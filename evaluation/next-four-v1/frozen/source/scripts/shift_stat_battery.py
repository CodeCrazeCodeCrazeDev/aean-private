"""Shift-detection statistic battery (`shift-stat-v1`) -- the cheap
companion to defer_shift_probe.py --detect-only.

defer-shift-v1's recorded negative (2026-11-07): ridge-residual CUSUM
fires ~0.75-0.85 in BOTH regimes; the per-transition logistic
discriminator sits at chance; episode-mean disc never fires. This
battery tests the remaining hypothesis classes under the same probe
shift, all rules-driven, no model load:

  slopes   per-episode OLS slope of each of the 19 obs fields
  rates    recovered-rate statistics (revenue growth, churn mean,
           share/cash/revenue/regime slopes, burn mean)
  actions  per-episode action-type frequencies (the deployed policy's
           own compensation stream is itself an observable)

Statistic, not p-value fishing: we report the pooled effect size d per
candidate, so a detector proposal needs |d| comfortably above ~1 to be
worth a real (PUCT) run. A result that can't separate can't defer.

    PYTHONPATH=. python scripts/shift_stat_battery.py
    PYTHONPATH=. python scripts/shift_stat_battery.py --smoke
"""
import argparse
import json
import random
import sys
import os
from dataclasses import replace

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import numpy as np

from eval.baselines import rules_policy
from env.economy import (EconomyConfig, EconomyEnv, N_STATE_FIELDS,
                         BINS_PER_FIELD)
from env.generation import sample_axes
from scripts.defer_shift_probe import SHIFT, NATURAL

PROTOCOL = "shift-stat-v1"

FIELD_NAMES = ["cash", "product_quality", "team", "team_quality",
               "reputation", "tech_debt", "revenue", "burn", "churn",
               "month", "price", "equity", "customers", "regime",
               "comp_price", "share", "cit0", "cit1", "cit2"]


def episodes(seed, n, horizon, shift, scale=1.0):
    rng = random.Random(seed)
    env = EconomyEnv(EconomyConfig(seed=0))
    scaled = {k: v * scale for k, v in SHIFT.items()}
    out = []
    for _ in range(n):
        env.reset(axes=sample_axes(rng))
        if shift:
            env.spec = replace(env.spec, **scaled)
        acts, Fs, steps = [], [], []
        for _ in range(horizon):
            obs = env.obs_tokens()
            Fs.append(env.obs_features()[0].numpy().copy())
            a, p = rules_policy(env)
            acts.append(a)
            steps.append((obs, a, list(p)))
            _, _, done, _ = env.step(a, list(p))
            steps[-1] = steps[-1] + (env.obs_tokens(),)
            if done:
                break
        out.append((np.asarray(acts), np.stack(Fs), steps))
    return out


def _fit(t, v):
    return np.polyfit(t, v, 1)[0] if len(v) > 1 else 0.0


def _ridge(seed, horizon):
    """The in-dist transition model the defer gate's residual CUSUM is
    built on -- fit once on scripted in-dist pairs (the same base
    calibrate_detector uses), shared by every residual statistic."""
    from belief.forecaster import RidgeTransition
    from training.wm_pretrain import collect_pairs
    return RidgeTransition.fit(
        collect_pairs(6, seed=seed + 77, horizon=horizon))


def _real_bins(obs):
    return obs[0].numpy() - np.arange(N_STATE_FIELDS) * BINS_PER_FIELD


def episode_stats(eps, ridge=None):
    """Per-episode candidate statistics -> dict of equal-length arrays."""
    names = (["slope_" + FIELD_NAMES[k] for k in range(N_STATE_FIELDS)]
             + ["rev_growth", "churn_mean", "burn_mean"]
             + ["actfreq_%d" % a for a in range(11)]
             + (["resid_" + FIELD_NAMES[k] for k in range(N_STATE_FIELDS)]
                + ["resid_pooled"] if ridge is not None else []))
    rows = []
    for acts, F, steps in eps:
        t = np.arange(len(F))
        r = [_fit(t, F[:, k]) for k in range(N_STATE_FIELDS)]
        rev, churn, burn = F[:, 6], F[:, 8], F[:, 7]
        r += [float(np.mean(np.diff(rev) / (np.abs(rev[:-1]) + 0.05)))
              if len(rev) > 1 else 0.0,
              float(np.mean(churn)), float(np.mean(burn))]
        fr = np.bincount(acts, minlength=11) / max(len(acts), 1)
        r += fr.tolist()
        if ridge is not None:
            # per-episode mean |ridge residual| per field: the CUSUM's
            # per-step inputs aggregated to episode level -- the shift
            # lives in the transition coefficients, so a persistent
            # residual bias is the sufficient statistic the per-step
            # version could not isolate
            acc = np.zeros(N_STATE_FIELDS)
            for obs, a, p, nxt in steps:
                pred = ridge.next_bins(obs, a, p)
                acc += np.abs(pred - _real_bins(nxt))
            acc /= max(len(steps), 1)
            r += acc.tolist()
            r.append(float(acc.mean()))
        rows.append(r)
    return {n: np.array([row[i] for row in rows])
            for i, n in enumerate(names)}


def effect_sizes(A, B):
    out = {}
    for k in A:
        sd = float(np.sqrt((A[k].var() + B[k].var()) / 2)) + 1e-9
        out[k] = {"mean_in": float(A[k].mean()),
                  "mean_shifted": float(B[k].mean()),
                  "d": float((B[k].mean() - A[k].mean()) / sd)}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=24)
    ap.add_argument("--horizons", default="16,32")
    ap.add_argument("--seed", type=int, default=1234)
    ap.add_argument("--shift-scale", type=float, default=1.0,
                    help="multiply the probe shift's params -- bounds "
                         "the effect size where detection starts")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--out", default="data/shift_stat_battery.json")
    args = ap.parse_args(argv)

    n = 6 if args.smoke else args.episodes
    horizons = [int(h) for h in args.horizons.split(",")]
    if args.smoke:
        horizons = horizons[:1]

    scaled = {k: v * args.shift_scale for k, v in SHIFT.items()}
    report = {"protocol": PROTOCOL, "shift": scaled,
              "shift_scale": args.shift_scale,
              "natural_ranges": NATURAL, "seed": args.seed,
              "episodes": n, "horizons": {},
              "basis": "simulated", "ground_truth": False,
              "note": "pooled effect sizes; |d| >> 1 needed before a "
                      "detector earns a real PUCT defer-gate run"}
    for h in horizons:
        ridge = _ridge(args.seed, h)
        A = episode_stats(episodes(args.seed, n, h, False,
                                   args.shift_scale), ridge)
        B = episode_stats(episodes(args.seed, n, h, True,
                                   args.shift_scale), ridge)
        es = effect_sizes(A, B)
        ranked = sorted(es.items(), key=lambda kv: -abs(kv[1]["d"]))
        report["horizons"][str(h)] = {
            "top": [{"stat": k, **v} for k, v in ranked[:8]],
            "all": es,
            "max_abs_d": abs(ranked[0][1]["d"])}
        print(f"== horizon {h} (n={n} per regime) ==")
        for k, v in ranked[:8]:
            print(f"  {k:22s} in={v['mean_in']:9.4f} "
                  f"sh={v['mean_shifted']:9.4f} d={v['d']:+.2f}")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1)
        print(f"wrote {args.out}")
    return report


if __name__ == "__main__":
    main()
