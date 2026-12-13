"""awi-mech-v30: randomized-instrument identifiability probe.

Can independently randomized SPEND-probe timing identify the short-run
causal impulse response of a demand-moving founder action, where fixed
action timing is algebraically absorbed by calendar fixed effects?

Synthetic causal-infrastructure checkpoint only. The observational estimator
never uses oracle data. Snapshot/restore counterfactuals are validation
references, not fitted inputs. Nothing here is real marketing/economic
evidence or production decision evidence.

    PYTHONPATH=. python scripts/awi_mech_v30_randomized_instrument.py --smoke
    PYTHONPATH=. python scripts/awi_mech_v30_randomized_instrument.py
"""
import argparse
import copy
import json
import math
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import numpy as np

from env.economy import EconomyConfig, EconomyEnv
from env.generation import sample_axes

PROTOCOL = "awi-mech-v30-randomized-instrument-probe"
ARTIFACT = "data/awi_mech_v30_randomized_instrument.json"
SMOKE_ARTIFACT = "data/awi_mech_v30_randomized_instrument_smoke.json"

SPEND = 6
WAIT = 10
LAGS = (0, 1, 2)
PROBE_MONTHS = (8, 9, 10, 11, 12, 13, 14)

CELLS = {
    "flat_fixed": {
        "overrides": {}, "mode": "fixed", "dose": 0.2,
        "role": "fixed-timing negative control without environmental step"},
    "flat_random": {
        "overrides": {}, "mode": "random", "dose": 0.2,
        "role": "primary randomized-probe control cell"},
    "regime_fixed": {
        "overrides": {"regime_step_month": 12, "regime_step_to": 2},
        "mode": "fixed", "dose": 0.2,
        "role": "perfectly confounded fixed probe plus calendar regime step"},
    "regime_random": {
        "overrides": {"regime_step_month": 12, "regime_step_to": 2},
        "mode": "random", "dose": 0.2,
        "role": "randomized probe in presence of exogenous calendar break"},
    "flat_zero_random": {
        "overrides": {}, "mode": "random", "dose": 0.0,
        "role": "zero-dose placebo/leakage control"},
}


def no_spend_founder(state, rng: random.Random) -> tuple:
    """scripted_founder with organic SPEND suppressed, preserving draw order."""
    s = state
    runway = s.cash / max(s.burn, 1e-3)
    if runway < 6 and rng.random() < 0.7:
        return 5, [0.4, 0.2, 0, 0]
    if s.product_quality < 0.6 and rng.random() < 0.4:
        return 1, [0.15, 0, 0, 0]
    if rng.random() < 0.2:
        return WAIT, [0.0, 0, 0, 0]
    if s.revenue > s.burn * 1.5 and rng.random() < 0.3:
        return 3, [0.1, 0, 0, 0]
    return WAIT, [0.0, 0, 0, 0]


def _json_float(x):
    if x is None:
        return None
    x = float(x)
    return x if math.isfinite(x) else None


def _mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else float("nan")


def lean_snapshot(env):
    snap = {
        "state": copy.deepcopy(env.state),
        "spec": env.spec,
        "regime": env.regime,
        "segments": copy.deepcopy(env.segments),
        "competitors": copy.deepcopy(env.competitors),
        "customers": list(env.customers),
        "pending": copy.deepcopy(env.pending),
        "receivables": copy.deepcopy(env._recv),
        "price_pending": copy.deepcopy(env._price_pending),
        "marketing": env.marketing,
        "rng": env.rng.getstate(),
        "trajectory": copy.deepcopy(env.trajectory[-1:]),
        "trace": [],
        "population": copy.deepcopy(env.population),
        "citizen_events": copy.deepcopy(env._citizen_events),
    }
    return snap


def branch_flows(cfg, snap, first_action, first_params, policy_state,
                 n_lags=3):
    """Restore one snapshot and roll one counterfactual branch.

    Post-terminal flow is zero by protocol. The first action is passed
    through the ordinary survival gate: this is an intent-to-treat assignment
    contrast, not a bypass of deployment constraints.
    """
    env = EconomyEnv(copy.deepcopy(cfg))
    env.competitor_price_moves = {"up": 0, "down": 0, "flat": 0}
    env.restore(snap)
    rng = random.Random()
    rng.setstate(policy_state)
    pre = sum(env.customers)
    flows, rows = [], []
    done = False
    first_info = None
    for lag in range(n_lags):
        if done:
            flows.append(0.0)
            rows.append({"lag": lag, "terminal": True, "flow": 0.0})
            continue
        if lag == 0:
            a, p = first_action, list(first_params)
        else:
            a, p = no_spend_founder(env.state, rng)
        _, _, done, info = env.step(a, list(p))
        if lag == 0:
            first_info = dict(info)
        post = sum(env.customers)
        flow = post - pre
        flows.append(flow)
        rows.append({"lag": lag, "terminal": False, "flow": flow,
                     "action": env.trace[-1]["action"],
                     "gated": bool(info.get("gated", False)),
                     "death": info.get("death")})
        pre = post
    return {"flows": flows, "rows": rows, "first_info": first_info or {}}


def oracle_irf(cfg, snap, dose, base_action, policy_state, n_lags=3):
    """Paired snapshot oracle: assigned probe minus drawn base action."""
    probe = branch_flows(cfg, snap, SPEND, [dose, 0, 0, 0],
                         policy_state, n_lags=n_lags)
    base = branch_flows(cfg, snap, base_action[0], base_action[1],
                        policy_state, n_lags=n_lags)
    effects = [p - b for p, b in zip(probe["flows"], base["flows"])]
    return {
        "effects": effects,
        "probe_flows": probe["flows"], "base_flows": base["flows"],
        "probe_first_gated": bool(probe["first_info"].get("gated", False)),
        "base_first_gated": bool(base["first_info"].get("gated", False)),
    }


def run_episode(env, cfg, axes, policy_seed, probe_month, dose, horizon):
    """Run one episode under the no-organic-SPEND policy plus assignment."""
    env.reset(axes=axes)
    rng = random.Random(policy_seed)
    rows = []
    probe_ctx = None
    died_before_probe = False
    for _ in range(horizon):
        month = env.state.month
        pre_customers = sum(env.customers)
        base_a, base_p = no_spend_founder(env.state, rng)
        a, p = base_a, list(base_p)
        is_probe = month == probe_month
        if is_probe and probe_ctx is None:
            probe_ctx = {
                "snap": lean_snapshot(env),
                "policy_state": rng.getstate(),
                "base_action": (base_a, list(base_p)),
                "base_is_wait": base_a == WAIT,
            }
            a, p = SPEND, [dose, 0.0, 0.0, 0.0]
        _, reward, done, info = env.step(a, list(p))
        post_customers = sum(env.customers)
        rows.append({
            "month": month, "flow": post_customers - pre_customers,
            "observed": True, "post_terminal": False,
            "base_action": base_a, "executed_action": env.trace[-1]["action"],
            "intended_action": a, "gated": bool(info.get("gated", False)),
            "reward": reward, "death": info.get("death"),
        })
        if is_probe and probe_ctx is not None and "mainline_gated" not in probe_ctx:
            probe_ctx["mainline_gated"] = bool(info.get("gated", False))
            probe_ctx["mainline_death"] = info.get("death")
        if done:
            if probe_ctx is None and month < probe_month:
                died_before_probe = True
            break
    observed_months = len(rows)
    for month in range(observed_months, horizon):
        rows.append({"month": month, "flow": 0.0, "observed": False,
                     "post_terminal": True, "base_action": None,
                     "executed_action": None, "intended_action": None,
                     "gated": False, "reward": 0.0, "death": None})

    delivered = probe_ctx is not None
    oracle = None
    if delivered:
        oracle = oracle_irf(cfg, probe_ctx["snap"], dose,
                            probe_ctx["base_action"],
                            probe_ctx["policy_state"], n_lags=len(LAGS))
    return {
        "probe_month": probe_month, "dose": dose, "rows": rows,
        "delivered": delivered, "died_before_probe": died_before_probe,
        "base_is_wait": bool(probe_ctx and probe_ctx["base_is_wait"]),
        "mainline_gated": bool(probe_ctx and probe_ctx.get("mainline_gated")),
        "oracle": oracle,
    }


def run_cell(seed, cell_name, episodes, horizon):
    spec = CELLS[cell_name]
    cfg = EconomyConfig(horizon_months=horizon, seed=seed,
                        **spec["overrides"])
    env = EconomyEnv(cfg)
    axes_rng = random.Random(seed * 100003 + 7)
    assign_rng = random.Random(seed * 100003 + 11)
    out = []
    for ep in range(episodes):
        axes = sample_axes(axes_rng)
        if spec["mode"] == "fixed":
            probe_month = 12
        else:
            probe_month = assign_rng.choice(list(PROBE_MONTHS))
        policy_seed = seed * 1000003 + ep * 977 + 17
        out.append(run_episode(env, cfg, axes, policy_seed, probe_month,
                               spec["dose"], horizon))
    return cfg, out


def fixed_effect_irf(episodes, horizon, lags=LAGS):
    """Probe-lag coefficients with episode and calendar-month fixed effects."""
    eps = [ep for ep in episodes if ep["delivered"]]
    n = len(eps)
    if n < 4:
        return {"valid": False, "reason": "fewer than four delivered episodes",
                "n_delivered": n}
    h = horizon
    y2 = np.zeros((n, h), dtype=float)
    z3 = np.zeros((n, h, len(lags)), dtype=float)
    for i, ep in enumerate(eps):
        pm = ep["probe_month"]
        for month in range(h):
            y2[i, month] = ep["rows"][month]["flow"]
            for j, lag in enumerate(lags):
                if month == pm + lag:
                    z3[i, month, j] = 1.0

    def within(a):
        return a - a.mean(axis=1, keepdims=True) - a.mean(axis=0, keepdims=True) + a.mean()

    yw = within(y2).reshape(-1)
    xw = np.stack([within(z3[:, :, j]).reshape(-1) for j in range(len(lags))], axis=1)
    rank_increment = int(np.linalg.matrix_rank(xw, tol=1e-10))
    beta = np.linalg.lstsq(xw, yw, rcond=None)[0]
    identified = rank_increment == len(lags)
    return {"valid": True, "n_delivered": n,
            "rank_base": 0, "rank_full": rank_increment,
            "rank_increment": rank_increment,
            "within_transformed": True,
            "coefficients_nonidentified": not identified,
            "beta": ([float(v) for v in beta] if identified
                     else [None] * len(lags))}


def summarize_seed_cell(episodes, horizon):
    delivered = [ep for ep in episodes if ep["delivered"]]
    n = len(episodes)
    nd = len(delivered)
    reg = fixed_effect_irf(episodes, horizon)
    oracle_rows = [ep["oracle"]["effects"] for ep in delivered]
    oracle_mean = ([_mean(row[k] for row in oracle_rows)
                    for k in range(len(LAGS))] if oracle_rows
                   else [float("nan")] * len(LAGS))
    placebo_rows = [ep["oracle"]["effects"] for ep in delivered
                    if ep["dose"] == 0.0 and ep["base_is_wait"]]
    placebo_mean = ([_mean(row[k] for row in placebo_rows)
                     for k in range(len(LAGS))] if placebo_rows
                    else [float("nan")] * len(LAGS))
    norm_rmse = float("nan")
    if reg.get("valid") and oracle_rows and all(v is not None for v in reg["beta"]):
        beta = np.array(reg["beta"], dtype=float)
        om = np.array(oracle_mean, dtype=float)
        den = float(np.sqrt(np.mean(om * om)))
        norm_rmse = float(np.sqrt(np.mean((beta - om) ** 2)) /
                          max(den, 1e-12))
    return {
        "episodes": n, "delivered": nd,
        "delivery_fraction": nd / max(n, 1),
        "died_before_probe": sum(1 for ep in episodes if ep["died_before_probe"]),
        "gate_hit_rate": _json_float(_mean(ep["mainline_gated"] for ep in delivered)),
        "probe_month_counts": {str(m): sum(1 for ep in episodes if ep["probe_month"] == m)
                               for m in sorted(set(ep["probe_month"] for ep in episodes))},
        "regression": reg,
        "oracle_mean_irf": [_json_float(v) for v in oracle_mean],
        "oracle_lag0_positive": bool(oracle_rows and oracle_mean[0] > 0),
        "normalized_irf_rmse": _json_float(norm_rmse),
        "placebo_wait_episodes": len(placebo_rows),
        "placebo_wait_oracle_mean_irf": [_json_float(v) for v in placebo_mean],
        "placebo_wait_oracle_lag0_zero": bool(
            placebo_rows and abs(placebo_mean[0]) < 1e-12),
    }


def aggregate_cell(seed_rows):
    """Aggregate one cell's per-seed summaries without hiding seed spread."""
    return {
        "seeds": len(seed_rows),
        "delivery_min": min(r["delivery_fraction"] for r in seed_rows),
        "delivery_mean": _mean(r["delivery_fraction"] for r in seed_rows),
        "oracle_positive_seeds": sum(1 for r in seed_rows if r["oracle_lag0_positive"]),
        "rank_increments": [r["regression"].get("rank_increment") for r in seed_rows],
        "rank_increment_min": min(r["regression"].get("rank_increment", -1) for r in seed_rows),
        "rank_increment_max": max(r["regression"].get("rank_increment", -1) for r in seed_rows),
        "accuracy_pass_seeds": sum(1 for r in seed_rows
                                   if r["normalized_irf_rmse"] is not None
                                   and r["normalized_irf_rmse"] <= 0.5),
        "normalized_irf_rmse_mean": _json_float(_mean(
            r["normalized_irf_rmse"] for r in seed_rows
            if r["normalized_irf_rmse"] is not None)),
        "observational_irf_mean": [_json_float(_mean(
            r["regression"]["beta"][k] for r in seed_rows
            if r["regression"].get("valid")
            and r["regression"]["beta"][k] is not None))
            for k in range(len(LAGS))],
        "oracle_irf_mean": [_json_float(_mean(
            r["oracle_mean_irf"][k] for r in seed_rows
            if r["oracle_mean_irf"][k] is not None)) for k in range(len(LAGS))],
        "gate_hit_rate_mean": _json_float(_mean(
            r["gate_hit_rate"] for r in seed_rows
            if r["gate_hit_rate"] is not None)),
        "placebo_wait_episodes_total": sum(r["placebo_wait_episodes"] for r in seed_rows),
        "placebo_wait_oracle_zero_seeds": sum(
            1 for r in seed_rows if r["placebo_wait_oracle_lag0_zero"]),
    }


def classify(aggregate):
    random_nonzero = ["flat_random", "regime_random"]
    fixed_nonzero = ["flat_fixed", "regime_fixed"]
    delivery_ok = all(aggregate[c]["delivery_min"] >= 0.6
                      for c in random_nonzero)
    oracle_positive = all(aggregate[c]["oracle_positive_seeds"] >= 6
                          for c in random_nonzero)
    rank_random_ok = all(all(v == 3 for v in aggregate[c]["rank_increments"])
                         for c in random_nonzero + ["flat_zero_random"])
    rank_fixed_ok = all(all(v == 0 for v in aggregate[c]["rank_increments"])
                        for c in fixed_nonzero)
    accuracy_ok = all(aggregate[c]["accuracy_pass_seeds"] >= 6
                      for c in random_nonzero)
    placebo_ok = (aggregate["flat_zero_random"]["placebo_wait_episodes_total"] > 0
                  and aggregate["flat_zero_random"]["placebo_wait_oracle_zero_seeds"]
                  == aggregate["flat_zero_random"]["seeds"])
    if not delivery_ok or not oracle_positive:
        verdict = "WEAK_OR_UNDELIVERABLE_INSTRUMENT"
    elif rank_random_ok and rank_fixed_ok and accuracy_ok and placebo_ok:
        verdict = "RANDOMIZED_INSTRUMENT_IDENTIFIES_IRF"
    elif rank_random_ok and rank_fixed_ok:
        verdict = "FIXED_TIMING_NONIDENTIFIED_RANDOMIZATION_REQUIRED"
    else:
        verdict = "INCONCLUSIVE"
    return {
        "verdict": verdict,
        "criteria": {
            "delivery_ok": delivery_ok,
            "oracle_positive": oracle_positive,
            "rank_random_ok": rank_random_ok,
            "rank_fixed_ok": rank_fixed_ok,
            "accuracy_ok": accuracy_ok,
            "placebo_wait_oracle_zero_all_seeds": placebo_ok,
        },
    }


def run_measurement(seeds, episodes, horizon):
    t0 = time.time()
    report = {
        "protocol": PROTOCOL,
        "evidence_label": "[MEASURED SYNTHETIC CAUSAL-IDENTIFIABILITY PROBE]",
        "args": {"seeds": seeds, "episodes": episodes, "horizon": horizon},
        "cells": {k: {"role": v["role"], "dose": v["dose"], "mode": v["mode"]}
                  for k, v in CELLS.items()},
        "seed_results": {}, "aggregate": {},
    }
    for seed in seeds:
        skey = str(seed)
        report["seed_results"][skey] = {}
        for cell in CELLS:
            _cfg, episodes_rows = run_cell(seed, cell, episodes, horizon)
            report["seed_results"][skey][cell] = summarize_seed_cell(
                episodes_rows, horizon)
    for cell in CELLS:
        rows = [report["seed_results"][str(s)][cell] for s in seeds]
        report["aggregate"][cell] = aggregate_cell(rows)
    report["classification"] = classify(report["aggregate"])
    report["runtime_seconds"] = time.time() - t0
    report["scope"] = {
        "synthetic_only": True,
        "same_simulator_oracle": True,
        "oracle_is_estimator_consistency_reference_not_independent_truth": True,
        "real_world_evidence": False,
        "production_authorization": False,
        "neural_training": False,
        "scan_repair_claim": False,
    }
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=200)
    ap.add_argument("--horizon", type=int, default=24)
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=[9101, 9202, 9303, 9404, 9505, 9606, 9707, 9808])
    ap.add_argument("--out", default=ARTIFACT)
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()
    if args.smoke:
        args.seeds, args.episodes, args.out = [9101], 6, SMOKE_ARTIFACT
    report = run_measurement(args.seeds, args.episodes, args.horizon)
    if args.smoke:
        report["evidence_label"] = "[SMOKE_PLUMBING_ONLY]"
        report["classification"]["verdict"] = "SMOKE_PLUMBING_ONLY"
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print(json.dumps({
        "artifact": args.out,
        "runtime_seconds": report["runtime_seconds"],
        "verdict": report["classification"]["verdict"],
        "criteria": report["classification"]["criteria"],
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
