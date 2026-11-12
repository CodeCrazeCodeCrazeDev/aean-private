"""Tests for economic-model-v1's arithmetic and evidence boundary."""

from copy import deepcopy
import json
from pathlib import Path

import pytest

from ops.economic_model import NUMERIC_INPUTS, evaluate_document, evaluate_scenario


ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "data/economics/software_selection_economic_model_v1.json"


def current_document():
    return json.loads(MODEL.read_text(encoding="utf-8"))


def complete_inputs(**changes):
    values = {name: "0" for name in NUMERIC_INPUTS}
    values.update({
        "price_per_order": "100", "forecast_orders_per_month": "10",
        "new_customers_per_month": "10",
        "operator_hourly_cost": "1", "lifetime_orders_per_customer": "2",
        "operator_capacity_minutes_per_month": "10000",
        "opening_cash": "10000", "horizon_months": "3",
    })
    values.update(changes)
    return values


def provenance(basis="measured"):
    return [{"basis": basis, "source_id": "fixture-source",
             "as_of": "2026-11-12", "inputs": list(NUMERIC_INPUTS)}]


def test_current_model_is_replayable_assumption_only_and_grants_no_authority():
    result = evaluate_document(current_document())
    assert len(result["offers"]) == 3
    assert result["commercially_verified_offer_count"] == 0
    assert result["program_decision"] == "retain_research_pilot"
    assert result["authority_granted"] is False
    assert result["payment_authorized"] is False
    assert result["new_spending"] == "0.00"
    for offer in result["offers"]:
        assert {row["scenario_id"] for row in offer["scenarios"]} == {
            "base", "adverse", "scale-50-orders"}
        for row in offer["scenarios"]:
            assert row["evidence"]["evidentiary_coverage"] == "0.000000"
            assert row["commercially_verified"] is False


def test_decimal_calculation_can_pass_only_with_complete_evidence_and_controls():
    result = evaluate_scenario(
        complete_inputs(), provenance(), currency="USD",
        regulatory_status="authorized",
        vendor_obligations=[{"name": "terms", "status": "accepted"}],
        real_outcome_evidence=True,
    )
    assert result["status"] == "calculated"
    assert result["metrics"]["recognized_revenue"] == "1000.00"
    assert result["metrics"]["contribution_after_fixed"] == "1000.00"
    assert result["metrics"]["cash_projection"]["survives_horizon"] is True
    assert result["commercially_verified"] is True
    assert result["authority_granted"] is False
    assert result["decision"] == \
        "eligible_for_separate_commercial_authorization_review"


def test_unknown_is_not_zero_and_defers_calculation():
    inputs = complete_inputs(opening_cash=None)
    groups = provenance()
    groups.append({"basis": "unknown", "source_id": "missing-cash",
                   "as_of": "2026-11-12", "inputs": ["opening_cash"]})
    result = evaluate_scenario(
        inputs, groups, currency="USD", regulatory_status="unresolved",
        vendor_obligations=[], real_outcome_evidence=False)
    assert result["status"] == "deferred_missing_inputs"
    assert result["missing_inputs"] == ["opening_cash"]
    assert result["metrics"] is None
    assert result["decision"] == "gather_missing_evidence"


@pytest.mark.parametrize("field,value", [
    ("price_per_order", "-1"), ("refund_rate", "1.01"),
    ("opening_cash", "NaN"),
])
def test_invalid_numbers_fail_closed(field, value):
    inputs = complete_inputs(**{field: value})
    with pytest.raises(ValueError):
        evaluate_scenario(inputs, provenance(), currency="USD",
                          regulatory_status="unresolved",
                          vendor_obligations=[], real_outcome_evidence=False)


def test_capacity_and_adverse_conditions_can_overrule_positive_revenue():
    result = evaluate_scenario(
        complete_inputs(delivery_minutes_per_order="120",
                        operator_capacity_minutes_per_month="100"),
        provenance(), currency="USD", regulatory_status="authorized",
        vendor_obligations=[], real_outcome_evidence=True)
    assert result["metrics"]["recognized_revenue"] == "1000.00"
    assert result["metrics"]["operator_capacity_violation"] is True
    assert result["economically_positive"] is False
    assert result["commercially_verified"] is False


def test_program_rejects_nonzero_authorized_spending_and_missing_adverse_case():
    document = current_document()
    document["authorization"]["cash_spending_authorized"] = "1"
    with pytest.raises(ValueError, match="zero"):
        evaluate_document(document)
    document = current_document()
    document["offers"][0]["scenarios"] = [
        document["offers"][0]["scenarios"][0]]
    with pytest.raises(ValueError, match="base and adverse"):
        evaluate_document(document)


def test_document_replay_is_deterministic_and_input_bound():
    document = current_document()
    first = evaluate_document(document)
    assert evaluate_document(deepcopy(document)) == first
    changed = deepcopy(document)
    changed["offers"][1]["base_inputs"]["price_per_order"] = "30"
    replay = evaluate_document(changed)
    assert replay["input_sha256"] != first["input_sha256"]
    assert replay != first
