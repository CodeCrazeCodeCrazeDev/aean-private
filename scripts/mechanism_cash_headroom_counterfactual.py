"""mechanism-cash-headroom-counterfactual-v1.

Decision-relevant mechanism endpoint: in paired settle-delay economy
states, replay a grid of immediate SPEND fractions and measure whether
each transition-model arm can locate the maximum safe spend frontier.
This sharpens the earlier binary spend-safety test into a continuous
headroom error while avoiding the trivial monotonic ordering of pure
spend sizes.

Synthetic mechanism diagnostic only. It is not real-world evidence and
not independent architecture qualification.
"""
import argparse
import copy
import hashlib
import json
import math
import os
import random
import sys
import time
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from awi.collect import collect_records, as_pairs          # noqa: E402
from awi.constructor import ConstructedTransition, LagFeatureRidge, scan_settle_lag  # noqa: E402
from awi.decide import RUNWAY_FLOOR, _predict_cash_path    # noqa: E402
from awi.harness import predict_arm                              # noqa: E402
from awi.gru import GRUTransition                         # noqa: E402
from belief.forecaster import PersistTransition, RidgeTransition  # noqa: E402
from env.economy import BINS_PER_FIELD, EconomyConfig, EconomyEnv  # noqa: E402

# Reuse the already audited arm-construction surface and matrix layout.
from scripts.mechanism_counterfactual_ordering import build_arms  # noqa: E402

ARMS = ("persist", "stale", "retrain_plain", "pooled", "constructed",
        "constructed_feat", "oracle", "gru_pooled")
NONORACLE_CONTROLS = tuple(a for a in ARMS if a != "oracle")

# Uniform cash-fraction grid. 0 is WAIT; nonzero entries are SPEND.
GRID = [round(0.05 * i, 2) for i in range(11)]
EPS = 1e-9
MIN_SCORED_STATES = 100
MAX_GATE_SATURATION = 0.50
MAX_WAIT_UNSAFE_RATE = 0.50
MAX_NONMONOTONE_RATE = 0.30
ORACLE_MAX_FRONTIER_ERR = 0.05
ORACLE_MAX_FALSE_APPROVE = 0.10
SPECIFICITY_MAX_MARGIN = 0.02
SUPPORT_MARGIN = 0.05
NULL_MARGIN = 0.02


def _grid_key(frac):
    return f"{frac:.2f}"


def replay_spend_grid(env, records, k):
    """Replay WAIT/SPEND fractions from each captured pre-decision snapshot.

    Safety follows awi.decide.spend_safety_labels semantics, with the
    runway floor evaluated against each replayed month's burn: unsafe iff
    cash <= 0 or cash < burn_t * RUNWAY_FLOOR at any month in the window.
    Fractions rejected by the env's immediate runway gate are inadmissible
    rather than silently safe, preventing the hard gate from masquerading
    as mechanism knowledge.
    """
    rows = []
    for idx, rec in enumerate(records):
        if rec.get("snap") is None:
            continue
        outcomes = {}
        admissible_fracs = []
        blocked = False
        for frac in GRID:
            key = _grid_key(frac)
            if blocked:
                outcomes[key] = {"frac": frac, "admissible": False,
                                 "gated": True, "safe": False,
                                 "min_margin": None, "steps_replayed": 0,
                                 "cash_terminal": None, "shock": False,
                                 "whale": False}
                continue
            env.restore(rec["snap"])
            if not hasattr(env, "trace"):
                env.trace = []
            action = 10 if frac == 0.0 else 6
            params = [0.0] * 4 if frac == 0.0 else [frac, 0.0, 0.0, 0.0]
            _, _, done, info = env.step(action, list(params))
            gated = bool(info.get("gated", False))
            if frac > 0.0 and gated:
                # The survival gate is monotone in immediate spend size:
                # once blocked, all larger fractions are inadmissible too.
                outcomes[key] = {"frac": frac, "admissible": False,
                                 "gated": True, "safe": False,
                                 "min_margin": None, "steps_replayed": 0,
                                 "cash_terminal": None, "shock": False,
                                 "whale": False}
                blocked = True
                continue

            min_margin = env.state.cash - env.state.burn * RUNWAY_FLOOR
            cash_terminal = env.state.cash
            whale = bool(getattr(env, "_whale_loss", False))
            steps = 1
            for _ in range(k - 1):
                if done:
                    break
                _, _, done, _ = env.step(10, [0.0] * 4)
                steps += 1
                cash_terminal = env.state.cash
                margin = env.state.cash - env.state.burn * RUNWAY_FLOOR
                min_margin = min(min_margin, margin)
                whale = whale or bool(getattr(env, "_whale_loss", False))
            cash_nonpositive = env.state.cash <= 0
            unsafe = cash_nonpositive or min_margin < 0
            shock = bool(getattr(env, "_shocked", False))
            outcomes[key] = {"frac": frac, "admissible": not gated,
                             "gated": gated, "safe": not unsafe,
                             "min_margin": float(min_margin),
                             "steps_replayed": steps,
                             "cash_terminal": float(cash_terminal),
                             "shock": shock, "whale": whale}
            if not gated:
                admissible_fracs.append(frac)

        gate_boundary = max(admissible_fracs) if admissible_fracs else 0.0
        admissible_outcomes = [outcomes[_grid_key(f)] for f in admissible_fracs]
        safe_fracs = [o["frac"] for o in admissible_outcomes if o["safe"]]
        wait_safe = outcomes[_grid_key(0.0)]["safe"]
        f_true = max(safe_fracs) if safe_fracs and wait_safe else None
        seen_unsafe = False
        nonmonotone = False
        for o in sorted(admissible_outcomes, key=lambda z: z["frac"]):
            if not o["safe"]:
                seen_unsafe = True
            elif seen_unsafe:
                nonmonotone = True
        rows.append({
            "rec_index": idx, "t": rec["t"], "cash_t": rec["cash_t"],
            "outcomes": outcomes, "admissible_fracs": admissible_fracs,
            "gate_boundary": gate_boundary, "wait_safe": wait_safe,
            "f_true": f_true, "nonmonotone": nonmonotone,
            "any_shock": any(o["shock"] for o in outcomes.values()),
            "any_whale": any(o["whale"] for o in outcomes.values()),
        })
    return rows


def predicted_spend_path(arms, arm_name, rec, frac, k):
    """Predicted cash-bin path for frac then WAITs, using only information
    available at the decision month."""
    action = 10 if frac == 0.0 else 6
    params = [0.0] * 4 if frac == 0.0 else [frac, 0.0, 0.0, 0.0]
    ctx = {"feat_seq": list(rec["feat_seq"]),
           "act_seq": list(rec["act_seq"][:-1])}
    class _T:
        @staticmethod
        def next_bins(o, a, p, c):
            return predict_arm(arm_name, arms, o, a, p, c)
    return _predict_cash_path(_T, rec["obs"], rec["feat"],
                              rec["rev_seq"][:rec["t"]], action, params,
                              k, extra_ctx=ctx)


def eval_headroom_cell(records, k, arms, delay):
    cfg = EconomyConfig(horizon_months=200, settle_delay_months=delay)
    scratch = EconomyEnv(cfg)
    rows = replay_spend_grid(scratch, records, k)
    burn_bins = BINS_PER_FIELD

    state_metrics = []
    diagnostics = defaultdict(float)
    diagnostics["n_snapshots"] = len(rows)
    for row in rows:
        rec = records[row["rec_index"]]
        admissible = row["admissible_fracs"]
        diagnostics["wait_unsafe"] += int(not row["wait_safe"])
        diagnostics["nonmonotone"] += int(row["nonmonotone"])
        diagnostics["shock_states"] += int(row["any_shock"])
        diagnostics["whale_states"] += int(row["any_whale"])
        if row["f_true"] is None:
            diagnostics["censored_no_safe_wait"] += 1
            continue
        diagnostics["scored_states"] += 1
        diagnostics["gate_saturated"] += int(row["f_true"] >= row["gate_boundary"] - EPS)
        diagnostics["zero_frontier"] += int(row["f_true"] <= EPS)
        thr = int((rec["feat"][7] * 2.0 * RUNWAY_FLOOR / 5.0) * burn_bins)
        sm = {"f_true": row["f_true"], "gate_boundary": row["gate_boundary"]}
        for arm in ARMS:
            zero_pred_safe = False
            f_hat = 0.0
            # Full-grid scan; never bisect because marketing benefit can make
            # safety mildly non-monotone near the boundary.
            for frac in admissible:
                path = predicted_spend_path(arms, arm, rec, frac, k)
                pred_safe = min(path) >= thr
                if frac == 0.0:
                    zero_pred_safe = pred_safe
                elif pred_safe:
                    f_hat = frac
            sm[arm] = {
                "f_hat": f_hat,
                "frontier_abs_err": abs(f_hat - row["f_true"]),
                "frontier_overestimate": max(0.0, f_hat - row["f_true"]),
                "frontier_underestimate": max(0.0, row["f_true"] - f_hat),
                "false_approve": f_hat > row["f_true"] + EPS,
                "choice_min_margin": row["outcomes"][_grid_key(f_hat)]["min_margin"],
                "choice_unsafe": not row["outcomes"][_grid_key(f_hat)]["safe"],
                "zero_predicted_safe": bool(zero_pred_safe),
            }
        state_metrics.append(sm)

    arm_metrics = {}
    n = max(1, len(state_metrics))
    for arm in ARMS:
        vals = [s[arm] for s in state_metrics]
        arm_metrics[arm] = {
            "n": len(vals),
            "frontier_mae": sum(v["frontier_abs_err"] for v in vals) / n if vals else None,
            "frontier_overestimate_mean": sum(v["frontier_overestimate"] for v in vals) / n if vals else None,
            "frontier_underestimate_mean": sum(v["frontier_underestimate"] for v in vals) / n if vals else None,
            "false_approve_rate": sum(v["false_approve"] for v in vals) / n if vals else None,
            "choice_mean_min_margin": (sum(v["choice_min_margin"] for v in vals) / n
                                       if vals else None),
            "choice_unsafe_rate": sum(v["choice_unsafe"] for v in vals) / n if vals else None,
            "zero_predicted_safe_rate": sum(v["zero_predicted_safe"] for v in vals) / n if vals else None,
        }
    nsnap = max(1, len(rows))
    diag = dict(diagnostics)
    diag.update({
        "wait_unsafe_rate": diagnostics["wait_unsafe"] / nsnap,
        "nonmonotone_rate": diagnostics["nonmonotone"] / nsnap,
        "shock_state_rate": diagnostics["shock_states"] / nsnap,
        "whale_state_rate": diagnostics["whale_states"] / nsnap,
        "scored_state_rate": diagnostics["scored_states"] / nsnap,
        "gate_saturation_rate": (diagnostics["gate_saturated"] /
                                 max(1, diagnostics["scored_states"])),
        "zero_frontier_rate": (diagnostics["zero_frontier"] /
                               max(1, diagnostics["scored_states"])),
    })
    return {"n_snapshots": len(rows), "scored_states": len(state_metrics),
            "arms": arm_metrics, "diagnostics": diag,
            "state_metrics": state_metrics}


def combine_arm_metrics(cells):
    pooled = {}
    for arm in ARMS:
        total_n = sum(c["arms"][arm]["n"] for c in cells)
        z = {"n": total_n}
        for key in ("frontier_mae", "frontier_overestimate_mean",
                    "frontier_underestimate_mean", "false_approve_rate",
                    "choice_mean_min_margin", "choice_unsafe_rate",
                    "zero_predicted_safe_rate"):
            vals = []
            for c in cells:
                n = c["arms"][arm]["n"]
                v = c["arms"][arm][key]
                if n and v is not None:
                    vals.append(v * n)
            z[key] = sum(vals) / total_n if total_n and vals else None
        pooled[arm] = z
    return pooled


def combine_diag(cells):
    snaps = sum(c["n_snapshots"] for c in cells)
    scored = sum(c["scored_states"] for c in cells)
    def w(key, denom_cells=None):
        num = 0.0
        den = 0
        for c in cells:
            d = c["diagnostics"]
            weight = c["n_snapshots"] if denom_cells is None else denom_cells(c)
            if weight and d.get(key) is not None:
                num += d[key] * weight
                den += weight
        return num / den if den else None
    scored_weight = lambda c: c["scored_states"]
    return {
        "n_snapshots": snaps,
        "scored_states": scored,
        "scored_state_rate": scored / snaps if snaps else None,
        "wait_unsafe_rate": w("wait_unsafe_rate"),
        "nonmonotone_rate": w("nonmonotone_rate"),
        "shock_state_rate": w("shock_state_rate"),
        "whale_state_rate": w("whale_state_rate"),
        "gate_saturation_rate": w("gate_saturation_rate", scored_weight),
        "zero_frontier_rate": w("zero_frontier_rate", scored_weight),
    }


def err(arm_metrics):
    v = arm_metrics.get("frontier_mae")
    return float("inf") if v is None else v


def family_summary(cells):
    pooled = combine_arm_metrics(cells)
    diag = combine_diag(cells)
    strongest = min(NONORACLE_CONTROLS, key=lambda a: err(pooled[a]))
    margin = err(pooled[strongest]) - err(pooled["constructed"])
    oracle_err = err(pooled["oracle"])
    oracle_false = pooled["oracle"].get("false_approve_rate")
    return {"pooled": pooled, "diagnostics": diag,
            "strongest_nonoracle": strongest,
            "constructed_error_margin": margin,
            "endpoint_gates": {
                "enough_scored_states": diag["scored_states"] >= MIN_SCORED_STATES,
                "wait_unsafe_rate_ok": (diag["wait_unsafe_rate"] is not None
                                        and diag["wait_unsafe_rate"] <= MAX_WAIT_UNSAFE_RATE),
                "gate_not_saturated": (diag["gate_saturation_rate"] is not None
                                       and diag["gate_saturation_rate"] <= MAX_GATE_SATURATION),
                "nonmonotone_rate_ok": (diag["nonmonotone_rate"] is not None
                                        and diag["nonmonotone_rate"] <= MAX_NONMONOTONE_RATE),
                "oracle_frontier_calibrated": oracle_err <= ORACLE_MAX_FRONTIER_ERR,
                "oracle_false_approve_ok": (oracle_false is not None
                                            and oracle_false <= ORACLE_MAX_FALSE_APPROVE),
            }}


def classify(report):
    fams = report["family_summaries"]
    endpoint_ok = all(all(fams[str(d)]["endpoint_gates"].values())
                      for d in (3, 6))
    spec_margin = fams["specificity"]["constructed_error_margin"]
    specificity_ok = spec_margin <= SPECIFICITY_MAX_MARGIN
    replication = report["replication"]
    replicated = replication["n_positive"] >= 2 and replication["n_negative"] == 0
    margins = [fams[str(d)]["constructed_error_margin"] for d in (3, 6)]
    if not endpoint_ok:
        verdict = "ENDPOINT_UNINFORMATIVE_ORACLE_OR_TRIVIALITY_GATE_FAILED"
    elif not specificity_ok:
        verdict = "MECHANISM_VALUE_NOT_SPECIFIC"
    elif all(m >= SUPPORT_MARGIN for m in margins) and replicated:
        verdict = "MECHANISM_HEADROOM_VALUE_SUPPORTED"
    elif any(m < NULL_MARGIN for m in margins) or replication["n_negative"] >= 2:
        verdict = "MECHANISM_HEADROOM_VALUE_NOT_SUPPORTED"
    else:
        verdict = "MECHANISM_HEADROOM_VALUE_INCONCLUSIVE"
    return {"endpoint_ok": endpoint_ok, "specificity_ok": specificity_ok,
            "replication_ok": replicated, "delay_margins": margins,
            "specificity_margin": spec_margin, "verdict": verdict}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/mechanism_cash_headroom_counterfactual.json")
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--train-episodes", type=int, default=12)
    ap.add_argument("--probe-episodes", type=int, default=12)
    ap.add_argument("--eval-episodes", type=int, default=12)
    ap.add_argument("--train-seeds", type=int, nargs="+", default=[50, 51, 52])
    ap.add_argument("--eval-replicates", type=int, default=2)
    ap.add_argument("--gru-steps", type=int, default=350)
    ap.add_argument("--gru-hid", type=int, default=64)
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()
    if args.smoke:
        args.train_seeds = [50]
        args.train_episodes = args.probe_episodes = 4
        args.eval_episodes = 3
        args.eval_replicates = 1
        args.gru_steps = 20
        args.out = "data/mechanism_cash_headroom_counterfactual_smoke.json"

    t0 = time.time()
    families = {}
    detections = {}
    # k = D+2 covers the trough while delayed inflows settle; D0 specificity
    # uses the same formula (k=2).
    for delay, label in [(3, "3"), (6, "6"), (0, "specificity")]:
        cells = {}
        k = delay + 2
        for tseed in args.train_seeds:
            train = collect_records(
                args.train_episodes, seed=tseed, horizon=args.horizon,
                cfg=EconomyConfig(horizon_months=args.horizon))
            stale = RidgeTransition.fit(as_pairs(train))
            probe = collect_records(
                args.probe_episodes, seed=tseed * 1000 + 6000,
                horizon=args.horizon,
                cfg=EconomyConfig(horizon_months=args.horizon,
                                  settle_delay_months=delay))
            prop, arms = build_arms(train, probe, stale, delay,
                                    args.gru_steps, args.gru_hid, tseed)
            detections[f"{label}_t{tseed}"] = {
                "decided": prop.decided, "lag": prop.lag, "err": prop.err,
                "err0": prop.err0, "n": prop.n, "reason": prop.reason,
                "scores": prop.scores}
            eval_cache = {}
            for er in range(args.eval_replicates):
                es = 53000 + er
                if es not in eval_cache:
                    print(f"  [collect/eval] d{delay} t{tseed} k{k} e{es}", flush=True)
                    eval_cache[es] = collect_records(
                        args.eval_episodes, seed=es, horizon=args.horizon,
                        cfg=EconomyConfig(horizon_months=args.horizon,
                                          settle_delay_months=delay),
                        capture_spends=True)
                res = eval_headroom_cell(eval_cache[es], k, arms, delay)
                cells[f"t{tseed}_d{delay}_k{k}_e{es}"] = res
        families[label] = {
            "delay": delay, "k": k,
            "label": ("in-distribution settle=0 specificity control"
                      if delay == 0 else f"settle delay {delay}"),
            "cells": cells}

    summaries = {lab: family_summary(list(fam["cells"].values()))
                 for lab, fam in families.items()}
    # Replication unit is the training seed, pooling eval replicates. A cell
    # margin is control error minus constructed error (positive = better).
    replication_margins = []
    for delay in (3, 6):
        for tseed in args.train_seeds:
            subset = [c for lab, c in families[str(delay)]["cells"].items()
                      if lab.startswith(f"t{tseed}_")]
            fs = family_summary(subset)
            replication_margins.append({
                "delay": delay, "train_seed": tseed,
                "margin": fs["constructed_error_margin"],
                "constructed_mae": fs["pooled"]["constructed"]["frontier_mae"],
                "strongest_nonoracle": fs["strongest_nonoracle"]})
    positive = sum(1 for r in replication_margins if r["margin"] > 0)
    negative = sum(1 for r in replication_margins if r["margin"] < 0)
    report = {
        "experiment": "mechanism-cash-headroom-counterfactual-v1",
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "wall_seconds": time.time() - t0,
        "grid": GRID,
        "safety_rule": ("unsafe iff cash <= 0 or cash < burn_t * 3.0 at any "
                        "month in the replay window; gated nonzero spends are "
                        "inadmissible; full grid scan"),
        "families": families, "family_summaries": summaries,
        "detections": detections,
        "replication": {"unit": "training_seed_pooled_eval_replicates",
                         "cells": replication_margins,
                         "n_positive": positive, "n_negative": negative},
        "args": vars(args),
        "scope": "synthetic mechanism diagnostic only; not independent qualification",
        "smoke": bool(args.smoke),
    }
    verdict = classify(report)
    report["classification"] = verdict
    report["verdict"] = ("SMOKE_NO_SCIENTIFIC_VERDICT" if args.smoke
                         else verdict["verdict"])
    payload = json.dumps(report, indent=1)
    report["artifact_sha256_before_write"] = hashlib.sha256(
        payload.encode()).hexdigest()
    with open(args.out, "w") as f:
        json.dump(report, f, indent=1)
    print(json.dumps({"verdict": report["verdict"], "out": args.out,
                      "wall_seconds": report["wall_seconds"],
                      "classification": verdict}, indent=1))


if __name__ == "__main__":
    main()
