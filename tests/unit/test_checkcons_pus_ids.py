"""
L1 tests for checkcons check [11/11]: the SRDB's PUS parameter IDs against
openobsw's srdb/data/parameters.yaml (#237).

The openobsw side is a parameters.yaml written to tmp_path with the openobsw
v0.20 IDs the SRDB touches, so no openobsw checkout is needed.

Implements: SVF-DEV-233
"""
from __future__ import annotations

from pathlib import Path

import pytest

from svf.srdb.loader import SrdbLoader
from svf.tools.checkcons import CheckResult, check_pus_parameter_ids

_REPO = Path(__file__).parents[2]

# openobsw v0.20 parameters.yaml: the IDs the opensvf SRDB names or once used.
_OBSW_PARAMETERS = {
    "bdot_gain": 0x20A0, "adcs_kp": 0x20A1, "adcs_kd": 0x20A2, "bdot_hpf_tau": 0x20A3,
    "aocs_angle_err_rad": 0x20B0, "aocs_omega_mag": 0x20B1, "aocs_controller": 0x20B2,
    "bdot_mag_x": 0x20C0, "bdot_mag_y": 0x20C1, "bdot_mag_z": 0x20C2, "bdot_m_cmd_x": 0x20C3,
    "mtq_max_dipole": 0x3020,
    "sc_omega_x0": 0x3030, "sc_omega_y0": 0x3031, "sc_omega_z0": 0x3032,
    "obc_mode": 0x4001, "obc_obt": 0x4003, "obc_watchdog_status": 0x4004,
    "obc_memory_used_pct": 0x4006, "obc_health": 0x4008, "obc_reset_count": 0x4009,
    "obc_cpu_load": 0x400A,
}


def _obsw(tmp_path: Path, params: dict[str, int] = _OBSW_PARAMETERS) -> Path:
    root = tmp_path / "openobsw"
    (root / "srdb" / "data").mkdir(parents=True)
    body = "".join(f"  - id: 0x{pid:04X}\n    name: {name}\n    type: float32\n"
                   for name, pid in params.items())
    (root / "srdb" / "data" / "parameters.yaml").write_text("parameters:\n" + body)
    return root


def _param(name: str, pid: int, obsw: str | None = None) -> str:
    return (f"  {name}:\n"
            f"    description: test\n    unit: \"\"\n    dtype: float\n"
            f"    classification: TC\n    domain: AOCS\n    model_id: bdot\n"
            f"    pus:\n      apid: 0x101\n      service: 20\n      subservice: 1\n"
            f"      parameter_id: 0x{pid:04X}\n"
            + (f"      obsw: {obsw}\n" if obsw else ""))


def _svf(tmp_path: Path, *params: str) -> Path:
    root = tmp_path / "opensvf"
    (root / "srdb" / "baseline").mkdir(parents=True)
    (root / "srdb" / "baseline" / "aocs.yaml").write_text("parameters:\n" + "".join(params))
    return root


def _run(svf_root: Path, obsw_root: Path | None) -> CheckResult:
    result = CheckResult()
    check_pus_parameter_ids(svf_root, obsw_root, result)
    return result


@pytest.mark.requirement("SVF-DEV-233")
def test_repo_srdb_matches_openobsw_parameter_ids(tmp_path: Path) -> None:
    result = _run(_REPO, _obsw(tmp_path))
    assert result.errors == [] and result.warnings == []
    assert any("10 named as openobsw parameters" in n for n in result.info)


@pytest.mark.requirement("SVF-DEV-233")
def test_repo_srdb_has_no_duplicate_ids_without_openobsw() -> None:
    result = _run(_REPO, None)
    assert result.errors == []
    assert any("openobsw side skipped" in n for n in result.info)


@pytest.mark.requirement("SVF-DEV-233")
def test_dipole_limit_on_adcs_kp_is_an_error(tmp_path: Path) -> None:
    """The SRDB before SVF-DEV-233."""
    svf = _svf(tmp_path, _param("aocs.ctrl.bdot_max_dipole", 0x20A1))
    errors = _run(svf, _obsw(tmp_path)).errors
    assert len(errors) == 1
    assert "aocs.ctrl.bdot_max_dipole uses 0x20A1, openobsw's 'adcs_kp'" in errors[0]
    assert "'obsw: adcs_kp'" in errors[0]


@pytest.mark.requirement("SVF-DEV-233")
def test_named_parameter_renumbered_in_openobsw_is_an_error(tmp_path: Path) -> None:
    svf = _svf(tmp_path, _param("aocs.ctrl.bdot_max_dipole", 0x3020, "mtq_max_dipole"))
    moved = dict(_OBSW_PARAMETERS, mtq_max_dipole=0x3021)
    errors = _run(svf, _obsw(tmp_path, moved)).errors
    assert errors == ["[PUS-ID] aocs.ctrl.bdot_max_dipole is openobsw's 'mtq_max_dipole', "
                      "which is 0x3021, but the SRDB gives it 0x3020."]


@pytest.mark.requirement("SVF-DEV-233")
def test_named_parameter_missing_from_openobsw_is_an_error(tmp_path: Path) -> None:
    svf = _svf(tmp_path, _param("aocs.ctrl.bdot_max_dipole", 0x3020, "bdot_max_dipole"))
    errors = _run(svf, _obsw(tmp_path)).errors
    assert len(errors) == 1
    assert "names openobsw parameter 'bdot_max_dipole', which openobsw does not define" in errors[0]
    assert "0x3020 is 'mtq_max_dipole'" in errors[0]


@pytest.mark.requirement("SVF-DEV-233")
def test_duplicate_srdb_ids_are_an_error(tmp_path: Path) -> None:
    svf = _svf(tmp_path, _param("aocs.a.x", 0x2100), _param("aocs.b.y", 0x2100))
    errors = _run(svf, None).errors
    assert errors == ["[PUS-ID] parameter ID 0x2100 is used by aocs.a.x, aocs.b.y"]


@pytest.mark.requirement("SVF-DEV-233")
def test_unreadable_openobsw_parameters_is_a_warning_not_a_pass(tmp_path: Path) -> None:
    result = _run(_REPO, tmp_path / "no-such-checkout")
    assert result.errors == []
    assert len(result.warnings) == 1 and "skipping the openobsw side" in result.warnings[0]
    assert not any("compared with" in n for n in result.info)


@pytest.mark.requirement("SVF-DEV-233")
def test_srdb_loader_reads_and_exports_the_openobsw_name() -> None:
    loader = SrdbLoader()
    loader.load_baseline(_REPO / "srdb" / "baseline" / "aocs.yaml")
    defn = loader.build().get("aocs.ctrl.bdot_max_dipole")
    assert defn is not None and defn.pus is not None
    assert (defn.pus.parameter_id, defn.pus.obsw) == (0x3020, "mtq_max_dipole")
