"""awi-mech-v3: second mechanism family (price latency — statistical
signature, no conservation identity) + confidence-gated promotion.

Cells: L in {2,3} price_latency at probe=10; settle-scan specificity
control (must NOT fire); latency=0 control (must reject).

Arms: persist, stale, retrain_plain, pooled, plag_det (PriceLagRidge at
detected lag), plag_all (all lags), plag_oracle (true lag),
settle_wrong (mechanism-mismatch control).

Fields tracked: revenue(6), customers(12), cash(0), mean.

    PYTHONPATH=. python scripts/awi_mech_v3.py --smoke
    PYTHONPATH=. python scripts/awi_mech_v3.py --out data/awi_mech_v3.json
"""
import argparse
import json
import random
import time

import numpy as np
import torch
torch.set_num_threads(1)

from awi.collect import collect_records, as_pairs, price_probe_policy
from awi.constructor import (scan_settle_lag, scan_price_latency,
                             ConstructedTransition, PriceLagRidge)
from awi.harness import (eval_prediction, decision_eval, safety_eval,
                         predict_arm, make_ctx, real_bins, ci)
from belief.forecaster import PersistTransition, RidgeTransition
from env.economy import EconomyConfig
from env.generation import sample_axes

PROTOCOL = "awi-mech-v3"
FIELDS = {"cash": 0, "revenue": 6, "customers": 12}


def eval_fields(arms, records):
    out = {}
    for name in arms:
        miss = {k: [] for k in FIELDS}
        mf = []
        for r in records:
            nb = predict_arm(name, arms, r["obs"], r["action"],
                             r["params"], make_ctx(r))
            real = real_bins(r)
            for k, f in FIELDS.items():
                miss[k].append(float(nb[f] != real[f]))
            mf.append((nb != real).mean())
        out[name] = {k: float(np.mean(v)) for k, v in miss.items()}
        out[name]["field_miss"] = float(np.mean(mf))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--train-seeds", type=int, nargs="+",
                    default=[20, 21, 22])
    ap.add_argument("--eval-seeds", type=int, nargs="+",
                    default=[50000, 50001, 50002, 50003])
    ap.add_argument("--decision-seeds", type=int, nargs="+",
                    default=[60000, 60001, 60002, 60003])
    ap.add_argument("--train-episodes", type=int, default=24)
    ap.add_argument("--eval-episodes", type=int, default=16)
    ap.add_argument("--decision-episodes", type=int, default=8)
    ap.add_argument("--probe-episodes", type=int, default=10)
    ap.add_argument("--latencies", type=int, nargs="+", default=[2, 3])
    ap.add_argument("--out", default="data/awi_mech_v3.json")
    args = ap.parse_args()
    if args.smoke:
        args.train_seeds, args.eval_seeds = [20], [50000]
        args.decision_seeds = [60000]
        args.train_episodes = args.eval_episodes = 4
        args.decision_episodes, args.probe_episodes = 4, 3
        args.latencies = [2]

    H = args.horizon
    t0 = time.time()
    cfg0 = EconomyConfig(horizon_months=H)
    report = {"protocol": PROTOCOL, "args": vars(args), "seeds": {}}

    for tseed in args.train_seeds:
        # one collection policy everywhere: the only diff across cells
        # is the mechanism itself — coverage, not confounded behavior
        pol = lambda: price_probe_policy(random.Random(tseed))
        train = collect_records(args.train_episodes, seed=tseed,
                                horizon=H, cfg=cfg0, policy_fn=pol())
        stale = RidgeTransition.fit(as_pairs(train))
        d_rng = random.Random(11 + tseed)
        cells = {}
        for L in args.latencies:
            lab = f"l{L}"
            cfgL = EconomyConfig(horizon_months=H,
                                 price_latency_months=L)
            probe = collect_records(args.probe_episodes,
                                    seed=tseed * 1000 + 7000,
                                    horizon=H, cfg=cfgL,
                                    policy_fn=pol())
            prop_p = scan_price_latency(probe)
            prop_s = scan_settle_lag(probe)   # specificity: must NOT fire
            plag = prop_p.lag if prop_p.decided == "promote" else 0
            arms = {
                "persist": PersistTransition(),
                "stale": stale,
                "retrain_plain": RidgeTransition.fit(as_pairs(probe)),
                "pooled": RidgeTransition.fit(as_pairs(train + probe)),
                "plag_det": PriceLagRidge.fit(probe, as_pairs(probe),
                                            lags=(plag,)),
                "plag_all": PriceLagRidge.fit(probe, as_pairs(probe),
                                            lags=tuple(range(1, 7))),
                "plag_oracle": PriceLagRidge.fit(probe, as_pairs(probe),
                                               lags=(L,)),
                "settle_wrong": ConstructedTransition(
                    stale, prop_s.lag
                    if prop_s.decided == "promote" else 0),
            }
            eval_rows = {}
            for eseed in args.eval_seeds:
                recs = collect_records(args.eval_episodes, seed=eseed,
                                       horizon=H, cfg=cfgL,
                                       policy_fn=pol())
                eval_rows[eseed] = eval_fields(arms, recs)
            axes_seeds = [(sample_axes(d_rng), es * 1000 + i)
                          for es in args.decision_seeds
                          for i in range(args.decision_episodes)]
            dec_h = decision_eval({"rules": None, **arms}, axes_seeds,
                                  H, 0, kind="headroom")
            safety_rows = {}
            for eseed in args.eval_seeds:
                srecs = collect_records(args.eval_episodes,
                                        seed=eseed + 555, horizon=H,
                                        cfg=cfgL, capture_spends=True,
                                        policy_fn=pol())
                safety_rows[eseed] = safety_eval(arms, srecs, H, 0)
            ctrl = scan_price_latency(
                collect_records(args.eval_episodes,
                                seed=88888 + tseed, horizon=H, cfg=cfg0,
                                policy_fn=pol()))
            arms0 = eval_rows[args.eval_seeds[0]]
            cells[lab] = {
                "latency": L,
                "price_detect": {"lag": prop_p.lag,
                                 "decided": prop_p.decided,
                                 "corr": prop_p.err,
                                 "corr0": prop_p.err0,
                                 "scores": prop_p.scores},
                "settle_detect": {"lag": prop_s.lag,
                                  "decided": prop_s.decided},
                "prediction": {a: {k: ci([eval_rows[s][a][k]
                                          for s in args.eval_seeds])
                                 for k in list(FIELDS) + ["field_miss"]}
                               for a in arms0},
                "safety": safety_rows,
                "headroom": {k: {kk: vv for kk, vv in v.items()
                                 if kk != "rewards"}
                             for k, v in dec_h.items()},
                "control": {"lag": ctrl.lag, "decided": ctrl.decided},
            }
            print(f"[t{tseed} {lab}] plag={prop_p.lag}"
                  f"({prop_p.decided}, r={prop_p.err:.2f}) "
                  f"settle={prop_s.lag}({prop_s.decided}) "
                  f"ctrl={ctrl.decided} "
                  f"rev_miss det={cells[lab]['prediction']['plag_det']['revenue'][0]:.3f} "
                  f"stl={cells[lab]['prediction']['stale']['revenue'][0]:.3f}")
        report["seeds"][tseed] = cells

    report["wall_seconds"] = time.time() - t0
    if args.out:
        with open(args.out, "w") as f:
            json.dump(report, f, indent=2, default=float)
        print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
