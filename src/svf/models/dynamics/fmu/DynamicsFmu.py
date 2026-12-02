"""
Wrapper for the SpacecraftDynamics FMI 2.0 co-simulation FMU (opensvf-kde).

Where the FMU is found, first match wins:
  1. an explicit path (``fmu:`` on the dynamics equipment in spacecraft.yaml,
     relative to that file, or ``fmu_path=`` from Python);
  2. the ``SVF_DYNAMICS_FMU`` environment variable;
  3. ``models/SpacecraftDynamics.fmu`` in a directory above this package (a
     repository checkout), then in the working directory.
An explicit path or the variable is used alone: a wrong one is an error, not
a reason to fall back to another FMU.

Implements: SVF-DEV-230
"""
from __future__ import annotations

import os
from pathlib import Path

FMU_ENV_VAR = "SVF_DYNAMICS_FMU"
FMU_NAME = "SpacecraftDynamics.fmu"


def dynamics_fmu_candidates(explicit: str | Path | None = None) -> list[Path]:
    """The places searched for the dynamics FMU, in order."""
    if explicit is not None:
        return [Path(explicit)]
    env = os.environ.get(FMU_ENV_VAR)
    if env:
        return [Path(env)]
    here = Path(__file__).resolve()
    return ([p / "models" / FMU_NAME for p in here.parents]
            + [Path.cwd() / "models" / FMU_NAME])


def find_dynamics_fmu(explicit: str | Path | None = None) -> Path:
    """The dynamics FMU to load; FileNotFoundError naming what was tried."""
    candidates = dynamics_fmu_candidates(explicit)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    if explicit is not None:
        where = f"the given path {candidates[0]}"
    elif os.environ.get(FMU_ENV_VAR):
        where = f"{FMU_ENV_VAR}={candidates[0]}"
    else:
        where = (f"models/{FMU_NAME} above the installed package or in the "
                 f"working directory ({Path.cwd()})")
    raise FileNotFoundError(
        f"{FMU_NAME} not found at {where}. Set 'fmu:' on the dynamics "
        f"equipment in spacecraft.yaml (relative to that file) or {FMU_ENV_VAR}; "
        f"the FMU is in models/ of the opensvf repository, not in the PyPI package."
    )


class DynamicsFmu:
    """Wrapper for the SpacecraftDynamics FMI 2.0 Co-Simulation FMU."""

    def __init__(self, initial_omega: list[float] | None = None,
                 fmu_path: str | Path | None = None) -> None:
        import fmpy

        self.fmu_path = str(find_dynamics_fmu(fmu_path))

        self.unzipdir = fmpy.extract(self.fmu_path)
        model_desc = fmpy.read_model_description(self.fmu_path)
        self.fmu = fmpy.instantiate_fmu(
            unzipdir=self.unzipdir,
            model_description=model_desc,
            fmi_type="CoSimulation",
        )
        self.fmu.instantiate()
        self.fmu.setupExperiment(startTime=0.0)
        
        self.vrs = {
            "tq_mtq_x": 0, "tq_mtq_y": 1, "tq_mtq_z": 2,
            "q_w": 3, "q_x": 4, "q_y": 5, "q_z": 6,
            "omega_x": 7, "omega_y": 8, "omega_z": 9,
            "b_field_x": 10, "b_field_y": 11, "b_field_z": 12,
        }
        
        self.fmu.enterInitializationMode()
        if initial_omega is not None:
            self.fmu.setReal(
                [self.vrs["omega_x"], self.vrs["omega_y"], self.vrs["omega_z"]],
                initial_omega,
            )
        self.fmu.exitInitializationMode()

    def step_at(self, t: float, dt: float, mechanical_torque: list[float]) -> dict[str, list[float]]:
        self.fmu.setReal(
            [self.vrs["tq_mtq_x"], self.vrs["tq_mtq_y"], self.vrs["tq_mtq_z"]],
            mechanical_torque,
        )
        self.fmu.doStep(currentCommunicationPoint=t, communicationStepSize=dt)
        q = self.fmu.getReal([self.vrs["q_w"], self.vrs["q_x"], self.vrs["q_y"], self.vrs["q_z"]])
        w = self.fmu.getReal([self.vrs["omega_x"], self.vrs["omega_y"], self.vrs["omega_z"]])
        b = self.fmu.getReal([self.vrs["b_field_x"], self.vrs["b_field_y"], self.vrs["b_field_z"]])
        return {"attitude": list(q), "omega": list(w), "b_field": list(b)}

    def step(self, dt: float, mechanical_torque: list[float], _t: float = 0.0) -> dict[str, list[float]]:
        return self.step_at(t=_t, dt=dt, mechanical_torque=mechanical_torque)
