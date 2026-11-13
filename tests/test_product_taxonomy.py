"""product-taxonomy-v1 — type/category contract validation (MKT-05).
Contract data read from the frozen audit artifact, never duplicated."""

import pytest

from ops.product_taxonomy import (load_contract, taxonomy_report,
                                   validate_declaration)


def test_contract_loads_from_audit():
    c = load_contract()
    assert "saas" in c["product_types"]
    assert "ai_agent" in c["product_types"]
    assert c["initial_launch_categories"] == [
        "saas", "ai_applications", "business_productivity_software"]
    assert "products_distinct_from_offers" in c["commerce_invariants"]


def test_valid_saas_declaration():
    v = validate_declaration({
        "product_type": "saas", "category": "saas",
        "fields": {"service URL": "https://x", "billing period": "mo",
                   "seat/usage basis": "seat", "data regions": "us",
                   "DPA/security evidence": "doc",
                   "cancellation/export terms": "doc",
                   "availability basis": "99.9"}})
    assert v["verdict"] == "valid" and v["schema_complete"] is True
    assert v["launch_category"] is True
    assert v["listing_grants_nothing"] is True
    assert "entitlement" in v["fulfillment_boundary"]


def test_missing_fields_and_unknowns_fail_closed():
    v = validate_declaration({
        "product_type": "saas", "category": "saas",
        "fields": {"service URL": "https://x"}})
    assert v["verdict"] == "invalid"
    assert "billing period" in v["missing_required_fields"]
    assert len(v["missing_required_fields"]) == 6
    bad = validate_declaration({"product_type": "crypto_miner",
                                "category": "not_a_category"})
    assert bad["type_known"] is False and bad["category_known"] is False
    assert bad["verdict"] == "invalid"


def test_empty_values_do_not_satisfy():
    v = validate_declaration({
        "product_type": "api", "category": "apis",
        "fields": {"base endpoint": "", "authentication method": "  ",
                   "versioning": "v1", "rate limits": "100",
                   "metering unit": "call", "data policy": "x",
                   "SLA": "99", "deprecation terms": "y"}})
    assert "base endpoint" in v["missing_required_fields"]
    assert "authentication method" in v["missing_required_fields"]


def test_taxonomy_report_aggregates():
    rep = taxonomy_report([
        {"product_type": "saas", "category": "saas",
         "fields": {f: "x" for f in
                    load_contract()["product_types"]["saas"]
                    ["required_fields"]}},
        {"product_type": "api", "category": "apis", "fields": {}},
        {"category": "enterprise_software"},
    ])
    assert rep["declarations"] == 3 and rep["valid"] == 1
    assert rep["invalid"] == 2
    assert rep["by_type"]["<undeclared>"] == 1
    assert rep["missing_field_histogram"]
    assert rep["mutates"] is False and rep["authorizes"] is False
