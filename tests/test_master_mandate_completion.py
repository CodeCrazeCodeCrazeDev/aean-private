"""Executable honesty gates for master-mandate-completion-v1."""

from copy import deepcopy
import json
from pathlib import Path

from scripts.master_mandate_completion import validate_completion


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "audit/master_mandate_completion_v1.json"


def current():
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_current_record_validates_every_deliverable_and_source_contract():
    result = validate_completion(current())
    assert result["valid"], result["errors"]
    assert result["deliverable_count"] == 15
    assert result["complete_deliverable_count"] == 0
    assert result["source_verifier_count"] == 18
    assert result["source_verifiers_valid"] is True
    assert result["economic_replay_valid"] is True
    assert result["mandate_end_state_complete"] is False
    assert result["scale_authorized"] is False


def test_ids_order_artifacts_and_missing_proof_are_mandatory():
    data = current()
    data["deliverables"][0]["id"] = "D02"
    data["deliverables"][1]["artifacts"] = ["docs/not-real.md"]
    data["deliverables"][2]["missing_proof"] = []
    result = validate_completion(data)
    assert any("ordered D01-D15" in error for error in result["errors"])
    assert any("path missing" in error for error in result["errors"])
    assert any("explicit missing proof" in error for error in result["errors"])


def test_documentation_or_synthetic_work_cannot_become_completion():
    data = current()
    data["mandate_end_state_complete"] = True
    data["deliverables"][12]["complete"] = True
    result = validate_completion(data)
    assert any("end state cannot be marked complete" in error for error in result["errors"])
    assert any("D13 cannot be marked complete" in error for error in result["errors"])


def test_real_world_and_scale_claims_cannot_be_invented():
    data = current()
    data["program_claims"]["paying_customer_count"] = 1
    data["program_claims"]["genuine_entrepreneurial_intelligence_proven"] = True
    data["program_claims"]["scale_authorized"] = True
    result = validate_completion(data)
    assert any("paying_customer_count" in error for error in result["errors"])
    assert any("genuine_entrepreneurial_intelligence_proven" in error for error in result["errors"])
    assert any("scale_authorized" in error for error in result["errors"])


def test_next_gate_and_authority_boundaries_are_frozen():
    data = current()
    data["decision"]["next_gate"] = "launch_paid_marketplace"
    data["external_actions_authorized"] = True
    data["zero_new_spending"] = False
    result = validate_completion(data)
    assert any("next_gate" in error for error in result["errors"])
    assert any("external actions" in error for error in result["errors"])
    assert any("zero-new-spending" in error for error in result["errors"])


def test_source_verifier_failure_propagates(monkeypatch):
    data = current()
    broken = deepcopy(data)
    broken["deliverables"][1]["verifier"] = "unknown-v1"
    result = validate_completion(broken)
    assert any("unknown verifier" in error for error in result["errors"])
    assert any("missing source verifiers" in error for error in result["errors"])


def test_d11_cannot_drop_gate_a_source_verifiers():
    for verifier in ("gate-a-technical-evidence-v1",
                     "gate-a-participant-pack-v1",
                     "gate-a-operator-intake-v1",
                     "gate-a-review-inputs-v1",
                     "gate-a-status-v1"):
        data = current()
        d11 = next(row for row in data["deliverables"] if row["id"] == "D11")
        d11["verifiers"].remove(verifier)
        result = validate_completion(data)
        assert not result["valid"]
        assert any(f"missing source verifiers: {verifier}" == error
                   for error in result["errors"])


def test_d15_cannot_drop_current_goal_directive_verifier():
    data = current()
    d15 = next(row for row in data["deliverables"] if row["id"] == "D15")
    d15["verifier"] = None

    result = validate_completion(data)

    assert not result["valid"]
    assert "missing source verifiers: goal-directives-v1" in result["errors"]
