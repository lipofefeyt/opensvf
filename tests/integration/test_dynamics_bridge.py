"""
SVF Integration Test  -  Spacecraft Dynamics FMU Bridge
Exercises the FMPy bridge to the compiled C++ kinematics and dynamics engine.
Implements: KDE-001, KDE-002, KDE-003, SVF-DEV-061
"""

import pytest
from svf.models.dynamics.fmu.DynamicsFmu import DynamicsFmu

@pytest.mark.requirement("KDE-001", "KDE-002", "KDE-003", "KDE-004", "SVF-DEV-061")
def test_physics_bridge() -> None:
    """
    Verifies that the Python ctypes bridge successfully passes float arrays to the 
    C++ FMI interface and retrieves the numerically integrated results.
    """
    dynamics = DynamicsFmu()
    
    # Verify B-Field is present (KDE-004)
    state = dynamics.step(dt=0.0, mechanical_torque=[0.0, 0.0, 0.0])
    assert "b_field" in state
    assert len(state["b_field"]) == 3

    # 1. Verify Initial State
    state = dynamics.step(dt=0.0, mechanical_torque=[0.0, 0.0, 0.0])
    assert state['omega'] == [0.0, 0.0, 0.0], "Initial angular velocity should be zero."
    
    # 2. Apply Y-axis torque for 1 second (10 ticks of 0.1s)
    for _ in range(10):
        state = dynamics.step(dt=0.1, mechanical_torque=[0.0, 1.0, 0.0])
        
    # 3. Verify State Evolution
    assert state['omega'][1] > 0.0, "Y-axis angular velocity should be positive!"
    assert state['attitude'][0] != 1.0, "Attitude quaternion should have evolved!"

@pytest.mark.requirement("SVF-DEV-230")
def test_spacecraft_fmu_runs_without_a_checkout(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """After pip install: no models/ above the package or in the working
    directory; the FMU named by 'fmu:' in spacecraft.yaml drives the run."""
    import shutil
    import svf.models.dynamics.fmu.DynamicsFmu as dynamics_fmu
    from pathlib import Path
    from svf.config.spacecraft import SpacecraftLoader

    site = tmp_path / "site-packages" / "svf" / "models" / "dynamics" / "fmu"
    site.mkdir(parents=True)
    monkeypatch.setattr(dynamics_fmu, "__file__", str(site / "DynamicsFmu.py"))
    monkeypatch.delenv(dynamics_fmu.FMU_ENV_VAR, raising=False)
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    with pytest.raises(FileNotFoundError):
        dynamics_fmu.find_dynamics_fmu()          # the situation of #228

    mission = tmp_path / "mission"
    (mission / "plant").mkdir(parents=True)
    repo_fmu = Path(__file__).parents[2] / "models" / "SpacecraftDynamics.fmu"
    shutil.copy(repo_fmu, mission / "plant" / "SpacecraftDynamics.fmu")
    cfg = mission / "spacecraft.yaml"
    cfg.write_text(
        "spacecraft: Test\nequipment:\n  - id: kde\n    model: dynamics\n"
        "    fmu: plant/SpacecraftDynamics.fmu\n"
        "simulation:\n  dt: 0.1\n  stop_time: 0.5\n", encoding="utf-8")

    master = SpacecraftLoader.load(cfg)
    master.run()
    field = master._param_store.read("aocs.mag.true_x")
    assert field is not None and field.value != 0.0
