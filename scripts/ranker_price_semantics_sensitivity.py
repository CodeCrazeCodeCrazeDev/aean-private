"""ranker-price-semantics-sensitivity-v1.

Eval-only sensitivity-bound test of the frozen trt_w06_defer shifted-ToM
edge under full competitor-price/churn repair semantics. Legacy cells are
reused from ranker-tom-response-ablation-v1 after exact protocol and hash
validation; full-repair cells use fresh paired rules controls. Synthetic
evaluation only: full repair is a sensitivity bound, not validated economic
truth, and neither outcome grants architecture qualification.
"""
import argparse
import hashlib
import json
import math
import os
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
sys.path.insert(0, os.path.dirname(__file__))

import torch

torch.set_num_threads(1)

import canonical_verdict as cv
from aean.ranker import make_ranker
from belief import PersistTransition
from env.economy import EconomyConfig
from eval.baselines import draw_axes, ranker_defer, rules_policy

TRT_CKPTS = ["data/ranker_ordering_trt_s5101.pt",
             "data/ranker_ordering_trt_s5202.pt",
             "data/ranker_ordering_trt_s5303.pt"]
EVAL_SEEDS = cv.EVAL_SEEDS
REFERENCE_PATH = "data/ranker_tom_response_ablation.json"
REFERENCE_SHA256 = "086f129cb9f38287e81093b175bfe13fefbbd6a55fb6b2750731f75226d341e1"
FULL_REPAIR = {"competitor_price_param_mode": "ratio",
               "churn_price_sensitivity": 0.05,
               "tom_min_observations": 3,
               "tom_counts_windowed": True}
PROMOTION_DELTA = cv.MIN_DELTA
RETENTION_FLOOR = 0.5


def mean_ci(vals):
    n = len(vals)
    mean = statistics.mean(vals)
    se = statistics.stdev(vals) / math.sqrt(n) if n > 1 else float("nan")
    return {"mean": mean, "se": se,
            "ci95": [mean - 1.96 * se, mean + 1.96 * se],
            "n": n, "values": vals}


def atomic_write(path: Path, payload: dict, retries: int = 8) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    for _ in range(retries):
        try:
            tmp.replace(path)
            return
        except PermissionError:
            time.sleep(0.25)
    tmp.replace(path)


def validate_reference():
    raw = Path(REFERENCE_PATH).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != REFERENCE_SHA256:
        raise RuntimeError(f"legacy reference hash mismatch: {sha}")
    ref = json.loads(raw)
    proto = ref["protocol"]
    checks = {
        "id": proto.get("id") == "ranker-tom-response-ablation-v1",
        "arm": proto.get("arm") == "trt_w06_defer",
        "table": proto.get("table") == "shifted_tom",
        "eval_seeds": proto.get("eval_seeds") == EVAL_SEEDS,
        "episodes_per_table": proto.get("episodes_per_table") == cv.EPISODES_PER_TABLE,
        "horizon": proto.get("horizon") == cv.HORIZON,
        "sims": proto.get("sims") == cv.SIMS,
        "depth": proto.get("depth") == cv.DEPTH,
        "ckpts": proto.get("ckpts") == TRT_CKPTS,
        "legacy_mode": "legacy" in ref.get("summary", {}),
    }
    if not all(checks.values()):
        raise RuntimeError(f"legacy reference protocol mismatch: {checks}")
    return ref, {"sha256": sha, "checks": checks}


def summarize(ranker_cells, rules_cells):
    sd, rg, pg = [], [], []
    cells = {}
    for tseed, by_seed in ranker_cells.items():
        for eseed, cell in by_seed.items():
            rc = rules_cells[eseed]
            sd.append(cell["survival"] - rc["survival"])
            rg.append(cell["mean_return"] - rc["mean_return"])
            pg.append(cell["p_cash_neg"] - rc["p_cash_neg"])
            cells[f"{tseed}/{eseed}"] = {
                "survival_delta": sd[-1], "return_gap": rg[-1],
                "p_cash_neg_gap": pg[-1]}
    return {"survival_delta": mean_ci(sd),
            "return_gap": mean_ci(rg),
            "p_cash_neg_gap": mean_ci(pg),
            "cells": cells}


def classify(legacy_summary, full_summary):
    legacy = legacy_summary["survival_delta"]["mean"]
    full = full_summary["survival_delta"]["mean"]
    lo, hi = full_summary["survival_delta"]["ci95"]
    retention = full / legacy if legacy > 0 else float("nan")
    details = {"legacy_mean": legacy, "full_mean": full,
               "retention": retention, "full_ci95": [lo, hi],
               "promotion_delta": PROMOTION_DELTA,
               "retention_floor": RETENTION_FLOOR}
    robust = (full >= PROMOTION_DELTA and retention >= RETENTION_FLOOR
              and lo > 0)
    sensitive = (full < PROMOTION_DELTA or retention < RETENTION_FLOOR
                 or hi <= 0)
    if robust:
        return "RANKER_EDGE_SEMANTICS_ROBUST_BOUNDED", details
    if sensitive:
        return "RANKER_EDGE_SEMANTICS_SENSITIVE", details
    return "RANKER_EDGE_SEMANTICS_MIXED", details


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/ranker_price_semantics_sensitivity.json")
    ap.add_argument("--ckpts", default=",".join(TRT_CKPTS))
    ap.add_argument("--eval-seeds", default=",".join(map(str, EVAL_SEEDS)))
    ap.add_argument("--episodes-per-table", type=int, default=cv.EPISODES_PER_TABLE)
    ap.add_argument("--horizon", type=int, default=cv.HORIZON)
    ap.add_argument("--sims", type=int, default=cv.SIMS)
    ap.add_argument("--depth", type=int, default=cv.DEPTH)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    seeds = [int(s) for s in args.eval_seeds.split(",")]
    ckpts = args.ckpts.split(",")
    if args.smoke:
        seeds, ckpts = seeds[:1], ckpts[:1]
        args.episodes_per_table = 1
        args.horizon = 4
        args.sims = 2
        args.depth = 1
        if args.out == "data/ranker_price_semantics_sensitivity.json":
            args.out = "data/ranker_price_semantics_sensitivity_smoke.json"

    protocol = {
        "id": "ranker-price-semantics-sensitivity-v1",
        "arm": "trt_w06_defer", "table": "shifted_tom",
        "measured_semantics": {"full_repair": FULL_REPAIR},
        "legacy_reference": REFERENCE_PATH,
        "legacy_reference_sha256": REFERENCE_SHA256,
        "ckpts": ckpts, "eval_seeds": seeds,
        "episodes_per_table": args.episodes_per_table,
        "horizon": args.horizon, "sims": args.sims, "depth": args.depth,
        "transition": "persist",
        "paired_design": "fresh rules controls inside full-repair semantics; exact legacy cells reused after hash/protocol validation",
        "thresholds": {"promotion_delta": PROMOTION_DELTA,
                       "retention_floor": RETENTION_FLOOR},
        "scope": "synthetic sensitivity-bound eval only; full repair is not validated economics; no independent qualification",
        "smoke": args.smoke,
    }
    print(json.dumps({"protocol": protocol}, indent=1), flush=True)
    t0 = time.time()
    reference, reference_check = validate_reference()

    out_path = Path(args.out)
    partial_path = out_path.with_suffix(out_path.suffix + ".partial")
    if args.resume and partial_path.exists():
        state = json.loads(partial_path.read_text(encoding="utf-8"))
    elif args.resume and out_path.exists():
        state = json.loads(out_path.read_text(encoding="utf-8"))
    else:
        state = {"rules_full": {}, "ranker_full": {}}

    cfg = EconomyConfig(horizon_months=args.horizon, tom_competitors=2,
                        **FULL_REPAIR)
    axes_by_seed = {e: draw_axes(args.episodes_per_table, e) for e in seeds}

    for e in seeds:
        if str(e) in state["rules_full"]:
            continue
        cell = cv.run_cell(rules_policy, axes_by_seed[e], cfg,
                           args.horizon, seed_base=e)
        state["rules_full"][str(e)] = cell
        atomic_write(partial_path,
                     {"protocol": protocol, **state, "final": False})
        print(f"  [rules full] e{e}: surv {cell['survival']:.2f}", flush=True)

    persist = PersistTransition()
    for ck_path in ckpts:
        tseed = os.path.basename(ck_path).split("_s")[-1].split(".")[0]
        ck = torch.load(ck_path, map_location="cpu", weights_only=True)
        rk = make_ranker(ck.get("kind", "gru"))
        rk.load_state_dict(ck["ranker_state"])
        rk.eval()
        fn = ranker_defer(rk, persist, args.sims, args.depth)
        for e in seeds:
            if state["ranker_full"].get(tseed, {}).get(str(e)) is not None:
                continue
            cell = cv.run_cell(fn, axes_by_seed[e], cfg, args.horizon,
                               seed_base=e)
            state["ranker_full"].setdefault(tseed, {})[str(e)] = cell
            atomic_write(partial_path,
                         {"protocol": protocol, **state, "final": False})
            print(f"  [full] s{tseed} e{e}: surv {cell['survival']:.2f} "
                  f"ret {cell['mean_return']:+.2f} "
                  f"({cell['mean_dec_ms']:.0f}ms/dec)", flush=True)

    if args.smoke:
        verdict = "SMOKE_PLUMBING_ONLY"
        details = {"reason": "smoke run; scientific classification disabled"}
        full_summary = None
    else:
        full_summary = summarize(state["ranker_full"], state["rules_full"])
        verdict, details = classify(reference["summary"]["legacy"], full_summary)

    out = {"protocol": protocol,
           "reference_check": reference_check,
           "legacy_summary_reference": reference["summary"]["legacy"],
           "rules_full": state["rules_full"],
           "ranker_full": state["ranker_full"],
           "full_repair_summary": full_summary,
           "classification_details": details,
           "verdict": verdict,
           "wall_seconds": time.time() - t0,
           "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
           "final": not args.smoke}
    atomic_write(out_path, out)
    if not args.smoke and partial_path.exists():
        partial_path.unlink()
    print(json.dumps({"verdict": verdict,
                      "classification_details": details,
                      "out": str(out_path),
                      "wall_seconds": out["wall_seconds"]}, indent=1))


if __name__ == "__main__":
    main()
