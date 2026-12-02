"""
Where the dynamics model finds SpacecraftDynamics.fmu (#228).

"Installed" tests move this module's __file__ to a tmp_path site-packages and
the working directory to an empty directory, which is the situation after
`pip install opensvf`: no models/ anywhere above the package.

Implements: SVF-DEV-230
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import svf.models.dynamics.fmu.DynamicsFmu as dynamics_fmu
from svf.config.spacecraft import SpacecraftConfigError, SpacecraftLoader
from svf.config.validator import SpacecraftValidator
from svf.models.dynamics.fmu.DynamicsFmu import FMU_ENV_VAR, find_dynamics_fmu

_REPO_FMU = Path(__file__).parents[2] / "models" / "SpacecraftDynamics.fmu"


@pytest.fixture
def installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """No checkout: package under site-packages, working directory empty."""
    site = tmp_path / "venv" / "lib" / "site-packages" / "svf" / "models" / "dynamics" / "fmu"
    site.mkdir(parents=True)
    monkeypatch.setattr(dynamics_fmu, "__file__", str(site / "DynamicsFmu.py"))
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    monkeypatch.delenv(FMU_ENV_VAR, raising=False)
    return work


def _spacecraft(directory: Path, fmu_line: str = "") -> Path:
    cfg = directory / "spacecraft.yaml"
    cfg.write_text(
        "spacecraft: Test\n"
        "equipment:\n"
        "  - id: kde\n"
        "    model: dynamics\n"
        + fmu_line
        + "simulation:\n  dt: 0.1\n  stop_time: 0.2\n",
        encoding="utf-8",
    )
    return cfg


@pytest.mark.requirement("SVF-DEV-230")
def test_checkout_finds_the_repository_fmu(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(FMU_ENV_VAR, raising=False)
    assert find_dynamics_fmu() == _REPO_FMU.resolve()


@pytest.mark.requirement("SVF-DEV-230")
def test_installed_package_without_a_path_fails_and_says_what_to_set(installed: Path) -> None:
    with pytest.raises(FileNotFoundError) as exc:
        find_dynamics_fmu()
    message = str(exc.value)
    assert "above the installed package or in the working directory" in message
    assert "'fmu:'" in message and FMU_ENV_VAR in message and "PyPI" in message


@pytest.mark.requirement("SVF-DEV-230")
def test_environment_variable_names_the_fmu(installed: Path,
                                            monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FMU_ENV_VAR, str(_REPO_FMU))
    assert find_dynamics_fmu() == _REPO_FMU


@pytest.mark.requirement("SVF-DEV-230")
def test_wrong_explicit_path_does_not_fall_back(monkeypatch: pytest.MonkeyPatch,
                                                tmp_path: Path) -> None:
    """In a checkout the repository FMU exists, but a named one is used alone."""
    monkeypatch.delenv(FMU_ENV_VAR, raising=False)
    missing = tmp_path / "other.fmu"
    with pytest.raises(FileNotFoundError, match="the given path"):
        find_dynamics_fmu(missing)
    monkeypatch.setenv(FMU_ENV_VAR, str(missing))
    with pytest.raises(FileNotFoundError, match=f"{FMU_ENV_VAR}="):
        find_dynamics_fmu()


@pytest.mark.requirement("SVF-DEV-230")
def test_spacecraft_fmu_is_relative_to_the_spacecraft_file(installed: Path,
                                                           tmp_path: Path) -> None:
    mission = tmp_path / "mission"
    (mission / "plant").mkdir(parents=True)
    shutil.copy(_REPO_FMU, mission / "plant" / "SpacecraftDynamics.fmu")
    cfg = _spacecraft(mission, "    fmu: plant/SpacecraftDynamics.fmu\n")

    assert SpacecraftValidator.from_file(cfg) == []
    master = SpacecraftLoader.load(cfg)
    assert "kde" in [m.equipment_id for m in master._models]


@pytest.mark.requirement("SVF-DEV-230")
def test_installed_package_without_fmu_is_a_validation_error(installed: Path,
                                                             tmp_path: Path) -> None:
    """svf validate reports it before a run; loading fails with the same advice."""
    cfg = _spacecraft(tmp_path)
    issues = SpacecraftValidator.from_file(cfg)
    assert [i.code for i in issues] == ["DYNAMICS_FMU_NOT_FOUND"]
    assert "'fmu:'" in issues[0].message
    with pytest.raises(FileNotFoundError, match=FMU_ENV_VAR):
        SpacecraftLoader.load(cfg)


@pytest.mark.requirement("SVF-DEV-230")
def test_missing_spacecraft_fmu_is_a_config_error(tmp_path: Path) -> None:
    cfg = _spacecraft(tmp_path, "    fmu: plant/missing.fmu\n")
    assert [i.code for i in SpacecraftValidator.from_file(cfg)] == ["DYNAMICS_FMU_NOT_FOUND"]
    with pytest.raises(SpacecraftConfigError, match="FMU not found"):
        SpacecraftLoader.load(cfg)


@pytest.mark.requirement("SVF-DEV-230")
def test_fmu_on_a_model_without_one_is_a_config_error(tmp_path: Path) -> None:
    cfg = tmp_path / "spacecraft.yaml"
    cfg.write_text(
        "spacecraft: Test\nequipment:\n  - id: mag\n    model: magnetometer\n"
        "    fmu: plant/SpacecraftDynamics.fmu\n"
        "simulation:\n  dt: 0.1\n  stop_time: 0.2\n", encoding="utf-8")
    with pytest.raises(SpacecraftConfigError, match="'fmu' is not used by model 'magnetometer'"):
        SpacecraftLoader.load(cfg)
