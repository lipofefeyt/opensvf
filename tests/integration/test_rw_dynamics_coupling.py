"""
Reaction wheel torque reaches the body through the dynamics model (#227).

With no external torque, the momentum the wheels take is the momentum the
body loses: I w + h_rw stays at zero on every axis (the FMU's inertia is
0.002 kg m2 on each axis, opensvf-kde's default). Driven model by model,
in the same tick, it holds to rounding; through spacecraft.yaml and
SimulationMaster the dynamics model sees the wheels one tick late, as it
sees the magnetorquer.

Implements: SVF-DEV-234
"""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from svf.config.spacecraft import SpacecraftLoader
from svf.models.aocs.reaction_wheel import make_reaction_wheel
from svf.models.dynamics.kde_equipment import make_kde_equipment
from svf.stores.parameter_store import ParameterStore

I_BODY = 0.002          # kg m2, opensvf-kde default inertia (diagonal)
DT = 0.1
_REPO = Path(__file__).parents[2]


@pytest.mark.requirement("SVF-DEV-234")
def test_wheel_momentum_is_taken_from_the_body() -> None:
    store = ParameterStore()
    kde = make_kde_equipment(MagicMock(), store)
    wheels = [make_reaction_wheel(MagicMock(), store, equipment_id=w)
              for w in ("rw1", "rw2", "rw3")]
    kde.initialise()
    for w in wheels:
        w.initialise()

    commands = (1.0e-3, 0.0, 2.0e-3)          # Nm on x, y, z; then coast
    peak_h = worst_l = 0.0
    for k in range(300):
        for wheel, c in zip(wheels, commands if k < 150 else (0.0, 0.0, 0.0)):
            wid = wheel.equipment_id
            wheel.receive(f"aocs.{wid}.torque_cmd", c)
            wheel.do_step(t=k * DT, dt=DT)
            kde.receive(f"aocs.{wid}.torque", wheel.read_port(f"aocs.{wid}.torque"))
        kde.do_step(t=k * DT, dt=DT)
        rate = [kde.read_port(f"aocs.truth.rate_{a}") for a in "xyz"]
        h = [w.read_port(f"aocs.{w.equipment_id}.momentum") for w in wheels]
        peak_h = max(peak_h, max(abs(x) for x in h))
        worst_l = max(worst_l, max(abs(I_BODY * rate[i] + h[i]) for i in range(3)))
        if k == 149:
            assert rate[0] < -1.0 and rate[2] < -1.0 and rate[1] == pytest.approx(0.0)

    assert peak_h > 0.01
    assert worst_l < 1e-9 * peak_h


@pytest.mark.requirement("SVF-DEV-234")
def test_spacecraft_yaml_wires_the_wheels_to_the_dynamics(tmp_path: Path) -> None:
    cfg = tmp_path / "spacecraft.yaml"
    cfg.write_text(
        "spacecraft: Test\nequipment:\n"
        f"  - id: kde\n    model: dynamics\n    fmu: {_REPO / 'models' / 'SpacecraftDynamics.fmu'}\n"
        "  - id: rw3\n    model: reaction_wheel\n"
        "simulation:\n  dt: 0.1\n  stop_time: 3.0\n", encoding="utf-8")
    command = 2.0e-3
    master = SpacecraftLoader.load(cfg)
    master._command_store.inject("aocs.rw3.torque_cmd", command, t=0.0, source_id="test")
    master.run()

    rate = master._param_store.read("aocs.truth.rate_z")
    h = master._param_store.read("aocs.rw3.momentum")
    assert rate is not None and h is not None
    assert h.value > 0.003 and rate.value < -1.0
    # One tick of lag: at most one tick of wheel momentum is not yet on the body.
    assert abs(I_BODY * rate.value + h.value) <= command * DT
