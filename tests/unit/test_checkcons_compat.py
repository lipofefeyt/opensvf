"""
L1 tests for checkcons check [10/10] (compatibility pin and docs) and for
check [3/10] reading the frame structs from sim/sensor_inject.h only.

The opensvf and openobsw sides are written to tmp_path, so no openobsw
checkout is needed.

Implements: SVF-DEV-221, SVF-DEV-237, SVF-DEV-238
"""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from svf.models.dhs import obc_emulator
from svf.tools.checkcons import (
    ACTUATOR_FRAME_FIELD_TO_CMDSTORE_KEY,
    ACTUATOR_V5_FIELDS,
    SENSOR_FRAME_FIELD_TO_SVF_PORT,
    UNRELEASED,
    CheckResult,
    check_compatibility_pin,
    check_wire_protocol_c_side,
    wire_protocol_label,
)

_PIN = "v0.20"
_VERSION = "9.9.9"
_WIRE = list(obc_emulator.SUPPORTED_WIRE_PROTOCOLS)


def _svf(tmp_path: Path, *, yaml_pin: str = _PIN, readme_pin: str = _PIN,
         readme_wire: str = wire_protocol_label(_WIRE),
         pin: str = _PIN, yaml_wire: int | list[int] = _WIRE) -> Path:
    root = tmp_path / "opensvf"
    (root / "docs").mkdir(parents=True)
    (root / "pyproject.toml").write_text(f'[project]\nversion = "{_VERSION}"\n')
    (root / ".openobsw-version").write_text(pin + "\n")
    (root / "docs" / "compatibility.yaml").write_text(yaml.safe_dump({"releases": [{
        "opensvf": _VERSION, "openobsw": yaml_pin,
        "wire_protocol": yaml_wire,
        "sensor_frame_bytes": obc_emulator._SENSOR_LEN}]}))
    (root / "README.md").write_text(
        "| Package | Version | Notes |\n|---|---|---|\n"
        f"| opensvf | v{_VERSION} | Python 3.12 |\n"
        f"| openobsw | {readme_pin} (pinned in `.openobsw-version`) | "
        f"C11, wire protocol {readme_wire} |\n")
    return root


def _errors(root: Path) -> list[str]:
    result = CheckResult()
    check_compatibility_pin(root, None, result)
    return result.errors


@pytest.mark.requirement("SVF-DEV-221")
def test_compatibility_in_agreement_passes(tmp_path: Path) -> None:
    assert _errors(_svf(tmp_path)) == []


@pytest.mark.requirement("SVF-DEV-221")
def test_compatibility_row_disagreeing_with_pin_is_an_error(tmp_path: Path) -> None:
    errors = _errors(_svf(tmp_path, yaml_pin="v0.19"))
    assert len(errors) == 1
    assert "compatibility.yaml" in errors[0] and "v0.19" in errors[0]


@pytest.mark.requirement("SVF-DEV-221")
def test_missing_compatibility_row_is_an_error(tmp_path: Path) -> None:
    root = _svf(tmp_path)
    (root / "pyproject.toml").write_text('[project]\nversion = "9.9.10"\n')
    errors = _errors(root)
    assert any("no row for opensvf 9.9.10" in e for e in errors)


@pytest.mark.requirement("SVF-DEV-221")
def test_readme_disagreeing_with_pin_or_protocol_is_an_error(tmp_path: Path) -> None:
    errors = _errors(_svf(tmp_path, readme_pin="v0.18", readme_wire="v3"))
    assert any("README.md" in e and "v0.18" in e for e in errors)
    assert any("README.md" in e and "wire protocol v3" in e for e in errors)


@pytest.mark.requirement("SVF-DEV-238")
def test_naming_only_one_supported_protocol_is_an_error(tmp_path: Path) -> None:
    """Row and README must name every version the adapter accepts."""
    errors = _errors(_svf(tmp_path, yaml_wire=4, readme_wire="v4"))
    assert len(errors) == 2
    assert any("compatibility.yaml" in e and "wire_protocol is [4]" in e for e in errors)
    assert any("README.md" in e and "adapter speaks v4, v5" in e for e in errors)


@pytest.mark.requirement("SVF-DEV-221")
def test_pin_that_is_not_a_release_tag_is_an_error(tmp_path: Path) -> None:
    errors = _errors(_svf(tmp_path, pin="main", yaml_pin="main", readme_pin="main"))
    assert errors and all("not a release tag" in e for e in errors)


def _with_unreleased(root: Path, pin: str, first: bool = True) -> Path:
    """Add an "unreleased" row naming ``pin`` and move .openobsw-version to it."""
    path = root / "docs" / "compatibility.yaml"
    releases = yaml.safe_load(path.read_text())["releases"]
    row = {"opensvf": UNRELEASED, "openobsw": pin,
           "wire_protocol": _WIRE,
           "sensor_frame_bytes": obc_emulator._SENSOR_LEN}
    releases = [row] + releases if first else releases + [row]
    path.write_text(yaml.safe_dump({"releases": releases}))
    (root / ".openobsw-version").write_text("v0.21\n")
    readme = root / "README.md"
    readme.write_text(readme.read_text().replace(f"| openobsw | {_PIN} ", "| openobsw | v0.21 "))
    return root


@pytest.mark.requirement("SVF-DEV-237")
def test_unreleased_row_carries_the_moved_pin(tmp_path: Path) -> None:
    """The released row keeps the openobsw it was tested with."""
    assert _errors(_with_unreleased(_svf(tmp_path), "v0.21")) == []


@pytest.mark.requirement("SVF-DEV-237")
def test_unreleased_row_disagreeing_with_pin_is_an_error(tmp_path: Path) -> None:
    errors = _errors(_with_unreleased(_svf(tmp_path), "v0.22"))
    assert len(errors) == 1
    assert "opensvf unreleased" in errors[0] and "v0.22" in errors[0]


@pytest.mark.requirement("SVF-DEV-237")
def test_unreleased_row_must_be_the_first(tmp_path: Path) -> None:
    errors = _errors(_with_unreleased(_svf(tmp_path), "v0.21", first=False))
    assert any("must be the first" in e for e in errors)


@pytest.mark.requirement("SVF-DEV-237")
def test_unreleased_row_still_needs_the_released_row(tmp_path: Path) -> None:
    root = _with_unreleased(_svf(tmp_path), "v0.21")
    (root / "pyproject.toml").write_text('[project]\nversion = "9.9.10"\n')
    errors = _errors(root)
    assert any("no row for opensvf 9.9.10" in e for e in errors)


@pytest.mark.requirement("SVF-DEV-221")
def test_repository_compatibility_agrees_with_pin() -> None:
    assert _errors(Path(__file__).parents[2]) == []


def _struct(name: str, fields: list[str]) -> str:
    body = "\n".join(f"    float {f};" for f in fields)
    return f"typedef struct {{\n{body}\n}} {name};\n"


def _obsw(tmp_path: Path, canonical: bool = True,
          without: tuple[str, ...] = ()) -> Path:
    """An openobsw tree whose non-canonical frame copy has a renamed field."""
    root = tmp_path / "openobsw"
    sensor = list(SENSOR_FRAME_FIELD_TO_SVF_PORT)
    actuator = [f for f in ACTUATOR_FRAME_FIELD_TO_CMDSTORE_KEY if f not in without]
    stale = root / "contrib" / "svf_protocol" / "obsw_svf_protocol.h"
    stale.parent.mkdir(parents=True)
    stale.write_text(_struct("obsw_sensor_frame_t", ["renamed"] + sensor[1:])
                     + _struct("obsw_actuator_frame_t", actuator))
    if canonical:
        header = root / "sim" / "sensor_inject.h"
        header.parent.mkdir(parents=True)
        header.write_text(_struct("obsw_sensor_frame_t", sensor)
                          + _struct("obsw_actuator_frame_t", actuator))
    return root


@pytest.mark.requirement("SVF-DEV-221")
def test_c_structs_are_read_from_sensor_inject_h_only(tmp_path: Path) -> None:
    result = CheckResult()
    check_wire_protocol_c_side(_obsw(tmp_path), result)
    assert result.errors == []
    assert any("sensor_inject.h" in n for n in result.info)


@pytest.mark.requirement("SVF-DEV-221")
def test_missing_sensor_inject_h_warns_instead_of_reading_a_copy(tmp_path: Path) -> None:
    result = CheckResult()
    check_wire_protocol_c_side(_obsw(tmp_path, canonical=False), result)
    assert result.errors == []
    assert any("sensor_inject.h not found" in w for w in result.warnings)


@pytest.mark.requirement("SVF-DEV-238")
def test_v4_actuator_frame_without_thrust_is_accepted(tmp_path: Path) -> None:
    result = CheckResult()
    check_wire_protocol_c_side(_obsw(tmp_path, without=ACTUATOR_V5_FIELDS), result)
    assert result.errors == [] and result.warnings == []
    assert any("wire protocol v4" in n for n in result.info)


@pytest.mark.requirement("SVF-DEV-238")
def test_actuator_frame_with_part_of_the_thrust_is_an_error(tmp_path: Path) -> None:
    result = CheckResult()
    check_wire_protocol_c_side(_obsw(tmp_path, without=("thrust_y",)), result)
    assert len(result.errors) == 1 and "'thrust_y'" in result.errors[0]
