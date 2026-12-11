"""awi-mech-v16: non-separated compound — conditional delay + jitter.

Large orders (>=18u) book m+2+U{0..1}, small book m+5+U{0..1} — a
bimodal jittered delay. No temporal separation exists, so the
segment trick cannot help; the conditional matcher must recover
(d_f, d_s, j) jointly. Controls: uniform jitter (2,4) covering the
same support, and the static v14 conditional cell.
"""
import argparse
import json
import random
import time

import numpy as np

from awi.pipeline import (scan_delivery_window,
                          scan_delivery_window_conditional,
                          PipeLagJitter, PipeLagConditional,
                          PipeLagConditionalJitter, RidgeWarehouse,
                          PersistWarehouse, to_arrived_bin)
from env.warehouse import (WarehouseConfig, collect_warehouse_records,
                           order_probe_policy)

PROTOCOL = "awi-mech-v16"
BASE_DELAY = 1
D_F, D_S, THR, JJ = 2, 5, 18.0, 1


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
    ap.add_argument("--out", default="data/awi_mech_v16.json")
    args = ap.parse_args()
    if args.smoke:
        args.train_seeds, args.eval_seeds = [30], [52000]
        args.train_episodes = args.eval_episodes = 4
        args.probe_episodes = 8

    W = args.weeks
    t0 = time.time()
    cfg_base = WarehouseConfig(weeks=W, pipeline_delay=BASE_DELAY)
    cells = {
        "cond_jit": WarehouseConfig(weeks=W, pipeline_delay=D_S,
                                    delay_jitter=JJ, delay_fast=D_F,
                                    delay_fast_min=THR),
        "jit24": WarehouseConfig(weeks=W, pipeline_delay=D_F,
                                 delay_jitter=4),
        "cond_static": WarehouseConfig(weeks=W, pipeline_delay=D_S,
                                      delay_fast=D_F,
                                      delay_fast_min=THR),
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
            cprop, pair, j_c, _ = scan_delivery_window_conditional(
                probe, thr=THR, max_jitter=3)
            det_d = prop.lag if prop.decided == "promote" else BASE_DELAY
            df_d, ds_d = (pair if cprop.decided == "promote"
                          else (det_d, det_d))
            arms = {
                "persist": PersistWarehouse(),
                "stale": stale,
                "retrain_plain": RidgeWarehouse.fit(probe),
                "pipe_win": PipeLagJitter.fit(probe, det_d, j_hat),
                "pipe_cj_oracle": PipeLagConditionalJitter.fit(
                    probe, D_F, D_S, THR, JJ),
                "pipe_cj_det": PipeLagConditionalJitter.fit(
                    probe, df_d, ds_d, THR, j_c),
                "pipe_cond_static": PipeLagConditional.fit(
                    probe, D_F, D_S, THR),
                "pipe_jit24": PipeLagJitter.fit(probe, D_F, 4),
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
                "cond": {"pair": pair, "j": j_c,
                         "decided": cprop.decided, "err": cprop.err},
                "prediction": {
                    a: float(np.mean([eval_rows[s][a]
                                      for s in args.eval_seeds]))
                    for a in arms},
            }
            print(f"[t{tseed} {lab}] whole=({prop.lag},{j_hat})"
                  f"{prop.decided} cond={pair}+j{j_c}{cprop.decided} "
                  f"cj={rows[lab]['prediction']['pipe_cj_det']:.3f} "
                  f"win={rows[lab]['prediction']['pipe_win']:.3f} "
                  f"stale={rows[lab]['prediction']['stale']:.3f}")
        report["seeds"][tseed] = rows

    report["wall_seconds"] = time.time() - t0
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"saved {args.out} ({time.time()-t0:.0f}s)")


if __name__ == "__main__":
    main()
