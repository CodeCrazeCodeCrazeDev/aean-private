"""awi-mech-v2: confirmation of the awi-mech-v1 amended protocol on
UNTOUCHED seeds, plus sweeps. Protocol: docs/awi/10 amendment B.

Cells
-----
delay sweep     D in {2,3,4,6} at probe=10 (D=3 = replication cell,
                fresh seeds — v1 used tseeds {0,1,2}/eval {10000+})
probe sweep     probe_episodes in {4,10,20} at D=3 (structure-vs-data
                crossover for retrain_plain/constructed_feat/gru)
substrates      citizens64 / tom2 at D=3, probe=10 (does construction
                survive when demand is micro-generated?)

Seeds (untouched): train {10,11,12}, eval {30000..30003},
decision {40000..40003}.

Arms: v1 set + gru_probe / gru_pooled (memory-capable learned baseline,
same evidence budget). GRU runs prediction everywhere and enters
decision/safety suites only where --gru-decide cells apply (cost).

    PYTHONPATH=. python scripts/awi_mech_v2.py --smoke
    PYTHONPATH=. python scripts/awi_mech_v2.py --out data/awi_mech_v2.json
"""
import argparse
import json
import random
import time

import numpy as np
import torch
torch.set_num_threads(1)

from awi.collect import collect_records, as_pairs
from awi.constructor import (scan_settle_lag, ConstructedTransition,
                             LagFeatureRidge)
from awi.gru import GRUTransition
from awi.harness import (eval_prediction, decision_eval, safety_eval,
                         predict_arm, ci)
from belief.forecaster import PersistTransition, RidgeTransition
from env.economy import EconomyConfig
from env.generation import sample_axes

PROTOCOL = "awi-mech-v2"
SUBSTRATES = {"aggregate": {},
              "citizens": {"citizen_population": 64},
              "tom": {"tom_competitors": 2}}


def build_arms(train, probe, stale, D, gru_steps, gru_seed, gru_hid=64):
    prop = scan_settle_lag(probe)
    arms = {
        "persist": PersistTransition(),
        "stale": stale,
        "retrain_plain": RidgeTransition.fit(as_pairs(probe)),
        "pooled": RidgeTransition.fit(as_pairs(train + probe)),
        "constructed": ConstructedTransition(
            stale, prop.lag if prop.decided == "promote" else 0),
        "constructed_feat": LagFeatureRidge.fit(probe, as_pairs(probe)),
        "oracle": ConstructedTransition(stale, D),
    }
    if gru_steps > 0:
        arms["gru_probe"] = GRUTransition.fit(probe, steps=gru_steps,
                                             hid=gru_hid, seed=gru_seed)
        arms["gru_pooled"] = GRUTransition.fit(train + probe,
                                               steps=gru_steps,
                                               hid=gru_hid,
                                               seed=gru_seed + 1)
    return prop, arms


def run_cell(label, tseed, train, stale, D, probe_eps, substrate,
             args, d_rng):
    cfg_extra = SUBSTRATES[substrate]
    cfgD = EconomyConfig(horizon_months=args.horizon,
                         settle_delay_months=D, **cfg_extra)
    probe = collect_records(probe_eps, seed=tseed * 1000 + 6000,
                            horizon=args.horizon, cfg=cfgD)
    prop, arms = build_arms(train, probe, stale, D,
                            args.gru_steps if label in args.gru_cells
                            else 0, tseed, args.gru_hid)

    eval_rows, det_robust = {}, []
    for eseed in args.eval_seeds:
        recs = collect_records(args.eval_episodes, seed=eseed,
                               horizon=args.horizon, cfg=cfgD)
        eval_rows[eseed] = eval_prediction(arms, recs)
        pr2 = scan_settle_lag(
            collect_records(probe_eps, seed=eseed + 77,
                            horizon=args.horizon, cfg=cfgD))
        det_robust.append(pr2.lag)

    axes_seeds = [(sample_axes(d_rng), es * 1000 + i)
                  for es in args.decision_seeds
                  for i in range(args.decision_episodes)]
    dec_arms = (arms if label in args.gru_cells
                else {k: v for k, v in arms.items()
                      if not k.startswith("gru")})
    dec_gate = decision_eval({"rules": None, **dec_arms}, axes_seeds,
                             args.horizon, D, kind="gate",
                             cfg_extra=cfg_extra)
    dec_head = decision_eval({"rules": None, **dec_arms}, axes_seeds,
                             args.horizon, D, kind="headroom",
                             cfg_extra=cfg_extra)

    safety_rows = {}
    for eseed in args.eval_seeds:
        srecs = collect_records(args.eval_episodes, seed=eseed + 555,
                                horizon=args.horizon, cfg=cfgD,
                                capture_spends=True)
        safety_rows[eseed] = safety_eval(dec_arms, srecs, args.horizon,
                                         D, cfg_extra=cfg_extra)

    ctrl = collect_records(args.eval_episodes, seed=99999 + tseed,
                           horizon=args.horizon,
                           cfg=EconomyConfig(horizon_months=args.horizon,
                                             **cfg_extra))
    prop_ctrl = scan_settle_lag(ctrl)

    arms0 = eval_rows[args.eval_seeds[0]]
    cell = {
        "label": label, "delay": D, "probe_eps": probe_eps,
        "substrate": substrate,
        "adapt": {"lag": prop.lag, "decided": prop.decided,
                  "err0": prop.err0, "err": prop.err},
        "detect_robust": det_robust,
        "prediction": {a: ci([eval_rows[s][a]["cash_miss"]
                              for s in args.eval_seeds])
                       for a in arms0},
        "prediction_mae": {a: ci([eval_rows[s][a]["cash_mae"]
                                  for s in args.eval_seeds])
                           for a in arms0},
        "safety": safety_rows,
        "decision_gate": {k: {kk: vv for kk, vv in v.items()
                              if kk != "rewards"}
                          for k, v in dec_gate.items()},
        "decision_headroom": {k: {kk: vv for kk, vv in v.items()
                                  if kk != "rewards"}
                              for k, v in dec_head.items()},
        "control": {"lag": prop_ctrl.lag, "decided": prop_ctrl.decided},
    }
    return cell


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--train-seeds", type=int, nargs="+",
                    default=[10, 11, 12])
    ap.add_argument("--eval-seeds", type=int, nargs="+",
                    default=[30000, 30001, 30002, 30003])
    ap.add_argument("--decision-seeds", type=int, nargs="+",
                    default=[40000, 40001, 40002, 40003])
    ap.add_argument("--train-episodes", type=int, default=24)
    ap.add_argument("--eval-episodes", type=int, default=16)
    ap.add_argument("--decision-episodes", type=int, default=8)
    ap.add_argument("--delays", type=int, nargs="+", default=[2, 3, 4, 6])
    ap.add_argument("--probes", type=int, nargs="+", default=[4, 10, 20])
    ap.add_argument("--gru-steps", type=int, default=150)
    ap.add_argument("--gru-hid", type=int, default=64)
    ap.add_argument("--substrates", nargs="*",
                    default=["citizens", "tom"])
    ap.add_argument("--protocol", default=PROTOCOL)
    ap.add_argument("--out", default="data/awi_mech_v2.json")
    args = ap.parse_args()
    if args.smoke:
        args.train_seeds, args.eval_seeds = [10], [30000]
        args.decision_seeds = [40000]
        args.train_episodes, args.eval_episodes = 4, 6
        args.decision_episodes = 4
        args.delays, args.probes = [3], [4]
        args.gru_steps = 30

    t0 = time.time()
    cfg0 = EconomyConfig(horizon_months=args.horizon)
    # cells carrying GRU arms incl. decision/safety: all probe>=10 delay
    # cells + the probe-sweep's largest cell + substrates
    gru_cells = {f"d{D}_p{P}" for D in args.delays for P in args.probes
                 if P >= 10}
    gru_cells |= {f"d3_p{max(args.probes)}"}
    gru_cells |= set(args.substrates)
    args.gru_cells = gru_cells

    report = {"protocol": args.protocol,
              "args": {k: v for k, v in vars(args).items()
                       if isinstance(v, (int, float, str, bool, list))},
              "gru_cells": sorted(gru_cells), "seeds": {}}
    for tseed in args.train_seeds:
        train = collect_records(args.train_episodes, seed=tseed,
                                horizon=args.horizon, cfg=cfg0)
        stale = RidgeTransition.fit(as_pairs(train))
        d_rng = random.Random(7 + tseed)
        cells = {}
        for D in args.delays:
            for P in args.probes:
                lab = f"d{D}_p{P}"
                cells[lab] = run_cell(lab, tseed, train, stale, D, P,
                                      "aggregate", args, d_rng)
                print(f"[t{tseed} {lab}] lag={cells[lab]['adapt']['lag']} "
                      f"{cells[lab]['adapt']['decided']} "
                      f"con={cells[lab]['prediction']['constructed'][0]:.3f} "
                      f"stl={cells[lab]['prediction']['stale'][0]:.3f} "
                      f"pool={cells[lab]['prediction']['pooled'][0]:.3f}")
        for sub in args.substrates:
            cells[sub] = run_cell(sub, tseed, train, stale, 3, 10, sub,
                                  args, d_rng)
            print(f"[t{tseed} {sub}] lag={cells[sub]['adapt']['lag']} "
                  f"{cells[sub]['adapt']['decided']} "
                  f"con={cells[sub]['prediction']['constructed'][0]:.3f} "
                  f"stl={cells[sub]['prediction']['stale'][0]:.3f}")
        report["seeds"][tseed] = cells

    report["wall_seconds"] = time.time() - t0
    if args.out:
        with open(args.out, "w") as f:
            json.dump(report, f, indent=2, default=float)
        print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
