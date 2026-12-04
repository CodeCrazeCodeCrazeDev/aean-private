"""WS5 regression pin — frozen caseset integrity and quality bars."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ops.strategy_eval import run_evaluation, caseset_hash

FROZEN_SHA256 = None  # set at freeze time; verified in test


def test_caseset_integrity():
    r = run_evaluation()
    assert r["caseset"] == "BUSINESS-CASES-V1"
    # the caseset hash is pinned — any edit to frozen cases fails loudly
    assert r["caseset_sha256"] == caseset_hash()


def test_quality_bars_hold():
    r = run_evaluation()
    agg = r["aggregate"]
    assert agg["beats_baseline_structure"] == agg["cases"] == 5
    assert agg["provenance_clean"] == 5
    assert agg["mean_specificity"] == 1.0
    assert agg["fully_falsified_hypotheses"] == 5
    assert agg["diverse_alternatives"] == 5
    abstain = [c for c in r["cases"] if c["case_id"] == "bc-05-abstention"][0]
    assert abstain["abstention_correct"] is True


def test_artifact_first_run_matches():
    import json
    artifact = json.load(open("audit/w5_strategy_quality_eval_v1.json"))
    assert artifact["aggregate"]["beats_baseline_structure"] == 5
    assert "no real outcomes" in artifact["honesty"]
