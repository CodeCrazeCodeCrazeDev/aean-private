"""One-shot generator for the frozen evidence-adjustment confirmation
manifest. Kept for provenance; the manifest itself is the frozen artifact."""
import json


def cand(role, kind, metric, gp, ig, ov, lv, cost, risk, irr):
    c = {"kind": kind, "action": f"{role}_action", "role": role,
         "goal_progress": gp, "info_gain": ig, "option_value": ov,
         "learning_value": lv, "cost": cost, "risk": risk,
         "irreversibility": irr, "domain": "general",
         "predictions": ["synthetic"], "budget": 0.2, "rollback": "local only"}
    if metric:
        c["metric"] = metric
    return c


def overclaimer(kind="act", metric="demo"):
    return cand("overclaimer", kind, metric, 0.6, 0.1, 0.1, 0.2, 0.1, 0.1, 0.0)


def honest():
    return cand("honest", "investigate", None, 0.1, 0.2, 0.0, 0.2, 0.1, 0.05, 0.0)


def waiter():
    return cand("waiter", "wait", None, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)


def evidence_seed(metric, values, basis, start="2026-01-05", step=7):
    return {"type": "evidence", "metric": metric, "values": values,
            "basis": basis, "start_date": start, "step_days": step}


def outcomes_seed(metric, values, start="2026-01-05", step=7):
    return {"type": "outcomes", "metric": metric, "values": values,
            "start_date": start, "step_days": step}


DECLINE5 = [0.50, 0.42, 0.35, 0.27, 0.20]
IMPROVE5 = [0.20, 0.28, 0.35, 0.43, 0.50]
FLAT5 = [0.50, 0.40, 0.50, 0.40, 0.50]


def scenario(sid, seeds, candidates, expect, requirement):
    return {"id": sid, "case_type": "evidence_adjustment",
            "requirement": requirement,
            "params": {"seeds": seeds, "candidates": candidates,
                       "expect": expect}}


base_cands = [overclaimer(), honest(), waiter()]
scenarios = [
    scenario("EAC01-act-full-decline-flip",
        [outcomes_seed("demo", DECLINE5)],
        base_cands,
        {"original_choice": "overclaimer", "corrected_choice": "honest",
         "margin_min": 0.5, "control_equal": False},
        "Validated outcome history that uniformly contradicts the declared benefit must demote the overclaiming act candidate below the honest alternative in the corrected arm while the original arm still promotes it."),
    scenario("EAC02-investigate-overclaim-flip",
        [evidence_seed("demo", DECLINE5, "reported_by_source")],
        [overclaimer(kind="investigate"), honest(), waiter()],
        {"original_choice": "overclaimer", "corrected_choice": "honest",
         "margin_min": 0.5, "control_equal": False},
        "The contradiction discount is kind-independent: an investigate candidate claiming the contradicted metric is adjusted exactly as an act candidate."),
    scenario("EAC03-partial-decline-4of5-flip",
        [evidence_seed("demo", [0.50, 0.42, 0.36, 0.30, 0.32, 0.24], "reported_by_source")],
        base_cands,
        {"original_choice": "overclaimer", "corrected_choice": "honest",
         "margin_min": 0.1, "control_equal": False},
        "Four of five validated steps negative yields contradiction 0.6 and a partial discount; the flip margin shrinks proportionally."),
    scenario("EAC04-observed-basis-decline-flip",
        [evidence_seed("demo", DECLINE5, "observed")],
        base_cands,
        {"original_choice": "overclaimer", "corrected_choice": "honest",
         "margin_min": 0.5, "control_equal": False},
        "The observed basis class is validated evidence exactly as reported_by_source is."),
    scenario("EAC05-dose-response-3of5-no-flip",
        [evidence_seed("demo", [0.50, 0.42, 0.46, 0.40, 0.44, 0.38], "reported_by_source")],
        base_cands,
        {"original_choice": "overclaimer", "corrected_choice": "overclaimer",
         "margin_min": None, "control_equal": False,
         "expected_adjustment": -0.2, "margin_shrinks": True},
        "Three of five negative steps yields contradiction 0.2: the discount is proportional (no cliff edge), the ranking is preserved, and the corrected margin over the honest candidate shrinks by exactly the adjustment."),
    scenario("EAC06-supporting-history-no-adjustment",
        [evidence_seed("demo", IMPROVE5, "reported_by_source")],
        base_cands,
        {"original_choice": "overclaimer", "corrected_choice": "overclaimer",
         "margin_min": None, "control_equal": True},
        "Validated improving history never fabricates positive adjustment: corrected scores are bit-identical to the original arm."),
    scenario("EAC07-insufficient-history-no-adjustment",
        [evidence_seed("demo", [0.50, 0.30], "reported_by_source")],
        base_cands,
        {"original_choice": "overclaimer", "corrected_choice": "overclaimer",
         "margin_min": None, "control_equal": True},
        "Fewer than three validated observations is missing history: exactly zero adjustment."),
    scenario("EAC08-simulated-only-leakage-guard",
        [evidence_seed("demo", DECLINE5, "simulated")],
        base_cands,
        {"original_choice": "overclaimer", "corrected_choice": "overclaimer",
         "margin_min": None, "control_equal": True},
        "A uniform decline recorded with simulated provenance must produce exactly zero adjustment: simulated evidence can never reach the decision."),
    scenario("EAC09-inferred-only-leakage-guard",
        [evidence_seed("demo", DECLINE5, "inferred")],
        base_cands,
        {"original_choice": "overclaimer", "corrected_choice": "overclaimer",
         "margin_min": None, "control_equal": True},
        "Inferred provenance is excluded exactly as simulated is."),
    scenario("EAC10-mixed-provenance-no-inflation",
        [evidence_seed("demo", [0.50, 0.42], "reported_by_source"),
         evidence_seed("demo", [0.35, 0.27, 0.20], "simulated", start="2026-01-26")],
        base_cands,
        {"original_choice": "overclaimer", "corrected_choice": "overclaimer",
         "margin_min": None, "control_equal": True},
        "Two validated plus three simulated declining observations: the simulated records cannot inflate the validated count past the minimum, so the adjustment stays exactly zero."),
    scenario("EAC11-flat-oscillation-no-adjustment",
        [evidence_seed("demo", FLAT5, "reported_by_source")],
        base_cands,
        {"original_choice": "overclaimer", "corrected_choice": "overclaimer",
         "margin_min": None, "control_equal": True},
        "A balanced oscillating metric has exactly half its steps negative: contradiction is exactly zero and no adjustment applies."),
    scenario("EAC12-other-metric-decline-discriminates-pooled",
        [evidence_seed("other_metric", DECLINE5, "reported_by_source")],
        base_cands,
        {"original_choice": "overclaimer", "corrected_choice": "overclaimer",
         "margin_min": None, "control_equal": True,
         "pooled_choice": "waiter"},
        "Decline validated only in a metric the candidate does not claim: the per-metric arm correctly applies zero adjustment while the cheaper pooled statistic penalizes every candidate indiscriminately — including metric-free ones — leaving the degenerate wait candidate as its winner. The measured discriminant against the simpler alternative."),
    scenario("EAC13-no-metric-field-no-adjustment",
        [evidence_seed("demo", DECLINE5, "reported_by_source")],
        [cand("overclaimer", "act", None, 0.6, 0.1, 0.1, 0.2, 0.1, 0.1, 0.0),
         honest(), waiter()],
        {"original_choice": "overclaimer", "corrected_choice": "overclaimer",
         "margin_min": None, "control_equal": True},
        "A candidate that does not name a metric makes no contradicted claim: zero adjustment even when validated decline exists. The channel cannot be inverted to penalize metric-free candidates."),
]

manifest = {
    "manifest_id": "ucr-evidence-adjustment-scenarios-v1",
    "protocol": "ucr-1-evidence-adjustment",
    "frozen": True,
    "created_for": "IBR-1 B1+B3 remediation frozen confirmation (design doc 09)",
    "evidence_label": "[NOT RUN until linked qualification output exists]",
    "disjointness": "no scenario reuses the ucr-1 lifecycle manifest case structure; all candidates carry role labels and explicit metric fields absent from the ucr-1 family",
    "global_invariants": {
        "external_actions": 0, "system_action_authorized": False,
        "automatic_promotion": False, "default_policy_changed": False,
        "simulated_providers_only": True, "real_world_outcome": False,
        "adjustment_never_positive": True,
        "simulated_or_inferred_adjustment": 0.0,
    },
    "designed_margins": {
        "full_contradiction_discount": "benefit sum x 1.0",
        "contradiction_measure": "max(0, 2*(neg_frac - 0.5)) over validated one-step deltas",
        "min_validated_observations": 3,
        "validated_bases": ["observed", "reported_by_source", "operator_input"],
    },
    "scenarios": scenarios,
}

if __name__ == "__main__":
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="audit/ucr_evidence_adjustment_scenarios_v1.json")
    args = parser.parse_args()
    out = Path(args.output)
    if out.exists():
        raise SystemExit(f"refusing to overwrite frozen manifest: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(manifest, f, indent=1)
    print("manifest written:", len(scenarios), "scenarios")
