"""awi-mech-v15: compound co-active mechanisms — step + jitter.

Delay steps 3->5 at week 13 AND jitters U{0..1} throughout. The
segmented window scan should decompose it into (3,1)/(5,1) per half;
the joint PipeLagStepJitter compose is exact where a step-only or
jitter-only compose is wrong-type. Controls: pure jitter (3,3)
matched-support, stationary step-anchor and jitter-anchor cells.
"""
import argparse
import json
import random
import time

import numpy as np

from awi.pipeline import (scan_delivery_window,
                          scan_delivery_window_segments,
                          PipeLagJitter, PipeLagStep, PipeLagStepJitter,
                          RidgeWarehouse, PersistWarehouse,
                          to_arrived_bin)
from env.warehouse import (WarehouseConfig, collect_warehouse_records,
                           order_probe_policy)

PROTOCOL = "awi-mech-v15"
BASE_DELAY = 1
D0, D1, JJ, S = 3, 5, 1, 13


def eval_arrived(arms, records):
    out = {}
    for name in arms:
        miss = []
        for r in records:
            if r.get("next_arrived") is None:
                continue
            nb = arms[name].next_bin(r, {"ord_seq": r["ord_seq"]})
            miss.append(float(nb != to_arrived_bin(r["next_arrived"])))
        out[name] = float(np.mean(miss))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--weeks", type=int, default=26)
    ap.add_argument("--train-seeds", type=int, nargs="+",
                    default=[30, 31, 32])
    ap.add_argument("--eval-seeds", type=int, nargs="+",
                    default=[52000, 52001, 52002])
    ap.add_argument("--train-episodes", type=int, default=24)
    ap.add_argument("--eval-episodes", type=int, default=16)
    ap.add_argument("--probe-episodes", type=int, default=16)
    ap.add_argument("--out", default="data/awi_mech_v15.json")
    args = ap.parse_args()
    if args.smoke:
        args.train_seeds, args.eval_seeds = [30], [52000]
        args.train_episodes = args.eval_episodes = 4
        args.probe_episodes = 8

    W = args.weeks
    t0 = time.time()
    cfg_base = WarehouseConfig(weeks=W, pipeline_delay=BASE_DELAY)
    cells = {
        "step35j1": WarehouseConfig(weeks=W, pipeline_delay=D0,
                                    delay_jitter=JJ,
                                    delay_step_week=S,
                                    delay_step_to=D1),
        "jit33": WarehouseConfig(weeks=W, pipeline_delay=D0,
                                 delay_jitter=3),
        "d3j1": WarehouseConfig(weeks=W, pipeline_delay=D0,
                                delay_jitter=JJ),
        "d5j1": WarehouseConfig(weeks=W, pipeline_delay=D1,
                                delay_jitter=JJ),
    }
    report = {"protocol": PROTOCOL, "args": vars(args), "seeds": {}}

    for tseed in args.train_seeds:
        pol = order_probe_policy(random.Random(tseed))
        train = collect_warehouse_records(
            args.train_episodes, seed=tseed, cfg=cfg_base, policy_fn=pol)
        stale = RidgeWarehouse.fit(train)
        rows = {}
        for lab, cfg in cells.items():
            probe = collect_warehouse_records(
                args.probe_episodes, seed=tseed * 1000 + 9000,
                cfg=cfg, policy_fn=pol)
            prop, j_hat, _ = scan_delivery_window(probe)
            seg = scan_delivery_window_segments(probe, split_week=S)
            lo_p, lo_j, _ = seg["early"]
            hi_p, hi_j, _ = seg["late"]
            det_d = prop.lag if prop.decided == "promote" else BASE_DELAY
            lo_d = lo_p.lag if lo_p.decided == "promote" else D0
            hi_d = hi_p.lag if hi_p.decided == "promote" else lo_d
            lo_jj = lo_j if lo_p.decided == "promote" else 0
            hi_jj = hi_j if hi_p.decided == "promote" else 0
            arms = {
                "persist": PersistWarehouse(),
                "stale": stale,
                "retrain_plain": RidgeWarehouse.fit(probe),
                "pipe_win": PipeLagJitter.fit(probe, det_d, j_hat),
                "pipe_step_only": PipeLagStep.fit(probe, lo_d, hi_d, S),
                "pipe_sj_oracle": PipeLagStepJitter.fit(
                    probe, D0, D1, S, JJ),
                "pipe_sj_det": PipeLagStepJitter.fit(
                    probe, lo_d, hi_d, S, max(lo_jj, hi_jj)),
                "pipe_jit33": PipeLagJitter.fit(probe, D0, 3),
            }
            eval_rows = {}
            for eseed in args.eval_seeds:
                recs = collect_warehouse_records(
                    args.eval_episodes, seed=eseed, cfg=cfg,
                    policy_fn=pol)
                eval_rows[eseed] = eval_arrived(arms, recs)
            rows[lab] = {
                "whole": {"d": prop.lag, "j": j_hat,
                          "decided": prop.decided, "err": prop.err},
                "segments": {"early": {"d": lo_p.lag, "j": lo_j,
                                       "decided": lo_p.decided},
                             "late": {"d": hi_p.lag, "j": hi_j,
                                      "decided": hi_p.decided},
                             "drift": seg["drift"]},
                "prediction": {
                    a: float(np.mean([eval_rows[s][a]
                                      for s in args.eval_seeds]))
                    for a in arms},
            }
            print(f"[t{tseed} {lab}] whole=({prop.lag},{j_hat})"
                  f"{prop.decided} seg=({lo_p.lag},{lo_j})"
                  f"/({hi_p.lag},{hi_j}) drift={seg['drift']} "
                  f"sj_det={rows[lab]['prediction']['pipe_sj_det']:.3f} "
                  f"win={rows[lab]['prediction']['pipe_win']:.3f} "
                  f"stale={rows[lab]['prediction']['stale']:.3f}")
        report["seeds"][tseed] = rows

    report["wall_seconds"] = time.time() - t0
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"saved {args.out} ({time.time()-t0:.0f}s)")


if __name__ == "__main__":
    main()
