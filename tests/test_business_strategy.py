"""Executable checks for business-strategy-v1."""

import json
from pathlib import Path

from scripts.business_strategy import validate_business_strategy


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "audit/business_strategy_v1.json"


def current():
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_current_strategy_is_complete_but_remains_preselection_research():
    result = validate_business_strategy(current())
    assert result["valid"], result["errors"]
    assert result["source_artifact_count"] == 4
    assert result["differentiation_hypothesis_count"] == 6
    assert result["segment_candidate_count"] == 5
    assert result["selected_segment_count"] == 0
    assert result["acquisition_channel_count"] == 4
    assert result["monetization_model_count"] == 10
    assert result["pricing_test_count"] == 3
    assert result["expansion_stage_count"] == 6
    assert result["strategy_metric_count"] == 16
    assert result["pivot_stop_rule_count"] == 8
    assert result["commercially_verified_offer_count"] == 0
    assert result["consenting_owner_count"] == 0
    assert result["real_customer_outcome_count"] == 0
    assert result["external_actions_authorized"] is False
    assert result["commercial_launch_authorized"] is False
    assert result["scale_authorized"] is False


def test_strategy_is_pinned_to_current_market_economic_and_mvi_evidence():
    data = current()
    data["source_artifacts"][0]["sha256"] = "0" * 64
    data["source_artifacts"][1]["path"] = "docs/not-real.md"
    result = validate_business_strategy(data)
    assert any("source hash mismatch" in error for error in result["errors"])
    assert any("source-artifact set is incomplete" in error
               for error in result["errors"])
    assert any("source artifact missing: docs/not-real.md" in error
               for error in result["errors"])


def test_segment_cannot_be_selected_or_given_invented_market_evidence():
    data = current()
    segment = data["segment_candidates"][0]
    segment["selected"] = True
    segment["willingness_to_pay"] = "high"
    segment["acquisition_economics"] = "viable"
    segment["real_customer_outcomes"] = 1
    data["entry_selection_gate"]["decision_state"] = "selected"
    data["entry_selection_gate"]["selected_segment"] = segment["id"]
    result = validate_business_strategy(data)
    assert any("selected without evidence" in error for error in result["errors"])
    assert any("overclaims market evidence" in error for error in result["errors"])
    assert any("invents customer outcomes" in error for error in result["errors"])
    assert any("decision_state" in error for error in result["errors"])
    assert any("selected_segment" in error for error in result["errors"])


def test_entry_gate_cannot_be_weakened():
    data = current()
    gate = data["entry_selection_gate"]
    gate["minimum_consented_participants_per_priority_segment"] = 1
    gate["minimum_paid_commitments_in_winning_segment"] = 0
    gate["maximum_privacy_failures"] = 1
    gate["adverse_case_positive_contribution_required"] = False
    gate["independent_purchase_decision_required"] = False
    result = validate_business_strategy(data)
    for field in (
        "minimum_consented_participants_per_priority_segment",
        "minimum_paid_commitments_in_winning_segment",
        "maximum_privacy_failures",
        "adverse_case_positive_contribution_required",
        "independent_purchase_decision_required",
    ):
        assert any(field in error for error in result["errors"])


def test_acquisition_channels_cannot_claim_execution_or_bypass_gate_a():
    data = current()
    channel = data["acquisition_strategy"]["channels"][0]
    channel["automated"] = True
    channel["external_action_executed"] = True
    channel["requires_gate_a_and_recipient_basis"] = False
    channel["status"] = "validated"
    data["acquisition_strategy"]["state"] = "automated_growth"
    data["external_actions_authorized"] = True
    data["new_spending_cap"] = "100"
    result = validate_business_strategy(data)
    assert any("exceeds manual zero-spend research" in error
               for error in result["errors"])
    assert any("weakens controls" in error for error in result["errors"])
    assert any("overclaims execution" in error for error in result["errors"])
    assert any("cannot authorize external actions" in error
               for error in result["errors"])
    assert any("new-spending cap" in error for error in result["errors"])


def test_monetization_and_prices_remain_unverified_and_unauthorized():
    data = current()
    fixed = next(row for row in data["monetization_models"]
                 if row["id"] == "fixed_fee_procurement")
    fixed["status"] = "launched"
    fixed["commercially_verified"] = True
    fixed["authorized"] = True
    price = data["pricing_tests"][1]
    price["price"] = "39"
    price["validated"] = True
    price["authorized_to_charge"] = True
    result = validate_business_strategy(data)
    assert any("overclaims readiness" in error for error in result["errors"])
    assert any("not the bounded primary hypothesis" in error
               for error in result["errors"])
    assert any("pricing test personalized_research_29 changed" in error
               for error in result["errors"])
    assert any("overclaims validation" in error for error in result["errors"])


def test_expansion_current_evidence_and_launch_claims_fail_closed():
    data = current()
    data["expansion_model"][2]["depends_on"] = ["multi_vendor_marketplace"]
    data["expansion_model"][3]["status"] = "complete"
    data["current_evidence"]["consenting_owner_count"] = 1
    data["current_evidence"]["commercially_verified_offers"] = 1
    data["current_evidence"]["observed_contribution_margin"] = "0.50"
    data["current_decision"]["entry_segment_selected"] = True
    data["current_decision"]["commercial_launch_authorized"] = True
    data["current_decision"]["scale_authorized"] = True
    result = validate_business_strategy(data)
    assert any("unresolved dependency" in error for error in result["errors"])
    assert any("overclaims progress" in error for error in result["errors"])
    assert any("overclaims consenting_owner_count" in error
               for error in result["errors"])
    assert any("overclaims commercially_verified_offers" in error
               for error in result["errors"])
    assert any("overclaims observed_contribution_margin" in error
               for error in result["errors"])
    assert any("bounded business decision changed" in error
               for error in result["errors"])
    assert any("overclaims commercial_launch_authorized" in error
               for error in result["errors"])
    assert any("overclaims scale_authorized" in error
               for error in result["errors"])
