"""
L3: a TC(20,1) built from the SRDB sets the flight software parameter the
SRDB says it does (#237).

The b-dot dipole limit is taken from the SRDB entry aocs.ctrl.bdot_max_dipole,
set in obsw_sim with TC(20,1) and then shown to limit the b-dot dipoles in
SAFE; the ADCS gain Kp, which had the same ID before SVF-DEV-233, is read
back unchanged.

Implements: SVF-DEV-233
"""
from __future__ import annotations

import os
import struct
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from svf.models.dhs.obc import MODE_NOMINAL, MODE_SAFE
from svf.models.dhs.obc_emulator import OBCEmulatorAdapter
from svf.pus.tc import PusTcBuilder, PusTcPacket
from svf.srdb.loader import SrdbLoader
from svf.stores.command_store import CommandStore
from svf.stores.parameter_store import ParameterStore

_repo = Path(__file__).parent.parent.parent
_candidates = [
    Path(p) for p in (os.environ.get("OBSW_SIM"),) if p
] + [
    _repo / "bin" / "obsw_sim",
    _repo.parent / "openobsw" / "build" / "sim" / "obsw_sim",
]
OBSW_SIM = next((p for p in _candidates if p.exists()), _candidates[0])

pytestmark = pytest.mark.skipif(
    not OBSW_SIM.exists(), reason=f"obsw_sim not found at {OBSW_SIM}"
)

DT = 0.1
ADCS_KP_ID, ADCS_KP_DEFAULT = 0x20A1, 0.5      # openobsw v0.20 parameters.yaml, sim/main.c


def _srdb_id(name: str) -> int:
    loader = SrdbLoader()
    for f in sorted((_repo / "srdb" / "baseline").glob("*.yaml")):
        loader.load_baseline(f)
    defn = loader.build().get(name)
    assert defn is not None and defn.pus is not None, name
    return defn.pus.parameter_id


class _Obsw:
    def __init__(self) -> None:
        self.store, self.cmd = ParameterStore(), CommandStore()
        self.adapter = OBCEmulatorAdapter(sim_path=OBSW_SIM, sync_protocol=MagicMock(),
                                          store=self.store, command_store=self.cmd,
                                          sync_timeout=5.0)
        self.t, self.seq = 0.0, 0
        self.tm: list[tuple[int, int, bytes]] = []
        self.field = (2.0e-5, -1.0e-5, 3.5e-5)

    def run(self, ticks: int) -> None:
        for _ in range(ticks):
            for axis, value in zip("xyz", self.field):
                self.store.write(f"aocs.mag.field_{axis}", value, t=self.t, model_id="mag")
            self.adapter.do_step(t=self.t, dt=DT)
            self.t = round(self.t + DT, 6)
        self.tm += [(p.service, p.subservice, p.app_data) for p in self.adapter.get_tm_queue()]

    def tc(self, service: int, subservice: int, data: bytes) -> None:
        self.seq += 1
        self.adapter.receive_tc(PusTcBuilder().build(PusTcPacket(
            apid=0x010, sequence_count=self.seq, service=service,
            subservice=subservice, app_data=data)))

    def dipoles(self) -> list[float]:
        out = []
        for a in "xyz":
            e = self.cmd.peek(f"aocs.mtq.dipole_{a}")
            assert e is not None
            out.append(e.value)
        return out

    def get(self, pid: int) -> float:
        self.tm.clear()
        self.tc(20, 3, struct.pack(">H", pid))
        self.run(2)
        reports = [d for s, ss, d in self.tm if (s, ss) == (20, 2)
                   and struct.unpack_from(">H", d, 0)[0] == pid]
        assert reports, f"no TM(20,2) for 0x{pid:04X}"
        return float(struct.unpack_from(">f", reports[-1], 2)[0])


@pytest.mark.requirement("SVF-DEV-233")
def test_srdb_dipole_limit_id_limits_the_flight_software_bdot() -> None:
    limit = 2.0
    dipole_id = _srdb_id("aocs.ctrl.bdot_max_dipole")
    obsw = _Obsw()
    obsw.adapter.initialise()
    try:
        obsw.store.write("aocs.mag.status", 1.0, t=0.0, model_id="mag")
        obsw.run(5)
        obsw.adapter.receive("dhs.obc.mode_cmd", float(MODE_NOMINAL))   # S20 set: NOMINAL only
        obsw.run(5)
        obsw.tc(20, 1, struct.pack(">Hf", dipole_id, limit))
        obsw.run(3)
        assert not [d for s, ss, d in obsw.tm if (s, ss) == (1, 2)], "TC(20,1) rejected"

        assert obsw.get(dipole_id) == pytest.approx(limit)
        assert obsw.get(ADCS_KP_ID) == pytest.approx(ADCS_KP_DEFAULT), \
            "the TC set the ADCS gain Kp, not the dipole limit"

        obsw.adapter.receive("dhs.obc.mode_cmd", float(MODE_SAFE))       # b-dot runs in SAFE
        obsw.run(5)
        obsw.field = (obsw.field[0] + 3.0e-4, obsw.field[1], obsw.field[2] - 2.0e-4)
        obsw.run(1)                                                      # glitch: saturates
        peak = max(abs(v) for v in obsw.dipoles())
        mode = obsw.store.read("dhs.obc.mode")
        assert mode is not None and mode.value == float(MODE_SAFE)
        assert peak == pytest.approx(limit), f"b-dot dipole peak {peak}, limit {limit}"
    finally:
        obsw.adapter.teardown()
    health = obsw.adapter.link_health()
    assert health.healthy, "; ".join(health.problems())
