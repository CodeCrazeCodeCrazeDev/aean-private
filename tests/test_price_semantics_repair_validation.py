"""Artifact-level checks for econ-price-semantics-repair-validation-v1."""
import json


def test_price_semantics_repair_artifact_formal_negative_and_replication():
    with open("data/price_semantics_repair_validation.json") as fh:
        x = json.load(fh)
    assert x["protocol"]["id"] == "econ-price-semantics-repair-validation-v1"
    assert x["verdict"] == "REPAIR_MECHANISM_FAILED"
    assert x["analysis"]["reason"] == "legacy produced downward competitor moves"
    assert x["legacy_reference_check"]["available"] is True
    assert x["legacy_reference_check"]["max_abs_diff"] == 0.0


def test_price_semantics_repair_artifact_core_mechanism_readout():
    with open("data/price_semantics_repair_validation.json") as fh:
        x = json.load(fh)
    policies = x["protocol"]["policies"]
    for table in x["protocol"]["tables"]:
        down = sum(x["results"]["ratio_only"][table][h][p]
                   ["competitor_price_moves"]["down"]
                   for h in ("24", "72") for p in policies)
        assert down > 0
    legacy = x["results"]["legacy"]["shifted_tom"]["72"]
    full = x["results"]["full_repair"]["shifted_tom"]["72"]
    legacy_excess = (legacy["price_mod_p06"]["mean_return"]
                     - legacy["wait_hold"]["mean_return"])
    full_excess = (full["price_mod_p06"]["mean_return"]
                   - full["wait_hold"]["mean_return"])
    assert legacy_excess > 40.0
    assert full_excess < 0.0
    assert full["price_mod_p06"]["survival"] == 0.0
    assert x["results"]["ratio_only"]["shifted_tom"]["72"]["price_mod_p06"]["mean_competitor_price"] < 0.5
