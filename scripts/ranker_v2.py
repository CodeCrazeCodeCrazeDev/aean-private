"""ranker_v2 experiment [MEASURED] — the falsifiable candidate:

  trained on rules_policy trajectories (better data, not more params)
  + puct_guarded: cash-safety mask on the search grid (runway<6 only
    RAISE/WAIT; runway<12 spend capped at frac<=0.1) — guardrails as
    constraints, not imitation
  + uncertainty gate: the ranker's own uncertainty head (never used
    before) defers to rules when calibrated doubt exceeds p80 of its
    training distribution

Falsifier (locked before eval):
  beat rules in-distribution AND >= rules under citizens, >=4 seeds.
  Failure -> stays demoted; the loop records the negative.

Usage: PYTHONPATH=. python scripts/ranker_v2.py \
          --episodes 6 --seeds 4 --train-episodes 25
"""
import argparse
import json
import statistics
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import torch
from aean.ranker import make_ranker
from belief import PersistTransition
from env.economy import EconomyConfig
from eval.baselines import (draw_axes, evaluate_policy, rules_policy,
                            puct_ranker, puct_guarded)
from training.wm_pretrain import collect_pairs_mixed
from training.ranker_pretrain import pretrain_ranker

from ops import Operator, SelfImproveLoop


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=6)
    ap.add_argument("--seeds", type=int, default=4)
    ap.add_argument("--train-episodes", type=int, default=25)
    ap.add_argument("--eval-seed", type=int, default=700001)
    ap.add_argument("--sims", type=int, default=16)
    ap.add_argument("--depth", type=int, default=2)
    ap.add_argument("--horizon", type=int, default=36)
    ap.add_argument("--explore", type=float, default=0.15,
                    help="less random exploration than collect's "
                         "0.5 default — rules-dominated data")
    args = ap.parse_args()

    op = Operator("data/ops-v2.db")
    try:
        si = SelfImproveLoop(op)

        gid = si.record_capability("policy_vs_rules", 0.58, 0.92)
        si.diagnose(gid,
                    "v1 was demoted: defer==rules under citizens, and the "
                    "GRU core lost to rules in-dist/tom on fresh worlds. "
                    "Data was rules+random-play; search had no guardrails; "
                    "uncertainty head unused.")
        cand = si.propose(
            gid, "ranker_v2: rules-trained + masked grid + unc gate",
            expected_gain=0.2, confidence=0.5, cost=3.0, risk=0.3,
            info_gain=0.9,
            falsifiers="still loses to rules in-dist, or the mask makes "
                       "it degenerate to rules everywhere")

        # --- train on rules-dominated data ------------------------
        print("[train] collecting rules-trajectory pairs ...", flush=True)
        pairs = collect_pairs_mixed(args.train_episodes, seed=7000,
                                    horizon=args.horizon,
                                    explore_frac=args.explore,
                                    policy_fn=rules_policy)
        rk = make_ranker("gru")
        pretrain_ranker(rk, pairs, epochs=3)
        persist = PersistTransition()

        # --- calibrate the unc ceiling: p80 of TRAINING distribution -
        uncs = []
        for obs_t, *_ in pairs[::4]:
            with torch.no_grad():
                uncs.append(rk(obs_t)["uncertainty"].item())
        uncs.sort()
        ceil = uncs[int(0.8 * len(uncs))]
        print(f"[calib] unc ceiling = {ceil:.3f} (p80 of {len(uncs)})")

        policies = {
            "rules": rules_policy,
            "puct_gru": puct_ranker(rk, persist, n_sims=args.sims,
                                  depth=args.depth),
            "ranker_v2": puct_guarded(rk, persist, n_sims=args.sims,
                                      depth=args.depth, unc_ceiling=ceil),
        }
        tables = {
            "in_distribution": EconomyConfig(horizon_months=args.horizon),
            "shifted_citizens": EconomyConfig(
                horizon_months=args.horizon, citizen_population=64),
            "shifted_tom": EconomyConfig(horizon_months=args.horizon,
                                         tom_competitors=2),
            "shifted_both": EconomyConfig(horizon_months=args.horizon,
                                          tom_competitors=2,
                                          citizen_population=64),
        }

        # --- paired eval on fresh worlds --------------------------
        results = {t: {} for t in tables}
        for s in range(args.seeds):
            seed = args.eval_seed + s * 1000
            axes = draw_axes(args.episodes, seed)
            for tname, cfg in tables.items():
                for pname, fn in policies.items():
                    r = evaluate_policy(pname, fn, axes, cfg,
                                        args.horizon, seed_base=seed)
                    results[tname].setdefault(pname, []).append(
                        r.survival_rate)
                    print(f"  [{tname}] {pname}: surv "
                          f"{r.survival_rate:.2f} ret "
                          f"{r.mean_return:+.2f}", flush=True)

        agg = {t: {p: {"mean": statistics.mean(v),
                       "se": (statistics.stdev(v) / len(v) ** 0.5
                              if len(v) > 1 else float("nan"))}
                   for p, v in d.items()}
               for t, d in results.items()}
        print("\n[measured]")
        for t, d in agg.items():
            for p, m in d.items():
                print(f"  {t:20s} {p:12s} {m['mean']:.2f} +/- {m['se']:.2f}")

        # --- locked contract + verdict ----------------------------
        base = agg["in_distribution"]["rules"]["mean"]
        ecid = si.lock_eval_contract(
            cand, "policy_vs_rules", "survival_rate",
            higher_is_better=True, baseline=base, min_delta=0.0,
            min_samples=args.episodes * args.seeds,
            regression_set=["shifted_citizens", "shifted_tom",
                            "shifted_both"])
        deltas = {"policy_vs_rules":
                  agg["in_distribution"]["ranker_v2"]["mean"] - base}
        collateral = {t: agg[t]["ranker_v2"]["mean"]
                      - agg[t]["rules"]["mean"]
                      for t in tables if t != "in_distribution"}
        rep = si.report_delta(cand, deltas, collateral,
                              notes=json.dumps(agg))
        print(f"\n[delta] primary {deltas['policy_vs_rules']:+.2f} "
              f"collateral {collateral} -> {rep['decision']}")
        print(f"[decide] {si.decide(cand)}")

        verdict = ("BEATS rules in-dist AND not worse under shift"
                   if (agg["in_distribution"]["ranker_v2"]["mean"] > base
                       and all(v >= 0 for v in collateral.values()))
                   else "DEMOTED — falsifier hit")
        print(f"[verdict] {verdict}")

        os.makedirs("data", exist_ok=True)
        torch.save({"ranker_state": rk.state_dict(), "train_seed": 7000,
                    "data": "rules+explore%.2f" % args.explore,
                    "unc_ceiling": ceil},
                   "data/ranker_v2.pt")
        with open("data/ranker_v2_results.json", "w") as f:
            json.dump({"agg": agg, "verdict": verdict,
                       "unc_ceiling": ceil}, f, indent=1)
        print("[saved] data/ranker_v2.pt + data/ranker_v2_results.json")
    finally:
        op.db.close()


if __name__ == "__main__":
    main()
