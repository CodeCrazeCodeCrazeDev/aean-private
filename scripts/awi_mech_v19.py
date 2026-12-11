"""awi-mech-v19: ramp drift — linear delay ramp, the last untested
nonstationary shape.

v13 showed a delay STEP confuses with jitter at whole-scan level and
the segmented 2-regime scan repairs it. A RAMP is a staircase of
micro-regimes — delay(m) = D0 + (m-S)//ramp capped at D1 — covering
the same arrival support differently. Question: does the taxonomy
distinguish ramp from step/jitter, and is a ramp-aware compose
(delay as a function of booking week) needed for exact prediction?

Cells: ramp35r4 (D0=3, D1=5, step=13, ramp=4 → delays 3,4,5 at weeks
13,17,21), step35 (v13 step anchor), jit32 (stationary same
support), d3/d5 stationary anchors. Seeds 30-32.
"""
import argparse
import json
import random
import time

import numpy as np

from awi.pipeline import (scan_delivery_window,
                          scan_delivery_window_segments,
                          PipeLagJitter, PipeLagStep, PipeLagRamp,
                          RidgeWarehouse, PersistWarehouse,
                          to_arrived_bin)
from env.warehouse import (WarehouseConfig, collect_warehouse_records,
                           order_probe_policy)

PROTOCOL = "awi-mech-v19"
BASE_DELAY = 1
D0, D1, STEP, RAMP = 3, 5, 13, 4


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
    ap.add_argument("--step-week", type=int, default=STEP)
    ap.add_argument("--out", default="data/awi_mech_v19.json")
    args = ap.parse_args()
    if args.smoke:
        args.train_seeds, args.eval_seeds = [30], [52000]
        args.train_episodes = args.eval_episodes = 4
        args.probe_episodes = 6

    W, S = args.weeks, args.step_week
    t0 = time.time()
    cfg_base = WarehouseConfig(weeks=W, pipeline_delay=BASE_DELAY)
    cells = {
        "ramp35r4": WarehouseConfig(weeks=W, pipeline_delay=D0,
                                    delay_step_week=S, delay_step_to=D1,
                                    delay_ramp_weeks=RAMP),
        "step35": WarehouseConfig(weeks=W, pipeline_delay=D0,
                                  delay_step_week=S, delay_step_to=D1),
        "jit32": WarehouseConfig(weeks=W, pipeline_delay=D0,
                                 delay_jitter=2),
        "d3": WarehouseConfig(weeks=W, pipeline_delay=D0),
        "d5": WarehouseConfig(weeks=W, pipeline_delay=D1),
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
            prop, j_hat, grid = scan_delivery_window(probe)
            seg = scan_delivery_window_segments(probe, split_week=S)
            lo_p, lo_j, _ = seg["early"]
            hi_p, hi_j, _ = seg["late"]
            det_d = prop.lag if prop.decided == "promote" else BASE_DELAY
            arms = {
                "persist": PersistWarehouse(),
                "stale": stale,
                "pipe_win": PipeLagJitter.fit(probe, det_d, j_hat),
                "pipe_step": PipeLagStep.fit(probe, D0, D1, S),
                "pipe_ramp": PipeLagRamp.fit(probe, D0, D1, S, RAMP),
                "pipe_jit32": PipeLagJitter.fit(probe, D0, 2),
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
                  f"win={rows[lab]['prediction']['pipe_win']:.3f} "
                  f"ramp={rows[lab]['prediction']['pipe_ramp']:.3f} "
                  f"stale={rows[lab]['prediction']['stale']:.3f}")
        report["seeds"][tseed] = rows

    report["wall_seconds"] = time.time() - t0
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"saved {args.out} ({time.time()-t0:.0f}s)")


if __name__ == "__main__":
    main()
