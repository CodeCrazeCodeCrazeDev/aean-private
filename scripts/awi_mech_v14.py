"""awi-mech-v14: conditional mechanism — order-size-dependent delay.

Large orders (>=18u) book the fast lane (d=2), small the slow (d=5):
a BIMODAL delay sharing support [2,5] with uniform jitter (2,3).
Whole-probe window scan (predicted: reads it as jitter) vs the
conditional matcher (per-order width-0 windows by size lane).
Endpoint: next_arrived bin-miss under each compose type.

Cells: fast2slow5, jit23 (same support), d2/d5 anchors. Seeds 30-32.
"""
import argparse
import json
import random
import time

import numpy as np

from awi.pipeline import (scan_delivery_window,
                          scan_delivery_window_conditional,
                          PipeLagJitter, PipeLagConditional,
                          RidgeWarehouse, PersistWarehouse,
                          to_arrived_bin)
from env.warehouse import (WarehouseConfig, collect_warehouse_records,
                           order_probe_policy)

PROTOCOL = "awi-mech-v14"
BASE_DELAY = 1
D_F, D_S, THR = 2, 5, 18.0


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
    ap.add_argument("--out", default="data/awi_mech_v14.json")
    args = ap.parse_args()
    if args.smoke:
        args.train_seeds, args.eval_seeds = [30], [52000]
        args.train_episodes = args.eval_episodes = 4
        args.probe_episodes = 8

    W = args.weeks
    t0 = time.time()
    cfg_base = WarehouseConfig(weeks=W, pipeline_delay=BASE_DELAY)
    cells = {
        "fast2slow5": WarehouseConfig(weeks=W, pipeline_delay=D_S,
                                      delay_fast=D_F,
                                      delay_fast_min=THR),
        "jit23": WarehouseConfig(weeks=W, pipeline_delay=D_F,
                                 delay_jitter=D_S - D_F),
        "d2": WarehouseConfig(weeks=W, pipeline_delay=D_F),
        "d5": WarehouseConfig(weeks=W, pipeline_delay=D_S),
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
            cprop, pair, _jh, _ = scan_delivery_window_conditional(
                probe, thr=THR)
            det_d = prop.lag if prop.decided == "promote" else BASE_DELAY
            df_d, ds_d = (pair if cprop.decided == "promote"
                          else (det_d, det_d))
            arms = {
                "persist": PersistWarehouse(),
                "stale": stale,
                "retrain_plain": RidgeWarehouse.fit(probe),
                "pipe_win": PipeLagJitter.fit(probe, det_d, j_hat),
                "pipe_cond_oracle": PipeLagConditional.fit(
                    probe, D_F, D_S, THR),
                "pipe_cond_det": PipeLagConditional.fit(
                    probe, df_d, ds_d, THR),
                "pipe_jit23": PipeLagJitter.fit(probe, D_F, D_S - D_F),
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
                "cond": {"pair": pair, "decided": cprop.decided,
                         "err": cprop.err,
                         "runner_up": cprop.runner_up_err},
                "prediction": {
                    a: float(np.mean([eval_rows[s][a]
                                      for s in args.eval_seeds]))
                    for a in arms},
            }
            print(f"[t{tseed} {lab}] whole=({prop.lag},{j_hat})"
                  f"{prop.decided} cond={pair}{cprop.decided} "
                  f"win={rows[lab]['prediction']['pipe_win']:.3f} "
                  f"cond_det={rows[lab]['prediction']['pipe_cond_det']:.3f} "
                  f"stale={rows[lab]['prediction']['stale']:.3f}")
        report["seeds"][tseed] = rows

    report["wall_seconds"] = time.time() - t0
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"saved {args.out} ({time.time()-t0:.0f}s)")


if __name__ == "__main__":
    main()
