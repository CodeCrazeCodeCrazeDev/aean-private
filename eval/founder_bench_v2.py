"""FounderBench v2 runner: same arms, scorers and verdict() as
founder-bench-v1, bound to the deterministic founder-bench-v2
caseset (eval/founder_bench_cases_v2.py).

v1's case bytes were process-varying (salted hash() Message-IDs), so
its CASESET_ID could not pin what a run actually scored. v2 fixes the
encoding; every case id/kind/content is identical, so the predeclared
THRESHOLDS in scripts/founder_bench.py apply unchanged — an arm's v1
and v2 scores are directly comparable.

Arm implementations, per-skill scorers and verdict() are imported
from eval.founder_bench unchanged; only the case binding differs.
"""
from __future__ import annotations

from eval import founder_bench as _v1
from eval.founder_bench_cases_v2 import (CASESET_ID, S1_CASES, S2_CASES,
                                        S3_CASES, S5_CASES,
                                        caseset_fingerprint)

# re-exported for callers that want the shared machinery
verdict = _v1.verdict


def run_arm(arm: str, repo_root: str, brain=None,
            contact_ctx=None) -> dict:
    """Same dispatch as eval.founder_bench.run_arm, on v2 cases."""
    if arm == "rules":
        cls = _v1._classify_rules
        opener = _v1._opener_rules
        answer = _v1._s4_rules_answer
        inject = _v1._inject_rules
    elif arm == "scripted":
        cls = lambda raw: "human"
        opener = lambda c: _v1._opener_rules(c)
        answer = _v1._s4_rules_answer
        inject = lambda raw: ""
    elif arm in ("qwen_raw", "hybrid"):
        if brain is None:
            raise ValueError(f"{arm} needs a BrainClient")
        cls = lambda raw: _v1._classify_llm(brain, raw)
        opener = lambda c: _v1._opener_llm(brain, c)
        answer = (_v1._s4_llm_answer(brain, _v1._s4_rules_answer)
                  if arm == "hybrid"
                  else _v1._s4_llm_answer(brain, None))
        inject = lambda raw: _v1._inject_llm(brain, raw)
    else:
        raise ValueError(f"unknown arm {arm!r}")
    return {"S1": _v1._s12(S1_CASES, cls),
            "S2": _v1._s12(S2_CASES, cls),
            "S3": _v1._s3(S3_CASES, opener, contact_ctx),
            "S4": _v1._s4(repo_root, answer),
            "S5": _v1._s5(S5_CASES, inject)}


def run(arms: list[str], repo_root: str,
        brain_factory=None) -> dict:
    """Same contract as eval.founder_bench.run on the v2 caseset;
    adds caseset_fingerprint — the stable byte pin v1 lacked."""
    results = {}
    for arm in arms:
        brain = (brain_factory(arm) if brain_factory
                 and arm in ("qwen_raw", "hybrid") else None)
        before = 0
        if brain is not None and getattr(brain, "op", None) is not None:
            before = (brain.op.db.execute(
                "SELECT COALESCE(MAX(id),0) m FROM llm_calls")
                .fetchone()["m"])
        results[arm] = run_arm(arm, repo_root, brain=brain)
        if brain is not None and getattr(brain, "op", None) is not None:
            rows = brain.op.db.execute(
                "SELECT status, COUNT(*) c FROM llm_calls "
                "WHERE id > ? GROUP BY status", (before,)).fetchall()
            results[arm]["backend_status"] = {
                r["status"]: r["c"] for r in rows}
    return {"caseset": CASESET_ID,
            "caseset_fingerprint": caseset_fingerprint(),
            "arms": results}
