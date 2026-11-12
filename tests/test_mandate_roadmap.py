"""Executable gates for mandate-roadmap-v1."""

from copy import deepcopy
import json
from pathlib import Path

from scripts.mandate_roadmap import validate_roadmap


ROOT = Path(__file__).resolve().parents[1]
ROADMAP = ROOT / "audit/mandate_roadmap_v1.json"


def current():
    return json.loads(ROADMAP.read_text(encoding="utf-8"))


def test_current_roadmap_is_complete_in_structure_but_no_phase_is_qualified():
    result = validate_roadmap(current())
    assert result["valid"], result["errors"]
    assert result["phase_count"] == 9
    assert result["qualified_phases"] == []
    assert result["current_phase_gate"] == "phase_0_not_passed"
    assert result["scale_authorized"] is False


def test_missing_phase_or_evidence_fails():
    data = current()
    data["phases"].pop()
    result = validate_roadmap(data)
    assert not result["valid"]
    assert any("0 through 8" in error for error in result["errors"])
    data = current()
    data["phases"][0]["evidence"] = ["docs/does-not-exist.md"]
    result = validate_roadmap(data)
    assert any("evidence missing" in error for error in result["errors"])


def test_nonzero_authority_and_early_qualification_fail():
    data = current()
    data["phases"][0]["resources"]["cash_budget"]["current_authorized"] = "1"
    assert not validate_roadmap(data)["valid"]
    data = current()
    data["phases"][2]["status"] = "qualified"
    data["phases"][2]["phase_qualified"] = True
    result = validate_roadmap(data)
    assert any("qualified before dependencies" in error for error in result["errors"])


def test_marketplace_and_commercial_gates_are_mandatory():
    data = current()
    phase5 = data["phases"][5]
    for field in ("deliverables", "entry_criteria", "exit_criteria",
                  "stop_or_demotion", "milestones"):
        phase5[field] = ["placeholder"]
    phase5["resources"]["people_roles"] = ["placeholder"]
    phase5["resources"]["technical"] = ["placeholder"]
    result = validate_roadmap(data)
    assert any("phase 5 missing commerce gate" in error
               for error in result["errors"])
