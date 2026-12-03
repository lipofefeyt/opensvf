"""
SVF KDE Equipment
NativeEquipment wrapper around the C++ Kinematics and Dynamics Engine FMU.

Bridges the opensvf-kde FMI 2.0 Co-Simulation binary into the SVF tick loop
with SRDB-canonical port names.

Port mapping:
  IN:  aocs.mtq.torque_x/y/z  ← MTQ generated torques (Nm)
       aocs.rw1/rw2/rw3.torque ← torque the reaction wheels on the body
                              x, y, z axes took (Nm)
  OUT: aocs.truth.rate_x/y/z  → GYRO/CSS truth input (rad/s)
       aocs.mag.true_x/y/z    → MAG truth input (T)
       aocs.attitude.quaternion_w/x/y/z → ParameterStore

The FMU integrates I dw/dt = tau - w x (I w) for a body torque tau and has
no wheel state, so the wheels are coupled here: each tick the FMU gets

    tau = tau_mtq - tau_rw

where tau_rw is the torque the wheels took (their change of momentum), so
the body gets the opposite and momentum is exchanged exactly along each
axis. The gyroscopic term -w x h_rw of the wheel momentum is not applied:
added from outside the FMU with the previous tick's rate it is an explicit
rotation update, which grows without bound at the rates a wheel can give a
small body. It needs the wheel momentum inside the FMU (opensvf-kde).
Wheels rw1, rw2 and rw3 are on the body x, y and z axes, the IDs the OBC
adapter commands.

Implements: KDE-001, KDE-002, KDE-003, KDE-004, SVF-DEV-061, SVF-DEV-230,
SVF-DEV-234
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from svf.core.abstractions import SyncProtocol
from svf.core.equipment import PortDefinition, PortDirection
from svf.core.native_equipment import NativeEquipment
from svf.stores.parameter_store import ParameterStore
from svf.stores.command_store import CommandStore

logger = logging.getLogger(__name__)

# Reaction wheels on the body x, y, z axes (the IDs OBCEmulatorAdapter
# commands: rw_torque_x/y/z -> aocs.rw1/rw2/rw3.torque_cmd).
_WHEELS = ("rw1", "rw2", "rw3")


def make_kde_equipment(
    sync_protocol: SyncProtocol,
    store: ParameterStore,
    command_store: Optional[CommandStore] = None,
    initial_omega: Optional[list[float]] = None,
    fmu_path: Optional[str | Path] = None,
) -> NativeEquipment:
    """
    Create a KDE NativeEquipment wrapping the SpacecraftDynamics FMU.

    Inputs:
        aocs.mtq.torque_x/y/z   -  mechanical torques from MTQ (Nm)

    Outputs:
        aocs.truth.rate_x/y/z            -  true angular rates (rad/s)
        aocs.mag.true_x/y/z              -  true magnetic field (T)
        aocs.attitude.quaternion_w/x/y/z  -  true attitude quaternion

    ``fmu_path`` names the FMU; without it the FMU is searched for as
    ``find_dynamics_fmu()`` describes. The search runs here, so a missing FMU
    fails when the spacecraft is built, not at the first tick.
    """
    from svf.models.dynamics.fmu.DynamicsFmu import DynamicsFmu, find_dynamics_fmu

    fmu_file = find_dynamics_fmu(fmu_path)
    dynamics: Optional[DynamicsFmu] = None
    sim_time: list[float] = [0.0]

    def _kde_step(eq: NativeEquipment, t: float, dt: float) -> None:
        nonlocal dynamics
        if dynamics is None:
            return

        mtq = [eq.read_port(f"aocs.mtq.torque_{a}") for a in "xyz"]
        tau_rw = [eq.read_port(f"aocs.{w}.torque") for w in _WHEELS]
        torque = [mtq[i] - tau_rw[i] for i in range(3)]

        state = dynamics.step_at(t=sim_time[0], dt=dt, mechanical_torque=torque)
        sim_time[0] += dt

        eq.write_port("aocs.truth.rate_x", state["omega"][0])
        eq.write_port("aocs.truth.rate_y", state["omega"][1])
        eq.write_port("aocs.truth.rate_z", state["omega"][2])

        eq.write_port("aocs.mag.true_x", state["b_field"][0])
        eq.write_port("aocs.mag.true_y", state["b_field"][1])
        eq.write_port("aocs.mag.true_z", state["b_field"][2])

        eq.write_port("aocs.attitude.quaternion_w", state["attitude"][0])
        eq.write_port("aocs.attitude.quaternion_x", state["attitude"][1])
        eq.write_port("aocs.attitude.quaternion_y", state["attitude"][2])
        eq.write_port("aocs.attitude.quaternion_z", state["attitude"][3])

        logger.debug(
            f"[kde] t={t:.2f} ω=({state['omega'][0]:.4f},"
            f"{state['omega'][1]:.4f},{state['omega'][2]:.4f}) rad/s"
        )

    eq = NativeEquipment(
        equipment_id="kde",
        ports=[
            PortDefinition("aocs.mtq.torque_x", PortDirection.IN,
                           unit="Nm", description="MTQ torque X"),
            PortDefinition("aocs.mtq.torque_y", PortDirection.IN,
                           unit="Nm", description="MTQ torque Y"),
            PortDefinition("aocs.mtq.torque_z", PortDirection.IN,
                           unit="Nm", description="MTQ torque Z"),
            *[PortDefinition(f"aocs.{w}.torque", PortDirection.IN, unit="Nm",
                             description=f"Torque the reaction wheel on body {axis} took")
              for w, axis in zip(_WHEELS, "xyz")],
            PortDefinition("aocs.truth.rate_x", PortDirection.OUT,
                           unit="rad/s", description="True angular rate X"),
            PortDefinition("aocs.truth.rate_y", PortDirection.OUT,
                           unit="rad/s", description="True angular rate Y"),
            PortDefinition("aocs.truth.rate_z", PortDirection.OUT,
                           unit="rad/s", description="True angular rate Z"),
            PortDefinition("aocs.mag.true_x", PortDirection.OUT,
                           unit="T", description="True magnetic field X"),
            PortDefinition("aocs.mag.true_y", PortDirection.OUT,
                           unit="T", description="True magnetic field Y"),
            PortDefinition("aocs.mag.true_z", PortDirection.OUT,
                           unit="T", description="True magnetic field Z"),
            PortDefinition("aocs.attitude.quaternion_w", PortDirection.OUT,
                           description="True attitude quaternion W"),
            PortDefinition("aocs.attitude.quaternion_x", PortDirection.OUT,
                           description="True attitude quaternion X"),
            PortDefinition("aocs.attitude.quaternion_y", PortDirection.OUT,
                           description="True attitude quaternion Y"),
            PortDefinition("aocs.attitude.quaternion_z", PortDirection.OUT,
                           description="True attitude quaternion Z"),
        ],
        step_fn=_kde_step,
        sync_protocol=sync_protocol,
        store=store,
        command_store=command_store,
    )

    # Lazy-initialise FMU on first initialise() call
    original_initialise = eq.initialise

    def _initialise(start_time: float = 0.0) -> None:
        nonlocal dynamics
        dynamics = DynamicsFmu(initial_omega=initial_omega, fmu_path=fmu_file)
        sim_time[0] = start_time
        logger.info("[kde] SpacecraftDynamics FMU initialised")
        original_initialise(start_time)

    eq.initialise = _initialise  # type: ignore[method-assign]
    return eq
