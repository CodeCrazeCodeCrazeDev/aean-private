"""Predeclared verdict-rule checks for ranker-price-semantics-sensitivity-v1."""

from scripts.ranker_price_semantics_sensitivity import classify


def _summary(mean, lo, hi):
    return {"survival_delta": {"mean": mean, "ci95": [lo, hi]},
            "return_gap": {"mean": 0.0}, "p_cash_neg_gap": {"mean": 0.0}}


def test_ranker_price_semantics_verdict_boundaries():
    legacy = _summary(0.38888888888888895, 0.2, 0.5)
    verdict, details = classify(legacy, _summary(0.20, 0.01, 0.39))
    assert verdict == "RANKER_EDGE_SEMANTICS_ROBUST_BOUNDED"
    assert details["retention"] > 0.5

    verdict, _ = classify(legacy, _summary(0.149, 0.0, 0.3))
    assert verdict == "RANKER_EDGE_SEMANTICS_SENSITIVE"

    verdict, _ = classify(legacy, _summary(0.20, -0.01, 0.41))
    assert verdict == "RANKER_EDGE_SEMANTICS_MIXED"


def test_ranker_price_semantics_retention_floor():
    legacy = _summary(0.4, 0.2, 0.6)
    verdict, details = classify(legacy, _summary(0.15, 0.01, 0.29))
    assert verdict == "RANKER_EDGE_SEMANTICS_SENSITIVE"
    assert abs(details["retention"] - 0.375) < 1e-12


def test_ranker_price_semantics_measured_artifact():
    import json
    with open("data/ranker_price_semantics_sensitivity.json") as fh:
        x = json.load(fh)
    assert x["protocol"]["id"] == "ranker-price-semantics-sensitivity-v1"
    assert x["verdict"] == "RANKER_EDGE_SEMANTICS_SENSITIVE"
    assert x["reference_check"]["sha256"] == x["protocol"]["legacy_reference_sha256"]
    assert all(x["reference_check"]["checks"].values())
    details = x["classification_details"]
    assert details["legacy_mean"] > 0.15
    assert details["full_mean"] < 0
    assert details["retention"] < 0.5
    assert x["full_repair_summary"]["survival_delta"]["n"] == 12
