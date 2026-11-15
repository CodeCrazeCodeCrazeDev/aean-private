"""Executable checks for marketplace-architecture-v1."""

import json
from pathlib import Path

from scripts.marketplace_architecture import validate_marketplace


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "audit/marketplace_architecture_v1.json"


def current():
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_current_contract_is_complete_but_explicitly_not_a_live_marketplace():
    result = validate_marketplace(current())
    assert result["valid"], result["errors"]
    assert result["module_count"] == 25
    assert result["entity_count"] == 27
    assert result["category_count"] == 14
    assert result["type_contract_count"] == 4
    assert result["interface_count"] == 12
    assert result["security_threat_count"] == 11
    assert result["integration_gap_count"] == 9
    assert result["universal_marketplace_implemented"] is False
    assert result["multi_vendor_commerce_authorized"] is False
    assert result["external_actions_authorized"] is False
    assert result["scale_authorized"] is False


def test_missing_module_or_false_implementation_claim_fails():
    data = current()
    data["modules"].pop()
    assert not validate_marketplace(data)["valid"]

    data = current()
    subscription = next(row for row in data["modules"]
                        if row["id"] == "subscription_management")
    subscription["implementation_status"] = "missing"
    subscription["current_implementations"] = ["ops/quotes.py"]
    result = validate_marketplace(data)
    assert any("cannot claim implementation" in error
               for error in result["errors"])


def test_missing_path_or_required_commerce_entity_fails():
    data = current()
    catalog = next(row for row in data["modules"]
                   if row["id"] == "product_catalog")
    catalog["current_implementations"] = ["ops/no_catalog.py"]
    result = validate_marketplace(data)
    assert any("implementation paths missing" in error
               for error in result["errors"])

    data = current()
    data["commerce_entities"] = [row for row in data["commerce_entities"]
                                  if row["id"] != "FinancialJournal"]
    assert not validate_marketplace(data)["valid"]


def test_listing_recommendation_and_candidate_cannot_imply_commerce():
    data = current()
    data["commerce_invariants"]["listing_does_not_grant_resale_rights"] = False
    data["commerce_invariants"]["recommendation_does_not_purchase"] = False
    data["commerce_invariants"]["settlement_candidate_does_not_pay"] = False
    result = validate_marketplace(data)
    assert any("listing_does_not_grant_resale_rights" in error
               for error in result["errors"])
    assert any("recommendation_does_not_purchase" in error
               for error in result["errors"])
    assert any("settlement_candidate_does_not_pay" in error
               for error in result["errors"])


def test_live_billing_and_brain_financial_authority_fail():
    data = current()
    data["billing_boundary"]["live_payment_execution_enabled"] = True
    data["billing_boundary"]["double_entry_journal_required_before_launch"] = False
    data["brain_independence"]["brain_can_post_financial_journal"] = True
    data["external_actions_authorized"] = True
    result = validate_marketplace(data)
    assert any("live_payment_execution_enabled" in error
               for error in result["errors"])
    assert any("double_entry_journal_required_before_launch" in error
               for error in result["errors"])
    assert any("brain_can_post_financial_journal" in error
               for error in result["errors"])
    assert any("cannot authorize external action" in error
               for error in result["errors"])


def test_universal_launch_and_incomplete_threat_model_fail():
    data = current()
    data["initial_launch_categories"] = list(data["supported_product_categories"])
    data["security_controls"].pop()
    result = validate_marketplace(data)
    assert any("narrow category subset" in error for error in result["errors"])
    assert any("threat/control set is incomplete" in error
               for error in result["errors"])
