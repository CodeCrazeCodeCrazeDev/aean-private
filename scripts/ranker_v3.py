"""ranker_v3 [MEASURED] — attacks the diagnosed mechanisms:

  - HISTORY WINDOW: pairs are re-windowed into k-step sequences so
    the GRU sees trend, not snapshot (the citizens blind spot)
  - STATE-AWARE MASK: spend cap = runway/120 (floor .05), not flat .1
  - GRADED UNCERTAINTY: unc>hi->rules, unc>lo->safe mask only
  - PER-DOMAIN CAPABILITY: ToM is registered as its own capability
    where v2 was dominant — not diluted into one global verdict

Falsifier (locked before eval): beat rules in-dist AND >= rules
under citizens across >=4 seeds. ToM result reported separately
as its own capability.

Usage: PYTHONPATH=. python scripts/ranker_v3.py --episodes 6 \
          --seeds 4 --train-episodes 25 --window 4
"""
import argparse
import json
import statistics
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import torch
from collections import deque
from aean.ranker import make_ranker
from belief import PersistTransition
from env.economy import EconomyConfig
from eval.baselines import (draw_axes, evaluate_policy, rules_policy,
                            puct_guarded_v3)
from training.wm_pretrain import collect_pairs_mixed
from training.ranker_pretrain import pretrain_ranker

from ops import Operator, SelfImproveLoop


def windowize(pairs, k: int):
    """Turn flat single-step pairs into k-step obs sequences.
    Episodes concatenate in `pairs`; `done` marks the boundary —
    earlier steps are left-padded with the first obs."""
    out, hist = [], deque(maxlen=k)
    for obs_t, a, p, r, done, obs_t1 in pairs:
        hist.append(obs_t[0])
        seq = list(hist)
        while len(seq) < k:
            seq.insert(0, seq[0])
        hist1 = deque(hist, maxlen=k)
        hist1.append(obs_t1[0])
        seq1 = list(hist1)
        while len(seq1) < k:
            seq1.insert(0, seq1[0])
        out.append((torch.cat(seq).unsqueeze(0), a, p, r, done,
                    torch.cat(seq1).unsqueeze(0)))
        if done:
            hist.clear()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=6)
    ap.add_argument("--seeds", type=int, default=4)
    ap.add_argument("--train-episodes", type=int, default=25)
    ap.add_argument("--eval-seed", type=int, default=800001)
    ap.add_argument("--sims", type=int, default=16)
    ap.add_argument("--depth", type=int, default=2)
    ap.add_argument("--horizon", type=int, default=36)
    ap.add_argument("--window", type=int, default=4)
    ap.add_argument("--explore", type=float, default=0.15)
    args = ap.parse_args()

    op = Operator("data/ops-v3.db")
    try:
        si = SelfImproveLoop(op)

        gid = si.record_capability("policy_vs_rules", 0.38, 0.62)
        si.diagnose(gid,
                    "v2 diagnosed: GRU recurrence ran over fields-within-"
                    "a-step (no trend); flat mask strangled in-dist "
                    "BUILD; unc head used as binary gate")
        cand = si.propose(
            gid, "ranker_v3: windowed history + proportional mask + "
                 "graded unc gate", expected_gain=0.25, confidence=0.5,
            cost=3.0, risk=0.3, info_gain=0.9,
            falsifiers="still loses in-dist | citizens unchanged | "
                       "window makes no difference")
        # ToM registered as its own capability — v2 was dominant there
        gid_tom = si.record_capability("tom_adversarial", 0.81, 0.95)
        cand_tom = si.propose(gid_tom, "promote v2 for ToM domain only",
                              expected_gain=0.15, confidence=0.7,
                              cost=0.0, risk=0.1)

        # --- collect rules data, windowize, train ------------------
        print("[train] collecting + windowizing pairs ...", flush=True)
        raw = collect_pairs_mixed(args.train_episodes, seed=7000,
                                  horizon=args.horizon,
                                  explore_frac=args.explore,
                                  policy_fn=rules_policy)
        pairs = windowize(raw, args.window)
        rk = make_ranker("gru")
        pretrain_ranker(rk, pairs, epochs=3)
        persist = PersistTransition()

        uncs = sorted(
            rk(seq)["uncertainty"].item() for seq, *_ in pairs[::4])
        hi = uncs[int(0.85 * len(uncs))]
        lo = uncs[int(0.55 * len(uncs))]
        print(f"[calib] unc lo={lo:.3f} hi={hi:.3f} "
              f"(p55/p85 of {len(uncs)})")

        policies = {
            "rules": rules_policy,
            "ranker_v3": puct_guarded_v3(rk, persist, n_sims=args.sims,
                                         depth=args.depth, unc_hi=hi,
                                         unc_lo=lo, window=args.window),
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

        base = agg["in_distribution"]["rules"]["mean"]
        need = SelfImproveLoop.required_n(base, 0.15)
        print(f"[precision-planning] binary survival-rate normal "
              f"approximation to detect +.15 over rules {base:.2f} "
              f"needs n~{need} independent episodes per arm; ran "
              f"{args.episodes*args.seeds}")

        ecid = si.lock_eval_contract(
            cand, "policy_vs_rules", "survival_rate",
            higher_is_better=True, baseline=base, min_delta=0.0,
            min_samples=args.episodes * args.seeds,
            regression_set=["shifted_citizens", "shifted_tom",
                            "shifted_both"])
        deltas = {"policy_vs_rules":
                  agg["in_distribution"]["ranker_v3"]["mean"] - base}
        collateral = {t: agg[t]["ranker_v3"]["mean"]
                      - agg[t]["rules"]["mean"]
                      for t in tables if t != "in_distribution"}
        rep = si.report_delta(cand, deltas, collateral,
                              notes=json.dumps(agg))
        print(f"\n[delta] primary {deltas['policy_vs_rules']:+.2f} "
              f"collateral {collateral} -> {rep['decision']}")

        tom_delta = (agg["shifted_tom"]["ranker_v3"]["mean"]
                     - agg["shifted_tom"]["rules"]["mean"])
        print(f"[tom] v3 vs rules: {tom_delta:+.2f} "
              f"(v3 {agg['shifted_tom']['ranker_v3']['mean']:.2f} vs "
              f"rules {agg['shifted_tom']['rules']['mean']:.2f})")

        verdict = ("PROMOTE for ToM domain" if tom_delta > 0 else
                   "DEMOTED" if deltas["policy_vs_rules"] < 0 else
                   "MIXED")
        print(f"[verdict] {verdict}")

        os.makedirs("data", exist_ok=True)
        torch.save({"ranker_state": rk.state_dict(), "train_seed": 7000,
                    "window": args.window, "unc_lo": lo, "unc_hi": hi},
                   "data/ranker_v3.pt")
        with open("data/ranker_v3_results.json", "w") as f:
            json.dump({"agg": agg, "verdict": verdict,
                       "required_n": need, "unc_lo": lo, "unc_hi": hi},
                      f, indent=1)
        print("[saved] data/ranker_v3.pt + data/ranker_v3_results.json")
    finally:
        op.db.close()


if __name__ == "__main__":
    main()
