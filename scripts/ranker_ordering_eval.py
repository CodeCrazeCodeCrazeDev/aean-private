"""Canonical-style paired eval for the w=0.6 ordering-treatment ranker
[MEASURED target] -- the gate the head-level promotion requires.

The ranker-ordering falsifier promoted trt_w06 at HEAD level (held-out
sign-acc +0.15). This script runs the decision-level gate: the SAME
protocol constants as canonical-verdict-v1 (4 withheld eval seeds x
6 paired episodes x 4 tables, horizon 24, PUCT sims=16 depth=2,
persist transition), evaluating the three saved treatment checkpoints
as ONE arm ("trt_w06": 3 training seeds x 4 eval cells = 12 paired
cells per table).

Rules cells are REUSED from data/canonical_verdict.json -- identical
eval seeds/episodes/horizon, so the pairing is exact and rules are not
re-run. ranker_gru's recorded deltas are printed alongside for the
same-cell comparison (different training seeds: distribution-level,
not paired-by-seed).

This is an eval-only probe arm under canonical-v1 constants, so its id
is a VARIANT (canonical-verdict-v1-trtW06): the frozen verdict itself
is unchanged.

Promotion rule (same as canonical): paired survival delta vs rules
>= +0.15 with Holm-adjusted p<0.05 in >=1 table AND no Holm-significant
loss in any table.

Usage (repo root):
  PYTHONPATH=. python scripts/ranker_ordering_eval.py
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

import canonical_verdict as cv          # frozen helpers: run_cell/stats
from aean.ranker import make_ranker
from aean.planner import puct_plan, persist_step
from belief import PersistTransition
from env.economy import EconomyConfig, BINS_PER_FIELD
from env.trace import action_grid
from eval.baselines import (draw_axes, puct_ranker, ranker_defer,
                            rules_policy)
from functools import partial

torch.set_num_threads(1)


def puct_ranker_masked(ranker, transition, n_sims, depth, drop):
    """Ablated arm: PUCT over the grid MINUS `drop` action types. Tests
    whether a named harm cell (e.g. PRICE spam) is causal: if masking
    it recovers return, the attribution was right."""
    step = partial(persist_step, transition=transition)
    def pick(env):
        grid = [c for c in action_grid(env) if c[0] not in drop]
        pr = puct_plan(ranker, env.obs_tokens(), grid, n_sims=n_sims,
                       depth=depth, step_fn=step)
        return pr.action_idx, list(pr.params)
    return pick


def defer_masked(ranker, transition, n_sims, depth, drop,
                 drop_below_runway=None):
    """ranker_defer semantics (observable citizen gate -> rules) with
    the masked grid on the ungated states. drop_below_runway:
    (action_idx, runway_min) -- drop that action only when runway <
    runway_min (conditional mask: the audit localized the PRICE harm
    to runway<12 while the ToM edge uses it elsewhere)."""
    step = partial(persist_step, transition=transition)
    def pick(env):
        obs = env.obs_tokens()
        if (obs[0, 16:19] % BINS_PER_FIELD != 0).any().item():
            return rules_policy(env)
        grid = [c for c in action_grid(env) if c[0] not in drop]
        if drop_below_runway is not None:
            a_idx, rw_min = drop_below_runway
            runway = env.state.cash / max(env.state.burn, 1e-3)
            if runway < rw_min:
                grid = [c for c in grid if c[0] != a_idx]
        pr = puct_plan(ranker, obs, grid, n_sims=n_sims, depth=depth,
                       step_fn=step)
        return pr.action_idx, list(pr.params)
    return pick


def defer_pricecap(ranker, transition, n_sims, depth, min_gap=2):
    """ranker_defer semantics + frequency cap on PRICE: if the previous
    month also chose PRICE, drop it from the grid -- blocks the
    monthly price-hike spam the audit named while preserving periodic
    price moves the ToM edge uses. Stateful across steps, reset on
    episode boundary (month wraps back)."""
    step = partial(persist_step, transition=transition)
    st = {"m": -99, "a": -1}
    def pick(env):
        obs = env.obs_tokens()
        m = env.state.month
        if m <= st["m"]:                    # new episode
            st["m"], st["a"] = -99, -1
        if (obs[0, 16:19] % BINS_PER_FIELD != 0).any().item():
            st["m"], st["a"] = m, -1
            return rules_policy(env)
        grid = action_grid(env)
        if st["a"] == 0 and m - st["m"] < min_gap:
            grid = [c for c in grid if c[0] != 0]
        pr = puct_plan(ranker, obs, grid, n_sims=n_sims, depth=depth,
                       step_fn=step)
        st["m"], st["a"] = m, pr.action_idx
        return pr.action_idx, list(pr.params)
    return pick


def puct_masked_cond(ranker, transition, n_sims, depth, drop_below_runway):
    """trt arm with the conditional mask and no citizen gate."""
    step = partial(persist_step, transition=transition)
    a_idx, rw_min = drop_below_runway
    def pick(env):
        grid = action_grid(env)
        runway = env.state.cash / max(env.state.burn, 1e-3)
        if runway < rw_min:
            grid = [c for c in grid if c[0] != a_idx]
        pr = puct_plan(ranker, env.obs_tokens(), grid, n_sims=n_sims,
                       depth=depth, step_fn=step)
        return pr.action_idx, list(pr.params)
    return pick

TRT_CKPTS = [("5101", "data/ranker_ordering_trt_s5101.pt"),
             ("5202", "data/ranker_ordering_trt_s5202.pt"),
             ("5303", "data/ranker_ordering_trt_s5303.pt")]
MIN_DELTA = cv.MIN_DELTA


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpts", default=",".join(p for _, p in TRT_CKPTS))
    ap.add_argument("--canonical", default="data/canonical_verdict.json")
    ap.add_argument("--episodes-per-table", type=int,
                    default=cv.EPISODES_PER_TABLE)
    ap.add_argument("--horizon", type=int, default=cv.HORIZON)
    ap.add_argument("--sims", type=int, default=cv.SIMS)
    ap.add_argument("--depth", type=int, default=cv.DEPTH)
    ap.add_argument("--arms", default="trt",
                    help="comma list: trt (raw PUCT) | defer "
                         "(observable-citizen gate -> rules, "
                         "ranker_defer semantics)")
    ap.add_argument("--mask", default="",
                    help="comma list of action indices dropped from the "
                         "grid (ablation probe; e.g. '0' removes PRICE "
                         "-- the audit-named harm cell)")
    ap.add_argument("--eval-seeds", default=None,
                    help="comma list; defaults to the canonical seeds. "
                         "Fresh seeds compute their own rules cells "
                         "(replication, not reuse).")
    ap.add_argument("--out", default="data/ranker_ordering_eval.json")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    canon = json.load(open(args.canonical))
    proto = canon["protocol"]
    eval_seeds = ([int(s) for s in args.eval_seeds.split(",")]
                  if args.eval_seeds else proto["eval_seeds"])
    if args.smoke:
        eval_seeds = eval_seeds[:1]
        args.episodes_per_table = 2

    tables = {t: EconomyConfig(horizon_months=args.horizon, **cv.TABLES[t])
              for t in cv.TABLES}
    protocol = {"id": "canonical-verdict-v1-trtW06-"
                      + "-".join(args.arms.split(","))
                      + ("" if args.eval_seeds is None
                         else "-repl" + args.eval_seeds.split(",")[0]
                              + "+"),
                "parent_protocol": proto["id"],
                "arms": args.arms.split(","),
                "ckpt_source": "ranker-ordering-v1, rank_weight 0.6",
                "masked_actions": args.mask,
                "ckpts": [p for p in args.ckpts.split(",")],
                "eval_seeds": eval_seeds,
                "episodes_per_table": args.episodes_per_table,
                "horizon": args.horizon, "sims": args.sims,
                "depth": args.depth, "transition": "persist",
                "rules_cells": f"reused from {args.canonical} "
                               "(identical protocol constants)",
                "promotion_rule": proto["promotion_rule"],
                "smoke": args.smoke}
    print(json.dumps({"protocol": protocol}, indent=1))

    # ---- rules cells: reuse canonical's when the (table, seed) cell
    # exists AND episodes_per_table matches; compute fresh otherwise
    # (replication on new eval seeds, same paired-world machinery) ----
    can_reuse = (args.episodes_per_table
                 == proto["episodes_per_table"])
    rules_cells = {}
    for tname in tables:
        for e in eval_seeds:
            r = (canon["rules"][tname]["per_eval_seed"].get(str(e))
                 if can_reuse else None)
            src = "reused"
            if r is None:
                axes = draw_axes(args.episodes_per_table, e)
                r = cv.run_cell(rules_policy, axes, tables[tname],
                                args.horizon, seed_base=e)
                src = "computed"
            rules_cells[(tname, e)] = r
            print(f"  [rules, {src}] {tname} e{e}: surv "
                  f"{r['survival']:.2f} p_neg {r['p_cash_neg']:.2f}",
                  flush=True)

    persist = PersistTransition()
    drop = [int(a) for a in args.mask.split(",") if a.strip() != ""]
    if drop:
        build = {"trt": lambda rk, t, n_sims, depth: puct_ranker_masked(
                     rk, t, n_sims, depth, drop),
                 "defer": lambda rk, t, n_sims, depth: defer_masked(
                     rk, t, n_sims, depth, drop)}
        arm_names = {"trt": f"trt_w06_m{''.join(map(str, drop))}",
                     "defer": f"trt_w06_defer_m{''.join(map(str, drop))}"}
    else:
        build = {"trt": puct_ranker, "defer": ranker_defer,
                 # conditional: PRICE (0) masked only when runway < 12
                 "deferc": lambda rk, t, n_sims, depth: defer_masked(
                     rk, t, n_sims, depth, drop=set(),
                     drop_below_runway=(0, 12.0)),
                 "trtc": lambda rk, t, n_sims, depth: puct_masked_cond(
                     rk, t, n_sims, depth, drop_below_runway=(0, 12.0)),
                 "deferf": lambda rk, t, n_sims, depth: defer_pricecap(
                     rk, t, n_sims, depth, min_gap=2)}
        arm_names = {"trt": "trt_w06", "defer": "trt_w06_defer",
                     "deferc": "trt_w06_defer_p0lt12",
                     "trtc": "trt_w06_p0lt12",
                     "deferf": "trt_w06_defer_p0gap2"}
    arm_ids = [a for a in args.arms.split(",")]
    cells = {}                       # cells[arm][tseed][tname][e]
    t0 = time.time()
    for ck_path in args.ckpts.split(","):
        tseed = os.path.basename(ck_path).split("_s")[-1].split(".")[0]
        ck = torch.load(ck_path, map_location="cpu", weights_only=True)
        rk = make_ranker(ck.get("kind", "gru"))
        rk.load_state_dict(ck["ranker_state"])
        rk.eval()
        for aid in arm_ids:
            fn = build[aid](rk, persist, args.sims, args.depth)
            for tname, cfg in tables.items():
                for e in eval_seeds:
                    axes = draw_axes(args.episodes_per_table, e)
                    cell = cv.run_cell(fn, axes, cfg, args.horizon,
                                       seed_base=e)
                    cells.setdefault(aid, {}).setdefault(
                        tseed, {}).setdefault(tname, {})[str(e)] = cell
                    print(f"  [{tname}] {aid} s{tseed} e{e}: surv "
                          f"{cell['survival']:.2f} p_neg "
                          f"{cell['p_cash_neg']:.2f} ret "
                          f"{cell['mean_return']:+.2f} "
                          f"({cell['mean_dec_ms']:.0f}ms/dec)",
                          flush=True)

    # ---- paired deltas vs reused rules cells ----
    out = {"protocol": protocol, "arms": {}, "deltas": {},
           "verdict": {}}
    flat = []                                   # (aid, tname) cells
    for aid in arm_ids:
        aname = arm_names[aid]
        out["deltas"][aname] = {}
        out["arms"][aname] = {}
        for tname in tables:
            deltas, survs = [], []
            for tseed, per_table in cells[aid].items():
                for e in eval_seeds:
                    deltas.append(
                        per_table[tname][str(e)]["survival"]
                        - rules_cells[(tname, e)]["survival"])
                    survs.append(per_table[tname][str(e)]["survival"])
            md = statistics.mean(deltas)
            se = (statistics.stdev(deltas) / math.sqrt(len(deltas))
                  if len(deltas) > 1 else float("nan"))
            p = cv.norm_p_two_sided(md, se)
            out["arms"][aname][tname] = {
                "survival_mean": statistics.mean(survs)}
            out["deltas"][aname][tname] = {
                "delta_mean": md, "delta_se": se,
                "ci95": cv.ci95(md, se), "n_paired_cells": len(deltas),
                "p_raw": p, "per_seed_deltas": deltas}
            flat.append((aid, tname))

    adj = cv.holm_adjust(
        [out["deltas"][arm_names[a]][t]["p_raw"] for a, t in flat])
    for (aid, t), padj in zip(flat, adj):
        d = out["deltas"][arm_names[aid]][t]
        d["p_holm"] = padj
        d["significant_win"] = d["delta_mean"] >= MIN_DELTA and padj < 0.05
        d["significant_loss"] = d["delta_mean"] < 0 and padj < 0.05

    for aid in arm_ids:
        aname = arm_names[aid]
        wins = [t for a, t in flat
                if a == aid and out["deltas"][aname][t]["significant_win"]]
        losses = [t for a, t in flat
                  if a == aid
                  and out["deltas"][aname][t]["significant_loss"]]
        verdict = ("PROMOTED: " + aname + " beats rules on "
                   + str(wins)) if wins and not losses else \
            ("NO-ADVANCE: " + aname + " " +
             (f"collapsed on {losses}" if losses
              else "clears no +0.15 Holm-significant win")
             + "; operating policy stays rules + VoI probe.")
        out["verdict"][aname] = {"text": verdict, "wins": wins,
                                 "losses": losses}
    out["canonical_ranker_gru_deltas"] = {
        t: canon["deltas"]["ranker_gru"][t]["delta_mean"]
        for t in tables}
    out["wall_seconds"] = time.time() - t0
    with open(args.out, "w") as f:
        json.dump(out, f, indent=1)

    print("\n==== ORDERING EVAL vs RULES (canonical-v1 constants) ====")
    for aid in arm_ids:
        aname = arm_names[aid]
        for t in tables:
            d = out["deltas"][aname][t]
            g = canon["deltas"]["ranker_gru"][t]
            flag = ("WIN" if d["significant_win"]
                    else "LOSS" if d["significant_loss"] else "   ")
            print(f"  {aname:14s} {t:18s} surv "
                  f"{out['arms'][aname][t]['survival_mean']:.2f} "
                  f"delta {d['delta_mean']:+.2f} "
                  f"p_holm {d['p_holm']:.3f} {flag} | gru "
                  f"{g['delta_mean']:+.2f}")
        print(f"  -> {out['verdict'][aname]['text']}")
    print(f"[saved] {args.out}")


if __name__ == "__main__":
    main()
