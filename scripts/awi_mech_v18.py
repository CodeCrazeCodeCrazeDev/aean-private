"""awi-mech-v18: latent-covariate compound — per-episode delay lane.

Each episode draws a hidden lane from delay_lane_options={2,5}: the
delay differs per episode with no observable marker. Detection must
cluster per-episode argmin lags (each episode internally consistent
under one lane). Controls: uniform jitter (2,3) covering the same
support, stationary d2/d5 anchors.
"""
import argparse
import json
import random
import time

import numpy as np

from awi.pipeline import (scan_delivery_window, scan_delivery_lanes,
                          PipeLagJitter, PipeLagLaneOracle,
                          PipeLagLaneJitterAdaptive, RidgeWarehouse,
                          PersistWarehouse, to_arrived_bin)
from env.warehouse import (WarehouseConfig, collect_warehouse_records,
                           order_probe_policy)

PROTOCOL = "awi-mech-v18"
BASE_DELAY = 1


def eval_arrived(arms, records):
    out = {}
    for name in arms:
        miss = []
        for r in records:
            if r.get("next_arrived") is None:
                continue
            nb = arms[name].next_bin(r, {"ord_seq": r["ord_seq"],
                                         "arr_seq": r["arr_seq"]})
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
    ap.add_argument("--probe-episodes", type=int, default=24)
    ap.add_argument("--out", default="data/awi_mech_v18.json")
    args = ap.parse_args()
    if args.smoke:
        args.train_seeds, args.eval_seeds = [30], [52000]
        args.train_episodes = args.eval_episodes = 4
        args.probe_episodes = 10

    W = args.weeks
    t0 = time.time()
    cfg_base = WarehouseConfig(weeks=W, pipeline_delay=BASE_DELAY)
    cells = {
        "latent25_j1": WarehouseConfig(weeks=W, delay_jitter=1,
                                       delay_lane_options=(2, 5)),
        "jit24": WarehouseConfig(weeks=W, pipeline_delay=2,
                                 delay_jitter=4),
        "latent25_j0": WarehouseConfig(weeks=W,
                                       delay_lane_options=(2, 5)),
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
            lprop, lanes, j_mode, per_ep = scan_delivery_lanes(
                probe, max_jitter=3)
            det_d = prop.lag if prop.decided == "promote" else BASE_DELAY
            use_lanes = lanes if lprop.decided == "promote" else [det_d]
            arms = {
                "persist": PersistWarehouse(),
                "stale": stale,
                "retrain_plain": RidgeWarehouse.fit(probe),
                "pipe_win": PipeLagJitter.fit(probe, det_d, j_hat),
                "pipe_lane_oracle": PipeLagLaneOracle(),
                "pipe_lane_det": PipeLagLaneJitterAdaptive.fit(
                    probe, use_lanes, max_jitter=3),
                "pipe_jit24": PipeLagJitter.fit(probe, 2, 4),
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
                "lanes": {"decided": lprop.decided, "lanes": lanes,
                          "j_mode": j_mode, "frac_clean": lprop.err,
                          "per_ep_dj": [[e["d"], e["j"]]
                                        for e in per_ep]},
                "prediction": {
                    a: float(np.mean([eval_rows[s][a]
                                      for s in args.eval_seeds]))
                    for a in arms},
            }
            print(f"[t{tseed} {lab}] whole=({prop.lag},{j_hat})"
                  f"{prop.decided} lanes={lanes}+j{j_mode}"
                  f"{lprop.decided}(clean={lprop.err:.2f}) "
                  f"lane_det={rows[lab]['prediction']['pipe_lane_det']:.3f} "
                  f"win={rows[lab]['prediction']['pipe_win']:.3f} "
                  f"stale={rows[lab]['prediction']['stale']:.3f}")
        report["seeds"][tseed] = rows

    report["wall_seconds"] = time.time() - t0
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"saved {args.out} ({time.time()-t0:.0f}s)")


if __name__ == "__main__":
    main()
