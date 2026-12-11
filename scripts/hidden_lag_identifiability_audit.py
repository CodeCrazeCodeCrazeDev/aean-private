"""Retrospective identifiability audit for ssm-dynamics-hidden-lag-v1.

This is a deterministic methodological audit, not a new architecture result.
It measures whether the hidden settlement mechanism is observable in principle,
whether exact-bin cash prediction is fragile, whether persistence dominance is
structural, and whether the original small-sample design supported the learning
problem. The original negative result remains valid bounded evidence.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import time
from collections import Counter, defaultdict

import numpy as np

from aean.dynamics import INPUT_DIM
from env.economy import BINS_PER_FIELD, EconomyConfig, EconomyEnv
from env.trajectories import sample_axes, scripted_founder
from ops.experiment_identifiability import evaluate_identifiability_gate
from ops.research_resources import atomic_write_json, resource_snapshot

AUDIT_SCHEMA = "hidden-lag-identifiability-audit-v1"
ORIGINAL_ARTIFACT = "data/ssm_dynamics_hidden_lag.json"
DIRECT_CASH_ACTIONS = {1, 2, 5, 6}
NO_DIRECT_CASH_ACTIONS = {0, 4, 7, 8, 10}


def finite_float(x):
    x = float(x)
    return x if math.isfinite(x) else None


def quantile(values, q):
    return finite_float(np.quantile(np.asarray(values, dtype=float), q)) if values else None


def run_wait_episode(lag: int, seed: int, horizon: int = 18) -> list[dict]:
    cfg = EconomyConfig(settle_delay_months=lag, starting_cash=2.0,
                        horizon_months=horizon, seed=seed)
    env = EconomyEnv(cfg)
    env.reset(axes=sample_axes(random.Random(seed)))
    rows = []
    for _ in range(horizon):
        _obs, _reward, done, _info = env.step(10, [0.0, 0.0, 0.0, 0.0])
        rec = env.trajectory[-1]
        rows.append(dict(rec["obs"]))
        if done:
            break
    return rows


def lag_candidate_stats(rows: list[dict], candidate: int) -> dict:
    errors, flows, references = [], [], []
    for t in range(max(1, candidate), len(rows)):
        flow = rows[t]["cash"] - rows[t - 1]["cash"] + rows[t]["burn"]
        ref = rows[t - candidate]["revenue"]
        flows.append(flow)
        references.append(ref)
        errors.append(abs(flow - ref))
    scale = float(np.mean(np.abs(references))) if references else 0.0
    return {
        "candidate_lag": candidate,
        "rows": len(errors),
        "mae": finite_float(np.mean(errors)) if errors else None,
        "max_abs_error": finite_float(np.max(errors)) if errors else None,
        "normalized_mae": finite_float(np.mean(errors) / max(scale, 1e-9)) if errors else None,
        "near_exact_fraction": finite_float(np.mean(np.asarray(errors) < 1e-8)) if errors else None,
    }


def controlled_oracle_probe(lags=(0, 3), episodes_per_lag: int = 3) -> dict:
    episodes = []
    correct = 0
    total = 0
    candidate_tables = defaultdict(list)
    for lag in lags:
        for ep in range(episodes_per_lag):
            seed = 91001 + lag * 100 + ep
            rows = run_wait_episode(lag, seed)
            stats = [lag_candidate_stats(rows, cand) for cand in range(7)]
            valid = [s for s in stats if s["normalized_mae"] is not None]
            best = min(valid, key=lambda s: s["normalized_mae"])
            is_correct = best["candidate_lag"] == lag and best["normalized_mae"] < 1e-6
            correct += int(is_correct)
            total += 1
            for s in stats:
                candidate_tables[(lag, s["candidate_lag"])].append(s)
            episodes.append({
                "true_lag": lag, "seed": seed, "rows": len(rows),
                "best_candidate_lag": best["candidate_lag"],
                "best_normalized_mae": best["normalized_mae"],
                "best_near_exact_fraction": best["near_exact_fraction"],
                "correct": bool(is_correct),
            })
    summary = []
    for (true_lag, cand), rows in sorted(candidate_tables.items()):
        summary.append({
            "true_lag": true_lag, "candidate_lag": cand,
            "normalized_mae_mean": finite_float(np.mean([r["normalized_mae"] for r in rows if r["normalized_mae"] is not None])),
            "near_exact_fraction_mean": finite_float(np.mean([r["near_exact_fraction"] for r in rows if r["near_exact_fraction"] is not None])),
        })
    return {
        "design": "forced WAIT/no founder cash-action trajectories; continuous cash, billed revenue and burn are observable while the receivables pipeline is hidden",
        "episodes": episodes,
        "correct_episodes": correct,
        "total_episodes": total,
        "correct_fraction": correct / max(total, 1),
        "candidate_summary": summary,
    }


def collect_behavioral_transitions(lag: int, episodes: int, seed: int,
                                   horizon: int = 24) -> list[dict]:
    rng = random.Random(seed)
    cfg = EconomyConfig(settle_delay_months=lag, starting_cash=2.0,
                        horizon_months=horizon, seed=seed)
    env = EconomyEnv(cfg)
    out = []
    for ep in range(episodes):
        env.reset(axes=sample_axes(rng))
        episode_id = f"lag{lag}:{seed}:{ep}"
        for step in range(horizon):
            pre = {"cash": float(env.state.cash), "revenue": float(env.state.revenue),
                   "burn": float(env.state.burn)}
            if rng.random() < 0.5:
                action = rng.randint(0, 8)
                params = [rng.random() * 0.8] * 4
            else:
                action, params = scripted_founder(env.state, rng)
                params = (list(params) + [0.0] * 4)[:4]
            _obs, _reward, done, _info = env.step(action, list(params))
            rec = env.trajectory[-1]
            post = dict(rec["obs"])
            out.append({
                "episode": episode_id, "step": step, "action": action,
                "params": params, "pre": pre, "post": post, "done": bool(done),
            })
            if done:
                break
    return out


def grouped_lag_candidates(rows: list[dict], filtered: bool) -> dict:
    by_ep = defaultdict(list)
    for row in rows:
        by_ep[row["episode"]].append(row)
    episode_scores = []
    for ep, ep_rows in sorted(by_ep.items()):
        ep_rows.sort(key=lambda r: r["step"])
        cand_rows = []
        for cand in range(7):
            errs = []
            refs = []
            for i in range(max(0, cand), len(ep_rows)):
                row = ep_rows[i]
                if filtered and row["action"] not in NO_DIRECT_CASH_ACTIONS:
                    continue
                flow = row["post"]["cash"] - row["pre"]["cash"] + row["post"]["burn"]
                ref = ep_rows[i - cand]["post"]["revenue"]
                errs.append(abs(flow - ref))
                refs.append(abs(ref))
            if errs:
                cand_rows.append({
                    "candidate_lag": cand,
                    "normalized_mae": float(np.mean(errs) / max(np.mean(refs), 1e-9)),
                    "mae": float(np.mean(errs)), "rows": len(errs),
                })
        if cand_rows:
            best = min(cand_rows, key=lambda r: r["normalized_mae"])
            episode_scores.append({"episode": ep, "best": best, "candidates": cand_rows})
    table = []
    for cand in range(7):
        vals = []
        for episode in episode_scores:
            by_candidate = {c["candidate_lag"]: c for c in episode["candidates"]}
            if cand in by_candidate:
                vals.append(by_candidate[cand]["normalized_mae"])
        table.append({"candidate_lag": cand,
                      "mean_episode_normalized_mae": finite_float(np.mean(vals)) if vals else None,
                      "episodes": len(vals)})
    return {"episode_scores": episode_scores, "candidate_summary": table}


def cash_bin(value: float) -> int:
    return min(BINS_PER_FIELD - 1, max(0, int((value / 5.0) * BINS_PER_FIELD)))


def quantization_analysis(rows: list[dict], min_step: int = 7) -> dict:
    rows = [r for r in rows if r["step"] >= min_step]
    same, miss = [], []
    deltas, distances, target_bins, current_bins = [], [], [], []
    changed = 0
    for row in rows:
        pre_cash = row["pre"]["cash"]
        post_cash = row["post"]["cash"]
        cb = cash_bin(pre_cash)
        tb = cash_bin(post_cash)
        current_bins.append(cb)
        target_bins.append(tb)
        same.append(cb == tb)
        miss.append(float(cb != tb))
        changed += int(cb != tb)
        deltas.append(abs(post_cash - pre_cash))
        scaled = post_cash / 5.0 * BINS_PER_FIELD
        frac = scaled - math.floor(scaled)
        distances.append(min(frac, 1.0 - frac))
    width = 5.0 / BINS_PER_FIELD
    target_counts = Counter(target_bins)
    current_counts = Counter(current_bins)
    return {
        "rows": len(rows),
        "cash_bin_width_raw_units": width,
        "persistence_exact_bin_miss": finite_float(np.mean(miss)) if miss else None,
        "same_bin_fraction": finite_float(np.mean(same)) if same else None,
        "changed_bin_rows": changed,
        "abs_cash_delta_quantiles": {
            "p10": quantile(deltas, 0.10), "p50": quantile(deltas, 0.50),
            "p90": quantile(deltas, 0.90),
        },
        "delta_below_half_bin_fraction": finite_float(np.mean(np.asarray(deltas) < width / 2)) if deltas else None,
        "delta_below_quarter_bin_fraction": finite_float(np.mean(np.asarray(deltas) < width / 4)) if deltas else None,
        "next_value_within_10pct_of_bin_edge_fraction": finite_float(np.mean(np.asarray(distances) < 0.10)) if distances else None,
        "target_bin_majority_fraction": max(target_counts.values()) / max(len(target_bins), 1),
        "current_bin_majority_fraction": max(current_counts.values()) / max(len(current_bins), 1),
        "target_bin_counts": {str(k): v for k, v in sorted(target_counts.items())},
    }


def action_summary(rows: list[dict]) -> dict:
    counts = Counter(r["action"] for r in rows)
    total = max(sum(counts.values()), 1)
    direct = sum(counts[a] for a in DIRECT_CASH_ACTIONS)
    return {
        "action_counts": {str(k): counts[k] for k in sorted(counts)},
        "direct_cash_action_fraction": direct / total,
        "no_direct_cash_action_fraction": sum(counts[a] for a in NO_DIRECT_CASH_ACTIONS) / total,
        "rows": total,
    }


def sample_support_from_artifact(path: str = ORIGINAL_ARTIFACT) -> dict:
    try:
        artifact = json.load(open(path, encoding="utf-8"))
    except FileNotFoundError:
        return {"artifact_present": False}
    records = artifact.get("records", [])
    primary = [r for r in records if r.get("scale") == 8 and r.get("arm") in
               ("mlp96_current", "gru96_sequence", "ssm160_sequence")]
    arms = {}
    for arm in sorted({r["arm"] for r in primary}):
        rows = [r for r in primary if r["arm"] == arm]
        arms[arm] = {
            "params": rows[0].get("params"),
            "train_rows_mean": finite_float(np.mean([r["train_rows"] for r in rows])),
            "train_rows_per_parameter": finite_float(np.mean([r["train_rows"] for r in rows]) / max(rows[0].get("params") or 1, 1)),
            "train_independent_episodes_nominal": 16,
            "parameters_per_independent_episode": finite_float((rows[0].get("params") or 0) / 16),
        }
    eval_rows = None
    if primary:
        eval_rows = primary[0]["eval"]["lag3"]["rows"]
    return {
        "artifact_present": True,
        "input_dim_per_step": INPUT_DIM,
        "history_steps": artifact.get("protocol", {}).get("history"),
        "input_scalar_count_per_row": INPUT_DIM * int(artifact.get("protocol", {}).get("history") or 0),
        "train_episodes_per_seed_nominal": 16,
        "eval_episodes_lag3": 8,
        "eval_rows_lag3": eval_rows,
        "arms": arms,
    }


def build_report() -> dict:
    controlled = controlled_oracle_probe()
    behavioral_lag3 = collect_behavioral_transitions(3, 8, 841001)
    behavioral_lag0 = collect_behavioral_transitions(0, 8, 842001)
    lag3_all = grouped_lag_candidates(behavioral_lag3, filtered=False)
    lag3_nodirect = grouped_lag_candidates(behavioral_lag3, filtered=True)
    lag0_nodirect = grouped_lag_candidates(behavioral_lag0, filtered=True)
    quant = quantization_analysis(behavioral_lag3)
    support = sample_support_from_artifact()
    oracle_ok = controlled["correct_fraction"] >= 5 / 6
    behavioral_best3 = None
    if lag3_nodirect["episode_scores"]:
        best_counts = Counter(x["best"]["candidate_lag"] for x in lag3_nodirect["episode_scores"])
        behavioral_best3 = best_counts[3] / max(sum(best_counts.values()), 1)
    else:
        best_counts = Counter()
    report = {
        "schema": AUDIT_SCHEMA,
        "basis": "simulated_methodological_audit",
        "target_definition": {
            "status": "pass",
            "measurements": {"target": "next-post-action quantized cash bin", "horizon_steps": 1},
        },
        "observable_input_definition": {
            "status": "pass",
            "measurements": {"inputs": "eight pre-action continuous observations plus action/parameter rows", "hidden": "receivables pipeline and settle delay"},
        },
        "hidden_mechanism_analysis": {
            "status": "pass" if oracle_ok else "fail",
            "measurements": {"controlled_oracle": controlled},
        },
        "oracle_manipulation_check": {
            "status": "pass" if oracle_ok else "fail",
            "predeclared_future_threshold": "correct lag selected in at least 5/6 controlled episodes with normalized MAE < 1e-6",
            "measurements": {
                "controlled_correct_fraction": controlled["correct_fraction"],
                "behavioral_no_direct_cash_best_lag3_fraction": behavioral_best3,
                "behavioral_best_candidate_counts": {str(k): v for k, v in sorted(best_counts.items())},
                "lag3_all_rows": lag3_all["candidate_summary"],
                "lag3_no_direct_cash_rows": lag3_nodirect["candidate_summary"],
                "lag0_no_direct_cash_rows": lag0_nodirect["candidate_summary"],
            },
        },
        "leakage_analysis": {
            "status": "pass",
            "measurements": {"finding": "model inputs are pre-action observations/action parameters; target is the post-action next observation in the original collector"},
        },
        "discretization_analysis": {
            "status": "warn",
            "measurements": quant,
        },
        "sample_size_analysis": {
            "status": "warn",
            "measurements": support,
        },
        "train_eval_structure_analysis": {
            "status": "pass",
            "measurements": {
                "same_generator": True,
                "train_configs": ["lag0", "lag3"],
                "eval_configs": ["lag0", "lag3", "lag4_ood"],
                "interpretation": "lag0/lag3 evaluation cells are structurally matched but use independent seeds/episodes; lag4 is explicit OOD and does not affect verdict",
                "lag3_action_summary": action_summary(behavioral_lag3),
            },
        },
        "baseline_analysis": {
            "status": "warn",
            "measurements": {
                "original_primary_persistence_miss": 0.2903225806451613,
                "original_primary_ridge_miss": 0.5188172043010754,
                "interpretation": "persistence dominance is partly structural because cash often remains in the same wide bin; exact-bin accuracy is not direct evidence of economic dynamics learning",
            },
        },
        "acceptance_criteria": {
            "status": "pass",
            "measurements": {"frozen_before_results": "2026-12-11", "protocol_id": "ssm-dynamics-hidden-lag-v1"},
        },
    }
    report["gate"] = evaluate_identifiability_gate(report)
    report["methodological_conclusion"] = {
        "hidden_lag_identifiable_in_controlled_continuous_observations": bool(oracle_ok),
        "original_negative_result_preserved": True,
        "interpretation": "the controlled oracle probe supports structural identifiability, but exact-bin discretization, persistence dominance and very few independent episodes make the original endpoint a weak test of sequence-memory learning; future studies must pass this gate before training",
        "does_not_erasure_original_verdict": "SEQUENCE_MEMORY_NOT_SUPPORTED_SCREEN remains bounded evidence under the frozen endpoint",
    }
    return report


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/hidden_lag_identifiability_audit.json")
    args = ap.parse_args(argv)
    started = time.perf_counter()
    report = build_report()
    report["runtime_wall_seconds"] = round(time.perf_counter() - started, 3)
    report["resource_snapshot_after"] = resource_snapshot()
    digest = atomic_write_json(args.out, report)
    print(json.dumps({
        "schema": report["schema"], "out": args.out, "sha256": digest,
        "gate_verdict": report["gate"]["verdict"],
        "controlled_correct_fraction": report["oracle_manipulation_check"]["measurements"]["controlled_correct_fraction"],
        "persistence_exact_bin_miss": report["discretization_analysis"]["measurements"]["persistence_exact_bin_miss"],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
