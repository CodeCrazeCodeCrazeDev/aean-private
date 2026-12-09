"""awi-mech-v10: DECISION-LEVEL mechanism value — does the composed
pipeline knowledge improve the reorder policy when the inbound
credit covers the new order's FULL lead time (deep-queue), versus
shallow next-week credit (v6's policy) or none (naive)?

Cells: (D,j) in {(3,0),(3,1),(5,0),(5,2)} x 3 train seeds; 8 paired
decision seeds each. Arms:
  naive       order = target - on_hand
  shallow     order = target - on_hand - E[arr_{t+1} | oracle (D,j)]
  deep_oracle order = target - on_hand - E[inbound t+1..t+D+j | (D,j)]
  deep_det    same, with (d_hat,j_hat) from scan_delivery_window
Metrics: total reward mean/sem + stockout rate.

    PYTHONPATH=. python scripts/awi_mech_v10.py --smoke
    PYTHONPATH=. python scripts/awi_mech_v10.py --out data/awi_mech_v10.json
"""
import argparse
import json
import random
import time

import numpy as np
import torch
torch.set_num_threads(1)

from awi.pipeline import (scan_delivery_window, PipeLagJitter,
                          expected_inbound)
from env.warehouse import (WarehouseConfig, WarehouseEnv,
                           collect_warehouse_records,
                           order_probe_policy)

PROTOCOL = "awi-mech-v10"
BASE_DELAY = 1
TARGET = 70.0


def rollout(seed, weeks, D, J, policy):
    env = WarehouseEnv(WarehouseConfig(
        weeks=weeks, pipeline_delay=D, delay_jitter=J, seed=seed))
    env.reset()
    ord_hist, tot = [], 0.0
    for t in range(weeks):
        o = env.obs()
        order = policy(o, ord_hist, t)
        _, r, done, _ = env.step(order)
        ord_hist.append(order)
        tot += r
    stockout = (sum(1 for x in env.trajectory if x["lost"] > 0)
                / max(1, len(env.trajectory)))
    return tot, stockout


def run_cell(tseed, D, J, seeds, weeks, probe_eps):
    pol = order_probe_policy(random.Random(tseed))
    probe = collect_warehouse_records(
        probe_eps, seed=tseed * 1000 + 9000,
        cfg=WarehouseConfig(weeks=weeks, pipeline_delay=D,
                            delay_jitter=J), policy_fn=pol)
    prop, j_hat, _ = scan_delivery_window(probe)
    detected = prop.decided in ("promote", "defer")
    d_hat, j_use = (prop.lag, j_hat) if detected else (BASE_DELAY, 0)

    jit_orc = PipeLagJitter.fit(probe, D, J)

    arms = {
        "naive": lambda o, h, t: max(0.0, TARGET - o["on_hand"]),
        "shallow": lambda o, h, t: max(
            0.0, TARGET - o["on_hand"]
            - jit_orc.next_units({"week": t, "ord_seq": h},
                                 {"ord_seq": h})),
        "deep_oracle": lambda o, h, t: max(
            0.0, TARGET - o["on_hand"]
            - expected_inbound(h, t, D, J, D + J)),
        "deep_det": lambda o, h, t: max(
            0.0, TARGET - o["on_hand"]
            - expected_inbound(h, t, d_hat, j_use, d_hat + j_use)),
    }
    res = {}
    for name, policy in arms.items():
        rs, so = zip(*(rollout(s, weeks, D, J, policy) for s in seeds))
        res[name] = {"reward_mean": float(np.mean(rs)),
                     "reward_sem": float(np.std(rs) / len(seeds) ** .5),
                     "stockout": float(np.mean(so))}
    return {"D": D, "j": J,
            "detect": {"d_hat": prop.lag, "j_hat": j_hat,
                       "decided": prop.decided,
                       "exact": bool(prop.lag == D and j_hat == J)},
            "decision": res}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--weeks", type=int, default=26)
    ap.add_argument("--train-seeds", type=int, nargs="+",
                    default=[90, 91, 92])
    ap.add_argument("--decision-seeds", type=int, nargs="+",
                    default=[i for i in range(64000, 64008)])
    ap.add_argument("--probe-episodes", type=int, default=10)
    ap.add_argument("--cells", type=int, nargs="+",
                    default=[3, 0, 3, 1, 5, 0, 5, 2])
    ap.add_argument("--out", default="data/awi_mech_v10.json")
    args = ap.parse_args()
    cells = [(args.cells[i], args.cells[i + 1])
             for i in range(0, len(args.cells), 2)]
    if args.smoke:
        args.train_seeds = [90]
        args.decision_seeds = [64000, 64001]
        args.probe_episodes = 3
        cells = [(3, 1)]

    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args),
              "cells_arg": cells, "seeds": {}}
    for tseed in args.train_seeds:
        rows = {}
        for D, J in cells:
            lab = f"d{D}j{J}"
            c = run_cell(tseed, D, J, args.decision_seeds,
                         args.weeks, args.probe_episodes)
            rows[lab] = c
            d = c["decision"]
            print(f"[t{tseed} {lab}] det=({c['detect']['d_hat']},"
                  f"{c['detect']['j_hat']}){c['detect']['decided']} "
                  f"nv={d['naive']['reward_mean']:.1f} "
                  f"sh={d['shallow']['reward_mean']:.1f} "
                  f"dorc={d['deep_oracle']['reward_mean']:.1f} "
                  f"ddet={d['deep_det']['reward_mean']:.1f} "
                  f"so_nv={d['naive']['stockout']:.2f} "
                  f"so_dd={d['deep_det']['stockout']:.2f}", flush=True)
        report["seeds"][tseed] = rows
    report["wall_seconds"] = time.time() - t0
    if args.out:
        with open(args.out, "w") as f:
            json.dump(report, f, indent=2, default=float)
        print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
