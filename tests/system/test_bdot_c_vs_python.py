"""
L3: openobsw's C b-dot (obsw_sim, SAFE mode) against opensvf's Python
reference controller, for the same magnetometer history (#226).

Both get the same field, tick by tick: the adapter sends it to obsw_sim in
the sensor frame, as float32, and the Python controller gets the same float32
values. The dipoles obsw_sim returns in the actuator frame are compared with
the Python ones at every tick. The history covers a slow and a fast tumble
and a magnetometer glitch large enough to saturate the dipoles, so the
finite difference, the high-pass filter and the saturation are all exercised.

obsw_sim runs with its defaults (gain 1e4, max dipole 10 Am2, HPF tau 15 s,
openobsw sim/main.c); the Python controller is given the same values.

Implements: SVF-DEV-232
"""
from __future__ import annotations

import math
import os
import struct
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from svf.models.aocs.bdot_controller import make_bdot_controller
from svf.models.dhs.obc_emulator import OBCEmulatorAdapter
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
TICKS = 400
# obsw_sim defaults (sim/main.c S20 table and bdot_cfg, openobsw v0.20)
GAIN, MAX_DIPOLE, HPF_TAU = 1.0e4, 10.0, 15.0
# The C side computes in float32 (field, dt from float32 sim_time, filter
# state); after the glitch the filter state carries its rounding for a few
# seconds: largest difference 3.4e-6 Am2 against obsw_sim v0.20. ATOL is a
# millionth of the saturation limit.
RTOL, ATOL = 1e-3, 1e-5     # Am2


def _f32(x: float) -> float:
    return float(struct.unpack("<f", struct.pack("<f", x))[0])


def _field(k: int) -> tuple[float, float, float]:
    """A tumbling field (~40 uT) with a rate change and a glitch, in T."""
    t = k * DT
    rate = 0.05 if k < 200 else 0.4                        # rad/s
    angle = rate * t if k < 200 else 0.05 * 20.0 + 0.4 * (t - 20.0)
    c, s = math.cos(angle), math.sin(angle)
    b0 = (2.0e-5, -1.0e-5, 3.5e-5)
    b = (c * b0[0] - s * b0[1], s * b0[0] + c * b0[1], b0[2])
    if 300 <= k < 303:                                     # glitch: saturates
        b = (b[0] + 3.0e-4, b[1], b[2] - 2.0e-4)
    return (_f32(b[0]), _f32(b[1]), _f32(b[2]))


def _c_dipoles() -> list[tuple[float, float, float]]:
    store, cmd = ParameterStore(), CommandStore()
    adapter = OBCEmulatorAdapter(sim_path=OBSW_SIM, sync_protocol=MagicMock(),
                                 store=store, command_store=cmd, sync_timeout=5.0)
    adapter.initialise()
    out: list[tuple[float, float, float]] = []
    try:
        store.write("aocs.mag.status", 1.0, t=0.0, model_id="mag")
        for k in range(TICKS):
            t = round(k * DT, 6)
            for axis, value in zip("xyz", _field(k)):
                store.write(f"aocs.mag.field_{axis}", value, t=t, model_id="mag")
            adapter.do_step(t=t, dt=DT)
            entries = [cmd.peek(f"aocs.mtq.dipole_{a}") for a in "xyz"]
            assert all(e is not None for e in entries), f"no actuator frame at tick {k}"
            out.append(tuple(e.value for e in entries))   # type: ignore[union-attr,misc]
    finally:
        adapter.teardown()
    health = adapter.link_health()
    assert health.healthy, "; ".join(health.problems())
    mode = store.read("dhs.obc.mode")
    assert mode is not None and mode.value == 1.0, "obsw_sim left SAFE: b-dot did not run"
    return out


def _python_dipoles(hpf_tau: float) -> list[tuple[float, float, float]]:
    bdot = make_bdot_controller(MagicMock(), ParameterStore(), gain=GAIN,
                                max_dipole=MAX_DIPOLE, hpf_tau=hpf_tau)
    bdot.receive("aocs.bdot.enable", 1.0)
    out: list[tuple[float, float, float]] = []
    for k in range(TICKS):
        for axis, value in zip("xyz", _field(k)):
            bdot.receive(f"aocs.mag.field_{axis}", value)
        bdot.do_step(t=round(k * DT, 6), dt=DT)
        out.append(tuple(bdot.read_port(f"aocs.mtq.dipole_{a}") for a in "xyz"))  # type: ignore[misc]
    return out


def _mismatches(c: list[tuple[float, float, float]],
                py: list[tuple[float, float, float]]) -> list[str]:
    return [f"tick {k} axis {'xyz'[i]}: C {cv:.6g} Python {pv:.6g}"
            for k, (cr, pr) in enumerate(zip(c, py))
            for i, (cv, pv) in enumerate(zip(cr, pr))
            if abs(cv - pv) > RTOL * abs(pv) + ATOL]


@pytest.fixture(scope="module")
def c_dipoles() -> list[tuple[float, float, float]]:
    return _c_dipoles()


@pytest.mark.requirement("SVF-DEV-232")
def test_python_bdot_matches_obsw_bdot_tick_by_tick(
    c_dipoles: list[tuple[float, float, float]],
) -> None:
    py = _python_dipoles(HPF_TAU)
    bad = _mismatches(c_dipoles, py)
    assert not bad, f"{len(bad)} mismatches, first: " + "; ".join(bad[:5])

    # The history exercised what it is meant to: commands, and saturation.
    peak = max(abs(v) for row in c_dipoles for v in row)
    assert peak == pytest.approx(MAX_DIPOLE)
    assert sum(1 for row in c_dipoles if any(abs(v) > 1e-3 for v in row)) > TICKS // 2


@pytest.mark.requirement("SVF-DEV-232")
def test_comparison_tells_the_filter_apart(
    c_dipoles: list[tuple[float, float, float]],
) -> None:
    """Without the high-pass filter (the Python controller before
    SVF-DEV-232) the same comparison fails: it can detect a divergence."""
    assert len(_mismatches(c_dipoles, _python_dipoles(0.0))) > TICKS // 4
