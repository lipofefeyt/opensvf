"""
L1 tests for the equipment-ID warnings of SpacecraftValidator: models whose
ports the OBC adapter and the dynamics model use by fixed names.

Implements: SVF-DEV-228
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from svf.config.validator import ADAPTER_EQUIPMENT_IDS, SpacecraftValidator
from svf.tools.checkcons import (
    ACTUATOR_FRAME_FIELD_TO_CMDSTORE_KEY,
    SENSOR_FRAME_FIELD_TO_SVF_PORT,
)

_REPO = Path(__file__).parents[2]


def _cfg(obsw_type: str, *equipment: tuple[str, str]) -> dict[str, Any]:
    return {"spacecraft": "T", "obsw": {"type": obsw_type, "binary": "x"},
            "equipment": [{"id": i, "model": m} for i, m in equipment]}


def _warnings(cfg: dict[str, Any]) -> list[str]:
    return [i.message for i in SpacecraftValidator.fixed_port_id_warnings(cfg)]


@pytest.mark.requirement("SVF-DEV-228")
def test_renamed_sensors_and_actuators_warn_in_pipe_mode() -> None:
    msgs = _warnings(_cfg("pipe", ("mag1", "magnetometer"), ("gyro1", "gyroscope"),
                          ("mtq1", "magnetorquer"), ("str1", "star_tracker")))
    assert len(msgs) == 3
    assert any("magnetometer 'mag1'" in m and "Name the magnetometer 'mag'" in m for m in msgs)
    assert any("gyroscope 'gyro1'" in m for m in msgs)
    assert any("magnetorquer 'mtq1'" in m and "gets no command" in m for m in msgs)


@pytest.mark.requirement("SVF-DEV-228")
def test_default_ids_stub_mode_and_absent_models_do_not_warn() -> None:
    assert _warnings(_cfg("pipe", ("mag", "magnetometer"), ("gyro", "gyroscope"),
                          ("mtq", "magnetorquer"), ("rw2", "reaction_wheel"))) == []
    assert _warnings(_cfg("stub", ("mag1", "magnetometer"))) == []
    assert _warnings(_cfg("socket", ("css", "css"))) == []


@pytest.mark.requirement("SVF-DEV-228")
def test_dynamics_with_a_renamed_magnetometer_warns_in_any_mode() -> None:
    msgs = _warnings(_cfg("stub", ("kde", "dynamics"), ("mag1", "magnetometer")))
    assert len(msgs) == 1 and "aocs.mag.true_*" in msgs[0]


@pytest.mark.requirement("SVF-DEV-228")
def test_validate_reports_the_warnings_and_mission_files_have_none() -> None:
    issues = SpacecraftValidator()._run(_cfg("pipe", ("mag1", "magnetometer")), Path("."))
    assert [i.code for i in issues] == ["OBC_ADAPTER_EQUIPMENT_ID"]
    assert issues[0].severity == "warning"
    for f in [*(_REPO / "mission_mysat1").glob("spacecraft*.yaml"),
              _REPO / "docs" / "examples" / "integrate-obsw" / "spacecraft.yaml"]:
        assert [i for i in SpacecraftValidator.from_file(f)
                if i.code.endswith("_EQUIPMENT_ID")] == [], f.name


@pytest.mark.requirement("SVF-DEV-228")
def test_adapter_ids_match_the_wire_protocol_mapping() -> None:
    """The validator's table and checkcons' mapping name the same ports."""
    keys = set(SENSOR_FRAME_FIELD_TO_SVF_PORT.values()) | set(
        ACTUATOR_FRAME_FIELD_TO_CMDSTORE_KEY.values())
    prefixes = {k.split(".")[1] for k in keys if k.startswith("aocs.")}
    table = {i for ids, _ in ADAPTER_EQUIPMENT_IDS.values() for i in ids}
    assert prefixes == table


@pytest.mark.requirement("SVF-DEV-234")
def test_dynamics_with_a_wheel_off_the_body_axes_warns() -> None:
    msgs = _warnings(_cfg("stub", ("kde", "dynamics"), ("rw1", "reaction_wheel"),
                          ("rw_pitch", "reaction_wheel")))
    assert len(msgs) == 1
    assert "reaction wheel 'rw_pitch'" in msgs[0] and "does not reach the body" in msgs[0]
    assert _warnings(_cfg("stub", ("kde", "dynamics"), ("rw1", "reaction_wheel"),
                          ("rw3", "reaction_wheel"))) == []
    assert _warnings(_cfg("stub", ("rw_pitch", "reaction_wheel"))) == []   # no dynamics
