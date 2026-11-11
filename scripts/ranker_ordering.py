"""Pairwise-ordering fix experiment [falsifier]: does counterfactual
pairwise supervision repair the reward head's action ordering?

The decision audit (decision-audit-v1) measured the bottleneck:
reward-head sign-accuracy 0.29-0.42 on divergent (state, action)
pairs -- below chance -- while the persist transition was never the
problem. This script tests the most direct fix: train the SAME ranker
on the SAME single-branch pairs plus a logistic pairwise loss on
counterfactual pairs (both arms realized from one snapshot,
collect_cf_pairs).

Predeclared falsifier (locked before run):
  PROMOTED iff held-out sign-acc(treatment) - sign-acc(control)
  >= +0.10 on >= 2/3 training seeds AND treatment does not regress
  reward MSE by > 25%. Else ordering-via-pairwise-labels is not the
  fix and the next diagnosis is representation/data coverage.

Held-out sign-acc is a HEAD-LEVEL metric on paired one-step rewards --
necessary but not sufficient for promotion; a canonical-verdict-style
paired eval is required before any deployment claim.

Usage (repo root):
  PYTHONPATH=. python scripts/ranker_ordering.py
  PYTHONPATH=. python scripts/ranker_ordering.py --smoke
"""
import argparse
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import torch
import torch.nn.functional as F

from aean.ranker import make_ranker
from env.economy import EconomyConfig, with_action
from training.wm_pretrain import collect_cf_pairs
from env.economy import N_STATE_FIELDS
from training.ranker_pretrain import (pretrain_ranker,
                                      pretrain_ranker_pairwise)

torch.set_num_threads(1)

TRAIN_SEEDS = [5101, 5202, 5303]        # fresh: unused by any prior run
EVAL_SEED = 720001                      # withheld from train and verdict
MIN_SIGNACC_GAIN = 0.10
CONFIGS = [
    EconomyConfig(),
    EconomyConfig(tom_competitors=2),
    EconomyConfig(citizen_population=64),
]


def collect_mixed_cf(n_episodes_per_cfg, seed, horizon, explore=0.5,
                     n_alt=2, cf_depth=1):
    """collect_cf_pairs round-robin over the three canonical training
    configs -- same mixed distribution as collect_pairs_mixed."""
    pairs, cf = [], []
    for i, c in enumerate(CONFIGS):
        c2 = EconomyConfig(**{**vars(c), "horizon_months": horizon})
        p, cf_i = collect_cf_pairs(n_episodes=n_episodes_per_cfg,
                                   seed=seed + i * 1000,
                                   horizon=horizon,
                                   explore_frac=explore, cfg=c2,
                                   n_alt=n_alt, cf_depth=cf_depth)
        pairs += p
        cf += cf_i
    return pairs, cf


def ordering_metrics(ranker, cf):
    """Held-out pairwise ordering: sign-acc on non-tie pairs + pearson
    of (pred delta, realized delta). Delta = c[7] (multi-step paired
    return) when present, else the 1-step r2-r1."""
    ranker.eval()
    correct, tot, pd_, rd_ = 0, 0, [], []
    with torch.no_grad():
        for c in cf:
            obs, a1, p1, r1, a2, p2, r2 = c[:7]
            rd = c[7] if len(c) > 7 else r2 - r1
            if abs(rd) < 1e-4:
                continue
            d = (ranker(with_action(obs, a2, p2))["reward_pred"].item()
                 - ranker(with_action(obs, a1, p1))["reward_pred"].item())
            correct += (d > 0) == (rd > 0)
            tot += 1
            pd_.append(d)
            rd_.append(rd)
    mp, mr = (sum(pd_) / tot, sum(rd_) / tot) if tot else (0, 0)
    cov = sum((x - mp) * (y - mr) for x, y in zip(pd_, rd_))
    vx = sum((x - mp) ** 2 for x in pd_)
    vy = sum((y - mr) ** 2 for y in rd_)
    pear = cov / (vx * vy) ** 0.5 if vx * vy > 0 else float("nan")
    return {"n": tot, "sign_acc": correct / tot if tot else float("nan"),
            "pearson": pear}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes-per-cfg", type=int, default=10)
    ap.add_argument("--eval-episodes-per-cfg", type=int, default=4)
    ap.add_argument("--horizon", type=int, default=24)
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--hidden", type=int, default=128)
    ap.add_argument("--emb", type=int, default=64)
    ap.add_argument("--n-alt", type=int, default=2)
    ap.add_argument("--cf-depth", type=int, default=1,
                    help=">1: paired labels are cf_depth-month branch "
                         "returns (multi-step ordering), not 1-step r "
                         "-- the fix for reward-myopic PRICE spam")
    ap.add_argument("--rank-weight", type=float, default=1.0)
    ap.add_argument("--price-focus", type=int, default=0,
                    help="oversample harm-state cf pairs (PRICE p0=0.6 "
                         "vs rules' choice, cf_depth returns) N extra "
                         "times into the ordering loss")
    ap.add_argument("--seeds", default=",".join(map(str, TRAIN_SEEDS)))
    ap.add_argument("--out", default="data/ranker_ordering.json")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()
    if args.smoke:
        args.episodes_per_cfg = 2
        args.eval_episodes_per_cfg = 1
        args.epochs = 1
        args.seeds = "5101"
        if args.out == "data/ranker_ordering.json":
            args.out = "data/ranker_ordering_smoke.json"

    seeds = [int(s) for s in args.seeds.split(",")]
    protocol = {"id": f"ranker-ordering-v1-w{args.rank_weight}"
                      + (f"-h{args.hidden}e{args.epochs}"
                         if args.hidden != 128 or args.epochs != 3
                         else "")
                      + (f"-cf{args.cf_depth}" if args.cf_depth > 1
                         else ""),
                "train_seeds": seeds, "eval_seed": EVAL_SEED,
                "episodes_per_cfg": args.episodes_per_cfg,
                "eval_episodes_per_cfg": args.eval_episodes_per_cfg,
                "horizon": args.horizon, "epochs": args.epochs,
                "n_alt": args.n_alt, "rank_weight": args.rank_weight,
                "hidden": args.hidden, "emb": args.emb,
                "configs": ["base", "tom2", "citizens64"],
                "held_out_of_training": "shifted_both",
                "falsifier": (f"promote iff sign-acc gain >= +"
                              f"{MIN_SIGNACC_GAIN} on >=2/3 seeds and "
                              "reward MSE regression <= 25%"),
                "cf_depth": args.cf_depth,
                "note": "head-level metric on paired branch deltas "
                        "(1-step r at cf_depth=1, else cf_depth-month "
                        "returns) -- necessary not sufficient; "
                        "canonical eval is the gate"}
    print(json.dumps({"protocol": protocol}, indent=1))

    print("[eval pairs] collecting held-out counterfactual pairs ...",
          flush=True)
    _, cf_eval = collect_mixed_cf(args.eval_episodes_per_cfg, EVAL_SEED,
                                args.horizon, n_alt=args.n_alt,
                                cf_depth=args.cf_depth)
    print(f"  {len(cf_eval)} held-out cf pairs", flush=True)
    cf_eval_pf = []
    if args.price_focus:
        from training.wm_pretrain import collect_price_focus_cf
        cf_eval_pf = collect_price_focus_cf(
            n_episodes=args.eval_episodes_per_cfg, seed=EVAL_SEED + 7,
            horizon=args.horizon, cf_depth=max(args.cf_depth, 12))
        print(f"  {len(cf_eval_pf)} held-out PRICE-cell pairs",
              flush=True)

    rows = []
    for s in seeds:
        pairs, cf = collect_mixed_cf(args.episodes_per_cfg, s,
                                     args.horizon, n_alt=args.n_alt,
                                     cf_depth=args.cf_depth)
        if args.price_focus:
            from training.wm_pretrain import collect_price_focus_cf
            focus = collect_price_focus_cf(
                n_episodes=args.episodes_per_cfg, seed=s + 5000,
                horizon=args.horizon,
                cf_depth=max(args.cf_depth, 12))
            cf = cf + focus * args.price_focus
            print(f"  + {len(focus) * args.price_focus} "
                  "price-focus cf pairs", flush=True)
        print(f"[s{s}] {len(pairs)} pairs, {len(cf)} cf", flush=True)

        # same init for both arms: only the objective differs
        torch.manual_seed(s)
        base = make_ranker("gru", emb=args.emb, hidden=args.hidden)
        init = {k: v.clone() for k, v in base.state_dict().items()}
        ctl = make_ranker("gru", emb=args.emb, hidden=args.hidden)
        ctl.load_state_dict(init)
        trt = make_ranker("gru", emb=args.emb, hidden=args.hidden)
        trt.load_state_dict(init)

        h_ctl = pretrain_ranker(ctl, pairs, epochs=args.epochs)
        h_trt = pretrain_ranker_pairwise(trt, pairs, cf,
                                       epochs=args.epochs,
                                       rank_weight=args.rank_weight)
        m_ctl = ordering_metrics(ctl, cf_eval)
        m_trt = ordering_metrics(trt, cf_eval)
        row = {"seed": s,
               "ctl": {**m_ctl,
                       "reward_loss": h_ctl["reward_loss_history"][-1]},
               "trt": {**m_trt,
                       "reward_loss": h_trt["reward_loss_history"][-1],
                       "rank_loss": h_trt["rank_loss_history"][-1]},
               "gain": m_trt["sign_acc"] - m_ctl["sign_acc"]}
        if cf_eval_pf:
            pc, pt = (ordering_metrics(x, cf_eval_pf)
                      for x in (ctl, trt))
            row["price_cell"] = {"ctl": pc["sign_acc"],
                                 "trt": pt["sign_acc"],
                                 "gain": pt["sign_acc"] - pc["sign_acc"],
                                 "n": pt["n"]}
            print(f"    PRICE-cell sign-acc ctl {pc['sign_acc']:.3f} "
                  f"-> trt {pt['sign_acc']:.3f}", flush=True)
        rows.append(row)
        print(f"  ctl sign-acc {m_ctl['sign_acc']:.3f} "
              f"(pear {m_ctl['pearson']:+.3f}) | "
              f"trt sign-acc {m_trt['sign_acc']:.3f} "
              f"(pear {m_trt['pearson']:+.3f}) | gain "
              f"{row['gain']:+.3f}", flush=True)
        os.makedirs("data", exist_ok=True)
        torch.save({"ranker_state": trt.state_dict(),
                    "train_seed": s,
                    "protocol": protocol["id"]},
                   f"data/ranker_ordering_trt_s{s}"
                   f"{'_cf' + str(args.cf_depth) if args.cf_depth > 1 else ''}"
                   ".pt")

    gains = [r["gain"] for r in rows]
    wins = sum(g >= MIN_SIGNACC_GAIN for g in gains)
    mse_regr = [r["trt"]["reward_loss"] / max(r["ctl"]["reward_loss"],
                                             1e-9) for r in rows]
    promoted = wins >= max(1, (2 * len(seeds)) // 3) and \
        all(m <= 1.25 for m in mse_regr)
    verdict = ("PROMOTED to canonical-eval candidate"
               if promoted else
               "DEMOTED: pairwise labels did not fix ordering")
    out = {"protocol": protocol, "rows": rows,
           "mean_gain": statistics.mean(gains),
           "wins": wins, "mse_regression_ratio": mse_regr,
           "verdict": verdict}
    with open(args.out, "w") as f:
        json.dump(out, f, indent=1)
    print(f"\n==== RANKER ORDERING ====")
    for r in rows:
        print(f"  s{r['seed']}: ctl {r['ctl']['sign_acc']:.3f} -> "
              f"trt {r['trt']['sign_acc']:.3f} "
              f"(gain {r['gain']:+.3f})")
    print(f"mean gain {out['mean_gain']:+.3f} | {verdict}")
    print(f"[saved] {args.out}")


if __name__ == "__main__":
    main()
