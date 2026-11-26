"""Canonical rules-vs-ranker verdict [MEASURED target].

WHY THIS SCRIPT EXISTS: every prior ranker experiment ran under a
different protocol (train seed 7000 only, eval seeds 800001 / 90001 /
290001+, 6-16 episodes per cell, horizon 24-36, different arm sets), so
the recorded results disagree: rules in-distribution survival reads
0.11, 0.63 or 0.92 depending on which run you quote. This is the ONE
frozen protocol the verdict is decided under. If you change a constant,
change PROTOCOL_ID and treat it as a new experiment -- never tune the
protocol against the result.

Frozen protocol (canonical-verdict-v2 — citizen-physics re-measurement of v1):

  TRAINING   For each of TRAIN_SEEDS independent training seeds:
             collect_pairs_mixed(TRAIN_EPISODES_PER_CFG per config on
             {base, ToM-2 rivals, 64 citizens} -- the combined
             citizens+ToM condition is NEVER trained on), then
             pretrain_ranker (reward MSE + TD value + BC policy +
             self-calibration uncertainty) for TRAIN_EPOCHS epochs.
             Model init AND data both vary per seed -- an "independent
             training seed" means a fresh network, not the same
             checkpoint re-evaluated.
  ARMS       rules (the bar, no learning) |
             ranker_gru  = PUCT(GRU heads, persist transition)     |
             ranker_mlp  = PUCT(orderless-MLP heads, persist)      |
                          (control: does sequence position matter) |
             ranker_defer= ranker_gru + observable-citizen-field
                          gate -> rules                           |
             ranker_defer_frozen = the saved seed-7000 checkpoint
                          re-evaluated (artifact arm; reproduces
                          the documented withheld verdict)
  EVAL       EVAL_SEEDS withheld eval seeds x EPISODES_PER_TABLE
             episodes on ALL FOUR regimes, horizon HORIZON months.
             Same axes + env seed per (eval_seed, episode) for every
             arm -- paired worlds by construction. Eval seeds were
             never used for training OR for tuning any prior run.
  BUDGET     PUCT: n_sims=SIMS, depth=DEPTH (decision budget).
  METRICS    primary: survival_rate.
             downside bound: P(min trajectory cash <= 0) and mean
             min-cash per episode (not just reward -- death modes
             differ).
  DECISION   Per learned arm, per table: paired delta vs rules across
             the n_train x n_eval matched cells, mean +/- 95% CI, with
             a Holm-corrected two-sided p across ALL learned-arm cells.
             PROMOTED iff it wins by >= MIN_DELTA survival with
             Holm-adjusted p < 0.05 in >=1 table AND is not
             significantly worse than rules (padj < 0.05 loss) in ANY
             table. Otherwise the learned-core line stays stopped and
             the operating policy remains rules + VoI probe.
             (predeclared per .devin/rules/ai-entrepreneur-direction.md)

Cost discipline: the ~100k ranker is ~50x faster per decision than the
2.15M model, which is the only reason n_train=4 x n_eval=4 x 4 tables
is affordable on this CPU box. The big AEANModel PUCT arm is
deliberately excluded -- that comparison is a separate experiment, not
this verdict.

Usage (from repo root):
  PYTHONPATH=. OMP_NUM_THREADS=1 python scripts/canonical_verdict.py
  PYTHONPATH=. python scripts/canonical_verdict.py --smoke   # timing probe
"""
import argparse
import json
import math
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import torch

from aean.ranker import make_ranker
from belief import PersistTransition
from env.economy import EconomyEnv, EconomyConfig
from eval.baselines import (draw_axes, run_episode, rules_policy,
                            puct_ranker, ranker_defer)
from training.wm_pretrain import collect_pairs_mixed
from training.ranker_pretrain import pretrain_ranker

torch.set_num_threads(1)

PROTOCOL_ID = "canonical-verdict-v2"

# --- frozen constants -------------------------------------------------
# Never reuse seeds from earlier experiments: bakeoff train 0-3, ranker
# train 7000, eval ranges 90001/290001/800001. These are fresh.
TRAIN_SEEDS = [4101, 4202, 4303, 4404]
EVAL_SEEDS = [710001, 711001, 712001, 713001]
TRAIN_EPISODES_PER_CFG = 10      # x3 configs (combined regime held out)
TRAIN_EPOCHS = 3
EPISODES_PER_TABLE = 6           # per eval seed -> 24 eps per cell/arm
HORIZON = 24
SIMS = 16
DEPTH = 2
MIN_DELTA = 0.15                 # minimum worthwhile survival gain
TABLES = {
    "in_distribution": {},
    "shifted_tom": {"tom_competitors": 2},
    "shifted_citizens": {"citizen_population": 64},
    "shifted_both": {"tom_competitors": 2, "citizen_population": 64},
}
FROZEN_CKPT = "data/ranker_defer_frozen.pt"


def run_cell(policy, axes_list, cfg, horizon, seed_base):
    """Paired eval + downside metrics. env.trace is per-episode (reset
    clears it), so min trajectory cash is available for P(cash<0)."""
    eps = []
    for i, axes in enumerate(axes_list):
        ep_cfg = EconomyConfig(**{**vars(cfg), "seed": seed_base + i})
        env = EconomyEnv(ep_cfg)
        o = run_episode(env, axes, policy, horizon)
        cash = [r["obs"]["cash"] for r in env.trace]
        eps.append({"died": o.died, "death": o.death,
                    "ret": o.total_reward, "months": o.months,
                    "val": o.final_valuation,
                    "min_cash": min(cash) if cash else ep_cfg.starting_cash,
                    "neg_cash": bool(cash and min(cash) <= 0),
                    "dec_ms": o.decision_seconds * 1000})
    n = len(eps)
    return {
        "episodes": eps,
        "survival": sum(not e["died"] for e in eps) / n,
        "p_cash_neg": sum(e["neg_cash"] for e in eps) / n,
        "mean_min_cash": sum(e["min_cash"] for e in eps) / n,
        "mean_return": sum(e["ret"] for e in eps) / n,
        "mean_months": sum(e["months"] for e in eps) / n,
        "mean_dec_ms": sum(e["dec_ms"] for e in eps) / n,
    }


def ci95(mean, se):
    return [mean - 1.96 * se, mean + 1.96 * se] if not math.isnan(se) else None


def norm_p_two_sided(mean, se):
    """Two-sided p for H0: mean==0 under a normal approximation."""
    if se is None or math.isnan(se) or se <= 0:
        return float("nan")
    z = abs(mean) / se
    return math.erfc(z / math.sqrt(2))


def holm_adjust(pvals):
    """Holm step-down: returns adjusted p-values in original order."""
    n = len(pvals)
    order = sorted(range(n),
                   key=lambda i: (math.isnan(pvals[i]), pvals[i]))
    adj = [float("nan")] * n
    best = 0.0
    for rank, i in enumerate(order):
        if math.isnan(pvals[i]):
            break
        best = max(best, (n - rank) * pvals[i])
        adj[i] = min(1.0, best)
    return adj


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-seeds", default=",".join(map(str, TRAIN_SEEDS)))
    ap.add_argument("--eval-seeds", default=",".join(map(str, EVAL_SEEDS)))
    ap.add_argument("--train-episodes-per-cfg", type=int,
                    default=TRAIN_EPISODES_PER_CFG)
    ap.add_argument("--epochs", type=int, default=TRAIN_EPOCHS)
    ap.add_argument("--episodes-per-table", type=int,
                    default=EPISODES_PER_TABLE)
    ap.add_argument("--horizon", type=int, default=HORIZON)
    ap.add_argument("--sims", type=int, default=SIMS)
    ap.add_argument("--depth", type=int, default=DEPTH)
    ap.add_argument("--tables", default=",".join(TABLES))
    ap.add_argument("--no-frozen-arm", action="store_true")
    ap.add_argument("--out", default="data/canonical_verdict_v2.json")
    ap.add_argument("--smoke", action="store_true",
                    help="1 train seed, 1 eval seed, 2 episodes, 2 tables "
                         "-- a timing/plumbing probe, NOT the verdict")
    args = ap.parse_args()

    if args.smoke:
        args.train_seeds = "4101"
        args.eval_seeds = "710001"
        args.episodes_per_table = 2
        args.tables = "in_distribution,shifted_citizens"
        args.train_episodes_per_cfg = 2
        args.epochs = 1

    train_seeds = [int(s) for s in args.train_seeds.split(",")]
    eval_seeds = [int(s) for s in args.eval_seeds.split(",")]
    table_names = [t for t in TABLES if t in args.tables.split(",")]
    tables = {t: EconomyConfig(horizon_months=args.horizon, **TABLES[t])
              for t in table_names}

    protocol = {
        "id": PROTOCOL_ID, "smoke": args.smoke,
        "train_seeds": train_seeds, "eval_seeds": eval_seeds,
        "train_episodes_per_cfg": args.train_episodes_per_cfg,
        "train_configs": ["base", "tom2", "citizens64"],
        "held_out_of_training": "shifted_both",
        "epochs": args.epochs, "explore_frac": 0.5,
        "episodes_per_table": args.episodes_per_table,
        "horizon": args.horizon, "sims": args.sims, "depth": args.depth,
        "transition": "persist",
        "arms": ["rules", "ranker_gru", "ranker_mlp", "ranker_defer"]
                + ([] if args.no_frozen_arm else ["ranker_defer_frozen"]),
        "primary_metric": "survival",
        "downside_metrics": ["p_cash_neg", "mean_min_cash"],
        "promotion_rule": ("promote an arm iff paired survival delta vs "
                           "rules >= +0.15 with Holm-adjusted p<0.05 in "
                           ">=1 table AND no Holm-significant loss in "
                           "any table; else learned line stays stopped"),
        "torch": torch.__version__, "threads": torch.get_num_threads(),
    }
    print(json.dumps({"protocol": protocol}, indent=1))

    out = {"protocol": protocol, "rules": {}, "arms": {},
           "deltas": {}, "verdict": None}
    t0 = time.time()

    def save(final=False):
        tmp = args.out + ("" if final else ".partial")
        with open(tmp, "w") as f:
            json.dump(out, f, indent=1)

    # ---------- rules baseline: once per (table, eval_seed) ----------
    # identical axes/seed per (eval_seed, episode) across all arms below
    rules_cells = {}
    for tname, cfg in tables.items():
        for e in eval_seeds:
            axes = draw_axes(args.episodes_per_table, e)
            cell = run_cell(rules_policy, axes, cfg, args.horizon,
                            seed_base=e)
            rules_cells[(tname, e)] = cell
            print(f"  [rules] {tname} e{e}: surv {cell['survival']:.2f} "
                  f"p_neg {cell['p_cash_neg']:.2f} "
                  f"ret {cell['mean_return']:+.2f}", flush=True)
    for tname in table_names:
        cells = [rules_cells[(tname, e)] for e in eval_seeds]
        out["rules"][tname] = {
            "survival_mean": statistics.mean(c["survival"] for c in cells),
            "p_cash_neg": statistics.mean(c["p_cash_neg"] for c in cells),
            "mean_min_cash": statistics.mean(
                c["mean_min_cash"] for c in cells),
            "mean_return": statistics.mean(c["mean_return"] for c in cells),
            "per_eval_seed": {str(e): {k: v for k, v in c.items()
                                       if k != "episodes"}
                              for e, c in zip(eval_seeds, cells)}}
    save()

    # ---------- learned arms: fresh network per training seed --------
    persist = PersistTransition()
    frozen_rk = None
    if not args.no_frozen_arm and os.path.exists(FROZEN_CKPT):
        ck = torch.load(FROZEN_CKPT, map_location="cpu",
                        weights_only=True)
        frozen_rk = make_ranker("gru")
        frozen_rk.load_state_dict(ck["ranker_state"])
        frozen_rk.eval()
        print(f"[frozen arm] loaded {FROZEN_CKPT} "
              f"(train_seed={ck.get('train_seed')})")

    # cells[arm][train_seed][table][eval_seed] = cell
    cells = {}
    for s in train_seeds:
        print(f"[train seed {s}] collecting mixed pairs ...", flush=True)
        tt = time.time()
        pairs = collect_pairs_mixed(
            n_episodes=args.train_episodes_per_cfg * 3, seed=s,
            horizon=args.horizon, explore_frac=0.5)
        print(f"  {len(pairs)} pairs in {time.time()-tt:.0f}s", flush=True)
        torch.manual_seed(s)
        gru, mlp = make_ranker("gru"), make_ranker("mlp")
        tt = time.time()
        pretrain_ranker(gru, pairs, epochs=args.epochs)
        pretrain_ranker(mlp, pairs, epochs=args.epochs)
        gru.eval(); mlp.eval()
        print(f"  trained gru+mlp in {time.time()-tt:.0f}s", flush=True)
        os.makedirs("data", exist_ok=True)
        torch.save({"ranker_state": gru.state_dict(), "kind": "gru",
                    "train_seed": s, "protocol": PROTOCOL_ID},
                   f"data/canonical_verdict_v2_ranker_gru_s{s}.pt")
        torch.save({"ranker_state": mlp.state_dict(), "kind": "mlp",
                    "train_seed": s, "protocol": PROTOCOL_ID},
                   f"data/canonical_verdict_v2_ranker_mlp_s{s}.pt")

        arms = {
            "ranker_gru": puct_ranker(gru, persist, n_sims=args.sims,
                                      depth=args.depth),
            "ranker_mlp": puct_ranker(mlp, persist, n_sims=args.sims,
                                      depth=args.depth),
            "ranker_defer": ranker_defer(gru, persist, n_sims=args.sims,
                                         depth=args.depth),
        }
        for pname, fn in arms.items():
            tseed_key = s
            for tname, cfg in tables.items():
                for e in eval_seeds:
                    axes = draw_axes(args.episodes_per_table, e)
                    cell = run_cell(fn, axes, cfg, args.horizon,
                                    seed_base=e)
                    cells.setdefault(pname, {}).setdefault(
                        str(tseed_key), {}).setdefault(tname, {})[str(e)] \
                        = cell
                    print(f"  [{tname}] {pname} s{tseed_key} e{e}: "
                          f"surv {cell['survival']:.2f} "
                          f"p_neg {cell['p_cash_neg']:.2f} "
                          f"ret {cell['mean_return']:+.2f} "
                          f"({cell['mean_dec_ms']:.0f}ms/dec)",
                          flush=True)
                save()

    # frozen-checkpoint arm: deterministic net, evaluated ONCE (the
    # artifact arm reproduces the documented withheld-seed verdict)
    if frozen_rk is not None:
        fn = ranker_defer(frozen_rk, persist, n_sims=args.sims,
                          depth=args.depth)
        for tname, cfg in tables.items():
            for e in eval_seeds:
                axes = draw_axes(args.episodes_per_table, e)
                cell = run_cell(fn, axes, cfg, args.horizon,
                                seed_base=e)
                cells.setdefault("ranker_defer_frozen", {}).setdefault(
                    "frozen7000", {}).setdefault(tname, {})[str(e)] = cell
                print(f"  [{tname}] ranker_defer_frozen e{e}: "
                      f"surv {cell['survival']:.2f} "
                      f"p_neg {cell['p_cash_neg']:.2f} "
                      f"ret {cell['mean_return']:+.2f}", flush=True)
            save()

    # ---------- paired deltas vs rules -------------------------------
    # delta cell = (arm, table); observations = per (train_seed,
    # eval_seed) survival difference on identical worlds.
    learned_cells = []
    for pname, per_seed in cells.items():
        out["arms"][pname] = {}
        out["deltas"][pname] = {}
        for tname in table_names:
            deltas, survs, pneg = [], [], []
            per_seed_summary = {}
            for tseed_key, per_table in per_seed.items():
                d_s, s_s = [], []
                for e in eval_seeds:
                    c = per_table[tname][str(e)]
                    r = rules_cells[(tname, e)]
                    d_s.append(c["survival"] - r["survival"])
                    s_s.append(c["survival"])
                    pneg.append(c["p_cash_neg"])
                deltas += d_s
                survs += s_s
                per_seed_summary[tseed_key] = {
                    "survival_mean": statistics.mean(s_s),
                    "delta_mean": statistics.mean(d_s)}
            md = statistics.mean(deltas)
            se = (statistics.stdev(deltas) / math.sqrt(len(deltas))
                  if len(deltas) > 1 else float("nan"))
            p = norm_p_two_sided(md, se)
            learned_cells.append((pname, tname))
            out["arms"][pname][tname] = {
                "survival_mean": statistics.mean(survs),
                "p_cash_neg": statistics.mean(pneg),
                "per_train_seed": per_seed_summary}
            out["deltas"][pname][tname] = {
                "delta_mean": md, "delta_se": se, "ci95": ci95(md, se),
                "n_paired_cells": len(deltas), "p_raw": p,
                "per_seed_deltas": deltas}

    flat = [(a, t, out["deltas"][a][t]["p_raw"])
            for a, t in learned_cells]
    adj = holm_adjust([p for _, _, p in flat])
    for (a, t, _), padj in zip(flat, adj):
        out["deltas"][a][t]["p_holm"] = padj
        d = out["deltas"][a][t]
        d["significant_win"] = (d["delta_mean"] >= MIN_DELTA
                                and padj < 0.05)
        d["significant_loss"] = (d["delta_mean"] < 0 and padj < 0.05)

    # ---------- predeclared verdict ----------------------------------
    promoted, collapsed = [], []
    for pname in out["arms"]:
        wins = [t for t in table_names
                if out["deltas"][pname][t]["significant_win"]]
        losses = [t for t in table_names
                  if out["deltas"][pname][t]["significant_loss"]]
        if wins and not losses:
            promoted.append({"arm": pname, "wins": wins})
        if losses:
            collapsed.append({"arm": pname, "losses": losses})
    mixed = [{"arm": pname,
              "wins": [t for t in table_names
                       if out["deltas"][pname][t]["significant_win"]],
              "losses": [t for t in table_names
                         if out["deltas"][pname][t]["significant_loss"]]}
             for pname in out["arms"]
             if any(out["deltas"][pname][t]["significant_win"]
                    for t in table_names)
             and any(out["deltas"][pname][t]["significant_loss"]
                     for t in table_names)]
    if promoted:
        verdict = ("ADVANCE: " + "; ".join(
            f"{p['arm']} beats rules by >=+{MIN_DELTA} on {p['wins']} "
            "with no Holm-significant loss" for p in promoted))
    elif mixed:
        verdict = ("NO-ADVANCE: " + "; ".join(
            f"{m['arm']} won on {m['wins']} but collapsed on "
            f"{m['losses']} (Holm p<0.05)" for m in mixed)
            + f" -- no arm promotes under {PROTOCOL_ID}; operating "
            "policy stays rules + VoI probe.")
    else:
        verdict = ("NO-ADVANCE: no learned arm clears the +"
                   f"{MIN_DELTA} survival bar with Holm p<0.05 under "
                   f"{PROTOCOL_ID}; operating policy stays rules + VoI "
                   "probe.")
    out["verdict"] = {"text": verdict, "promoted": promoted,
                      "collapsed": collapsed, "mixed": mixed}
    out["wall_seconds"] = time.time() - t0
    save(final=True)
    if os.path.exists(args.out + ".partial"):
        os.remove(args.out + ".partial")

    print("\n==== CANONICAL VERDICT ====")
    for pname in out["arms"]:
        for tname in table_names:
            d = out["deltas"][pname][tname]
            flag = "WIN" if d["significant_win"] else \
                   "LOSS" if d["significant_loss"] else "   "
            ci = (f"{d['ci95'][0]:+.2f}..{d['ci95'][1]:+.2f}"
                  if d["ci95"] else "n/a")
            print(f"  {pname:22s} {tname:18s} "
                  f"surv {out['arms'][pname][tname]['survival_mean']:.2f} "
                  f"delta {d['delta_mean']:+.2f} "
                  f"CI {ci} "
                  f"p_holm {d['p_holm']:.3f} {flag}")
    print(f"\n{verdict}")
    print(f"[saved] {args.out}  ({out['wall_seconds']/60:.1f} min)")


if __name__ == "__main__":
    main()
