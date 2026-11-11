"""awi-mech-v1: model construction vs fixed models under an unseen
mechanism (settlement delay). Protocol: docs/awi/10_*.md.

Arms
----
persist          no model (floor control)
stale            ridge fit on settle_delay=0 data (Architecture A, fixed)
retrain_plain    ridge refit on shifted probe data only (Architecture B)
pooled           ridge refit on train+probe union ("just retrain"
                 control — the arm H-COMPOSE must beat)
constructed      stale ridge + detected SettlementDelay wired into the
                 cash field (Architecture C)
constructed_feat ridge refit + lag-revenue columns (alternative compose)
oracle           stale ridge + true delay (upper bound)

Lifecycle per training seed:
    fit on settle=0 -> adapt once on a dedicated shifted probe set
    (scan + refit) -> evaluate prediction on disjoint shifted eval
    episodes -> paired decision episodes -> settle=0 false-discovery
    control.

    PYTHONPATH=. python scripts/awi_mech_probe.py --smoke
    PYTHONPATH=. python scripts/awi_mech_probe.py \
        --out data/awi_mech_v1.json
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
from awi.decide import (model_gated_policy, headroom_policy, run_episode,
                        spend_safety_labels, predict_safety)
from belief.forecaster import PersistTransition, RidgeTransition
from env.economy import EconomyConfig, EconomyEnv, N_STATE_FIELDS, \
    BINS_PER_FIELD
from env.generation import sample_axes
from eval.baselines import rules_policy

PROTOCOL = "awi-mech-v1"
F, B = N_STATE_FIELDS, BINS_PER_FIELD
_OFFSETS = np.arange(F) * B


def _real_bins(rec):
    return rec["next"][0].numpy() - _OFFSETS


def _debin(b):
    return (int(b) + 0.5) / B


def _ctx(rec):
    return {"feat": rec["feat"],
            "rev_hist": rec["rev_seq"][:rec["t"]]}


def predict_arm(name, arms, obs, a, p, ctx):
    if name in ("persist", "stale", "retrain_plain", "pooled"):
        return arms[name].next_bins(obs, a, p)
    return arms[name].next_bins(obs, a, p, ctx)


def eval_prediction(arms, records):
    out = {}
    for name in arms:
        cash_miss, cash_mae, field_miss = [], [], []
        for r in records:
            nb = predict_arm(name, arms, r["obs"], r["action"],
                             r["params"], _ctx(r))
            real = _real_bins(r)
            cash_miss.append(float(nb[0] != real[0]))
            cash_mae.append(abs(_debin(nb[0]) - r["cash_next"] / 5.0))
            field_miss.append((nb != real).mean())
        out[name] = {"cash_miss": float(np.mean(cash_miss)),
                     "cash_mae": float(np.mean(cash_mae)),
                     "field_miss": float(np.mean(field_miss))}
    return out


def decision_eval(arms, axes_seeds, horizon, delay, kind="gate"):
    """Paired episodes: identical axes + env seed per cell across arms.
    kind='gate': rules + model spend veto. kind='headroom': spend size
    set by the arm's forecast (the decision the mechanism governs)."""
    res = {}
    for name, arm in arms.items():
        if name == "rules":
            pol = lambda env, rh: rules_policy(env)
        else:
            nb = (lambda n: (lambda o, a, p, c:
                             predict_arm(n, arms, o, a, p, c)))(name)
            pol = (model_gated_policy(arm, next_bins=nb) if kind == "gate"
                   else headroom_policy(arm, next_bins=nb))
        rewards, deaths, waste, months = [], [], [], []
        for ax, eseed in axes_seeds:
            env = EconomyEnv(EconomyConfig(
                horizon_months=horizon, settle_delay_months=delay,
                seed=eseed))
            ep = run_episode(env, ax, horizon, pol)
            rewards.append(ep["reward"])
            deaths.append(ep["died"])
            waste.append(ep["waste"])
            months.append(ep["months"])
        res[name] = {"reward_mean": float(np.mean(rewards)),
                     "reward_sem": float(np.std(rewards)
                                         / max(1, len(rewards)) ** .5),
                     "death_rate": float(np.mean(deaths)),
                     "waste_mean": float(np.mean(waste)),
                     "months_mean": float(np.mean(months)),
                     "rewards": rewards}
    return res


def safety_eval(arms, snap_records, horizon, delay):
    """Spend-safety classification vs realized ground truth.

    For each captured proposal the arm predicts breach/no-breach; the
    label is the env's own replay. Reported: accuracy, false-approve
    rate P(approve|unsafe) — the harm channel — and approval rate."""
    scratch = EconomyEnv(EconomyConfig(horizon_months=horizon,
                                     settle_delay_months=delay, seed=0))
    labels = spend_safety_labels(scratch, snap_records, k=4)
    out = {"n": len(labels),
           "unsafe_rate": (float(np.mean([l["unsafe"] for l in labels]))
                           if labels else None),
           "arms": {}}
    for name in arms:
        tp = tn = fp = fn = 0
        for l in labels:
            r = l["rec"]
            nb = (lambda n: (lambda o, a, p, c:
                             predict_arm(n, arms, o, a, p, c)))(name)
            pred_unsafe = predict_safety(nb, r, k=4)
            if l["unsafe"] and pred_unsafe: tp += 1
            elif l["unsafe"]: fn += 1                    # approved unsafe!
            elif pred_unsafe: fp += 1
            else: tn += 1
        n = max(1, len(labels))
        out["arms"][name] = {
            "acc": (tp + tn) / n,
            "false_approve": (fn / max(1, fn + tn)),
            "false_deny": (fp / max(1, fp + tp)),
            "approve_rate": (tn + fp) / n}
    return out


def ci(xs):
    xs = np.asarray(xs, dtype=float)
    if len(xs) < 2:
        return [float(xs.mean()), 0.0]
    return [float(xs.mean()),
            float(1.96 * xs.std(ddof=1) / len(xs) ** .5)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--settle-delay", type=int, default=3)
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--train-seeds", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--eval-seeds", type=int, nargs="+",
                    default=[10000, 10001, 10002, 10003])
    ap.add_argument("--train-episodes", type=int, default=24)
    ap.add_argument("--eval-episodes", type=int, default=16)
    ap.add_argument("--probe-episodes", type=int, default=10)
    ap.add_argument("--decision-seeds", type=int, nargs="+",
                    default=[20000, 20001, 20002, 20003])
    ap.add_argument("--decision-episodes", type=int, default=16)
    ap.add_argument("--out", default="data/awi_mech_v1.json")
    args = ap.parse_args()
    if args.smoke:
        args.train_seeds, args.eval_seeds = [0], [10000]
        args.train_episodes, args.eval_episodes = 4, 6
        args.probe_episodes = 3
        args.decision_seeds, args.decision_episodes = [20000], 6

    D, H = args.settle_delay, args.horizon
    t0 = time.time()
    cfg0 = EconomyConfig(horizon_months=H, settle_delay_months=0)
    cfgD = EconomyConfig(horizon_months=H, settle_delay_months=D)

    report = {"protocol": PROTOCOL, "settle_delay": D, "horizon": H,
              "args": vars(args), "seeds": {}}

    for tseed in args.train_seeds:
        # ---- fit base models on settle=0 ------------------------------
        train = collect_records(args.train_episodes, seed=tseed,
                                horizon=H, cfg=cfg0)
        stale = RidgeTransition.fit(as_pairs(train))

        # ---- adapt once on a dedicated shifted probe set --------------
        probe = collect_records(args.probe_episodes,
                                seed=tseed * 1000 + 5000,
                                horizon=H, cfg=cfgD)
        prop = scan_settle_lag(probe)
        arms = {
            "persist": PersistTransition(),
            "stale": stale,
            "retrain_plain": RidgeTransition.fit(as_pairs(probe)),
            "pooled": RidgeTransition.fit(as_pairs(train + probe)),
            "constructed": ConstructedTransition(
                stale, prop.lag if prop.decided == "promote" else 0),
            "constructed_feat": LagFeatureRidge.fit(probe,
                                                  as_pairs(probe)),
            "oracle": ConstructedTransition(stale, D),
        }

        # ---- prediction eval on disjoint shifted episodes -------------
        eval_rows, det_robust = {}, []
        for eseed in args.eval_seeds:
            recs = collect_records(args.eval_episodes, seed=eseed,
                                   horizon=H, cfg=cfgD)
            eval_rows[eseed] = eval_prediction(arms, recs)
            half = collect_records(args.probe_episodes,
                                   seed=eseed + 77, horizon=H, cfg=cfgD)
            pr2 = scan_settle_lag(half)
            det_robust.append({"seed": eseed, "lag": pr2.lag,
                               "decided": pr2.decided})

        # ---- paired decision eval -------------------------------------
        d_rng = random.Random(7)
        axes_seeds = [(sample_axes(d_rng), eseed * 1000 + i)
                      for eseed in args.decision_seeds
                      for i in range(args.decision_episodes)]
        dec_gate = decision_eval({**{"rules": None}, **arms},
                                 axes_seeds, H, D, kind="gate")
        dec_head = decision_eval({**{"rules": None}, **arms},
                                 axes_seeds, H, D, kind="headroom")

        # ---- spend-safety classification vs realized labels -----------
        safety_rows = {}
        for eseed in args.eval_seeds:
            srecs = collect_records(args.eval_episodes, seed=eseed + 555,
                                    horizon=H, cfg=cfgD,
                                    capture_spends=True)
            safety_rows[eseed] = safety_eval(arms, srecs, H, D)

        # ---- settle=0 false-discovery control --------------------------
        ctrl = collect_records(args.eval_episodes, seed=99999 + tseed,
                               horizon=H, cfg=cfg0)
        prop_ctrl = scan_settle_lag(ctrl)

        key = {
            "adapt_detection": {"lag": prop.lag, "decided": prop.decided,
                                "err0": prop.err0, "err": prop.err,
                                "scores": prop.scores},
            "detection_robustness": det_robust,
            "prediction": {arm: ci([eval_rows[s][arm]["cash_miss"]
                                    for s in args.eval_seeds])
                           for arm in eval_rows[args.eval_seeds[0]]},
            "prediction_mae": {arm: ci([eval_rows[s][arm]["cash_mae"]
                                        for s in args.eval_seeds])
                               for arm in eval_rows[args.eval_seeds[0]]},
            "prediction_by_seed": eval_rows,
            "decision_gate": {k: {kk: vv for kk, vv in v.items()
                                  if kk != "rewards"}
                              for k, v in dec_gate.items()},
            "decision_headroom": {k: {kk: vv for kk, vv in v.items()
                                      if kk != "rewards"}
                                  for k, v in dec_head.items()},
            "decision_rewards": {k: v["rewards"] for k, v
                                 in dec_head.items()},
            "safety": safety_rows,
            "control": {"lag": prop_ctrl.lag, "decided": prop_ctrl.decided,
                        "err0": prop_ctrl.err0, "err": prop_ctrl.err,
                        "scores": prop_ctrl.scores},
        }
        report["seeds"][tseed] = key
        print(f"[tseed={tseed}] adapt lag={prop.lag} {prop.decided} "
              f"(err {prop.err:.3f} vs d0 {prop.err0:.3f}) "
              f"robust={[d['lag'] for d in det_robust]} "
              f"ctrl={prop_ctrl.decided}(lag{prop_ctrl.lag})")
        for arm, (m, h) in key["prediction"].items():
            print(f"  {arm:<18} cash_miss {m:.3f} ±{h:.3f}")
        for tag, dec in (("gate", dec_gate), ("head", dec_head)):
            for arm, v in dec.items():
                print(f"  [{tag}] {arm:<16} reward {v['reward_mean']:+.3f} "
                      f"death {v['death_rate']:.2f} "
                      f"waste {v['waste_mean']:.2f}")
        for eseed, sr in safety_rows.items():
            print(f"  safety[{eseed}] n={sr['n']} "
                  f"unsafe={sr['unsafe_rate']}")
            for arm, v in sr["arms"].items():
                print(f"    {arm:<16} acc {v['acc']:.3f} "
                      f"fa {v['false_approve']:.3f} "
                      f"appr {v['approve_rate']:.3f}")

    report["wall_seconds"] = time.time() - t0
    if args.out:
        with open(args.out, "w") as f:
            json.dump(report, f, indent=2, default=float)
        print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
