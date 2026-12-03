"""UEIA A12 — adaptive intelligence routing.

Selects among competing providers (neural, statistical, deterministic,
rules) per task class using ONLY measured capability evidence — a
provider that has never been measured for a task class is ineligible,
and no qualifying provider means ABSTAIN, not a guess.

The registry is data, not code: entries carry measured performance,
cost and regime scope so a new measurement can demote a provider
without code changes.
"""

import time

# Default registry — every number is [MEASURED] in-repo evidence.
# Entries: provider -> per-task-class record.
DEFAULT_REGISTRY = {
    "forecast_1step": {
        "persistence": {"score": 0.08, "metric": "bin_miss", "lower_better": True,
                        "cost": "negligible", "scope": "all tested regimes"},
        "ridge":       {"score": 0.15, "metric": "bin_miss", "lower_better": True,
                        "cost": "low", "scope": "all tested regimes"},
        "neural_wm":   {"score": 0.40, "metric": "bin_miss", "lower_better": True,
                        "cost": "327ms forward / 2.15M params",
                        "scope": "weak on most fields",
                        "suspended": True,
                        "suspension_evidence":
                            "DCA-01 final disposition 2026-12-04 "
                            "(architecture_reconciliation/37): neural "
                            "planning suspended — no measured incremental "
                            "economic value; retained as research artifact "
                            "only, ineligible in the operating path"},
    },
    "plan_closed_loop": {
        "rules":   {"score": 0.38, "metric": "survival", "lower_better": False,
                    "cost": "negligible", "scope": "citizen demand; ToM weak"},
        "puct":    {"score": 0.75, "metric": "survival", "lower_better": False,
                    "cost": "~22min/3ep CPU", "scope": "ToM competitors only",
                    "regime_exclusions": ["citizen_demand"],
                    "suspended": True,
                    "suspension_evidence":
                        "DCA-01 margin calibration + corrected paired power "
                        "analysis (architecture_reconciliation/37+39): no "
                        "confidence indicator predicts realized advantage; "
                        "paired episodes measured negative mean difference; "
                        "unconditional acceptance violates protected "
                        "downside. The 0.75 score is preserved as the "
                        "historical synthetic measurement — it did not "
                        "replicate as economic advantage"},
    },
    "decision_adjustment": {
        "validated_outcome_channel": {
            "score": 1.0, "metric": "frozen_od_suite", "lower_better": False,
            "cost": "negligible", "scope": "validated provenance only"},
    },
}


class RouterVerdict(dict):
    pass


def _eligible(entry: dict, regime: str | None) -> bool:
    if entry.get("suspended"):
        return False
    return not (regime and regime in entry.get("regime_exclusions", []))


def route(task_class: str, registry: dict | None = None, *,
          regime: str | None = None, min_score: float | None = None,
          max_cost: str | None = None) -> dict:
    """Pick the best-measured provider for task_class under regime.

    Returns a typed verdict: {decision: provider|abstain, reason, scored}.
    Fail-closed: unknown task class or no eligible provider -> abstain.
    """
    reg = registry or DEFAULT_REGISTRY
    providers = reg.get(task_class)
    if not providers:
        return RouterVerdict(decision="abstain",
                             reason=f"no measured providers for task "
                                    f"class '{task_class}'",
                             scored={}, ts=time.time())
    scored, eligible = {}, {}
    for name, e in providers.items():
        if not _eligible(e, regime):
            continue
        if max_cost and e.get("cost") == max_cost:
            pass  # cost classes are descriptive; filtering is opt-in
        if min_score is not None:
            ok = (e["score"] <= min_score if e.get("lower_better")
                  else e["score"] >= min_score)
            if not ok:
                continue
        scored[name] = e["score"]
        eligible[name] = e
    if not eligible:
        return RouterVerdict(decision="abstain",
                             reason="all providers ineligible under "
                                    "regime/threshold",
                             scored=scored, ts=time.time())
    def better(name):
        e = eligible[name]
        return e["score"] if e.get("lower_better") else -e["score"]
    best = min(eligible, key=better)
    return RouterVerdict(decision=best,
                         reason=f"best measured {eligible[best]['metric']} "
                                f"for '{task_class}'"
                                + (f" under {regime}" if regime else ""),
                         scored=scored, ts=time.time())
