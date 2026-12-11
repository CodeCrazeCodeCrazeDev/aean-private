"""awi-mech-v4: THIRD mechanism family — feedback_delay (action->state
lag; deterministic input-side fingerprint, unlike family-2's weak
statistical signature and family-1's cash identity).

Intervention: EconomyConfig.feedback_delay_months forces
spec.feedback_delay. Train base on forced delay=1; probe+eval on
forced delay D in {3,4}. H-E3 replication test: does the
detect->validate->compose lifecycle generalize to a family that is
identifiable AND load-bearing on fields the base obs lacks history
for?

Arms: persist, stale, retrain_plain, pooled, flag_det
(FeedbackLagRidge at detected lag), flag_all (lags 1..6), flag_oracle
(true D), price_wrong (PriceLagRidge — mechanism-mismatch control).

Fields tracked: quality(1), team_quality(3), reputation(4), field_miss.

Controls: settle+price scans must REJECT on feedback data; feedback
scan on forced delay-1 must find lag<=1 or reject; validate_promote
(TEST stage) gates flag_det vs stale before crediting promotion.

    PYTHONPATH=. python scripts/awi_mech_v4.py --smoke
    PYTHONPATH=. python scripts/awi_mech_v4.py --out data/awi_mech_v4.json
"""
import argparse
import json
import random
import time

import numpy as np
import torch
torch.set_num_threads(1)

from awi.collect import collect_records, as_pairs, build_probe_policy
from awi.constructor import (scan_settle_lag, scan_price_latency,
                             scan_feedback_lag, PriceLagRidge,
                             FeedbackLagRidge, validate_promote)
from awi.harness import (decision_eval, safety_eval,
                         predict_arm, make_ctx, real_bins, ci)
from belief.forecaster import PersistTransition, RidgeTransition
from env.economy import EconomyConfig
from env.generation import sample_axes

PROTOCOL = "awi-mech-v4"
FIELDS = {"quality": 1, "team_quality": 3, "reputation": 4}
BASE_DELAY = 1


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
                    default=[30, 31, 32])
    ap.add_argument("--eval-seeds", type=int, nargs="+",
                    default=[51000, 51001, 51002, 51003])
    ap.add_argument("--decision-seeds", type=int, nargs="+",
                    default=[61000, 61001, 61002, 61003])
    ap.add_argument("--train-episodes", type=int, default=24)
    ap.add_argument("--eval-episodes", type=int, default=16)
    ap.add_argument("--decision-episodes", type=int, default=8)
    ap.add_argument("--probe-episodes", type=int, default=10)
    ap.add_argument("--delays", type=int, nargs="+", default=[3, 4])
    ap.add_argument("--out", default="data/awi_mech_v4.json")
    args = ap.parse_args()
    if args.smoke:
        args.train_seeds, args.eval_seeds = [30], [51000]
        args.decision_seeds = [61000]
        args.train_episodes = args.eval_episodes = 4
        args.decision_episodes, args.probe_episodes = 4, 3
        args.delays = [3]

    H = args.horizon
    t0 = time.time()
    cfg_base = EconomyConfig(horizon_months=H,
                             feedback_delay_months=BASE_DELAY)
    report = {"protocol": PROTOCOL, "args": vars(args), "seeds": {}}

    for tseed in args.train_seeds:
        pol = lambda: build_probe_policy(random.Random(tseed))
        train = collect_records(args.train_episodes, seed=tseed,
                                horizon=H, cfg=cfg_base,
                                policy_fn=pol())
        stale = RidgeTransition.fit(as_pairs(train))
        d_rng = random.Random(11 + tseed)
        cells = {}
        for D in args.delays:
            lab = f"d{D}"
            cfgD = EconomyConfig(horizon_months=H,
                                 feedback_delay_months=D)
            probe = collect_records(args.probe_episodes,
                                    seed=tseed * 1000 + 8000,
                                    horizon=H, cfg=cfgD,
                                    policy_fn=pol())
            prop_f = scan_feedback_lag(probe)
            prop_s = scan_settle_lag(probe)    # must NOT fire
            prop_p = scan_price_latency(probe)  # must NOT fire
            flag = prop_f.lag if prop_f.decided == "promote" else ()
            arms = {
                "persist": PersistTransition(),
                "stale": stale,
                "retrain_plain": RidgeTransition.fit(as_pairs(probe)),
                "pooled": RidgeTransition.fit(as_pairs(train + probe)),
                "flag_det": FeedbackLagRidge.fit(probe, as_pairs(probe),
                                               lags=tuple([flag])
                                               if flag else ()),
                "flag_all": FeedbackLagRidge.fit(probe, as_pairs(probe),
                                               lags=tuple(range(1, 7))),
                "flag_oracle": FeedbackLagRidge.fit(probe, as_pairs(probe),
                                                  lags=(D,)),
                "price_wrong": PriceLagRidge.fit(probe, as_pairs(probe),
                                               lags=(prop_p.lag
                                                     if prop_p.decided
                                                     == "promote"
                                                     else 2,)),
            }
            eval_rows = {}
            for eseed in args.eval_seeds:
                recs = collect_records(args.eval_episodes, seed=eseed,
                                       horizon=H, cfg=cfgD,
                                       policy_fn=pol())
                eval_rows[eseed] = eval_fields(arms, recs)
            # TEST stage: held-out validation gates promotion (v3 rule:
            # detection proposes, validation decides)
            holdout = collect_records(args.eval_episodes,
                                      seed=args.eval_seeds[0] + 777,
                                      horizon=H, cfg=cfgD,
                                      policy_fn=pol())
            gate = validate_promote(stale, arms["flag_det"], holdout,
                                    fields=tuple(FIELDS.values()),
                                    ctx_fn=make_ctx)
            axes_seeds = [(sample_axes(d_rng), es * 1000 + i)
                          for es in args.decision_seeds
                          for i in range(args.decision_episodes)]
            dec_h = decision_eval({"rules": None, **arms}, axes_seeds,
                                  H, 0, kind="headroom",
                                  cfg_extra={"feedback_delay_months": D})
            safety_rows = {}
            for eseed in args.eval_seeds:
                srecs = collect_records(args.eval_episodes,
                                        seed=eseed + 555, horizon=H,
                                        cfg=cfgD, capture_spends=True,
                                        policy_fn=pol())
                safety_rows[eseed] = safety_eval(
                    arms, srecs, H, 0,
                    cfg_extra={"feedback_delay_months": D})
            # delay-1 control: scan must NOT invent a shifted delay
            ctrl = scan_feedback_lag(
                collect_records(args.eval_episodes,
                                seed=88888 + tseed, horizon=H,
                                cfg=cfg_base, policy_fn=pol()))
            cells[lab] = {
                "delay": D,
                "feedback_detect": {"lag": prop_f.lag,
                                    "decided": prop_f.decided,
                                    "resp": prop_f.err,
                                    "scores": prop_f.scores},
                "settle_detect": {"lag": prop_s.lag,
                                  "decided": prop_s.decided},
                "price_detect": {"lag": prop_p.lag,
                                 "decided": prop_p.decided},
                "validate": gate,
                "prediction": {a: {k: ci([eval_rows[s][a][k]
                                          for s in args.eval_seeds])
                                   for k in
                                   list(FIELDS) + ["field_miss"]}
                               for a in arms},
                "safety": safety_rows,
                "headroom": {k: {kk: vv for kk, vv in v.items()
                                 if kk != "rewards"}
                             for k, v in dec_h.items()},
                "control": {"lag": ctrl.lag, "decided": ctrl.decided},
            }
            print(f"[t{tseed} {lab}] flag={prop_f.lag}"
                  f"({prop_f.decided}, r={prop_f.err:.3f}) "
                  f"settle={prop_s.decided} price={prop_p.decided} "
                  f"valid={gate['promote']} "
                  f"q_miss det="
                  f"{cells[lab]['prediction']['flag_det']['quality'][0]:.3f} "
                  f"stl={cells[lab]['prediction']['stale']['quality'][0]:.3f}")
        report["seeds"][tseed] = cells

    report["wall_seconds"] = time.time() - t0
    if args.out:
        with open(args.out, "w") as f:
            json.dump(report, f, indent=2, default=float)
        print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
