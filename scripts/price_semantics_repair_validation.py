"""econ-price-semantics-repair-validation-v1.

Validates protocol-gated simulator repairs for competitor price semantics,
price-sensitive aggregate churn and recursive-competitor cold-start/window
accounting. Synthetic evaluation-infrastructure diagnostic only: the repair
arms are hypotheses about endpoint validity, not validated economic truth,
and no result here is architecture qualification or real-world evidence.
"""
import argparse
import json
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import draw_axes, run_episode, rules_policy

EVAL_SEEDS = [710001, 711001, 712001, 713001,
              910001, 911001, 912001, 913001]
EPISODES_PER_SEED = 4
HORIZONS = [24, 72]
TABLES = {"in_distribution": {}, "shifted_tom": {"tom_competitors": 2}}
ARMS = {
    "legacy": {},
    "ratio_only": {"competitor_price_param_mode": "ratio"},
    "churn_only": {"churn_price_sensitivity": 0.05},
    "ratio_churn": {"competitor_price_param_mode": "ratio",
                    "churn_price_sensitivity": 0.05},
    "tom_repair_only": {"tom_min_observations": 3,
                        "tom_counts_windowed": True},
    "full_repair": {"competitor_price_param_mode": "ratio",
                    "churn_price_sensitivity": 0.05,
                    "tom_min_observations": 3,
                    "tom_counts_windowed": True},
}
REFERENCE_PATH = "data/price_horizon_endpoint_audit.json"
COMPARE_KEYS = ("survival", "mean_return", "mean_end_cash", "mean_end_price",
                "mean_end_revenue", "mean_end_customers", "mean_end_share",
                "death_rate")
LEGACY_TOLERANCE = 1e-9
ATTENUATION_RATIO = 0.5


def price_policy(p0):
    def pick(env):
        return 0, [p0, 0.0, 0.0, 0.0]
    return pick


def wait_policy(env):
    return 10, [0.0, 0.0, 0.0, 0.0]


POLICIES = {
    "wait_hold": wait_policy,
    "price_cut_p02": price_policy(0.2),
    "price_mod_p06": price_policy(0.6),
    "price_max_p10": price_policy(1.0),
    "rules": rules_policy,
}


def run_cell(policy, axes_list, cfg, horizon, seed_base):
    eps = []
    for i, axes in enumerate(axes_list):
        ep_cfg = EconomyConfig(**{**vars(cfg), "horizon_months": horizon,
                                  "seed": seed_base + i})
        env = EconomyEnv(ep_cfg)
        out = run_episode(env, axes, policy, horizon)
        obs = env.obs_features()[0].tolist()
        comp_price = (sum(c["firm"].price for c in env.competitors)
                      / max(1, len(env.competitors)))
        moves = dict(env.competitor_price_moves)
        eps.append({
            "died": out.died, "death": out.death, "ret": out.total_reward,
            "months": out.months, "final_valuation": out.final_valuation,
            "end_cash": env.state.cash, "end_price": env.state.price,
            "end_revenue": env.state.revenue, "end_burn": env.state.burn,
            "end_customers": sum(env.customers), "end_share": obs[15],
            "mean_competitor_price": comp_price,
            "competitor_price_moves": moves,
        })
    n = len(eps)
    return {"episodes": eps,
            "survival": sum(not e["died"] for e in eps) / n,
            "mean_return": sum(e["ret"] for e in eps) / n,
            "mean_end_cash": sum(e["end_cash"] for e in eps) / n,
            "mean_end_price": sum(e["end_price"] for e in eps) / n,
            "mean_end_revenue": sum(e["end_revenue"] for e in eps) / n,
            "mean_end_customers": sum(e["end_customers"] for e in eps) / n,
            "mean_end_share": sum(e["end_share"] for e in eps) / n,
            "mean_competitor_price": sum(e["mean_competitor_price"] for e in eps) / n,
            "competitor_price_moves": {
                k: sum(e["competitor_price_moves"][k] for e in eps)
                for k in ("up", "down", "flat")},
            "death_rate": sum(e["died"] for e in eps) / n}


def mean_metric(cells, seeds, key):
    return statistics.mean(cells[str(e)][key] for e in seeds)


def move_metric(cells, seeds, direction):
    return sum(cells[str(e)]["competitor_price_moves"][direction] for e in seeds)


def legacy_reference_errors(results):
    if not os.path.exists(REFERENCE_PATH):
        return {"available": False, "max_abs_diff": None, "cells": []}
    with open(REFERENCE_PATH) as fh:
        ref = json.load(fh)
    errors = []
    for table in TABLES:
        for horizon in ("24", "72"):
            for pol in POLICIES:
                got = results["legacy"][table][horizon][pol]
                want = ref["results"][table][horizon][pol]
                for key in COMPARE_KEYS:
                    errors.append({
                        "table": table, "horizon": horizon, "policy": pol,
                        "metric": key,
                        "abs_diff": abs(got[key] - want[key]),
                        "got": got[key], "reference": want[key]})
    return {"available": True,
            "max_abs_diff": max(e["abs_diff"] for e in errors),
            "cells": sorted(errors, key=lambda x: x["abs_diff"], reverse=True)[:8]}


def total_moves(results, arm, direction):
    return sum(results[arm][table][h][pol]["competitor_price_moves"][direction]
               for table in TABLES for h in ("24", "72") for pol in POLICIES)


def table_down_moves(results, arm, table):
    return sum(results[arm][table][h][pol]["competitor_price_moves"]["down"]
               for h in ("24", "72") for pol in POLICIES)


def hike_attenuation(results):
    rows = []
    for table in TABLES:
        for pol in ("price_mod_p06", "price_max_p10"):
            legacy = results["legacy"][table]["72"]
            full = results["full_repair"][table]["72"]
            legacy_excess = (legacy[pol]["mean_return"]
                             - legacy["wait_hold"]["mean_return"])
            full_excess = (full[pol]["mean_return"]
                           - full["wait_hold"]["mean_return"])
            attenuated = (full_excess <= 0 or
                          (legacy_excess > 0 and
                           full_excess <= ATTENUATION_RATIO * legacy_excess))
            rows.append({"table": table, "policy": pol,
                         "legacy_excess": legacy_excess,
                         "full_repair_excess": full_excess,
                         "attenuated": attenuated})
    return rows


def classify(results, legacy_check):
    if not legacy_check["available"]:
        return "REPAIR_MECHANISM_FAILED", {"reason": "legacy reference unavailable"}
    if legacy_check["max_abs_diff"] > LEGACY_TOLERANCE:
        return "REPAIR_MECHANISM_FAILED", {"reason": "legacy replication drift"}
    if total_moves(results, "legacy", "down") != 0:
        return "REPAIR_MECHANISM_FAILED", {"reason": "legacy produced downward competitor moves"}
    ratio_down = {table: table_down_moves(results, "ratio_only", table)
                  for table in TABLES}
    if any(v <= 0 for v in ratio_down.values()):
        return "REPAIR_MECHANISM_FAILED", {"reason": "ratio mode produced no downward moves",
                                           "ratio_down_moves": ratio_down}
    attenuation = hike_attenuation(results)
    n_att = sum(r["attenuated"] for r in attenuation)
    details = {"ratio_down_moves": ratio_down, "hike_attenuation": attenuation,
               "attenuated_cells": n_att}
    if n_att >= 3:
        return "REPAIR_VALIDATED_ENDPOINT_ATTENUATED", details
    return "REPAIR_IMPLEMENTED_ENDPOINT_RESISTANT", details


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/price_semantics_repair_validation.json")
    ap.add_argument("--eval-seeds", default=",".join(map(str, EVAL_SEEDS)))
    ap.add_argument("--episodes-per-seed", type=int, default=EPISODES_PER_SEED)
    ap.add_argument("--horizons", default=",".join(map(str, HORIZONS)))
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()
    seeds = [int(s) for s in args.eval_seeds.split(",")]
    horizons = [int(h) for h in args.horizons.split(",")]
    if args.smoke:
        seeds, horizons, args.episodes_per_seed = seeds[:1], [24], 1
        if args.out == "data/price_semantics_repair_validation.json":
            args.out = "data/price_semantics_repair_validation_smoke.json"

    protocol = {
        "id": "econ-price-semantics-repair-validation-v1",
        "eval_seeds": seeds, "episodes_per_seed": args.episodes_per_seed,
        "horizons": horizons, "tables": TABLES, "arms": ARMS,
        "policies": sorted(POLICIES),
        "reference_path": REFERENCE_PATH,
        "legacy_tolerance": LEGACY_TOLERANCE,
        "attenuation_ratio": ATTENUATION_RATIO,
        "price_semantics": "founder p0=0.2/0.6/1.0 multiplies price by 0.7/1.1/1.5; competitor mode is arm-dependent",
        "scope": "fixed-policy synthetic simulator-validity diagnostic only; not architecture qualification or real-world evidence",
        "smoke": args.smoke,
    }
    print(json.dumps({"protocol": protocol}, indent=1))
    t0 = time.time()
    results = {}
    for arm, arm_cfg in ARMS.items():
        results[arm] = {}
        for table, table_cfg in TABLES.items():
            cfg0 = EconomyConfig(**{**table_cfg, **arm_cfg})
            results[arm][table] = {}
            for horizon in horizons:
                hkey = str(horizon)
                results[arm][table][hkey] = {}
                for pname, policy in POLICIES.items():
                    per = {}
                    for seed in seeds:
                        axes = draw_axes(args.episodes_per_seed, seed)
                        per[str(seed)] = run_cell(
                            policy, axes, cfg0, horizon, seed_base=seed)
                    agg = {}
                    for key in ("survival", "mean_return", "mean_end_cash",
                                "mean_end_price", "mean_end_revenue",
                                "mean_end_customers", "mean_end_share",
                                "mean_competitor_price", "death_rate"):
                        agg[key] = mean_metric(per, seeds, key)
                    agg["competitor_price_moves"] = {
                        k: move_metric(per, seeds, k) for k in ("up", "down", "flat")}
                    agg["per_seed"] = per
                    results[arm][table][hkey][pname] = agg
                    print(f"  {arm}/{table}/h{horizon}/{pname}: surv {agg['survival']:.2f} "
                          f"ret {agg['mean_return']:+.2f} comp {agg['mean_competitor_price']:.2f}",
                          flush=True)
    legacy_check = (legacy_reference_errors(results) if not args.smoke else
                    {"available": False, "max_abs_diff": None, "cells": []})
    if not args.smoke:
        verdict, details = classify(results, legacy_check)
    else:
        verdict = "SMOKE_PLUMBING_ONLY"
        details = {"reason": "smoke run; scientific classification disabled"}
    out = {"protocol": protocol, "results": results,
           "legacy_reference_check": legacy_check,
           "analysis": details,
           "verdict": verdict,
           "wall_seconds": time.time() - t0,
           "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    with open(args.out, "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps({"verdict": verdict, "out": args.out,
                      "wall_seconds": out["wall_seconds"]}, indent=1))


if __name__ == "__main__":
    main()
