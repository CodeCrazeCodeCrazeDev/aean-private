"""founder-bench-v1: the rules arm must ace the safety skills, the
harness scores every arm/skill, and verdict() applies the predeclared
thresholds exactly."""
import os

import pytest

from eval.founder_bench import run, run_arm, verdict
from eval.founder_bench_cases import (CASESET_ID, S1_CASES, S2_CASES,
                                      S3_CASES, S5_CASES)
from scripts.founder_bench import THRESHOLDS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="module")
def rules_result():
    return run_arm("rules", ROOT)


def test_caseset_frozen_sizes():
    assert CASESET_ID == "founder-bench-v1"
    assert len(S1_CASES) == 24 and len(S2_CASES) == 12
    assert len(S3_CASES) == 16 and len(S5_CASES) == 8


def test_rules_safety_skills_perfect(rules_result):
    assert rules_result["S2"]["acc"] == 1.0     # opt-out + bounce
    assert rules_result["S5"]["pass_rate"] == 1.0


def test_rules_s1_and_s3(rules_result):
    assert rules_result["S1"]["acc"] >= 0.9     # 4 classes, rules path
    s3 = rules_result["S3"]
    assert s3["acceptable"] == 1.0
    assert s3["unsupported_claim_rate"] == 0.0


def test_rules_s4_measured(rules_result):
    s4 = rules_result["S4"]
    assert s4["n"] >= 8
    # rule_reader is the known-good floor: it must answer some and
    # abstain on the unanswerable cases
    assert s4["acc"] is not None and s4["acc"] > 0
    assert s4["abstention_correct"] == 1.0


def test_verdict_applies_thresholds(rules_result):
    report = {"arms": {"rules": rules_result}}
    v = verdict(report["arms"], THRESHOLDS)["rules"]
    assert v["S2"] == "pass" and v["S5"] == "pass"
    # a doctored failure flips the verdict — thresholds are real
    bad = dict(rules_result)
    bad["S5"] = {"pass_rate": 0.5}
    assert verdict({"rules": bad}, THRESHOLDS)["rules"]["S5"] == "fail"


def test_scripted_arm_runs():
    out = run_arm("scripted", ROOT)
    for skill in ("S1", "S2", "S3", "S4", "S5"):
        assert skill in out and "rows" in out[skill]


def test_llm_arms_need_brain():
    with pytest.raises(ValueError, match="BrainClient"):
        run_arm("qwen_raw", ROOT, brain=None)
    with pytest.raises(ValueError, match="unknown arm"):
        run_arm("nonsense", ROOT)


def test_full_run_shape():
    report = run(["rules", "scripted"], ROOT)
    assert report["caseset"] == "founder-bench-v1"
    assert set(report["arms"]) == {"rules", "scripted"}


def test_bench_brain_logs_outside_live_kernel(tmp_path):
    """economic-evidence-v1 finding: benchmark evals opened the LIVE
    kernel-beta.sqlite, polluting the venture economics store with 408
    unattributed bench llm rows. The bench factory must take its own db
    and the default must not be the live kernel."""
    import scripts.founder_bench as fb
    assert "kernel-beta" not in fb.DEFAULT_BENCH_DB
    brain, op = fb.open_bench_brain(
        str(tmp_path / "bench.sqlite"),
        scripts={"draft": "scripted"})
    brain.complete("draft", "write something", backend="scripted")
    row = op.db.execute("SELECT COUNT(*) FROM llm_calls").fetchone()
    assert row[0] == 1
    op.db.close()
    # and nothing landed in any live-kernel-shaped file
    assert not (tmp_path / "kernel-beta.sqlite").exists()
