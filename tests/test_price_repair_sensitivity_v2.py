"""Artifact-level checks for econ-price-repair-sensitivity-v2."""
import json


def test_price_repair_sensitivity_v2_formal_verdict_and_replication():
    with open("data/price_repair_sensitivity_v2.json") as fh:
        x = json.load(fh)
    assert x["protocol"]["id"] == "econ-price-repair-sensitivity-v2"
    assert x["verdict"] == "PRICE_ENDPOINT_SEMANTICS_SENSITIVE"
    assert x["legacy_reference_check"]["available"] is True
    assert x["legacy_reference_check"]["max_abs_diff"] == 0.0
    assert x["analysis"]["attenuation_summary"] == {
        "full_all": True, "ratio_all": True, "churn_all": True}


def test_price_repair_sensitivity_v2_positive_cells_and_oneshot_controls():
    with open("data/price_repair_sensitivity_v2.json") as fh:
        x = json.load(fh)
    cells = x["analysis"]["positive_legacy_hike_cells"]
    assert len(cells) == 2
    assert all(c["policy"] == "price_mod_p06" for c in cells)
    assert all(c["arms"]["full_repair"]["excess"] < 0 for c in cells)
    profiles = {(r["arm"], r["table"]): r for r in x["analysis"]["oneshot_profile"]}
    legacy = profiles[("legacy", "shifted_tom")]
    full = profiles[("full_repair", "shifted_tom")]
    assert legacy["oneshot_hike10"]["mean_return"] > legacy["oneshot_cut10"]["mean_return"]
    assert full["oneshot_cut10"]["mean_return"] > full["oneshot_hike10"]["mean_return"]
