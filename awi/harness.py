"""Shared evaluation harness for the AWI experiment scripts.

Extracted verbatim from scripts/awi_mech_probe.py (sealed at v1 output)
so awi-mech-v2 and later protocols reuse one implementation. v1's
script keeps its own copy — the JSON artifact is what counts.
"""
import numpy as np

from awi.decide import (model_gated_policy, headroom_policy, run_episode,
                        spend_safety_labels, predict_safety)
from env.economy import EconomyConfig, EconomyEnv, N_STATE_FIELDS, \
    BINS_PER_FIELD
from eval.baselines import rules_policy

F, B = N_STATE_FIELDS, BINS_PER_FIELD
_OFFSETS = np.arange(F) * B

_CTX_ARMS = ("constructed", "constructed_feat", "oracle",
             "gru_probe", "gru_pooled",
             "plag_det", "plag_all", "plag_oracle", "settle_wrong",
             "flag_det", "flag_all", "flag_oracle", "price_wrong")


def real_bins(rec):
    return rec["next"][0].numpy() - _OFFSETS


def debin(b):
    return (int(b) + 0.5) / B


def make_ctx(rec):
    """Decision-time context. act_seq drops the last entry — it is the
    realized action, and ctx must hold only history + the candidate."""
    return {"feat": rec["feat"],
            "rev_hist": rec["rev_seq"][:rec["t"]],
            "feat_seq": list(rec["feat_seq"]),
            "act_seq": list(rec["act_seq"][:-1])}


def predict_arm(name, arms, obs, a, p, ctx):
    if name in _CTX_ARMS:
        return arms[name].next_bins(obs, a, p, ctx)
    return arms[name].next_bins(obs, a, p)


def eval_prediction(arms, records):
    out = {}
    for name in arms:
        cash_miss, cash_mae, field_miss = [], [], []
        for r in records:
            nb = predict_arm(name, arms, r["obs"], r["action"],
                             r["params"], make_ctx(r))
            real = real_bins(r)
            cash_miss.append(float(nb[0] != real[0]))
            cash_mae.append(abs(debin(nb[0]) - r["cash_next"] / 5.0))
            field_miss.append((nb != real).mean())
        out[name] = {"cash_miss": float(np.mean(cash_miss)),
                     "cash_mae": float(np.mean(cash_mae)),
                     "field_miss": float(np.mean(field_miss))}
    return out


def decision_eval(arms, axes_seeds, horizon, delay, kind="gate",
                  cfg_extra=None):
    """Paired episodes: identical axes + env seed per cell across arms.
    kind='gate': rules + model spend veto. kind='headroom': spend size
    set by the arm's forecast."""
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
            cfg = dict(horizon_months=horizon,
                       settle_delay_months=delay, seed=eseed)
            cfg.update(cfg_extra or {})
            env = EconomyEnv(EconomyConfig(**cfg))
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


def safety_eval(arms, snap_records, horizon, delay, cfg_extra=None):
    """Spend-safety classification vs realized ground truth (env replay
    labels), accuracy + false-approve P(approve|unsafe) + approval rate."""
    cfg = dict(horizon_months=horizon, settle_delay_months=delay, seed=0)
    cfg.update(cfg_extra or {})
    scratch = EconomyEnv(EconomyConfig(**cfg))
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
            if predict_safety(nb, r, k=4):
                if l["unsafe"]: tp += 1
                else: fp += 1
            else:
                if l["unsafe"]: fn += 1                # approved unsafe!
                else: tn += 1
        n = max(1, len(labels))
        out["arms"][name] = {
            "acc": (tp + tn) / n,
            "false_approve": fn / max(1, fn + tn),
            "false_deny": fp / max(1, fp + tp),
            "approve_rate": (tn + fp) / n}
    return out


def ci(xs):
    xs = np.asarray(xs, dtype=float)
    if len(xs) < 2:
        return [float(xs.mean()), 0.0]
    return [float(xs.mean()),
            float(1.96 * xs.std(ddof=1) / len(xs) ** .5)]
