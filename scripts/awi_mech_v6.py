"""awi-mech-v6: ENVIRONMENT B — cross-domain replication of the
detect->validate->compose lifecycle on a NEW dynamical system
(env/warehouse.py: physical inventory, hidden inbound pipeline lag).
Same conservation-identity fingerprint class as family-1 settle
delay in a different ontology — the E8 precondition test.

Cells: D in {3,5} pipeline_delay vs forced base D=1. Arms: persist,
stale, retrain_plain, pooled, pipe_det (PipeLagTransition at detected
lag), pipe_oracle (true D), pipe_wrong (lag=1 misread — mismatch).

Endpoints: scan lag recovery; held-out next-arrived bin-miss (the
pipeline's load-bearing surface — arrived_{t+1} is hidden at decision
time); validate_warehouse TEST gate; reorder-policy decision eval
(stockout rate + reward) on paired env seeds.

    PYTHONPATH=. python scripts/awi_mech_v6.py --smoke
    PYTHONPATH=. python scripts/awi_mech_v6.py --out data/awi_mech_v6.json
"""
import argparse
import json
import random
import time

import numpy as np
import torch
torch.set_num_threads(1)

from awi.pipeline import (scan_delivery_lag, RidgeWarehouse,
                          PersistWarehouse, PipeLagTransition,
                          validate_warehouse)
from env.warehouse import (WarehouseConfig, WarehouseEnv,
                           collect_warehouse_records,
                           order_probe_policy)

PROTOCOL = "awi-mech-v6"
BASE_DELAY = 1
B = RidgeWarehouse.B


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


def decision_eval_wh(arms, seeds, weeks, delay, target=70.0):
    """Reorder-to-target policy: order = target - on_hand -
    predicted next-week inbound. Paired env seeds; metrics =
    stockout rate + reward. `naive` ignores in-transit entirely."""
    res = {}
    for name, arm in arms.items():
        lost_rate, rewards = [], []
        for s in seeds:
            env = WarehouseEnv(WarehouseConfig(
                weeks=weeks, pipeline_delay=delay, seed=s))
            env.reset()
            ord_hist = []
            tot = 0.0
            for t in range(weeks):
                o = env.obs()
                if name == "naive":
                    inbound = 0.0
                else:
                    rec = {"week": t, "on_hand": o["on_hand"],
                           "sales": o["sales"], "demand": o["demand"],
                           "ordered": o["ordered"],
                           "arrived": o["arrived"],
                           "ord_seq": ord_hist}
                    inbound = arm.next_units(
                        rec, {"ord_seq": ord_hist})
                order = max(0.0, target - o["on_hand"] - inbound)
                _, r, done, _ = env.step(order)
                ord_hist.append(order)
                tot += r
            lost_rate.append(
                sum(1 for x in env.trajectory if x["lost"] > 0)
                / max(1, len(env.trajectory)))
            rewards.append(tot)
        res[name] = {"reward_mean": float(np.mean(rewards)),
                     "reward_sem": float(np.std(rewards)
                                         / max(1, len(seeds)) ** .5),
                     "stockout_rate": float(np.mean(lost_rate))}
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--weeks", type=int, default=26)
    ap.add_argument("--train-seeds", type=int, nargs="+",
                    default=[50, 51, 52])
    ap.add_argument("--eval-seeds", type=int, nargs="+",
                    default=[53000, 53001, 53002, 53003])
    ap.add_argument("--decision-seeds", type=int, nargs="+",
                    default=[63000, 63001, 63002, 63003])
    ap.add_argument("--train-episodes", type=int, default=24)
    ap.add_argument("--eval-episodes", type=int, default=16)
    ap.add_argument("--decision-episodes", type=int, default=8)
    ap.add_argument("--probe-episodes", type=int, default=10)
    ap.add_argument("--delays", type=int, nargs="+", default=[3, 5])
    ap.add_argument("--out", default="data/awi_mech_v6.json")
    args = ap.parse_args()
    if args.smoke:
        args.train_seeds, args.eval_seeds = [50], [53000]
        args.decision_seeds = [63000]
        args.train_episodes = args.eval_episodes = 4
        args.decision_episodes, args.probe_episodes = 4, 3
        args.delays = [3]

    W = args.weeks
    t0 = time.time()
    cfg_base = WarehouseConfig(weeks=W, pipeline_delay=BASE_DELAY)
    report = {"protocol": PROTOCOL, "args": vars(args), "seeds": {}}
    d_rng = random.Random(11)

    for tseed in args.train_seeds:
        pol = order_probe_policy(random.Random(tseed))
        train = collect_warehouse_records(
            args.train_episodes, seed=tseed, cfg=cfg_base,
            policy_fn=pol)
        stale = RidgeWarehouse.fit(train)
        cells = {}
        for D in args.delays:
            lab = f"d{D}"
            cfgD = WarehouseConfig(weeks=W, pipeline_delay=D)
            probe = collect_warehouse_records(
                args.probe_episodes, seed=tseed * 1000 + 9000,
                cfg=cfgD, policy_fn=pol)
            prop = scan_delivery_lag(probe)
            # specificity: settle identity must NOT fire on this data
            # (economy record schema — cross-fire impossible by type,
            #  so instead control on delay-1 warehouse data below)
            # on reject the detected-lag compose falls back to the
            # base delay (= pipe_wrong); the TEST gate decides promote
            det_lag = (prop.lag if prop.decided == "promote"
                       else BASE_DELAY)
            arms = {
                "persist": PersistWarehouse(),
                "stale": stale,
                "retrain_plain": RidgeWarehouse.fit(probe),
                "pooled": RidgeWarehouse.fit(train + probe),
                "pipe_det": PipeLagTransition.fit(probe, det_lag),
                "pipe_oracle": PipeLagTransition.fit(probe, D),
                "pipe_wrong": PipeLagTransition.fit(probe, BASE_DELAY),
            }
            eval_rows = {}
            for eseed in args.eval_seeds:
                recs = collect_warehouse_records(
                    args.eval_episodes, seed=eseed, cfg=cfgD,
                    policy_fn=pol)
                eval_rows[eseed] = eval_arrived(arms, recs)
            holdout = collect_warehouse_records(
                args.eval_episodes, seed=args.eval_seeds[0] + 777,
                cfg=cfgD, policy_fn=pol)
            gate = validate_warehouse(
                stale, arms["pipe_det"], holdout,
                ctx=lambda r: {"ord_seq": r["ord_seq"]})
            dec = decision_eval_wh(
                dict(arms, naive=None), args.decision_seeds, W, D)
            ctrl = scan_delivery_lag(
                collect_warehouse_records(
                    args.eval_episodes, seed=88888 + tseed,
                    cfg=cfg_base, policy_fn=pol))
            cells[lab] = {
                "delay": D,
                "detect": {"lag": prop.lag, "decided": prop.decided,
                           "err": prop.err, "err0": prop.err0,
                           "scores": prop.scores},
                "validate": gate,
                "prediction": {a: [float(np.mean([eval_rows[s][a]
                                                  for s in
                                                  args.eval_seeds])),
                                   float(np.std([eval_rows[s][a]
                                                 for s in
                                                 args.eval_seeds]))]
                               for a in arms},
                "decision": dec,
                "control": {"lag": ctrl.lag, "decided": ctrl.decided},
            }
            print(f"[t{tseed} {lab}] lag={prop.lag}"
                  f"({prop.decided}, err={prop.err:.2f}) "
                  f"valid={gate['promote']} "
                  f"arr_miss det={cells[lab]['prediction']['pipe_det'][0]:.3f} "
                  f"stl={cells[lab]['prediction']['stale'][0]:.3f} "
                  f"orc={cells[lab]['prediction']['pipe_oracle'][0]:.3f}",
                  flush=True)
        report["seeds"][tseed] = cells

    report["wall_seconds"] = time.time() - t0
    if args.out:
        with open(args.out, "w") as f:
            json.dump(report, f, indent=2, default=float)
        print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
