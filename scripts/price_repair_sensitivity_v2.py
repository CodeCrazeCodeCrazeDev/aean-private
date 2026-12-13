"""econ-price-repair-sensitivity-v2.

Corrected sensitivity-bound protocol after v1's auxiliary legacy-no-downward
move gate proved false. Measures fixed repeated and one-shot price policies
across separable simulator-semantics repair arms. This is a synthetic
endpoint-stability diagnostic, not proof that any repaired economy is
economically correct and not architecture qualification.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from env.economy import EconomyConfig
from eval.baselines import draw_axes, rules_policy
from scripts.price_semantics_repair_validation import (
    ARMS, TABLES, EVAL_SEEDS, EPISODES_PER_SEED, HORIZONS,
    REFERENCE_PATH, COMPARE_KEYS, LEGACY_TOLERANCE, ATTENUATION_RATIO,
    price_policy, wait_policy, run_cell, mean_metric, move_metric)

OVERLAP_POLICIES = ("wait_hold", "price_cut_p02", "price_mod_p06",
                    "price_max_p10", "rules")


def oneshot_price_policy(p0):
    def pick(env):
        if env.state.month == 0:
            return 0, [p0, 0.0, 0.0, 0.0]
        return 10, [0.0, 0.0, 0.0, 0.0]
    return pick


POLICIES = {
    "wait_hold": wait_policy,
    "price_cut_p02": price_policy(0.2),
    "price_mod_p06": price_policy(0.6),
    "price_max_p10": price_policy(1.0),
    "rules": rules_policy,
    "oneshot_cut10": oneshot_price_policy(0.4),
    "oneshot_hike10": oneshot_price_policy(0.6),
}


def legacy_overlap_errors(results):
    if not os.path.exists(REFERENCE_PATH):
        return {"available": False, "max_abs_diff": None, "cells": []}
    with open(REFERENCE_PATH) as fh:
        ref = json.load(fh)
    errors = []
    for table in TABLES:
        for horizon in ("24", "72"):
            for pol in OVERLAP_POLICIES:
                got = results["legacy"][table][horizon][pol]
                want = ref["results"][table][horizon][pol]
                for key in COMPARE_KEYS:
                    errors.append({"table": table, "horizon": horizon,
                                   "policy": pol, "metric": key,
                                   "abs_diff": abs(got[key] - want[key]),
                                   "got": got[key], "reference": want[key]})
    return {"available": True,
            "max_abs_diff": max(e["abs_diff"] for e in errors),
            "cells": sorted(errors, key=lambda x: x["abs_diff"], reverse=True)[:8]}


def positive_hike_cells(results):
    rows = []
    for table in TABLES:
        legacy = results["legacy"][table]["72"]
        for pol in ("price_mod_p06", "price_max_p10"):
            legacy_excess = (legacy[pol]["mean_return"]
                             - legacy["wait_hold"]["mean_return"])
            if legacy_excess <= 0:
                continue
            row = {"table": table, "policy": pol,
                   "legacy_excess": legacy_excess, "arms": {}}
            for arm in ("ratio_only", "churn_only", "ratio_churn",
                        "tom_repair_only", "full_repair"):
                cell = results[arm][table]["72"]
                excess = (cell[pol]["mean_return"]
                          - cell["wait_hold"]["mean_return"])
                row["arms"][arm] = {
                    "excess": excess,
                    "attenuated": (excess <= 0 or
                                   excess <= ATTENUATION_RATIO * legacy_excess)}
            rows.append(row)
    return rows


def oneshot_profile(results):
    rows = []
    for arm in ARMS:
        for table in TABLES:
            cell = results[arm][table]["72"]
            rows.append({
                "arm": arm, "table": table,
                "oneshot_cut10": {k: cell["oneshot_cut10"][k] for k in
                                  ("survival", "mean_return", "mean_end_price",
                                   "mean_end_revenue", "mean_end_share")},
                "oneshot_hike10": {k: cell["oneshot_hike10"][k] for k in
                                   ("survival", "mean_return", "mean_end_price",
                                    "mean_end_revenue", "mean_end_share")}})
    return rows


def classify(results, legacy_check):
    if not legacy_check["available"]:
        return "MECHANISM_CHECK_FAILED", {"reason": "legacy reference unavailable"}
    if legacy_check["max_abs_diff"] > LEGACY_TOLERANCE:
        return "MECHANISM_CHECK_FAILED", {"reason": "legacy replication drift"}
    ratio_down = {
        table: sum(results["ratio_only"][table][h][p]["competitor_price_moves"]["down"]
                   for h in ("24", "72") for p in POLICIES)
        for table in TABLES}
    if any(v <= 0 for v in ratio_down.values()):
        return "MECHANISM_CHECK_FAILED", {"reason": "ratio mode produced no downward moves",
                                          "ratio_down_moves": ratio_down}
    cells = positive_hike_cells(results)
    details = {"ratio_down_moves": ratio_down,
               "positive_legacy_hike_cells": cells,
               "oneshot_profile": oneshot_profile(results)}
    if not cells:
        return "PRICE_ENDPOINT_MIXED_SENSITIVITY", {
            **details, "reason": "no positive legacy repeated-hike cells"}
    full_all = all(c["arms"]["full_repair"]["attenuated"] for c in cells)
    ratio_all = all(c["arms"]["ratio_only"]["attenuated"] for c in cells)
    churn_all = all(c["arms"]["churn_only"]["attenuated"] for c in cells)
    details["attenuation_summary"] = {"full_all": full_all,
                                      "ratio_all": ratio_all,
                                      "churn_all": churn_all}
    robust_all = all((not c["arms"]["full_repair"]["attenuated"] and
                      c["arms"]["full_repair"]["excess"] > 0)
                     for c in cells)
    if full_all and (ratio_all or churn_all):
        return "PRICE_ENDPOINT_SEMANTICS_SENSITIVE", details
    if robust_all:
        return "PRICE_ENDPOINT_SEMANTICS_ROBUST", details
    return "PRICE_ENDPOINT_MIXED_SENSITIVITY", details


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/price_repair_sensitivity_v2.json")
    ap.add_argument("--eval-seeds", default=",".join(map(str, EVAL_SEEDS)))
    ap.add_argument("--episodes-per-seed", type=int, default=EPISODES_PER_SEED)
    ap.add_argument("--horizons", default=",".join(map(str, HORIZONS)))
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()
    seeds = [int(s) for s in args.eval_seeds.split(",")]
    horizons = [int(h) for h in args.horizons.split(",")]
    if args.smoke:
        seeds, horizons, args.episodes_per_seed = seeds[:1], [24], 1
        if args.out == "data/price_repair_sensitivity_v2.json":
            args.out = "data/price_repair_sensitivity_v2_smoke.json"

    protocol = {
        "id": "econ-price-repair-sensitivity-v2",
        "eval_seeds": seeds, "episodes_per_seed": args.episodes_per_seed,
        "horizons": horizons, "tables": TABLES, "arms": ARMS,
        "policies": sorted(POLICIES),
        "overlap_reference_path": REFERENCE_PATH,
        "overlap_policies": list(OVERLAP_POLICIES),
        "legacy_tolerance": LEGACY_TOLERANCE,
        "attenuation_ratio": ATTENUATION_RATIO,
        "scope": "fixed-policy synthetic endpoint-stability sensitivity bounds; not validation of repaired economics or architecture qualification",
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
                          f"ret {agg['mean_return']:+.2f} price {agg['mean_end_price']:.2f}",
                          flush=True)
    legacy_check = (legacy_overlap_errors(results) if not args.smoke else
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
