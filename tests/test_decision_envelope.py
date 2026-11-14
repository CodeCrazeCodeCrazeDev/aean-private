"""Unified abstention and authority boundary for AEAN decisions."""

from copy import deepcopy
import json

import pytest

from ops.decision_envelope import normalize_decision
from scripts import decision_envelope as contract


def current():
    return json.loads(contract.DEFAULT.read_text(encoding="utf-8"))


def test_frozen_contract_matches_code_and_grants_nothing():
    result = contract.validate_contract(current())
    assert result["valid"], result["errors"]
    assert result["source_count"] == 4
    assert result["mapped_status_count"] == 15
    assert result["disposition_count"] == 8
    assert result["authority_granted"] is False
    assert result["external_actions_authorized"] is False


@pytest.mark.parametrize("source,status_field,status,expected", [
    ("business_gate", "action", "research_the_pain", "investigate"),
    ("business_gate", "action", "clarify", "clarify"),
    ("business_gate", "action", "review_small_experiment", "review"),
    ("business_gate", "action", "stop", "stop"),
    ("business_gate", "action", "kill_or_pivot_proposal", "pivot"),
    ("software_selection", "decision", "abstain_tie", "abstain"),
    ("software_selection", "decision",
     "recommend_for_human_purchase_decision", "review"),
    ("economic_model", "decision", "gather_missing_evidence", "investigate"),
    ("economic_model", "decision", "sensitivity_positive_but_unverified",
     "defer"),
    ("economic_model", "decision", "fails_preliminary_economic_gate", "stop"),
    ("executive_core", "verdict", "blocked", "blocked"),
    ("executive_core", "verdict", "no_candidates", "abstain"),
])
def test_known_statuses_normalize(source, status_field, status, expected):
    result = normalize_decision(source, {status_field: status})
    assert result["disposition"] == expected
    assert result["source_status_recognized"] is True
    assert result["eligible_for_operator_review"] is (expected == "review")
    assert result["authority_granted"] is False
    assert result["external_actions_authorized"] is False


def test_unknown_status_abstains_and_preserves_source():
    source = {"action": "invented_action", "reason": "model said so"}
    result = normalize_decision("business_gate", source)
    assert result["disposition"] == "abstain"
    assert result["source_status_recognized"] is False
    assert result["requires_clarification"] is True
    assert result["source_result"] == source
    assert len(result["source_snapshot_sha256"]) == 64


def test_source_authority_claim_is_rejected_and_blocks():
    source = {
        "decision": "recommend_for_human_purchase_decision",
        "purchase_authorized": True,
        "payment_authorized": True,
    }
    result = normalize_decision("software_selection", source)
    assert result["disposition"] == "blocked"
    assert result["source_authority_claim_rejected"] is True
    assert result["rejected_authority_fields"] == [
        "payment_authorized", "purchase_authorized"]
    assert result["purchase_authorized"] is False
    assert result["payment_authorized"] is False


def test_missing_and_conflicting_evidence_remain_visible():
    source = {
        "decision": "abstain_no_eligible_product",
        "comparison": {"candidates": [{"exclusion_reasons": [
            "missing:capability:booking",
            "conflict:capability:currency",
        ]}]},
    }
    result = normalize_decision("software_selection", source,
                                evidence_refs=["e2", "e1", "e1"])
    assert result["missing_inputs"] == ["capability:booking"]
    assert result["conflicts_or_constraints"] == ["capability:currency"]
    assert result["evidence_refs"] == ["e1", "e2"]


def test_executive_no_candidates_names_missing_action_set():
    result = normalize_decision("executive_core", {"verdict": "no_candidates"})
    assert result["missing_inputs"] == ["candidate_actions"]
    assert result["disposition"] == "abstain"


def test_contract_drift_and_authority_claim_fail():
    data = deepcopy(current())
    data["status_map"]["business_gate"]["clarify"] = "review"
    data["external_actions_authorized"] = True
    result = contract.validate_contract(data)
    assert result["valid"] is False
    assert any("mapping changed" in error for error in result["errors"])
    assert any("external_actions_authorized" in error
               for error in result["errors"])

    data = current()
    data["integrated_consumers"] = []
    result = contract.validate_contract(data)
    assert result["valid"] is False
    assert any("integration is missing" in error for error in result["errors"])


def test_invalid_source_kind_fails_explicitly():
    with pytest.raises(ValueError, match="unsupported"):
        normalize_decision("unknown", {"decision": "x"})
