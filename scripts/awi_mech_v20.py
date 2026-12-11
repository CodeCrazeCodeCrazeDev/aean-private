"""awi-mech-v20: broken conservation — delivery drops.

Every prior mechanism family preserves mass: an order lands
somewhere in [m+d, m+d+j]. Drops VIOLATE it — each booked order
lands w.p. 1-p, else never arrives. The window matcher scores
unmatched order+arrival mass; under drops the order-side residual
floor rises with p while arrival side still must match — leakage is
separable from lag-error. Repair: a (d,j,p) grid forgiving order
mass up to fraction p (arrival mass is never free).

Cells: drop10/drop30 (D=3, p in {.1,.3}), jit1 (D=3+j1, p=0 — must
not flag leakage), d3/d5 anchors. Seeds 30-32.
"""
import argparse
import json
import random
import time

import numpy as np

from awi.pipeline import (scan_delivery_window,
                          scan_delivery_window_leaky,
                          PipeLagJitter, PipeLagTransition,
                          RidgeWarehouse, PersistWarehouse,
                          to_arrived_bin, ARR_BIN)
from env.warehouse import (WarehouseConfig, collect_warehouse_records,
                           order_probe_policy)

PROTOCOL = "awi-mech-v20"
BASE_DELAY = 1


class PipeLagScaled:
    """Expected-value compose under drops: predicts (1-p)*O[w-d].
    Hypothesis: bin-miss favors the MODE (full mass, right 1-p of the
    time) over the mean — same finding as v7's mean-compose loss."""

    def __init__(self, d: int, keep: float):
        self.d, self.keep = d, keep

    def next_units(self, r, ctx=None):
        hist = (ctx or {}).get("ord_seq", r["ord_seq"])
        w = r["week"] + 1
        m = w - self.d
        return (self.keep * hist[m]
                if 0 <= m < len(hist) else 0.0)

    def next_bin(self, r, ctx=None):
        return to_arrived_bin(self.next_units(r, ctx))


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
    ap.add_argument("--out", default="data/awi_mech_v20.json")
    args = ap.parse_args()
    if args.smoke:
        args.train_seeds, args.eval_seeds = [30], [52000]
        args.train_episodes = args.eval_episodes = 4
        args.probe_episodes = 6

    W = args.weeks
    t0 = time.time()
    cfg_base = WarehouseConfig(weeks=W, pipeline_delay=BASE_DELAY)
    cells = {
        "drop10": WarehouseConfig(weeks=W, pipeline_delay=3,
                                  drop_prob=0.1),
        "drop30": WarehouseConfig(weeks=W, pipeline_delay=3,
                                  drop_prob=0.3),
        "jit1": WarehouseConfig(weeks=W, pipeline_delay=3,
                                delay_jitter=1),
        "d3": WarehouseConfig(weeks=W, pipeline_delay=3),
        "d5": WarehouseConfig(weeks=W, pipeline_delay=5),
    }
    report = {"protocol": PROTOCOL, "args": vars(args), "seeds": {}}

    for tseed in args.train_seeds:
        pol = order_probe_policy(random.Random(tseed))
        train = collect_warehouse_records(
            args.train_episodes, seed=tseed, cfg=cfg_base,
            policy_fn=pol)
        stale = RidgeWarehouse.fit(train)
        rows = {}
        for lab, cfg in cells.items():
            probe = collect_warehouse_records(
                args.probe_episodes, seed=tseed * 1000 + 9000,
                cfg=cfg, policy_fn=pol)
            prop, j_hat, _ = scan_delivery_window(probe)
            lprop, lj_hat, p_hat, _lgrid = scan_delivery_window_leaky(
                probe)
            det_d = prop.lag if prop.decided == "promote" else \
                BASE_DELAY
            arms = {
                "persist": PersistWarehouse(),
                "stale": stale,
                "pipe_win": PipeLagJitter.fit(probe, det_d, j_hat),
                "pipe_leaky": PipeLagJitter.fit(
                    probe,
                    lprop.lag if lprop.decided == "promote"
                    else BASE_DELAY, lj_hat),
                "pipe_scaled": PipeLagScaled(
                    lprop.lag if lprop.decided == "promote" else 3,
                    1.0 - p_hat),
                "pipe_oracle": PipeLagTransition.fit(probe, 3),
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
                "leaky": {"d": lprop.lag, "j": lj_hat, "p": p_hat,
                          "decided": lprop.decided, "err": lprop.err},
                "prediction": {
                    a: float(np.mean([eval_rows[s][a]
                                      for s in args.eval_seeds]))
                    for a in arms},
            }
            print(f"[t{tseed} {lab}] whole=({prop.lag},{j_hat})"
                  f"{prop.decided} leaky=({lprop.lag},{lj_hat},"
                  f"p={p_hat}){lprop.decided} "
                  f"win={rows[lab]['prediction']['pipe_win']:.3f} "
                  f"lk={rows[lab]['prediction']['pipe_leaky']:.3f} "
                  f"stale={rows[lab]['prediction']['stale']:.3f}")
        report["seeds"][tseed] = rows

    report["wall_seconds"] = time.time() - t0
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"saved {args.out} ({time.time()-t0:.0f}s)")


if __name__ == "__main__":
    main()
