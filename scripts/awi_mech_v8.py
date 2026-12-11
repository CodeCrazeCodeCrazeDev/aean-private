"""awi-mech-v8: REPAIRED DETECTION GATE — relative-dip promotion +
jitter-support estimation, regression-checked on archived v6/v7
scan scores before fresh collection.

Stage 1 (offline regression): apply relaxed_gate to the score dicts
stored in data/awi_mech_v6.json and data/awi_mech_v7.json; verify
(a) j=0 cells still promote at argmin==D; (b) delay-1 controls still
promote at lag 1 (regenerated deterministically); (c) jittered
argmins localize in support [D, D+j]. A shuffled-`ordered` control
must REJECT (specificity).

Stage 2 (fresh cells): D=3 x jitter {0,1,2,4} x 3 seeds — full
lifecycle with NO oracle knowledge: pipe_det uses (d_hat, j_hat)
from scan_delivery_lag_relaxed; pipe_jit uses oracle (D,j).

    PYTHONPATH=. python scripts/awi_mech_v8.py --smoke
    PYTHONPATH=. python scripts/awi_mech_v8.py --out data/awi_mech_v8.json
"""
import argparse
import json
import random
import time

import numpy as np
import torch
torch.set_num_threads(1)

from awi.pipeline import (scan_delivery_lag, scan_delivery_lag_relaxed,
                          relaxed_gate, RidgeWarehouse, PersistWarehouse,
                          PipeLagTransition, PipeLagJitter,
                          validate_warehouse)
from env.warehouse import (WarehouseConfig, collect_warehouse_records,
                           order_probe_policy)

PROTOCOL = "awi-mech-v8"
BASE_DELAY = 1
DELAY = 3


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


def regression_on_archives(paths):
    """Relaxed gate on archived score dicts. Returns per-cell verdicts."""
    rows = []
    for path, dmap in paths:
        try:
            rep = json.load(open(path))
        except FileNotFoundError:
            continue
        for ts, cells in rep.get("seeds", {}).items():
            for lab, c in cells.items():
                scores = {int(k): v for k, v
                          in c["detect"]["scores"].items()}
                decided, d_star, ratio, j_hat = relaxed_gate(scores)
                D, J = dmap(lab)
                rows.append({
                    "src": path.split("/")[-1], "seed": ts, "cell": lab,
                    "D": D, "j": J, "argmin": d_star,
                    "decided": decided, "dip_ratio": round(ratio, 3),
                    "j_hat": j_hat, "argmin_in_support":
                        bool(D <= d_star <= D + J)})
    return rows


def check_regressions(rows):
    ok = True
    detail = []
    for r in rows:
        if r["j"] == 0:
            good = (r["decided"] == "promote" and r["argmin"] == r["D"])
            detail.append(f"j0 {r['seed']} {r['cell']}: {r['decided']} "
                          f"lag={r['argmin']} -> {'OK' if good else 'FLIP'}")
            ok &= good
    return ok, detail


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--weeks", type=int, default=26)
    ap.add_argument("--train-seeds", type=int, nargs="+",
                    default=[70, 71, 72])
    ap.add_argument("--eval-seeds", type=int, nargs="+",
                    default=[55000, 55001, 55002, 55003])
    ap.add_argument("--train-episodes", type=int, default=24)
    ap.add_argument("--eval-episodes", type=int, default=16)
    ap.add_argument("--probe-episodes", type=int, default=10)
    ap.add_argument("--delay", type=int, default=DELAY)
    ap.add_argument("--jitters", type=int, nargs="+",
                    default=[0, 1, 2, 4])
    ap.add_argument("--out", default="data/awi_mech_v8.json")
    args = ap.parse_args()
    if args.smoke:
        args.train_seeds, args.eval_seeds = [70], [55000]
        args.train_episodes = args.eval_episodes = 4
        args.probe_episodes = 3
        args.jitters = [0, 2]

    W, D = args.weeks, args.delay
    t0 = time.time()
    cfg_base = WarehouseConfig(weeks=W, pipeline_delay=BASE_DELAY,
                               delay_jitter=0)
    report = {"protocol": PROTOCOL, "args": vars(args),
              "regression": {}, "seeds": {}}

    # ---- Stage 1: offline regression on archived scores ----
    rows = regression_on_archives([
        ("data/awi_mech_v6.json",
         lambda lab: (int(lab[1:]), 0)),
        ("data/awi_mech_v7.json",
         lambda lab: (DELAY, int(lab[1:])))])
    reg_ok, reg_detail = check_regressions(rows)
    jit_rows = [r for r in rows if r["j"] > 0]
    loc = sum(r["argmin_in_support"] and r["decided"] != "reject"
              for r in jit_rows)
    report["regression"] = {
        "archived_cells": len(rows), "j0_ok": reg_ok,
        "detail": reg_detail,
        "jittered_localized": f"{loc}/{len(jit_rows)}",
        "rows": rows}
    print(f"[regression] j0 flips clean={reg_ok}; "
          f"jittered localized+nonreject={loc}/{len(jit_rows)}",
          flush=True)

    # specificity control: shuffle `ordered` within episodes -> dip dies
    pol = order_probe_policy(random.Random(90))
    shuf_src = collect_warehouse_records(
        8, seed=90, cfg=WarehouseConfig(weeks=W, pipeline_delay=D),
        policy_fn=pol)
    eps, cur = [], []
    for r in shuf_src:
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
            x = dict(x)
            x["ordered"] = o
            shuffled.append(x)
    shuf_prop, _ = scan_delivery_lag_relaxed(shuffled)
    report["regression"]["shuffled_control"] = {
        "decided": shuf_prop.decided, "lag": shuf_prop.lag,
        "dip_ratio": round(shuf_prop.runner_up_err, 3)}
    print(f"[control] shuffled-orders decided={shuf_prop.decided} "
          f"(must be reject)", flush=True)

    # ---- Stage 2: fresh cells, full lifecycle, no oracle knowledge ----
    for tseed in args.train_seeds:
        pol = order_probe_policy(random.Random(tseed))
        train = collect_warehouse_records(
            args.train_episodes, seed=tseed, cfg=cfg_base,
            policy_fn=pol)
        stale = RidgeWarehouse.fit(train)
        cells = {}
        for J in args.jitters:
            lab = f"j{J}"
            cfgJ = WarehouseConfig(weeks=W, pipeline_delay=D,
                                   delay_jitter=J)
            probe = collect_warehouse_records(
                args.probe_episodes, seed=tseed * 1000 + 9000,
                cfg=cfgJ, policy_fn=pol)
            prop, j_hat = scan_delivery_lag_relaxed(probe)
            in_support = D <= prop.lag <= D + J
            detected = prop.decided in ("promote", "defer")
            d_hat = prop.lag if detected else BASE_DELAY
            j_use = j_hat if detected else 0
            arms = {
                "persist": PersistWarehouse(),
                "stale": stale,
                "retrain_plain": RidgeWarehouse.fit(probe),
                "pooled": RidgeWarehouse.fit(train + probe),
                "pipe_det": PipeLagJitter.fit(probe, d_hat, j_use),
                "pipe_oracle": PipeLagTransition.fit(probe, D),
                "pipe_jit": PipeLagJitter.fit(probe, D, J),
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
                "detect": {"lag": prop.lag, "decided": prop.decided,
                           "dip_ratio": prop.runner_up_err,
                           "j_hat": j_hat, "j_true": J,
                           "in_support": in_support,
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
            print(f"[t{tseed} {lab}] lag={prop.lag}"
                  f"({prop.decided}, dip={prop.runner_up_err:.2f},"
                  f" j_hat={j_hat} vs {J}) valid={gate['promote']} "
                  f"arr_miss det={cells[lab]['prediction']['pipe_det'][0]:.3f} "
                  f"stl={cells[lab]['prediction']['stale'][0]:.3f} "
                  f"jit_orc={cells[lab]['prediction']['pipe_jit'][0]:.3f}",
                  flush=True)
        report["seeds"][tseed] = cells

    report["wall_seconds"] = time.time() - t0
    if args.out:
        with open(args.out, "w") as f:
            json.dump(report, f, indent=2, default=float)
        print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
