"""CLI runner and verifier for the preregistered eco-supply-v1 experiment.

Usage:
  PYTHONPATH=. python scripts/eco_supply_experiment.py run
  PYTHONPATH=. python scripts/eco_supply_experiment.py verify
  PYTHONPATH=. python scripts/eco_supply_experiment.py show
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys
from typing import Any

from env.supply_network import (
    DEV_SCENARIO_FAMILIES,
    HELDOUT_SCENARIO_FAMILIES,
    INTERVENTION_BOUNDS,
    SIMULATED_PROVENANCE,
    Intervention,
)
from eval.eco_supply import (
    ACCEPTANCE_THRESHOLDS,
    DEFAULT_DEV_SEEDS,
    DEFAULT_HELDOUT_SEEDS,
    DEFAULT_SIMULATOR_CALL_BUDGET,
    EXPERIMENT_ID,
    run_experiment,
)

ROOT = Path(__file__).resolve().parents[1]
RESULTS_REL = "evaluation/eco_supply_v1/results.json"
ARMS = ("deterministic_baseline", "conventional_optimization", "ai_assisted_design")
SHARED_KEYS = (
    "same_constraints",
    "same_information",
    "same_simulator_call_budget",
    "same_cost_accounting",
    "same_scenarios",
)


def verify_results(data: dict[str, Any]) -> dict[str, Any]:
    """Fail-closed verifier for an eco-supply-v1 results artifact."""
    errors: list[str] = []
    if data.get("experiment_id") != EXPERIMENT_ID:
        errors.append(f"experiment_id mismatch: {data.get('experiment_id')!r}")
    if data.get("provenance") != SIMULATED_PROVENANCE:
        errors.append(f"provenance must be {SIMULATED_PROVENANCE!r}")
    if data.get("simulation_counts_as_real_outcome") is not False:
        errors.append("simulation_counts_as_real_outcome must be false")

    sc = data.get("shared_conditions") or {}
    for k in SHARED_KEYS:
        if sc.get(k) is not True:
            errors.append(f"shared_conditions.{k} must be true")

    dev_f = tuple(data.get("dev_scenario_families") or ())
    held_f = tuple(data.get("heldout_scenario_families") or ())
    if dev_f != DEV_SCENARIO_FAMILIES:
        errors.append(f"dev_scenario_families mismatch: {dev_f!r}")
    if held_f != HELDOUT_SCENARIO_FAMILIES:
        errors.append(f"heldout_scenario_families mismatch: {held_f!r}")
    if set(dev_f) & set(held_f):
        errors.append("dev and heldout scenario families overlap")

    dev_s = data.get("dev_seeds") or []
    held_s = data.get("heldout_seeds") or []
    if len(dev_s) < 4 or len(held_s) < 4:
        errors.append("min_seeds >= 4 required for both dev and heldout")

    budget = data.get("simulator_call_budget")
    if not isinstance(budget, int) or budget <= 0 or budget > DEFAULT_SIMULATOR_CALL_BUDGET:
        errors.append(f"invalid simulator_call_budget: {budget!r}")

    arms = data.get("arms") or {}
    if tuple(arms.keys()) != ARMS:
        errors.append(f"arms must be {ARMS}, got {tuple(arms.keys())}")

    acc = ACCEPTANCE_THRESHOLDS
    recomputed_accepted: dict[str, bool] = {}
    for name in ARMS:
        a = arms.get(name)
        if not isinstance(a, dict):
            errors.append(f"missing arm {name}")
            continue
        calls = a.get("simulator_calls")
        if not isinstance(calls, int) or calls < 0 or (isinstance(budget, int) and calls > budget):
            errors.append(f"{name}: simulator_calls {calls!r} exceeds budget {budget!r}")
        iv_dict = a.get("intervention")
        if not isinstance(iv_dict, dict) or set(iv_dict.keys()) != set(INTERVENTION_BOUNDS.keys()):
            errors.append(f"{name}: intervention keys must match {sorted(INTERVENTION_BOUNDS.keys())}")
        else:
            try:
                iv_errs = Intervention(**iv_dict).constraint_violations()
            except TypeError as exc:
                iv_errs = [str(exc)]
            if iv_errs:
                errors.append(f"{name}: out-of-bounds intervention {iv_errs}")
        h = a.get("heldout") or {}
        ci = h.get("relative_unmet_demand_reduction_ci95")
        hp = h.get("holm_p_value")
        expected_checks = {
            "min_relative_unmet_demand_reduction": (
                float(h.get("relative_unmet_demand_reduction_mean", -999))
                >= acc["min_relative_unmet_demand_reduction"]
            ),
            "ci95_excludes_zero": bool(isinstance(ci, list) and len(ci) == 2 and ci[0] > 0.0),
            "holm_significant": bool(hp is not None and not math.isnan(hp) and hp < 0.05),
            "max_new_insolvencies": int(h.get("new_insolvencies", 999)) <= acc["max_new_insolvencies"],
            "max_median_participant_profit_loss": (
                float(h.get("median_participant_profit_delta", -999))
                >= -acc["max_median_participant_profit_loss"]
            ),
            "max_hard_constraint_violations": (
                int(h.get("constraint_violations", 999)) <= acc["max_hard_constraint_violations"]
            ),
            "within_simulator_call_budget": bool(isinstance(calls, int) and isinstance(budget, int) and calls <= budget),
        }
        if a.get("acceptance_checks") != expected_checks:
            errors.append(f"{name}: acceptance_checks mismatch")
        exp_acc = all(expected_checks.values())
        if a.get("accepted") is not exp_acc:
            errors.append(f"{name}: accepted flag {a.get('accepted')!r} != recomputed {exp_acc!r}")
        recomputed_accepted[name] = exp_acc

    if not errors:
        det, opt, ai = arms["deterministic_baseline"], arms["conventional_optimization"], arms["ai_assisted_design"]
        ai_red = ai["heldout"]["relative_unmet_demand_reduction_mean"]
        opt_red = opt["heldout"]["relative_unmet_demand_reduction_mean"]
        ai_beats_margin = (ai_red - opt_red) >= acc["ai_must_beat_optimizer_by_abs"]
        ai_half = (
            ai_red >= opt_red
            and opt["compute_seconds"] > 0
            and ai["compute_seconds"] <= acc["ai_or_equal_at_compute_fraction"] * opt["compute_seconds"]
            and ai["simulator_calls"] <= acc["ai_or_equal_at_compute_fraction"] * opt["simulator_calls"]
        )
        ai_beats = bool(recomputed_accepted["ai_assisted_design"] and (ai_beats_margin or ai_half))
        if not any(recomputed_accepted.values()):
            exp_verdict, exp_sel = "negative_result_stop_domain_v", None
        elif ai_beats:
            exp_verdict, exp_sel = "ai_assisted_design_selected_sim_only", "ai_assisted_design"
        elif recomputed_accepted["conventional_optimization"] and (
            not recomputed_accepted["deterministic_baseline"]
            or opt_red > det["heldout"]["relative_unmet_demand_reduction_mean"]
        ):
            exp_verdict, exp_sel = "keep_conventional_optimizer", "conventional_optimization"
        elif recomputed_accepted["deterministic_baseline"]:
            exp_verdict, exp_sel = "keep_deterministic_baseline", "deterministic_baseline"
        else:
            exp_verdict, exp_sel = "ai_assisted_design_only_accepted_arm_sim_only", "ai_assisted_design"

        if data.get("verdict") != exp_verdict:
            errors.append(f"verdict {data.get('verdict')!r} != recomputed {exp_verdict!r}")
        if data.get("selected_arm") != exp_sel:
            errors.append(f"selected_arm {data.get('selected_arm')!r} != recomputed {exp_sel!r}")

    return {
        "experiment_id": EXPERIMENT_ID,
        "valid": not errors,
        "errors": errors,
        "verdict": data.get("verdict"),
        "selected_arm": data.get("selected_arm"),
        "provenance": data.get("provenance"),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run or verify eco-supply-v1")
    ap.add_argument("cmd", choices=("run", "verify", "show"))
    ap.add_argument("--out", default=RESULTS_REL, help="Output/input JSON path relative to repo root")
    args = ap.parse_args(argv)

    out_path = ROOT / args.out
    if args.cmd == "run":
        res = run_experiment(
            dev_seeds=DEFAULT_DEV_SEEDS,
            heldout_seeds=DEFAULT_HELDOUT_SEEDS,
            budget=DEFAULT_SIMULATOR_CALL_BUDGET,
        )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
        check = verify_results(res)
        print(json.dumps(check, indent=2))
        return 0 if check["valid"] else 1

    if not out_path.is_file():
        print(json.dumps({"experiment_id": EXPERIMENT_ID, "valid": False,
                          "errors": [f"missing results artifact: {args.out}"]}, indent=2))
        return 1

    data = json.loads(out_path.read_text(encoding="utf-8"))
    if args.cmd == "verify":
        check = verify_results(data)
        print(json.dumps(check, indent=2))
        return 0 if check["valid"] else 1

    # show
    print(f"Experiment: {data['experiment_id']} (provenance={data['provenance']}, "
          f"real_outcome={data['simulation_counts_as_real_outcome']})")
    print(f"Verdict: {data['verdict']} | Selected arm: {data['selected_arm']}")
    for name in ARMS:
        a = data["arms"][name]
        h = a["heldout"]
        print(
            f"  {name:26s} accepted={str(a['accepted']):5s} "
            f"calls={a['simulator_calls']:4d} t={a['compute_seconds']:.3f}s "
            f"held_red={h['relative_unmet_demand_reduction_mean']:+.3f} "
            f"ci={h['relative_unmet_demand_reduction_ci95']} "
            f"holm_p={h['holm_p_value']} "
            f"new_insolv={h['new_insolvencies']} "
            f"med_profit_delta={h['median_participant_profit_delta']:+.3f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
