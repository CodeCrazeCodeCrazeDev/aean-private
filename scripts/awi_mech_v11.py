"""awi-mech-v11: CALIBRATION-CONTROLLED decision value — v10's
negative conflated mechanism knowledge with target calibration.
Here each arm tunes its own reorder target S on a calibration
grid/seeds, then all arms compare at their calibrated best on
held-out decision seeds. If deep-queue credit has real decision
value its calibrated frontier dominates naive's.

Cells: (D,j) in {(3,0),(3,1),(5,0),(5,2)} x 3 train seeds.
Targets S in {40..160 step 10} x 4 calibration seeds; held-out
eval on 8 decision seeds.

    PYTHONPATH=. python scripts/awi_mech_v11.py --smoke
    PYTHONPATH=. python scripts/awi_mech_v11.py --out data/awi_mech_v11.json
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

PROTOCOL = "awi-mech-v11"
BASE_DELAY = 1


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


def make_arms(jit_orc, D, J, d_hat, j_use):
    def pol(name, target):
        def f(o, h, t):
            if name == "naive":
                inbound = 0.0
            elif name == "shallow":
                inbound = jit_orc.next_units(
                    {"week": t, "ord_seq": h}, {"ord_seq": h})
            elif name == "deep_oracle":
                inbound = expected_inbound(h, t, D, J, D + J)
            else:  # deep_det
                inbound = expected_inbound(h, t, d_hat, j_use,
                                           d_hat + j_use)
            return max(0.0, target - o["on_hand"] - inbound)
        return f
    return {n: (lambda S, n=n: pol(n, S)) for n in
            ("naive", "shallow", "deep_oracle", "deep_det")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--weeks", type=int, default=26)
    ap.add_argument("--train-seeds", type=int, nargs="+",
                    default=[90, 91, 92])
    ap.add_argument("--calib-seeds", type=int, nargs="+",
                    default=[65000, 65001, 65002, 65003])
    ap.add_argument("--decision-seeds", type=int, nargs="+",
                    default=[i for i in range(66000, 66008)])
    ap.add_argument("--targets", type=float, nargs="+",
                    default=[float(x) for x in range(40, 170, 10)])
    ap.add_argument("--probe-episodes", type=int, default=10)
    ap.add_argument("--cells", type=int, nargs="+",
                    default=[3, 0, 3, 1, 5, 0, 5, 2])
    ap.add_argument("--out", default="data/awi_mech_v11.json")
    args = ap.parse_args()
    cells = [(args.cells[i], args.cells[i + 1])
             for i in range(0, len(args.cells), 2)]
    if args.smoke:
        args.train_seeds = [90]
        args.calib_seeds = [65000]
        args.decision_seeds = [66000, 66001]
        args.targets = [60.0, 90.0]
        args.probe_episodes = 3
        cells = [(3, 1)]

    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args),
              "cells_arg": cells, "seeds": {}}
    for tseed in args.train_seeds:
        rows = {}
        for D, J in cells:
            lab = f"d{D}j{J}"
            pol = order_probe_policy(random.Random(tseed))
            probe = collect_warehouse_records(
                args.probe_episodes, seed=tseed * 1000 + 9000,
                cfg=WarehouseConfig(weeks=args.weeks, pipeline_delay=D,
                                    delay_jitter=J), policy_fn=pol)
            prop, j_hat, _ = scan_delivery_window(probe)
            detected = prop.decided in ("promote", "defer")
            d_hat, j_use = ((prop.lag, j_hat) if detected
                            else (BASE_DELAY, 0))
            jit_orc = PipeLagJitter.fit(probe, D, J)
            armf = make_arms(jit_orc, D, J, d_hat, j_use)
            cell = {"D": D, "j": J,
                    "detect": {"d_hat": prop.lag, "j_hat": j_hat,
                               "decided": prop.decided},
                    "calibration": {}, "eval": {}}
            for name in armf:
                curve = {}
                for S in args.targets:
                    rs = [rollout(s, args.weeks, D, J,
                                  armf[name](S))[0]
                          for s in args.calib_seeds]
                    curve[S] = float(np.mean(rs))
                S_star = max(curve, key=curve.get)
                cell["calibration"][name] = {
                    "S_star": S_star,
                    "curve": {str(k): round(v, 1)
                              for k, v in curve.items()}}
                rs, so = zip(*(rollout(s, args.weeks, D, J,
                                       armf[name](S_star))
                               for s in args.decision_seeds))
                cell["eval"][name] = {
                    "reward_mean": float(np.mean(rs)),
                    "reward_sem": float(np.std(rs)
                                        / len(args.decision_seeds)
                                        ** .5),
                    "stockout": float(np.mean(so))}
            rows[lab] = cell
            e = cell["eval"]
            print(f"[t{tseed} {lab}] det=({prop.lag},{j_hat})"
                  f"{prop.decided} "
                  f"nv={e['naive']['reward_mean']:.1f}"
                  f"@{cell['calibration']['naive']['S_star']:.0f} "
                  f"sh={e['shallow']['reward_mean']:.1f}"
                  f"@{cell['calibration']['shallow']['S_star']:.0f} "
                  f"dorc={e['deep_oracle']['reward_mean']:.1f}"
                  f"@{cell['calibration']['deep_oracle']['S_star']:.0f} "
                  f"ddet={e['deep_det']['reward_mean']:.1f}"
                  f"@{cell['calibration']['deep_det']['S_star']:.0f}",
                  flush=True)
        report["seeds"][tseed] = rows
    report["wall_seconds"] = time.time() - t0
    if args.out:
        with open(args.out, "w") as f:
            json.dump(report, f, indent=2, default=float)
        print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
