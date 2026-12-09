"""awi-mech-v7: STOCHASTIC CONSERVATION — jittered inbound pipeline
delay in Env-B (order at t lands at t+D+U{0..j}). Tests whether the
detect->validate->compose lifecycle degrades gracefully when the
fingerprint is noisy rather than exact.

Cells: D=3 x jitter {0,1,2} (j=0 = v6 replication anchor); 3 train
seeds. Arms: v6 set + pipe_jit (oracle D AND jitter law ->
expected-arrival compose). pipe_det = point-lag compose at the
detected lag (j=0 predictor) — the honest detection-only arm.

Endpoints: scan support-recovery (lag in [D, D+j]); next_arrived
bin-miss; validate_warehouse gate; miss-vs-jitter curve.

    PYTHONPATH=. python scripts/awi_mech_v7.py --smoke
    PYTHONPATH=. python scripts/awi_mech_v7.py --out data/awi_mech_v7.json
"""
import argparse
import json
import random
import time

import numpy as np
import torch
torch.set_num_threads(1)

from awi.pipeline import (scan_delivery_lag, RidgeWarehouse,
                          PersistWarehouse, PipeLagTransition,
                          PipeLagJitter, validate_warehouse)
from env.warehouse import (WarehouseConfig, collect_warehouse_records,
                           order_probe_policy)

PROTOCOL = "awi-mech-v7"
BASE_DELAY = 1
DELAY = 3


def eval_arrived(arms, records):
    out = {}
    tgt = [r for r in records if r.get("next_arrived") is not None]
    for name in arms:
        miss = []
        for r in tgt:
            ctx = {"ord_seq": r["ord_seq"]}
            real = RidgeWarehouse.to_bin(r["next_arrived"])
            miss.append(float(arms[name].next_bin(r, ctx) != real))
        out[name] = float(np.mean(miss)) if miss else float("nan")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--weeks", type=int, default=26)
    ap.add_argument("--train-seeds", type=int, nargs="+",
                    default=[60, 61, 62])
    ap.add_argument("--eval-seeds", type=int, nargs="+",
                    default=[54000, 54001, 54002, 54003])
    ap.add_argument("--train-episodes", type=int, default=24)
    ap.add_argument("--eval-episodes", type=int, default=16)
    ap.add_argument("--probe-episodes", type=int, default=10)
    ap.add_argument("--delay", type=int, default=DELAY)
    ap.add_argument("--jitters", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--out", default="data/awi_mech_v7.json")
    args = ap.parse_args()
    if args.smoke:
        args.train_seeds, args.eval_seeds = [60], [54000]
        args.train_episodes = args.eval_episodes = 4
        args.probe_episodes = 3
        args.jitters = [1]

    W, D = args.weeks, args.delay
    t0 = time.time()
    cfg_base = WarehouseConfig(weeks=W, pipeline_delay=BASE_DELAY,
                               delay_jitter=0)
    report = {"protocol": PROTOCOL, "args": vars(args), "seeds": {}}

    for tseed in args.train_seeds:
        pol = order_probe_policy(random.Random(tseed))
        train = collect_warehouse_records(
            args.train_episodes, seed=tseed, cfg=cfg_base,
            policy_fn=pol)
        stale = RidgeWarehouse.fit(train)
        cells = {}
        for J in args.jitters:
            lab = f"j{J}"
            cfgJ = WarehouseConfig(weeks=W, pipeline_delay=D,
                                   delay_jitter=J)
            probe = collect_warehouse_records(
                args.probe_episodes, seed=tseed * 1000 + 9000,
                cfg=cfgJ, policy_fn=pol)
            prop = scan_delivery_lag(probe)
            in_support = D <= prop.lag <= D + J
            det_lag = (prop.lag if prop.decided in ("promote", "defer")
                       else BASE_DELAY)
            arms = {
                "persist": PersistWarehouse(),
                "stale": stale,
                "retrain_plain": RidgeWarehouse.fit(probe),
                "pooled": RidgeWarehouse.fit(train + probe),
                "pipe_det": PipeLagTransition.fit(probe, det_lag),
                "pipe_oracle": PipeLagTransition.fit(probe, D),
                "pipe_jit": PipeLagJitter.fit(probe, D, J),
                "pipe_wrong": PipeLagTransition.fit(probe, BASE_DELAY),
            }
            eval_rows = {}
            for eseed in args.eval_seeds:
                recs = collect_warehouse_records(
                    args.eval_episodes, seed=eseed, cfg=cfgJ,
                    policy_fn=pol)
                eval_rows[eseed] = eval_arrived(arms, recs)
            holdout = collect_warehouse_records(
                args.eval_episodes, seed=args.eval_seeds[0] + 777,
                cfg=cfgJ, policy_fn=pol)
            gate = validate_warehouse(
                stale, arms["pipe_det"], holdout,
                ctx=lambda r: {"ord_seq": r["ord_seq"]})
            ctrl = scan_delivery_lag(
                collect_warehouse_records(
                    args.eval_episodes, seed=88888 + tseed,
                    cfg=cfg_base, policy_fn=pol))
            cells[lab] = {
                "jitter": J,
                "detect": {"lag": prop.lag, "decided": prop.decided,
                           "err": prop.err, "err0": prop.err0,
                           "in_support": in_support,
                           "scores": prop.scores},
                "validate": gate,
                "prediction": {a: [float(np.mean([eval_rows[s][a]
                                                  for s in
                                                  args.eval_seeds])),
                                   float(np.std([eval_rows[s][a]
                                                 for s in
                                                 args.eval_seeds]))]
                               for a in arms},
                "control": {"lag": ctrl.lag, "decided": ctrl.decided},
            }
            print(f"[t{tseed} {lab}] lag={prop.lag}"
                  f"({prop.decided}, err={prop.err:.2f}/0={prop.err0:.2f},"
                  f" supp={in_support}) valid={gate['promote']} "
                  f"arr_miss det={cells[lab]['prediction']['pipe_det'][0]:.3f} "
                  f"stl={cells[lab]['prediction']['stale'][0]:.3f} "
                  f"jit={cells[lab]['prediction']['pipe_jit'][0]:.3f}",
                  flush=True)
        report["seeds"][tseed] = cells

    report["wall_seconds"] = time.time() - t0
    if args.out:
        with open(args.out, "w") as f:
            json.dump(report, f, indent=2, default=float)
        print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
