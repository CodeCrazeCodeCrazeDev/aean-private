"""Bounded spec-jitter robustness evaluation for trt_w06_defer.

Predeclared diagnostic only: the exact-spec synthetic ToM advantage may be
spec-fitted. This script evaluates the frozen treatment checkpoints under
paired perturbations of sector axes and safe continuous EconomyConfig
scalars. It never jitters table-defining fields (tom_competitors,
citizen_population) or horizon_months, trains nothing, and does not modify
canonical verdict artifacts.

Usage:
  PYTHONPATH=. python scripts/defer_spec_jitter.py --smoke
  PYTHONPATH=. python scripts/defer_spec_jitter.py
"""
import argparse
import hashlib
import json
import math
import os
import random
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
from env.economy import EconomyEnv, EconomyConfig
from env.generation import SectorAxes
from eval.baselines import (draw_axes, run_episode, rules_policy,
                            ranker_defer)

TRT_CKPTS = [("5101", "data/ranker_ordering_trt_s5101.pt"),
             ("5202", "data/ranker_ordering_trt_s5202.pt"),
             ("5303", "data/ranker_ordering_trt_s5303.pt")]
# Fixed before results. exact is the reference cell; axes cells perturb the
# four SectorAxes; config cells perturb only starting_cash/salary_per_head;
# combined applies both. Table-defining fields and horizon are never changed.
JITTER_CELLS = {
    "exact": {"kind": "exact", "level": 0.0},
    "axes10": {"kind": "axes", "level": 0.10},
    "axes25": {"kind": "axes", "level": 0.25},
    "config25": {"kind": "config", "level": 0.25},
    "combined25": {"kind": "combined", "level": 0.25},
}
PROTECTED_CONFIG_FIELDS = {"tom_competitors", "citizen_population",
                           "horizon_months", "seed"}
MIN_DELTA = cv.MIN_DELTA


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def clamp01(x):
    return min(0.99, max(0.01, x))


def jitter_axes(axes: SectorAxes, level: float, rng: random.Random) -> SectorAxes:
    """Uniform multiplicative axis jitter in +/-level, clipped to [0.01, .99]."""
    if level == 0:
        return SectorAxes(axes.capital_intensity, axes.cycle_time,
                          axes.regulatory_load, axes.network_effects)
    vals = []
    for v in (axes.capital_intensity, axes.cycle_time,
              axes.regulatory_load, axes.network_effects):
        vals.append(clamp01(v * (1.0 + rng.uniform(-level, level))))
    return SectorAxes(*vals)


def jitter_config(cfg: EconomyConfig, level: float, rng: random.Random) -> dict:
    """Return cfg var updates for safe continuous scalars only."""
    if level == 0:
        return {}
    cash_factor = 1.0 + rng.uniform(-level, level)
    salary_factor = 1.0 + rng.uniform(-level, level)
    return {"starting_cash": cfg.starting_cash * cash_factor,
            "salary_per_head": cfg.salary_per_head * salary_factor,
            "_cash_factor": cash_factor, "_salary_factor": salary_factor}


def episode_worlds(axes_list, cfg: EconomyConfig, seed_base: int,
                   jitter_kind: str, level: float):
    """Deterministic per-episode axes/config jitter sequence.

    The sequence depends only on seed_base and the declared jitter cell, so
    rules and ranker arms receive exactly paired perturbed worlds.
    """
    rng = random.Random(f"{seed_base}:{jitter_kind}:{round(level * 1000)}")
    out = []
    for i, axes in enumerate(axes_list):
        a = (jitter_axes(axes, level, rng)
             if jitter_kind in ("axes", "combined") else axes)
        updates = (jitter_config(cfg, level, rng)
                   if jitter_kind in ("config", "combined") else {})
        public = {k: v for k, v in updates.items() if not k.startswith("_")}
        meta = {k: v for k, v in updates.items() if k.startswith("_")}
        if any(k in public for k in PROTECTED_CONFIG_FIELDS):
            raise AssertionError("protected config field jittered")
        out.append((i, a, public, meta))
    return out


def run_cell_jitter(policy, axes_list, cfg: EconomyConfig, horizon: int,
                    seed_base: int, jitter_kind: str, level: float) -> dict:
    """canonical_verdict.run_cell semantics over deterministic jittered worlds."""
    t0 = time.time()
    eps = []
    worlds = episode_worlds(axes_list, cfg, seed_base, jitter_kind, level)
    for i, axes, public_updates, meta in worlds:
        ep_cfg = EconomyConfig(**{**vars(cfg), **public_updates,
                                  "seed": seed_base + i})
        env = EconomyEnv(ep_cfg)
        o = run_episode(env, axes, policy, horizon)
        cash = [r["obs"]["cash"] for r in env.trace]
        eps.append({"died": o.died, "death": o.death,
                    "ret": o.total_reward, "months": o.months,
                    "val": o.final_valuation,
                    "min_cash": min(cash) if cash else ep_cfg.starting_cash,
                    "neg_cash": bool(cash and min(cash) <= 0),
                    "dec_ms": o.decision_seconds * 1000,
                    "jitter": {"kind": jitter_kind, "level": level, **meta}})
    n = len(eps)
    return {"episodes": eps,
            "survival": sum(not e["died"] for e in eps) / n,
            "p_cash_neg": sum(e["neg_cash"] for e in eps) / n,
            "mean_min_cash": sum(e["min_cash"] for e in eps) / n,
            "mean_return": sum(e["ret"] for e in eps) / n,
            "mean_months": sum(e["months"] for e in eps) / n,
            "mean_dec_ms": sum(e["dec_ms"] for e in eps) / n,
            "cell_seconds": time.time() - t0,
            "jitter_kind": jitter_kind, "jitter_level": level}


def summarize_delta(ranker_cell, rules_cell):
    return {"survival_delta": ranker_cell["survival"] - rules_cell["survival"],
            "p_cash_neg_gap": ranker_cell["p_cash_neg"] - rules_cell["p_cash_neg"],
            "mean_min_cash_gap": ranker_cell["mean_min_cash"] - rules_cell["mean_min_cash"],
            "mean_return_gap": ranker_cell["mean_return"] - rules_cell["mean_return"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes-per-table", type=int, default=cv.EPISODES_PER_TABLE)
    ap.add_argument("--eval-seeds", default=",".join(map(str, cv.EVAL_SEEDS)))
    ap.add_argument("--horizon", type=int, default=cv.HORIZON)
    ap.add_argument("--sims", type=int, default=cv.SIMS)
    ap.add_argument("--depth", type=int, default=cv.DEPTH)
    ap.add_argument("--tables", default=",".join(cv.TABLES.keys()))
    ap.add_argument("--cells", default=",".join(JITTER_CELLS.keys()))
    ap.add_argument("--ckpts", default=",".join(p for _, p in TRT_CKPTS))
    ap.add_argument("--out", default="data/defer_spec_jitter.json")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    eval_seeds = [int(s) for s in args.eval_seeds.split(",")]
    if args.smoke:
        eval_seeds = eval_seeds[:1]
        args.episodes_per_table = 1
        args.tables = "shifted_tom"
        args.cells = "exact,axes10"
        args.ckpts = args.ckpts.split(",")[0]
        if args.out == "data/defer_spec_jitter.json":
            args.out = "data/defer_spec_jitter_smoke.json"

    table_names = args.tables.split(",")
    cell_names = args.cells.split(",")
    ckpt_paths = args.ckpts.split(",")
    missing = [p for p in ckpt_paths if not os.path.exists(p)]
    if missing:
        raise FileNotFoundError(f"missing frozen checkpoints: {missing}")
    ckpt_hashes = {p: sha256(p) for p in ckpt_paths}

    protocol = {
        "id": "defer-spec-jitter-v1",
        "parent_protocol": "canonical-verdict-v1-trtW06-defer",
        "eval_seeds": eval_seeds,
        "episodes_per_table": args.episodes_per_table,
        "horizon": args.horizon, "sims": args.sims, "depth": args.depth,
        "tables": table_names, "jitter_cells": JITTER_CELLS,
        "selected_cells": cell_names,
        "protected_config_fields": sorted(PROTECTED_CONFIG_FIELDS),
        "ckpts": ckpt_paths, "ckpt_sha256": ckpt_hashes,
        "paired_design": "fresh rules controls for every jitter cell",
        "note": "synthetic robustness diagnostic only; no training or qualification",
        "smoke": args.smoke,
    }
    print(json.dumps({"protocol": protocol}, indent=1))

    tables = {t: EconomyConfig(horizon_months=args.horizon, **cv.TABLES[t])
              for t in table_names}
    t0 = time.time()
    rules_cells, ranker_cells = {}, {}
    for cname in cell_names:
        spec = JITTER_CELLS[cname]
        for tname, cfg in tables.items():
            for e in eval_seeds:
                axes = draw_axes(args.episodes_per_table, e)
                rc = run_cell_jitter(rules_policy, axes, cfg, args.horizon,
                                     seed_base=e, jitter_kind=spec["kind"],
                                     level=spec["level"])
                rules_cells[(cname, tname, str(e))] = rc
                print(f"  [rules] {cname}/{tname}/e{e}: surv {rc['survival']:.2f}",
                      flush=True)

    persist = PersistTransition()
    for ck_path in ckpt_paths:
        tseed = os.path.basename(ck_path).split("_s")[-1].split(".")[0]
        ck = torch.load(ck_path, map_location="cpu", weights_only=True)
        rk = make_ranker(ck.get("kind", "gru"))
        rk.load_state_dict(ck["ranker_state"])
        rk.eval()
        policy = ranker_defer(rk, persist, n_sims=args.sims, depth=args.depth)
        for cname in cell_names:
            spec = JITTER_CELLS[cname]
            for tname, cfg in tables.items():
                for e in eval_seeds:
                    axes = draw_axes(args.episodes_per_table, e)
                    cell = run_cell_jitter(policy, axes, cfg, args.horizon,
                                           seed_base=e, jitter_kind=spec["kind"],
                                           level=spec["level"])
                    ranker_cells[(tseed, cname, tname, str(e))] = cell
                    print(f"  [defer] s{tseed} {cname}/{tname}/e{e}: surv "
                          f"{cell['survival']:.2f} pneg {cell['p_cash_neg']:.2f} "
                          f"({cell['mean_dec_ms']:.0f}ms/dec)", flush=True)

    results, flat = {}, []
    for cname in cell_names:
        results[cname] = {}
        for tname in table_names:
            deltas, pneg_gaps, mincash_gaps, ret_gaps = [], [], [], []
            for ck_path in ckpt_paths:
                tseed = os.path.basename(ck_path).split("_s")[-1].split(".")[0]
                for e in eval_seeds:
                    k = (tseed, cname, tname, str(e))
                    r = rules_cells[(cname, tname, str(e))]
                    d = summarize_delta(ranker_cells[k], r)
                    deltas.append(d["survival_delta"])
                    pneg_gaps.append(d["p_cash_neg_gap"])
                    mincash_gaps.append(d["mean_min_cash_gap"])
                    ret_gaps.append(d["mean_return_gap"])
            md = statistics.mean(deltas)
            se = (statistics.stdev(deltas) / math.sqrt(len(deltas))
                  if len(deltas) > 1 else float("nan"))
            p = cv.norm_p_two_sided(md, se)
            results[cname][tname] = {
                "delta_mean": md, "delta_se": se, "ci95": cv.ci95(md, se),
                "p_raw": p, "n_paired_cells": len(deltas),
                "per_cell_deltas": deltas,
                "p_cash_neg_gap_mean": statistics.mean(pneg_gaps),
                "mean_min_cash_gap_mean": statistics.mean(mincash_gaps),
                "mean_return_gap_mean": statistics.mean(ret_gaps),
            }
            flat.append((cname, tname))
    adj = cv.holm_adjust([results[c][t]["p_raw"] for c, t in flat])
    for (c, t), padj in zip(flat, adj):
        d = results[c][t]
        d["p_holm"] = padj
        d["significant_win"] = d["delta_mean"] >= MIN_DELTA and padj < 0.05
        d["significant_loss"] = d["delta_mean"] < 0 and padj < 0.05

    # Primary robustness is judged on non-citizen jitter cells; citizen
    # tables are downside/regression guards.
    noncitizen_tables = [t for t in table_names
                         if "citizen" not in t and t != "shifted_both"]
    nonexact = [c for c in cell_names if c != "exact"]
    robust_positive, fragile, citizen_regressions = [], [], []
    for c in nonexact:
        for t in noncitizen_tables:
            if c in results and t in results[c]:
                d = results[c][t]
                if d["delta_mean"] >= MIN_DELTA:
                    robust_positive.append((c, t))
                if d["delta_mean"] < 0 or d["significant_loss"]:
                    fragile.append((c, t))
    for c in nonexact:
        for t in table_names:
            if "citizen" in t and t in results.get(c, {}):
                d = results[c][t]
                if d["significant_loss"] or d["p_cash_neg_gap_mean"] > 0:
                    citizen_regressions.append((c, t))
    denom = max(1, len(nonexact) * len(noncitizen_tables))
    if citizen_regressions:
        verdict = "SPEC_FRAGILE_CITIZEN_REGRESSION"
    elif len(robust_positive) / denom >= 2 / 3:
        verdict = "SPEC_ROBUST"
    elif fragile or results.get("exact", {}).get(
            "shifted_tom", {}).get("delta_mean", 0) < MIN_DELTA:
        verdict = "SPEC_FRAGILE"
    else:
        verdict = "INCONCLUSIVE_OR_MIXED"

    out = {"protocol": protocol, "results": results,
           "interpretation": {"robust_positive_cells": robust_positive,
                              "fragile_cells": fragile,
                              "citizen_regressions": citizen_regressions,
                              "noncitizen_cell_count": denom,
                              "verdict": verdict},
           "rules_cells": {";".join(k): v for k, v in rules_cells.items()},
           "ranker_cells": {";".join(k): v for k, v in ranker_cells.items()},
           "wall_seconds": time.time() - t0,
           "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    with open(args.out, "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps({"verdict": verdict, "out": args.out,
                      "wall_seconds": out["wall_seconds"]}, indent=1))


if __name__ == "__main__":
    main()
