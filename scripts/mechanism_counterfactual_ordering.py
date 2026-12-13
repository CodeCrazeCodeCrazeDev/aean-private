"""mechanism-counterfactual-ordering-v1.

Cash-trough counterfactual action ordering in the synthetic economy.
Predeclared in NEURAL_ARCHITECTURE_RESEARCH/EXPERIMENT_MANIFEST.json.
This is a mechanism-validity diagnostic, not independent qualification.

Usage:
  PYTHONPATH=. python scripts/mechanism_counterfactual_ordering.py --smoke
  PYTHONPATH=. python scripts/mechanism_counterfactual_ordering.py
"""
import argparse
import copy
import json
import math
import os
import sys
import time
from collections import defaultdict

import numpy as np
import torch

torch.set_num_threads(1)

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from awi.collect import collect_records, as_pairs
from awi.constructor import (scan_settle_lag, ConstructedTransition,
                             LagFeatureRidge)
from awi.decide import _predict_cash_path, _debin, RUNWAY_FLOOR
from awi.gru import GRUTransition
from awi.harness import make_ctx, predict_arm
from belief.forecaster import PersistTransition, RidgeTransition
from env.economy import EconomyConfig, EconomyEnv

PROTOCOL = "mechanism-counterfactual-ordering-v1"

CANDIDATES = [
    {"name": "WAIT", "action": 10, "params": [0.0, 0.0, 0.0, 0.0],
     "role": "anchor"},
    {"name": "SPEND05", "action": 6, "params": [0.05, 0.0, 0.0, 0.0],
     "role": "primary"},
    {"name": "SPEND15", "action": 6, "params": [0.15, 0.0, 0.0, 0.0],
     "role": "primary"},
    {"name": "SPEND30", "action": 6, "params": [0.30, 0.0, 0.0, 0.0],
     "role": "primary"},
    {"name": "SPEND50", "action": 6, "params": [0.50, 0.0, 0.0, 0.0],
     "role": "primary"},
    {"name": "BUILD15", "action": 1, "params": [0.15, 0.0, 0.0, 0.0],
     "role": "cross_action"},
    {"name": "BUY15", "action": 2, "params": [0.15, 0.0, 0.0, 0.0],
     "role": "cross_action"},
    {"name": "HIRE10", "action": 3, "params": [0.10, 0.0, 0.0, 0.0],
     "role": "directional_anchor_not_primary"},
]
PRIMARY_NAMES = [c["name"] for c in CANDIDATES
                 if c["role"] != "directional_anchor_not_primary"]
CAND_BY_NAME = {c["name"]: c for c in CANDIDATES}
MAIN_CELLS = [(3, 4), (3, 5), (6, 7), (6, 8)]
SPECIFICITY_CELL = (0, 4)
TRAIN_SEEDS = [50, 51, 52]
EVAL_SEEDS = [53000, 53001, 53002, 53003]
CONTROL_TRAIN_SEEDS = [50]
CONTROL_EVAL_SEEDS = [53000]
ARMS = ["persist", "stale", "retrain_plain", "pooled", "constructed",
        "constructed_feat", "oracle", "gru_pooled"]
NONORACLE_CONTROLS = [a for a in ARMS if a not in ("constructed", "oracle")]
EPS = 0.02
MIN_EQUAL_COST_PAIRS = 100
REPLAY_CASH_TOLERANCE = 1e-9
SPEND_ACTIONS = (1, 2, 6)


def margin_floor(rec):
    return rec["feat"][7] * 2.0 * RUNWAY_FLOOR


def immediate_spend(rec, cand):
    a, p = cand["action"], cand["params"]
    return rec["cash_t"] * p[0] if a in SPEND_ACTIONS else 0.0


def replay_candidates(env, records, k):
    """Realized paired candidate labels from pre-action snapshots.

    Returns one row per snapshot record. Candidate feasibility is evaluated
    before replay; infeasible candidates are excluded rather than silently
    collapsing to WAIT. The constant snapshot-burn floor isolates the cash
    settlement mechanism from the separate burn-prediction problem.
    """
    rows = []
    replay_abs_err = []
    for idx, rec in enumerate(records):
        if rec.get("snap") is None:
            continue
        floor = margin_floor(rec)
        row = {"rec_index": idx, "t": rec["t"], "cash_t": rec["cash_t"],
               "floor": floor, "candidates": {}}
        for cand in CANDIDATES:
            env.restore(rec["snap"])
            a, p = cand["action"], list(cand["params"])
            if env._gated(a, p):
                row["candidates"][cand["name"]] = {
                    "feasible": False,
                    "reason": "runway_gate_before_replay",
                }
                continue
            margins = []
            cash_path = []
            _, _, done, info = env.step(a, p)
            cash_path.append(env.state.cash)
            margins.append(env.state.cash - floor)
            for _h in range(1, k):
                if done or env.state.cash <= 0:
                    break
                _, _, done, _info = env.step(10, [0.0] * 4)
                cash_path.append(env.state.cash)
                margins.append(env.state.cash - floor)
            min_margin = min(margins) if margins else -float("inf")
            trough_rel = int(np.argmin(margins)) if margins else 0
            row["candidates"][cand["name"]] = {
                "feasible": True,
                "min_margin": float(min_margin),
                "terminal_margin": float(margins[-1]),
                "unsafe": bool(min_margin < 0.0),
                "trough_rel": trough_rel,
                "steps_replayed": len(margins),
                "spend_amount": float(immediate_spend(rec, cand)),
                "cash_path": [float(x) for x in cash_path],
            }
        # Sanity: replaying the recorded action must reproduce the recorded
        # first-step cash. step() applies the same gate, so use the raw action.
        env.restore(rec["snap"])
        env.step(rec["action"], list(rec["params"]))
        err = abs(env.state.cash - rec["cash_next"])
        replay_abs_err.append(err)
        row["recorded_replay_cash_abs_err"] = float(err)
        rows.append(row)
    return rows, max(replay_abs_err or [0.0])


class _ArmWrap:
    def __init__(self, name, arms):
        self.name = name
        self.arms = arms

    def next_bins(self, o, a, p, c):
        return predict_arm(self.name, self.arms, o, a, p, c)


def predicted_margins(arms, arm_name, rec, cand, k):
    """Predicted candidate margins under the shared WAIT-followup convention."""
    floor = margin_floor(rec)
    wrap = _ArmWrap(arm_name, arms)
    ctx = copy.deepcopy(make_ctx(rec))
    path = _predict_cash_path(
        wrap, rec["obs"], rec["feat"], rec["rev_seq"][:rec["t"]],
        cand["action"], list(cand["params"]), k, extra_ctx=ctx)
    margins = [_debin(int(b)) * 5.0 - floor for b in path]
    return {"min_margin": float(min(margins)),
            "unsafe": bool(min(margins) < 0.0),
            "trough_rel": int(np.argmin(margins)),
            "path_margins": [float(x) for x in margins]}


def _pair_outcome(real_diff, pred_diff, eps=EPS):
    if abs(real_diff) <= eps:
        return None
    if abs(pred_diff) <= eps:
        return 0.5
    return float((real_diff > 0) == (pred_diff > 0))


def score_rows(rows, predictions):
    """Arm-independent realized rows + arm predictions -> pair metrics.

    Primary pairs are the equal-immediate-cost cross-action contrasts
    (SPEND15/BUILD15/BUY15). Spend-size sweeps are retained only as a
    triviality diagnostic: they often reduce to "less immediate debit is
    better" and cannot isolate mechanism knowledge. WAIT/HIRE is reported
    as a directional anchor, not part of the primary score.
    """
    out = {a: {"pair_correct": 0.0, "pair_count": 0,
               "unsafe_tp": 0, "unsafe_fp": 0, "unsafe_fn": 0, "unsafe_tn": 0}
           for a in ARMS}
    spend_heuristic = {"correct": 0.0, "count": 0}
    declining = 0
    feasible_primary = 0
    unsafe_count = 0
    hire_pairs = hire_worse = 0
    equal_cost_possible = 0
    equal_cost_realized_ties = 0
    equal_cost_names = ("SPEND15", "BUILD15", "BUY15")
    for row in rows:
        ri = row["rec_index"]
        cands = row["candidates"]
        feasible_primary += sum(
            1 for n in PRIMARY_NAMES
            if cands.get(n, {}).get("feasible"))
        for n in PRIMARY_NAMES:
            c = cands.get(n)
            if c and c.get("feasible"):
                declining += int(c["trough_rel"] > 0)
                unsafe_count += int(c["unsafe"])
        if cands.get("HIRE10", {}).get("feasible") and                 cands.get("WAIT", {}).get("feasible"):
            hire_pairs += 1
            hire_worse += int(cands["HIRE10"]["min_margin"]
                              < cands["WAIT"]["min_margin"])

        primary_names = [n for n in PRIMARY_NAMES
                         if cands.get(n, {}).get("feasible")]

        # Diagnostic triviality control across unequal immediate spends.
        for i, ni in enumerate(primary_names):
            for nj in primary_names[i + 1:]:
                si = cands[ni]["spend_amount"]
                sj = cands[nj]["spend_amount"]
                if abs(si - sj) <= EPS:
                    continue
                rd = (cands[ni]["min_margin"]
                      - cands[nj]["min_margin"])
                if abs(rd) <= EPS:
                    continue
                hd = sj - si       # less spend -> higher margin
                hs = _pair_outcome(rd, hd)
                if hs is not None:
                    spend_heuristic["correct"] += hs
                    spend_heuristic["count"] += 1

        # Primary mechanism-sensitive stratum: equal immediate cash cost,
        # different action type/future consequence pathway.
        eq_names = [n for n in equal_cost_names
                    if cands.get(n, {}).get("feasible")]
        for i, ni in enumerate(eq_names):
            for nj in eq_names[i + 1:]:
                # Same action fraction and same state imply the same
                # immediate debit; retain the explicit check as a contract.
                if abs(cands[ni]["spend_amount"]
                       - cands[nj]["spend_amount"]) > EPS:
                    continue
                equal_cost_possible += 1
                rd = (cands[ni]["min_margin"]
                      - cands[nj]["min_margin"])
                if abs(rd) <= EPS:
                    equal_cost_realized_ties += 1
                    continue
                for arm in ARMS:
                    pd = (predictions[arm][ri][ni]["min_margin"]
                          - predictions[arm][ri][nj]["min_margin"])
                    sc = _pair_outcome(rd, pd)
                    if sc is not None:
                        out[arm]["pair_correct"] += sc
                        out[arm]["pair_count"] += 1

        # Binary safety classification remains a secondary endpoint over
        # feasible primary (non-HIRE) candidates.
        for n in primary_names:
            real_unsafe = cands[n]["unsafe"]
            for arm in ARMS:
                pred_unsafe = predictions[arm][ri][n]["unsafe"]
                key = ("unsafe_tp" if pred_unsafe and real_unsafe else
                       "unsafe_fp" if pred_unsafe and not real_unsafe else
                       "unsafe_fn" if (not pred_unsafe) and real_unsafe else
                       "unsafe_tn")
                out[arm][key] += 1
    for arm in ARMS:
        st = out[arm]
        st["pair_accuracy"] = (st["pair_correct"] / st["pair_count"]
                               if st["pair_count"] else None)
        total = sum(st[k] for k in
                    ("unsafe_tp", "unsafe_fp", "unsafe_fn", "unsafe_tn"))
        st["unsafe_accuracy"] = ((st["unsafe_tp"] + st["unsafe_tn"]) / total
                                 if total else None)
        st["unsafe_false_approve"] = (st["unsafe_fn"] / max(1, st["unsafe_fn"] + st["unsafe_tn"]))
    diagnostics = {
        "declining_trough_fraction": (declining / feasible_primary
                                      if feasible_primary else None),
        "declining_trough_count": declining,
        "unsafe_rate": (unsafe_count / feasible_primary
                        if feasible_primary else None),
        "unsafe_count": unsafe_count,
        "feasible_primary_replays": feasible_primary,
        "equal_cost_possible_pairs": equal_cost_possible,
        "equal_cost_realized_ties": equal_cost_realized_ties,
        "equal_cost_scored_pairs": equal_cost_possible - equal_cost_realized_ties,
        "spend_heuristic_accuracy": (spend_heuristic["correct"]
                                     / spend_heuristic["count"]
                                     if spend_heuristic["count"] else None),
        "spend_heuristic_correct": spend_heuristic["correct"],
        "spend_heuristic_pairs": spend_heuristic["count"],
        "hire_worse_than_wait_rate": (hire_worse / hire_pairs
                                      if hire_pairs else None),
        "hire_pairs": hire_pairs,
    }
    return out, diagnostics


def build_arms(train, probe, stale, true_delay, gru_steps, gru_hid, seed):
    prop = scan_settle_lag(probe)
    arms = {
        "persist": PersistTransition(),
        "stale": stale,
        "retrain_plain": RidgeTransition.fit(as_pairs(probe)),
        "pooled": RidgeTransition.fit(as_pairs(train + probe)),
        "constructed": ConstructedTransition(
            stale, prop.lag if prop.decided == "promote" else 0),
        "constructed_feat": LagFeatureRidge.fit(probe, as_pairs(probe)),
        "oracle": ConstructedTransition(stale, true_delay),
    }
    if gru_steps > 0:
        arms["gru_pooled"] = GRUTransition.fit(
            train + probe, steps=gru_steps, hid=gru_hid, seed=seed + 1)
    else:
        # Keep the arm surface stable for smoke plumbing without spending
        # meaningful compute; the smoke is not interpreted scientifically.
        arms["gru_pooled"] = arms["pooled"]
    return prop, arms


def eval_cell(records, k, arms, delay):
    # The replay clock must not inherit the snapshot month as a terminal
    # horizon: labels are counterfactual branches, so use a long horizon
    # and stop after k months/death rather than at the source episode end.
    cfg = EconomyConfig(horizon_months=200, settle_delay_months=delay)
    scratch = EconomyEnv(cfg)
    rows, max_err = replay_candidates(scratch, records, k)
    predictions = {a: defaultdict(dict) for a in ARMS}
    for row in rows:
        rec = records[row["rec_index"]]
        for cand in CANDIDATES:
            name = cand["name"]
            if not row["candidates"][name].get("feasible"):
                continue
            for arm in ARMS:
                predictions[arm][row["rec_index"]][name] = predicted_margins(
                    arms, arm, rec, cand, k)
    arm_metrics, diagnostics = score_rows(rows, predictions)
    return {"n_snapshots": len(rows),
            "recorded_replay_max_cash_abs_err": float(max_err),
            "arms": arm_metrics,
            "diagnostics": diagnostics}


def combine_metrics(cells):
    """Weighted-pool metrics across cell result dictionaries."""
    pooled = {}
    for arm in ARMS:
        keys = ["pair_correct", "pair_count", "unsafe_tp", "unsafe_fp",
                "unsafe_fn", "unsafe_tn"]
        z = {k: sum(c["arms"][arm][k] for c in cells) for k in keys}
        z["pair_accuracy"] = (z["pair_correct"] / z["pair_count"]
                              if z["pair_count"] else None)
        total = z["unsafe_tp"] + z["unsafe_fp"] + z["unsafe_fn"] + z["unsafe_tn"]
        z["unsafe_accuracy"] = ((z["unsafe_tp"] + z["unsafe_tn"]) / total
                                if total else None)
        z["unsafe_false_approve"] = (z["unsafe_fn"] / max(1, z["unsafe_fn"] + z["unsafe_tn"]))
        pooled[arm] = z
    return pooled


def combine_diag(cells):
    feasible = sum(c["diagnostics"]["feasible_primary_replays"] for c in cells)
    declining = sum(c["diagnostics"]["declining_trough_count"] for c in cells)
    unsafe = sum(c["diagnostics"]["unsafe_count"] for c in cells)
    spend_correct = sum(c["diagnostics"]["spend_heuristic_correct"] for c in cells)
    spend_pairs = sum(c["diagnostics"]["spend_heuristic_pairs"] for c in cells)
    equal_possible = sum(c["diagnostics"]["equal_cost_possible_pairs"] for c in cells)
    equal_ties = sum(c["diagnostics"]["equal_cost_realized_ties"] for c in cells)
    return {
        "declining_trough_fraction": (declining / feasible if feasible else None),
        "unsafe_rate": (unsafe / feasible if feasible else None),
        "spend_heuristic_accuracy": (spend_correct / spend_pairs if spend_pairs else None),
        "spend_heuristic_pairs": spend_pairs,
        "feasible_primary_replays": feasible,
        "equal_cost_possible_pairs": equal_possible,
        "equal_cost_realized_ties": equal_ties,
        "equal_cost_scored_pairs": equal_possible - equal_ties,
        "n_snapshots": sum(c["n_snapshots"] for c in cells),
        "recorded_replay_max_cash_abs_err": max(
            c["recorded_replay_max_cash_abs_err"] for c in cells),
    }


def acc(x):
    v = x.get("pair_accuracy")
    return -1.0 if v is None else v


def family_summary(cells):
    pooled = combine_metrics(cells)
    diag = combine_diag(cells)
    strongest = max(NONORACLE_CONTROLS, key=lambda a: acc(pooled[a]))
    margin = acc(pooled["constructed"]) - acc(pooled[strongest])
    oracle_margin = acc(pooled["oracle"]) - max(acc(pooled["persist"]),
                                                acc(pooled["stale"]))
    return {"pooled": pooled, "diagnostics": diag,
            "strongest_nonoracle": strongest,
            "constructed_margin": margin,
            "oracle_margin_over_max_persist_stale": oracle_margin,
            "endpoint_gates": {
                "unsafe_base_rate_ok": (diag["unsafe_rate"] is not None
                                        and 0.10 <= diag["unsafe_rate"] <= 0.50),
                "declining_trough_ok": (diag["declining_trough_fraction"] is not None
                                        and diag["declining_trough_fraction"] >= 0.15),
                "enough_equal_cost_pairs": (diag["equal_cost_scored_pairs"] is not None
                                            and diag["equal_cost_scored_pairs"] >= MIN_EQUAL_COST_PAIRS),
                "oracle_sensitive": oracle_margin >= 0.05,
                "recorded_replay_sane": (diag["recorded_replay_max_cash_abs_err"]
                                         <= REPLAY_CASH_TOLERANCE),
            }}


def classify(report):
    fams = report["family_summaries"]
    endpoint_ok = all(all(fams[str(d)]["endpoint_gates"].values())
                      for d in (3, 6))
    spec_margin = fams["specificity"]["constructed_margin"]
    specificity_ok = spec_margin <= 0.02
    replication = report["replication"]
    rep_ok = all(replication[str(d)]["positive_seed_fraction"] >= 2 / 3
                 for d in (3, 6))
    support_margins = all(fams[str(d)]["constructed_margin"] >= 0.05
                          for d in (3, 6))
    if not endpoint_ok:
        return "MECHANISM_ORDERING_ENDPOINT_UNINFORMATIVE"
    if not specificity_ok:
        return "MECHANISM_ORDERING_FALSIFIED"
    if support_margins and rep_ok:
        return "MECHANISM_ORDERING_SUPPORTED"
    if not support_margins:
        return "MECHANISM_ORDERING_FALSIFIED"
    return "MECHANISM_ORDERING_MIXED"


def collect_eval_records(delay, eval_seed, episodes, horizon):
    cfg = EconomyConfig(horizon_months=horizon, settle_delay_months=delay,
                        seed=eval_seed)
    return collect_records(episodes, seed=eval_seed, horizon=horizon,
                           cfg=cfg, capture_spends=True)


def run_family(delay, ks, train_seeds, eval_seeds, args):
    family = {"cells": {}, "by_train_seed": defaultdict(list)}
    eval_cache = {}
    for es in eval_seeds:
        eval_cache[es] = collect_eval_records(delay, es, args.eval_episodes,
                                              args.horizon)
    for tseed in train_seeds:
        train = collect_records(args.train_episodes, seed=tseed,
                                horizon=args.horizon,
                                cfg=EconomyConfig(horizon_months=args.horizon))
        stale = RidgeTransition.fit(as_pairs(train))
        probe_cfg = EconomyConfig(horizon_months=args.horizon,
                                  settle_delay_months=delay)
        probe = collect_records(args.probe_episodes, seed=tseed * 1000 + 6000,
                                horizon=args.horizon, cfg=probe_cfg)
        prop, arms = build_arms(train, probe, stale, delay,
                                args.gru_steps, args.gru_hid, tseed)
        for k in ks:
            for es in eval_seeds:
                label = f"t{tseed}_d{delay}_k{k}_e{es}"
                print(f"  [eval] {label}", flush=True)
                res = eval_cell(eval_cache[es], k, arms, delay)
                res["train_seed"] = tseed
                res["eval_seed"] = es
                res["delay"] = delay
                res["k"] = k
                res["detect"] = {"lag": prop.lag, "decided": prop.decided,
                                 "err0": prop.err0, "err": prop.err}
                family["cells"][label] = res
                family["by_train_seed"][tseed].append(res)
    return family


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/mechanism_counterfactual_ordering.json")
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--train-episodes", type=int, default=24)
    ap.add_argument("--probe-episodes", type=int, default=10)
    ap.add_argument("--eval-episodes", type=int, default=12)
    ap.add_argument("--gru-steps", type=int, default=150)
    ap.add_argument("--gru-hid", type=int, default=64)
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()
    if args.smoke:
        args.train_episodes = 4
        args.probe_episodes = 4
        args.eval_episodes = 3
        args.gru_steps = 20
        if args.out == "data/mechanism_counterfactual_ordering.json":
            args.out = "data/mechanism_counterfactual_ordering_smoke.json"

    t0 = time.time()
    protocol = {
        "id": PROTOCOL,
        "candidates": CANDIDATES,
        "primary_candidates": PRIMARY_NAMES,
        "arms": ARMS,
        "main_cells": MAIN_CELLS,
        "specificity_cell": SPECIFICITY_CELL,
        "train_seeds": TRAIN_SEEDS,
        "eval_seeds": EVAL_SEEDS,
        "control_train_seeds": CONTROL_TRAIN_SEEDS,
        "control_eval_seeds": CONTROL_EVAL_SEEDS,
        "eps_cash_units": EPS,
        "args": {k: v for k, v in vars(args).items()
                 if isinstance(v, (int, float, str, bool, list))},
        "scope": "synthetic mechanism diagnostic only; not independent qualification",
        "smoke": args.smoke,
    }
    print(json.dumps({"protocol": protocol}, indent=1))

    if args.smoke:
        main_train, main_eval = [50], [53000]
        cells = [(3, 4)]
    else:
        main_train, main_eval = TRAIN_SEEDS, EVAL_SEEDS
        cells_by_delay = {3: [4, 5], 6: [7, 8]}

    families = {}
    family_summaries = {}
    replication = {}
    if args.smoke:
        fam = run_family(3, [4], main_train, main_eval, args)
        families["3"] = fam
        family_summaries["3"] = family_summary(list(fam["cells"].values()))
        # smoke has no scientific verdict; fill parallel structures for output shape
        families["6"] = {"cells": {}, "by_train_seed": {}}
        family_summaries["6"] = family_summaries["3"]
        replication["3"] = {"positive_seed_fraction": 1.0, "margins": {}}
        replication["6"] = replication["3"]
    else:
        for delay, ks in cells_by_delay.items():
            print(f"[family] d{delay} ks{ks}", flush=True)
            fam = run_family(delay, ks, main_train, main_eval, args)
            families[str(delay)] = fam
            all_cells = list(fam["cells"].values())
            family_summaries[str(delay)] = family_summary(all_cells)
            seed_fracs = {}
            pos = 0
            for tseed, rows in fam["by_train_seed"].items():
                fs = family_summary(rows)
                seed_fracs[str(tseed)] = fs["constructed_margin"]
                pos += int(fs["constructed_margin"] > 0.0)
            replication[str(delay)] = {
                "positive_seed_fraction": pos / max(1, len(fam["by_train_seed"])),
                "margins": seed_fracs,
            }

    print("[family] specificity d0 k4", flush=True)
    spec_train = CONTROL_TRAIN_SEEDS if not args.smoke else [50]
    spec_eval = CONTROL_EVAL_SEEDS if not args.smoke else [53000]
    spec = run_family(0, [4], spec_train, spec_eval, args)
    family_summaries["specificity"] = family_summary(list(spec["cells"].values()))

    report = {"protocol": protocol,
              "families": families,
              "specificity_family": spec,
              "family_summaries": family_summaries,
              "replication": replication,
              "wall_seconds": time.time() - t0,
              "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    report["verdict"] = ("SMOKE_NO_SCIENTIFIC_VERDICT" if args.smoke
                         else classify(report))
    with open(args.out, "w") as f:
        json.dump(report, f, indent=1)
    print(json.dumps({"verdict": report["verdict"], "out": args.out,
                      "wall_seconds": report["wall_seconds"]}, indent=1))


if __name__ == "__main__":
    main()
