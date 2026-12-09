"""awi-mech-v21: unified mechanism-class detector — consolidation.

The v9-v20 arc produced five scans each answering one
decomposition. classify_delivery() runs all of them and returns the
mechanism class from their disagreement pattern: specific scans
(lanes/conditional/drift/leaky) fire flags, compounds are flag
unions, and the whole-window baseline is suppressed whenever a
specific scan already explained the data (its promote on
conditional/latent data is the containment artifact, not jitter).

Cells: one representative config per measured class — stationary d3,
jitter (3,1), conditional {2,5}, latent {2,5}, step35, drop30,
compound step+jitter. Seeds 30-32.
"""
import argparse
import json
import random
import time

from awi.pipeline import classify_delivery
from env.warehouse import (WarehouseConfig, collect_warehouse_records,
                           order_probe_policy)

PROTOCOL = "awi-mech-v21"
W, S, THR = 26, 13, 18.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--train-seeds", type=int, nargs="+",
                    default=[30, 31, 32])
    ap.add_argument("--probe-episodes", type=int, default=16)
    ap.add_argument("--out", default="data/awi_mech_v21.json")
    args = ap.parse_args()
    if args.smoke:
        args.train_seeds = [30]
        args.probe_episodes = 8

    t0 = time.time()
    cells = {
        "stationary3": (WarehouseConfig(weeks=W, pipeline_delay=3),
                        {"stationary"}),
        "jitter31": (WarehouseConfig(weeks=W, pipeline_delay=3,
                                     delay_jitter=1), {"jitter"}),
        "conditional25": (WarehouseConfig(
            weeks=W, pipeline_delay=5, delay_fast=2,
            delay_fast_min=THR), {"conditional"}),
        "latent25": (WarehouseConfig(weeks=W, pipeline_delay=3,
                                     delay_lane_options=(2, 5)),
                     {"latent"}),
        "step35": (WarehouseConfig(weeks=W, pipeline_delay=3,
                                   delay_step_week=S,
                                   delay_step_to=5), {"drift"}),
        "drop30": (WarehouseConfig(weeks=W, pipeline_delay=3,
                                   drop_prob=0.3), {"leaky"}),
        "compound_stepjit": (WarehouseConfig(
            weeks=W, pipeline_delay=3, delay_step_week=S,
            delay_step_to=5, delay_jitter=1), {"drift"}),
    }
    report = {"protocol": PROTOCOL, "args": vars(args), "seeds": {}}
    score = {"correct": 0, "total": 0}
    for tseed in args.train_seeds:
        pol = order_probe_policy(random.Random(tseed))
        rows = {}
        for lab, (cfg, want) in cells.items():
            probe = collect_warehouse_records(
                args.probe_episodes, seed=tseed * 1000 + 9000,
                cfg=cfg, policy_fn=pol)
            out = classify_delivery(probe, thr=THR, split_week=S)
            got = set(out["flags"])
            ok = want <= got
            score["correct"] += int(ok)
            score["total"] += 1
            rows[lab] = {"want": sorted(want), "class": out["class"],
                         "flags": out["flags"], "ok": ok,
                         "detail": out["detail"]}
            print(f"[t{tseed} {lab}] want={sorted(want)} "
                  f"class={out['class']} ok={ok}")
        report["seeds"][tseed] = rows
    report["score"] = score
    report["wall_seconds"] = time.time() - t0
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"saved {args.out} ({time.time()-t0:.0f}s) "
          f"score={score['correct']}/{score['total']}")


if __name__ == "__main__":
    main()
