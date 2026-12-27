"""
The names the recovery-evidence PoC imports from opensvf stay as they are.

OrbitFabric/spacecraft-recovery-evidence-poc drives obsw_sim through the L3
thermal harness in tests/system/test_obsw_alignment.py and a few model
constants (see docs/system-tests.md, "Used outside opensvf"). They are not
public API, but opensvf promised to keep them stable, so a rename fails
here instead of only in the PoC. Change one only together with a note to
that project.

No obsw_sim is needed: nothing here starts the simulator, so it runs with
the unit tests.

Implements: SVF-DEV-239
"""
from __future__ import annotations

import inspect

import pytest

from svf.models.dhs.obc import MODE_NOMINAL, MODE_SAFE
from svf.models.dhs.obc_thermal import NOMINAL_RAW
from svf.pus.services.s12_monitoring import PusService12
from svf.stores.parameter_store import ParameterStore
from tests.system import test_obsw_alignment as alignment


@pytest.mark.requirement("SVF-DEV-239")
def test_poc_constants_keep_their_names_and_values() -> None:
    assert alignment.DT == 0.1
    assert alignment.OBC_TEMPERATURE_PARAM == 0x0001
    assert alignment.HARD_LIMIT_RAW == 1250.0
    assert alignment.FAULT_RAW == 1300.0
    assert alignment.TEMPERATURE_SOFT_LIMIT == 0x0050
    assert alignment.TEMPERATURE_HARD_LIMIT == 0x0051
    assert alignment.SAFE_MODE_ENTRY == 0x0002
    assert alignment.NOMINAL_ENTRY == 0x0005
    assert alignment.SEVERITY_HIGH == 4
    assert (MODE_SAFE, MODE_NOMINAL) == (1, 2)
    assert NOMINAL_RAW == 650.0


@pytest.mark.requirement("SVF-DEV-239")
def test_poc_helpers_keep_their_names_and_signatures() -> None:
    assert issubclass(alignment.ThermalHarness, alignment.ObswHarness)
    for method in ("run", "stick", "tc"):
        assert callable(getattr(alignment.ThermalHarness, method))
    assert list(inspect.signature(alignment.ThermalHarness.run).parameters) == ["self", "ticks"]
    assert list(inspect.signature(alignment.ThermalHarness.stick).parameters) == ["self", "raw"]
    assert list(inspect.signature(alignment._s1_failures).parameters) == ["packets"]
    assert inspect.isclass(PusService12)


@pytest.mark.requirement("SVF-DEV-239")
def test_poc_harness_exposes_the_adapter_store() -> None:
    """The PoC reads and subscribes through the private adapter._store."""
    h = alignment.ThermalHarness()
    assert isinstance(h.adapter._store, ParameterStore)
    assert h.thermal is not None and h.faults is not None
