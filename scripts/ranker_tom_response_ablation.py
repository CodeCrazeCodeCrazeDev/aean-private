"""ranker-tom-response-ablation-v1.

Directly re-evaluates the frozen promoted ranker arm under controlled
RecursiveCompetitor PRICE-response semantics. Eval-only synthetic mechanism
ablation; no training, no canonical artifact mutation, no qualification.
"""
import argparse
import json
import math
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
sys.path.insert(0, os.path.dirname(__file__))

import torch

torch.set_num_threads(1)

import canonical_verdict as cv
from aean.ranker import make_ranker
from belief import PersistTransition
from env.economy import EconomyConfig
from eval.baselines import draw_axes, ranker_defer, rules_policy
from scripts.tom_price_response_sensitivity import (
    RESPONSE_MODES, install_response_mode)

TRT_CKPTS = ["data/ranker_ordering_trt_s5101.pt",
             "data/ranker_ordering_trt_s5202.pt",
             "data/ranker_ordering_trt_s5303.pt"]
EVAL_SEEDS = cv.EVAL_SEEDS
ARTIFACT_RATIO = 0.2
PROMOTION_DELTA = cv.MIN_DELTA


def controlled_policy(base_policy, mode):
    def pick(env):
        if not getattr(env, "_tom_response_ablation_installed", False):
            install_response_mode(env, mode)
            env._tom_response_ablation_installed = True
        return base_policy(env)
    return pick


def mean_ci(vals):
    n = len(vals)
    mean = statistics.mean(vals)
    se = statistics.stdev(vals) / math.sqrt(n) if n > 1 else float("nan")
    return {"mean": mean, "se": se,
            "ci95": [mean - 1.96 * se, mean + 1.96 * se],
            "n": n, "values": vals}


def classify(summary):
    legacy = summary["legacy"]["survival_delta"]["mean"]
    controls = ["no_price_response", "price_aware_undercut"]
    reduced = []
    robust = []
    for mode in controls:
        val = summary[mode]["survival_delta"]["mean"]
        if val <= 0 or (legacy > 0 and val <= ARTIFACT_RATIO * legacy):
            reduced.append(mode)
        if val >= PROMOTION_DELTA:
            robust.append(mode)
    if legacy >= PROMOTION_DELTA and len(reduced) == len(controls):
        return "RANKER_TOM_EDGE_RESPONSE_ARTIFACT"
    if legacy >= PROMOTION_DELTA and len(robust) == len(controls):
        return "RANKER_TOM_EDGE_ROBUST_TO_RESPONSE"
    return "RANKER_TOM_EDGE_MIXED_OR_UNREPLICATED"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/ranker_tom_response_ablation.json")
    ap.add_argument("--ckpts", default=",".join(TRT_CKPTS))
    ap.add_argument("--eval-seeds", default=",".join(map(str, EVAL_SEEDS)))
    ap.add_argument("--episodes-per-table", type=int, default=cv.EPISODES_PER_TABLE)
    ap.add_argument("--horizon", type=int, default=cv.HORIZON)
    ap.add_argument("--sims", type=int, default=cv.SIMS)
    ap.add_argument("--depth", type=int, default=cv.DEPTH)
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    seeds = [int(s) for s in args.eval_seeds.split(",")]
    ckpts = args.ckpts.split(",")
    modes = list(RESPONSE_MODES)
    if args.smoke:
        seeds, ckpts, args.episodes_per_table = seeds[:1], ckpts[:1], 1
        if args.out == "data/ranker_tom_response_ablation.json":
            args.out = "data/ranker_tom_response_ablation_smoke.json"

    protocol = {
        "id": "ranker-tom-response-ablation-v1",
        "parent_protocol": "canonical-verdict-v1-trtW06-defer",
        "arm": "trt_w06_defer", "table": "shifted_tom",
        "response_modes": modes, "ckpts": ckpts, "eval_seeds": seeds,
        "episodes_per_table": args.episodes_per_table,
        "horizon": args.horizon, "sims": args.sims, "depth": args.depth,
        "transition": "persist", "paired_design": "fresh rules controls per response mode",
        "thresholds": {"promotion_delta": PROMOTION_DELTA,
                       "artifact_ratio": ARTIFACT_RATIO},
        "scope": "synthetic mechanism ablation; not independent qualification",
        "smoke": args.smoke,
    }
    print(json.dumps({"protocol": protocol}, indent=1))
    t0 = time.time()
    cfg = EconomyConfig(horizon_months=args.horizon, tom_competitors=2)

    rules = {}
    for mode in modes:
        rules[mode] = {}
        for e in seeds:
            axes = draw_axes(args.episodes_per_table, e)
            pol = controlled_policy(rules_policy, mode)
            cell = cv.run_cell(pol, axes, cfg, args.horizon, seed_base=e)
            rules[mode][str(e)] = cell
            print(f"  [rules] {mode}/e{e}: surv {cell['survival']:.2f}", flush=True)

    persist = PersistTransition()
    ranker = {}
    for ck_path in ckpts:
        tseed = os.path.basename(ck_path).split("_s")[-1].split(".")[0]
        ck = torch.load(ck_path, map_location="cpu", weights_only=True)
        rk = make_ranker(ck.get("kind", "gru"))
        rk.load_state_dict(ck["ranker_state"])
        rk.eval()
        base = ranker_defer(rk, persist, args.sims, args.depth)
        for mode in modes:
            fn = controlled_policy(base, mode)
            for e in seeds:
                axes = draw_axes(args.episodes_per_table, e)
                cell = cv.run_cell(fn, axes, cfg, args.horizon, seed_base=e)
                ranker.setdefault(mode, {}).setdefault(tseed, {})[str(e)] = cell
                print(f"  [{mode}] s{tseed} e{e}: surv {cell['survival']:.2f} "
                      f"ret {cell['mean_return']:+.2f} ({cell['mean_dec_ms']:.0f}ms/dec)",
                      flush=True)

    summary = {}
    for mode in modes:
        sd, rg, pg = [], [], []
        cells = {}
        for tseed, by_seed in ranker[mode].items():
            for eseed, cell in by_seed.items():
                rc = rules[mode][eseed]
                sd.append(cell["survival"] - rc["survival"])
                rg.append(cell["mean_return"] - rc["mean_return"])
                pg.append(cell["p_cash_neg"] - rc["p_cash_neg"])
                cells[f"{tseed}/{eseed}"] = {
                    "survival_delta": sd[-1], "return_gap": rg[-1],
                    "p_cash_neg_gap": pg[-1]}
        summary[mode] = {"survival_delta": mean_ci(sd),
                         "return_gap": mean_ci(rg),
                         "p_cash_neg_gap": mean_ci(pg),
                         "cells": cells}
    verdict = classify(summary)
    out = {"protocol": protocol, "rules": rules, "ranker": ranker,
           "summary": summary, "verdict": verdict,
           "wall_seconds": time.time() - t0,
           "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    with open(args.out, "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps({"summary": {m: {k: v for k, v in s.items() if k != "cells"}
                                      for m, s in summary.items()},
                      "verdict": verdict, "wall_seconds": out["wall_seconds"]}, indent=1))


if __name__ == "__main__":
    main()
