"""awi-mech-v9: JOINT (d,j) WINDOW-ASSIGNMENT DETECTOR — the jitter-
invariant is 'every order lands once inside [m+d, m+d+j]', scored by
unmatched flow mass via greedy interval matching. Parsimony picks
the narrowest matching window (containment alone can't localize).

Stage 1 (regression): regenerate archived probe cells (v6: D{3,5}
j0 seeds50-52; v7: D3 j{0,1,2} seeds60-62; v8: D3 j{0,1,2,4} seeds
70-72 — same seeds/configs => same mechanism, different demand
realization) and rescan with the window detector. j=0 cells must
promote at (D,0); archived jittered cells must promote; delay-1
controls promote at lag 1; shuffled-orders control must not promote.

Stage 2 (fresh cells): D=3 x jitter {1,2,4,6} x seeds 80-82 —
pipe_det at detected (d_hat,j_hat), no oracle knowledge.

    PYTHONPATH=. python scripts/awi_mech_v9.py --smoke
    PYTHONPATH=. python scripts/awi_mech_v9.py --out data/awi_mech_v9.json
"""
import argparse
import json
import random
import time

import numpy as np
import torch
torch.set_num_threads(1)

from awi.pipeline import (scan_delivery_window, RidgeWarehouse,
                          PersistWarehouse, PipeLagTransition,
                          PipeLagJitter, validate_warehouse)
from env.warehouse import (WarehouseConfig, collect_warehouse_records,
                           order_probe_policy)

PROTOCOL = "awi-mech-v9"
BASE_DELAY = 1
DELAY = 3
W = 26


def _probe(tseed, D, J, eps=10, weeks=W):
    pol = order_probe_policy(random.Random(tseed))
    return collect_warehouse_records(
        eps, seed=tseed * 1000 + 9000,
        cfg=WarehouseConfig(weeks=weeks, pipeline_delay=D,
                            delay_jitter=J),
        policy_fn=pol)


def eval_arrived(arms, records):
    out = {}
    tgt = [r for r in records if r.get("next_arrived") is not None]
    for name in arms:
        miss = []
        for r in tgt:
            ctx = {"ord_seq": r["ord_seq"]}
            real = RidgeWarehouse.to_bin(r["next_arrived"])
            miss.append(float(arms[name].next_bin(r, ctx) != real))
        out[name] = float(np.mean(miss)) if miss else float("nan")
    return out


def regression_cells():
    """(label, tseed, D, J) for archived probe cells."""
    cells = []
    for ts in (50, 51, 52):                      # v6: j=0
        for D in (3, 5):
            cells.append((f"v6_t{ts}_d{D}", ts, D, 0))
    for ts in (60, 61, 62):                      # v7: D3 j{0,1,2}
        for J in (0, 1, 2):
            cells.append((f"v7_t{ts}_j{J}", ts, 3, J))
    for ts in (70, 71, 72):                      # v8: D3 j{0,1,2,4}
        for J in (0, 1, 2, 4):
            cells.append((f"v8_t{ts}_j{J}", ts, 3, J))
    return cells


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--train-seeds", type=int, nargs="+",
                    default=[80, 81, 82])
    ap.add_argument("--eval-seeds", type=int, nargs="+",
                    default=[56000, 56001, 56002, 56003])
    ap.add_argument("--train-episodes", type=int, default=24)
    ap.add_argument("--eval-episodes", type=int, default=16)
    ap.add_argument("--probe-episodes", type=int, default=10)
    ap.add_argument("--jitters", type=int, nargs="+",
                    default=[1, 2, 4, 6])
    ap.add_argument("--out", default="data/awi_mech_v9.json")
    args = ap.parse_args()
    if args.smoke:
        args.train_seeds, args.eval_seeds = [80], [56000]
        args.train_episodes = args.eval_episodes = 4
        args.probe_episodes = 3
        args.jitters = [2]

    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args),
              "regression": {}, "seeds": {}}

    # ---- Stage 1: regression on regenerated archived cells ----
    rows = []
    for lab, ts, D, J in regression_cells():
        prop, j_hat, _ = scan_delivery_window(_probe(ts, D, J))
        rows.append({"cell": lab, "D": D, "j": J,
                     "decided": prop.decided, "d_hat": prop.lag,
                     "j_hat": j_hat, "resid": prop.err,
                     "mis": prop.runner_up_err,
                     "exact": bool(prop.lag == D and j_hat == J)})
        print(f"[reg {lab}] {prop.decided} d={prop.lag} j={j_hat} "
              f"(true {D},{J}) resid={prop.err:.3f}", flush=True)
    j0_ok = all(r["decided"] == "promote" and r["d_hat"] == r["D"]
                and r["j_hat"] == 0 for r in rows if r["j"] == 0)
    jit = [r for r in rows if r["j"] > 0]
    jit_prom = sum(r["decided"] == "promote" for r in jit)
    jit_exact = sum(r["exact"] for r in jit)
    report["regression"] = {"cells": len(rows), "j0_clean": j0_ok,
                            "jittered_promoted": f"{jit_prom}/{len(jit)}",
                            "jittered_exact": f"{jit_exact}/{len(jit)}",
                            "rows": rows}
    print(f"[regression] j0 clean={j0_ok}; jittered promote "
          f"{jit_prom}/{len(jit)} exact {jit_exact}/{len(jit)}",
          flush=True)

    # delay-1 control
    for ts in (80, 81):
        prop, j_hat, _ = scan_delivery_window(_probe(ts, BASE_DELAY, 0))
        report["regression"].setdefault("delay1_controls", []).append(
            {"seed": ts, "decided": prop.decided, "d_hat": prop.lag})
        print(f"[control d1 s{ts}] {prop.decided} lag={prop.lag}",
              flush=True)

    # shuffled-orders specificity control
    src = _probe(90, DELAY, 0)
    eps, cur = [], []
    for r in src:
        if r["week"] == 0 and cur:
            eps.append(cur)
            cur = []
        cur.append(r)
    eps.append(cur)
    shuffled = []
    sr = random.Random(91)
    for ep in eps:
        orders = [x["ordered"] for x in ep]
        perm = list(orders)
        sr.shuffle(perm)
        for x, o in zip(ep, perm):
            x = dict(x); x["ordered"] = o
            shuffled.append(x)
    sprop, _, _ = scan_delivery_window(shuffled)
    report["regression"]["shuffled_control"] = {
        "decided": sprop.decided, "resid": sprop.err}
    print(f"[control shuffled] decided={sprop.decided} "
          f"resid={sprop.err:.3f} (must not promote)", flush=True)

    # ---- Stage 2: fresh cells ----
    for tseed in args.train_seeds:
        pol = order_probe_policy(random.Random(tseed))
        train = collect_warehouse_records(
            args.train_episodes, seed=tseed,
            cfg=WarehouseConfig(weeks=W, pipeline_delay=BASE_DELAY),
            policy_fn=pol)
        stale = RidgeWarehouse.fit(train)
        cells = {}
        for J in args.jitters:
            lab = f"j{J}"
            cfgJ = WarehouseConfig(weeks=W, pipeline_delay=DELAY,
                                   delay_jitter=J)
            probe = collect_warehouse_records(
                args.probe_episodes, seed=tseed * 1000 + 9000,
                cfg=cfgJ, policy_fn=pol)
            prop, j_hat, _ = scan_delivery_window(probe)
            detected = prop.decided in ("promote", "defer")
            d_hat = prop.lag if detected else BASE_DELAY
            j_use = j_hat if detected else 0
            arms = {
                "persist": PersistWarehouse(),
                "stale": stale,
                "retrain_plain": RidgeWarehouse.fit(probe),
                "pooled": RidgeWarehouse.fit(train + probe),
                "pipe_det": PipeLagJitter.fit(probe, d_hat, j_use),
                "pipe_oracle": PipeLagTransition.fit(probe, DELAY),
                "pipe_jit": PipeLagJitter.fit(probe, DELAY, J),
                "pipe_wrong": PipeLagTransition.fit(probe, BASE_DELAY),
            }
            eval_rows = {}
            for eseed in args.eval_seeds:
                recs = collect_warehouse_records(
                    args.eval_episodes, seed=eseed, cfg=cfgJ,
                    policy_fn=pol)
                eval_rows[eseed] = eval_arrived(arms, recs)
            holdout = collect_warehouse_records(
                args.eval_episodes, seed=args.eval_seeds[0] + 777,
                cfg=cfgJ, policy_fn=pol)
            gate = validate_warehouse(
                stale, arms["pipe_det"], holdout,
                ctx=lambda r: {"ord_seq": r["ord_seq"]})
            cells[lab] = {
                "jitter": J,
                "detect": {"d_hat": prop.lag, "j_hat": j_hat,
                           "decided": prop.decided,
                           "resid": prop.err, "mis": prop.runner_up_err,
                           "exact": bool(prop.lag == DELAY
                                         and j_hat == J),
                           "scores": prop.scores},
                "validate": gate,
                "prediction": {a: [float(np.mean([eval_rows[s][a]
                                                  for s in
                                                  args.eval_seeds])),
                                   float(np.std([eval_rows[s][a]
                                                 for s in
                                                 args.eval_seeds]))]
                               for a in arms},
            }
            print(f"[t{tseed} {lab}] ({prop.lag},{j_hat})"
                  f"({prop.decided}, resid={prop.err:.3f}) "
                  f"valid={gate['promote']} "
                  f"det={cells[lab]['prediction']['pipe_det'][0]:.3f} "
                  f"stl={cells[lab]['prediction']['stale'][0]:.3f} "
                  f"orc={cells[lab]['prediction']['pipe_jit'][0]:.3f}",
                  flush=True)
        report["seeds"][tseed] = cells

    report["wall_seconds"] = time.time() - t0
    if args.out:
        with open(args.out, "w") as f:
            json.dump(report, f, indent=2, default=float)
        print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
