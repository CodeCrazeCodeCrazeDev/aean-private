"""awi-mech-v12: episodic-mechanism family (whale churn).

Fourth signature class: rare large spikes in the churn feature from
stochastic segment whale churn (env whale_fraction). Fingerprint is an
EVENT, not a lag — detection = robust-baseline spike counting; the
composed arm adds the unconditional whale expectation to the churn
forecast, which at realistic w is sub-bin (the honest load-bearing
surface under unpredictable event timing).

Cells: w in {0, 0.2, 0.4} x train seeds {30,31,32}. w=0 is the
specificity control (scan must not promote). Endpoint: next-churn
bin-miss overall + on event months (real churn bin a spike).
"""
import argparse
import json
import random
import time

import numpy as np
import torch
torch.set_num_threads(1)

from awi.collect import collect_records, as_pairs
from awi.constructor import (scan_whale_churn, WhaleChurnRidge,
                             validate_promote, WHALE_CHURN_FIELD,
                             WHALE_SPIKE_FLOOR)
from awi.harness import make_ctx, real_bins, ci
from belief.forecaster import PersistTransition, RidgeTransition
from env.economy import EconomyConfig

PROTOCOL = "awi-mech-v12"
F = WHALE_CHURN_FIELD


def eval_churn(arms, records):
    """Churn-field bin-miss per arm, split event vs non-event months.
    Event = real next-churn is a spike above the median+MAD baseline
    (same gate as the scan, applied to observed realizations)."""
    real_churn = [float(r["next"][0].numpy()[F]) / 16.0 for r in records]
    med = float(np.median(real_churn))
    mad = float(np.median([abs(c - med) for c in real_churn]))
    thr = med + max(4.0 * mad, WHALE_SPIKE_FLOOR)
    out = {}
    for name in arms:
        miss, miss_ev, miss_ne = [], [], []
        for i, r in enumerate(records):
            nb = arms[name].next_bins(r["obs"], r["action"], r["params"])
            real = real_bins(r)
            miss.append(float(nb[F] != real[F]))
            (miss_ev if real_churn[i] > thr else miss_ne).append(
                float(nb[F] != real[F]))
        out[name] = {
            "churn_miss": float(np.mean(miss)),
            "churn_miss_event": float(np.mean(miss_ev))
            if miss_ev else None,
            "churn_miss_nonevent": float(np.mean(miss_ne)),
            "n_event": len(miss_ev)}
    out["_event_rate"] = len(miss_ev) / max(1, len(records))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--train-seeds", type=int, nargs="+",
                    default=[30, 31, 32])
    ap.add_argument("--eval-seeds", type=int, nargs="+",
                    default=[52000, 52001, 52002])
    ap.add_argument("--train-episodes", type=int, default=24)
    ap.add_argument("--eval-episodes", type=int, default=16)
    ap.add_argument("--probe-episodes", type=int, default=16)
    ap.add_argument("--whales", type=float, nargs="+",
                    default=[0.2, 0.4])
    ap.add_argument("--out", default="data/awi_mech_v12.json")
    args = ap.parse_args()
    if args.smoke:
        args.train_seeds, args.eval_seeds = [30], [52000]
        args.train_episodes = args.eval_episodes = 6
        args.probe_episodes = 8
        args.whales = [0.4]

    H = args.horizon
    t0 = time.time()
    cfg0 = EconomyConfig(horizon_months=H, whale_fraction_override=0.0)
    report = {"protocol": PROTOCOL, "args": vars(args), "seeds": {}}

    for tseed in args.train_seeds:
        train = collect_records(args.train_episodes, seed=tseed,
                                horizon=H, cfg=cfg0)
        stale = RidgeTransition.fit(as_pairs(train))
        cells = {}
        # w=0 specificity control
        ctrl_prop = scan_whale_churn(
            collect_records(args.probe_episodes,
                            seed=88888 + tseed, horizon=H, cfg=cfg0))
        for w in args.whales:
            lab = f"w{w}"
            cfgW = EconomyConfig(horizon_months=H, whale_fraction_override=w)
            probe = collect_records(args.probe_episodes,
                                    seed=tseed * 1000 + 9000,
                                    horizon=H, cfg=cfgW)
            prop = scan_whale_churn(probe)
            w_hat = prop.err if prop.decided == "promote" else 0.0
            arms = {
                "persist": PersistTransition(),
                "stale": stale,
                "retrain_plain": RidgeTransition.fit(as_pairs(probe)),
                "pooled": RidgeTransition.fit(as_pairs(train + probe)),
                "whale_det": WhaleChurnRidge.fit(probe, as_pairs(probe),
                                               w_hat=w_hat),
                "whale_oracle": WhaleChurnRidge.fit(
                    probe, as_pairs(probe), w_hat=w),
                "whale_wrong": WhaleChurnRidge.fit(
                    probe, as_pairs(probe), w_hat=0.6),
            }
            eval_rows = {}
            for eseed in args.eval_seeds:
                recs = collect_records(args.eval_episodes, seed=eseed,
                                       horizon=H, cfg=cfgW)
                eval_rows[eseed] = eval_churn(arms, recs)
            holdout = collect_records(args.eval_episodes,
                                      seed=args.eval_seeds[0] + 777,
                                      horizon=H, cfg=cfgW)
            gate = validate_promote(stale, arms["whale_det"], holdout,
                                    fields=(F,))
            cells[lab] = {
                "whale_fraction": w,
                "detect": {"decided": prop.decided,
                           "w_hat": prop.err, "n_spikes": prop.n,
                           "scores": prop.scores},
                "validate": gate,
                "prediction": {
                    a: {k: ci([eval_rows[s][a][k]
                               for s in args.eval_seeds])
                        if k != "n_event" else
                        sum(eval_rows[s][a][k]
                            for s in args.eval_seeds)
                        for k in eval_rows[args.eval_seeds[0]][a]}
                    for a in arms},
                "event_rate": ci([eval_rows[s]["_event_rate"]
                                  for s in args.eval_seeds]),
            }
            print(f"[t{tseed} {lab}] {prop.decided} w_hat={prop.err:.3f} "
                  f"(true {w}) n={prop.n} valid={gate['promote']} "
                  f"ev_miss oracle="
                  f"{cells[lab]['prediction']['whale_oracle']['churn_miss_event'][0]} "
                  f"stale={cells[lab]['prediction']['stale']['churn_miss_event'][0]}")
        report["seeds"][tseed] = {
            "control_w0": {"decided": ctrl_prop.decided,
                           "n_spikes": ctrl_prop.n},
            "cells": cells}

    report["wall_seconds"] = time.time() - t0
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"saved {args.out} ({time.time()-t0:.0f}s)")


if __name__ == "__main__":
    main()
