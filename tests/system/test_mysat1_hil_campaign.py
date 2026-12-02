"""
L3: the MySat-1 HIL campaign, as shipped, against the pinned openobsw obsw_sim.

freertos_hil_campaign.yaml names spacecraft_hil.yaml (pipe mode, bin/obsw_sim)
and is run unchanged through the same CampaignRunner as `svf campaign`, so the
MySat-1 HIL configuration stays exercised in CI (#230).

Implements: SVF-DEV-231
"""
from __future__ import annotations

from pathlib import Path

import pytest

from svf.campaign.campaign_runner import CampaignRunner
from svf.campaign.procedure import Verdict

_repo = Path(__file__).parent.parent.parent
_campaign = _repo / "mission_mysat1" / "campaigns" / "freertos_hil_campaign.yaml"
OBSW_SIM = _repo / "bin" / "obsw_sim"      # spacecraft_hil.yaml: ../bin/obsw_sim

pytestmark = pytest.mark.skipif(
    not OBSW_SIM.exists(),
    reason=f"obsw_sim not found at {OBSW_SIM} (bash scripts/build_obsw_sim.sh)",
)


@pytest.mark.requirement("SVF-DEV-231")
def test_mysat1_hil_campaign_runs_on_obsw_sim() -> None:
    report = CampaignRunner.from_yaml(_campaign).run()

    assert report.spacecraft.endswith("spacecraft_hil.yaml")
    verdicts = {r.procedure_id: r.verdict for r in report.results}
    errors = {r.procedure_id: r.error for r in report.results}
    assert verdicts == {
        "TC-HIL-001": Verdict.PASS,
        "TC-HIL-002": Verdict.PASS,
        "TC-HIL-003": Verdict.PASS,
        # The host obsw_sim does not run FreeRTOS: no diagnostics to check.
        "TC-HIL-004": Verdict.INCONCLUSIVE,
    }, errors

    for result in report.results:
        if result.verdict != Verdict.PASS:
            continue
        link = result.link
        assert link is not None, result.procedure_id
        assert link["tm_parsed"] > 0, result.procedure_id
        assert link["tm_dropped"] == 0, result.procedure_id
        assert link["desyncs"] == 0, result.procedure_id
        assert link["tc_syncs_missed"] == 0, result.procedure_id
        assert link["healthy"], result.procedure_id
