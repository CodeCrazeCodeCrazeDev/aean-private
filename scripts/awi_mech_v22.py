"""awi-mech-v22: three-way compound — conditional + jitter + drift.

The flag-union classifier handled every pairwise compound. The
untested limit: THREE mechanisms on non-separated dimensions —
order-size lanes {2,5} AND U{0,1} jitter AND a mid-episode drift
that only moves the slow lane (5 -> 6 @ wk13). The fast lane's
support is shared across the step, masking the drift under the
window scans.

Cells: cjs (the 3-way), condjit25 (v16 control), step35 (v13
control), drop30 (leaky control). Seeds 30-32.
"""
import argparse
import json
import random
import time

from awi.pipeline import classify_delivery
from env.warehouse import (WarehouseConfig, collect_warehouse_records,
                           order_probe_policy)

PROTOCOL = "awi-mech-v22"
W, S, THR = 26, 13, 18.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--train-seeds", type=int, nargs="+",
                    default=[30, 31, 32])
    ap.add_argument("--probe-episodes", type=int, default=16)
    ap.add_argument("--out", default="data/awi_mech_v22.json")
    args = ap.parse_args()
    if args.smoke:
        args.train_seeds = [30]
        args.probe_episodes = 8

    t0 = time.time()
    cells = {
        # big orders (>=18) -> m+2+U{0,1} always; small -> m+5+j pre-13,
        # m+6+j post-13. Truth: {conditional, jitter, drift}.
        "cjs": (WarehouseConfig(
            weeks=W, pipeline_delay=5, delay_step_week=S,
            delay_step_to=6, delay_fast=2, delay_fast_min=THR,
            delay_jitter=1), {"conditional", "jitter", "drift"}),
        "condjit25": (WarehouseConfig(
            weeks=W, pipeline_delay=5, delay_fast=2,
            delay_fast_min=THR, delay_jitter=1),
            {"conditional", "jitter"}),
        "step35": (WarehouseConfig(
            weeks=W, pipeline_delay=3, delay_step_week=S,
            delay_step_to=5), {"drift"}),
        "drop30": (WarehouseConfig(weeks=W, pipeline_delay=3,
                                   drop_prob=0.3), {"leaky"}),
    }
    report = {"protocol": PROTOCOL, "args": vars(args), "seeds": {}}
    hit = {"fired": 0, "true": 0, "false": 0}
    for tseed in args.train_seeds:
        pol = order_probe_policy(random.Random(tseed))
        rows = {}
        for lab, (cfg, want) in cells.items():
            probe = collect_warehouse_records(
                args.probe_episodes, seed=tseed * 1000 + 9000,
                cfg=cfg, policy_fn=pol)
            out = classify_delivery(probe, thr=THR, split_week=S)
            got = set(out["flags"])
            hit["fired"] += len(want & got)
            hit["true"] += len(want)
            hit["false"] += len(got - want)
            rows[lab] = {"want": sorted(want), "class": out["class"],
                         "flags": out["flags"],
                         "recall": len(want & got) / len(want),
                         "false": sorted(got - want),
                         "detail": out["detail"]}
            print(f"[t{tseed} {lab}] want={sorted(want)} "
                  f"class={out['class']} "
                  f"false={sorted(got - want)}")
        report["seeds"][tseed] = rows
    report["hits"] = hit
    report["wall_seconds"] = time.time() - t0
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"saved {args.out} ({time.time()-t0:.0f}s) "
          f"recall={hit['fired']}/{hit['true']} "
          f"false={hit['false']}")


if __name__ == "__main__":
    main()
