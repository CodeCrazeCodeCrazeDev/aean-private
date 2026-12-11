"""ssm-dynamics-hidden-lag-v1 -- memory-dependent economic dynamics screen.

This is a small synthetic diagnostic, not neural re-entry or formal
architecture qualification. It tests a bottleneck other than action ordering:
whether short sequence models can infer a hidden settlement-lag mechanism from
economic history better than the stronger of current-state persistence/ridge forecasters, and
whether a bounded diagonal state-space recurrence is competitive with a GRU.

Primary acceptance is frozen before results. Let improvement mean the stronger simple baseline's cash
miss minus model cash miss on heldout lag3 rows, and let SSM-minus-GRU cash
improvement mean GRU cash miss minus SSM cash miss.

* SSM_DYNAMICS_ADVANTAGE_SCREEN: SSM beats the stronger simple baseline by >=0.05 mean cash-miss
  improvement and on >=2/3 seeds; SSM beats GRU by >=0.03 mean and on >=2/3
  seeds; every all-field miss ratio SSM/GRU <=1.10.
* SSM_DYNAMICS_RESOURCE_COMPETITIVE_SCREEN: SSM beats the stronger simple baseline by the same rule;
  SSM is within +0.02 mean cash miss of GRU and no seed is worse by >0.05;
  every all-field miss ratio <=1.10; parameter ratio <=0.9; mean train CPU-time
  ratio <=1.25.
* SSM_DYNAMICS_ACCURACY_COMPETITIVE_RUNTIME_UNSUPPORTED: same accuracy and
  parameter result, but mean train CPU-time ratio >1.25.
* SEQUENCE_MEMORY_SUPPORTED_SSM_NOT_COMPETITIVE: GRU meets the simple-baseline memory
  rule but the SSM verdicts above fail.
* SEQUENCE_MEMORY_NOT_SUPPORTED_SCREEN otherwise.

The lag4 cell is an out-of-distribution diagnostic only and never affects the
verdict. This experiment does not claim real-world economic intelligence.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import time
from collections import defaultdict

import numpy as np
import psutil
import torch
import torch.nn.functional as F

from aean.dynamics import make_dynamics_forecaster
from belief import RidgeTransition
from env.economy import BINS_PER_FIELD, EconomyConfig, EconomyEnv, \
    N_STATE_FIELDS
from env.trajectories import scripted_founder, sample_axes
from ops.research_resources import JsonCheckpoint, ResearchResourceLock, \
    atomic_write_json, preflight, resource_snapshot, set_process_memory_limit

torch.set_num_threads(1)

PROTOCOL_ID = "ssm-dynamics-hidden-lag-v1"
TRAIN_SEEDS = [8101, 8202, 8303]
EVAL_SEED = 840001
SCALE_CELLS = [4, 8]
PRIMARY_SCALE = 8
HISTORY = 8
HORIZON = 24
EPOCHS = 24
ARMS = {
    "mlp96_current": {"kind": "mlp", "hidden": 96,
                      "role": "current-state neural no-memory control"},
    "gru96_sequence": {"kind": "gru", "hidden": 96,
                       "role": "recurrent neural sequence baseline"},
    "ssm160_sequence": {"kind": "ssm", "hidden": 160,
                        "role": "bounded diagonal state-space challenger"},
}
PRIMARY_GRU = "gru96_sequence"
PRIMARY_SSM = "ssm160_sequence"
FIELD_OFFSETS = torch.arange(N_STATE_FIELDS) * BINS_PER_FIELD
CASH_FIELD = 0


def lag_configs():
    return {
        "lag0": EconomyConfig(settle_delay_months=0, starting_cash=2.0),
        "lag3": EconomyConfig(settle_delay_months=3, starting_cash=2.0),
    }


def eval_configs():
    out = lag_configs()
    out["lag4_ood"] = EconomyConfig(settle_delay_months=4, starting_cash=2.0)
    return out


def _params4(params):
    return (list(params or []) + [0.0] * 4)[:4]


def collect_examples(n_episodes: int, seed: int, horizon: int,
                     cfg: EconomyConfig, history: int = HISTORY,
                     explore_frac: float = 0.5) -> list:
    """Collect short continuous histories and quantized next-state targets."""
    rng = random.Random(seed)
    base = EconomyConfig(**{**vars(cfg), "horizon_months": horizon,
                            "seed": seed})
    env = EconomyEnv(base)
    examples = []
    for ep in range(n_episodes):
        env.reset(axes=sample_axes(rng))
        steps = []
        for _step in range(horizon):
            obs_feat = env.obs_features()[0].clone()
            obs_tok = env.obs_tokens()
            if rng.random() < explore_frac:
                action = rng.randint(0, 8)  # exclude KILL: terminal rows erase the dynamics history being tested
                params = [rng.random() * 0.8] * 4
            else:
                action, params = scripted_founder(env.state, rng)
            _, reward, done, _ = env.step(action, list(params))
            next_tok = env.obs_tokens()
            steps.append({
                "obs_feat": obs_feat,
                "obs_tok": obs_tok,
                "action": action,
                "params": _params4(params),
                "reward": reward,
                "done": done,
                "next_tok": next_tok,
            })
            if done:
                break
        for idx in range(history - 1, len(steps)):
            window = steps[idx - history + 1:idx + 1]
            xrows = []
            for row in window:
                av = torch.tensor([row["action"] / 10.0] + row["params"],
                                  dtype=torch.float32)
                xrows.append(torch.cat([row["obs_feat"], av]))
            cur = steps[idx]
            target_bins = cur["next_tok"][0].long() - FIELD_OFFSETS
            current_bins = cur["obs_tok"][0].long() - FIELD_OFFSETS
            examples.append({
                "x": torch.stack(xrows),
                "target_bins": target_bins,
                "current_bins": current_bins,
                "episode": f"{seed}:{ep}",
                "step": idx,
                "pair": (cur["obs_tok"], cur["action"], cur["params"],
                         cur["reward"], cur["done"], cur["next_tok"]),
            })
    return examples


def collect_mixed(n_episodes_per_cfg: int, seed: int, horizon: int,
                  configs: dict, history: int = HISTORY) -> dict:
    out = {}
    for i, (name, cfg) in enumerate(configs.items()):
        rows = collect_examples(
            n_episodes_per_cfg, seed + i * 1000, horizon, cfg, history)
        for row in rows:
            row["config"] = name
            row["episode"] = f"{name}:{row['episode']}"
        out[name] = rows
    return out


def flatten_examples(grouped: dict) -> list:
    rows = []
    for cfg_rows in grouped.values():
        rows.extend(cfg_rows)
    return rows


def cluster_bootstrap_mean(values, clusters, resamples: int = 500,
                           seed: int = 0):
    vals = np.asarray(values, dtype=float)
    clusters = np.asarray(clusters)
    if len(vals) == 0:
        return [None, None]
    grouped = defaultdict(list)
    for v, c in zip(vals, clusters):
        grouped[c].append(float(v))
    keys = sorted(grouped)
    rng = np.random.default_rng(seed)
    means = []
    for _ in range(resamples):
        chosen = rng.choice(keys, size=len(keys), replace=True)
        sample = np.concatenate([grouped[k] for k in chosen])
        means.append(float(np.mean(sample)))
    return [float(np.quantile(means, 0.025)),
            float(np.quantile(means, 0.975))]


def paired_cluster_bootstrap_diff(a_values, b_values, clusters,
                                  resamples: int = 500, seed: int = 0):
    """Cluster bootstrap mean(a-b) on paired rows."""
    a = np.asarray(a_values, dtype=float)
    b = np.asarray(b_values, dtype=float)
    clusters = np.asarray(clusters)
    grouped = defaultdict(list)
    for av, bv, c in zip(a, b, clusters):
        grouped[c].append(float(av - bv))
    keys = sorted(grouped)
    if not keys:
        return [None, None]
    rng = np.random.default_rng(seed)
    means = []
    for _ in range(resamples):
        chosen = rng.choice(keys, size=len(keys), replace=True)
        sample = np.concatenate([grouped[k] for k in chosen])
        means.append(float(np.mean(sample)))
    return [float(np.quantile(means, 0.025)),
            float(np.quantile(means, 0.975))]


def expected_calibration_error(confidences, correctness, bins: int = 10):
    conf = np.asarray(confidences, dtype=float)
    corr = np.asarray(correctness, dtype=float)
    if len(conf) == 0:
        return None
    ece = 0.0
    edges = np.linspace(0.0, 1.0, bins + 1)
    for i in range(bins):
        mask = (conf >= edges[i]) & (conf < edges[i + 1])
        if i == bins - 1:
            mask = (conf >= edges[i]) & (conf <= edges[i + 1])
        if mask.any():
            ece += mask.mean() * abs(float(conf[mask].mean())
                                     - float(corr[mask].mean()))
    return float(ece)


def metrics_from_predictions(pred_bins, examples, cash_probs=None):
    targets = torch.stack([e["target_bins"] for e in examples]).numpy()
    pred = np.asarray(pred_bins)
    cash_miss = (pred[:, CASH_FIELD] != targets[:, CASH_FIELD]).astype(float)
    all_miss = (pred != targets).astype(float).mean(1)
    episodes = [e["episode"] for e in examples]
    out = {
        "rows": len(examples),
        "cash_miss": float(np.mean(cash_miss)),
        "cash_miss_cluster95": cluster_bootstrap_mean(cash_miss, episodes),
        "all_field_miss": float(np.mean(all_miss)),
        "all_field_miss_cluster95": cluster_bootstrap_mean(all_miss, episodes),
        "cash_misses": cash_miss.astype(int).tolist(),
        "all_field_misses_mean_by_row": all_miss.astype(float).tolist(),
        "episode_ids": episodes,
    }
    if cash_probs is not None:
        probs = np.asarray(cash_probs, dtype=float)
        target_cash = targets[:, CASH_FIELD]
        nll = -np.log(np.clip(
            probs[np.arange(len(target_cash)), target_cash], 1e-12, 1.0))
        conf = probs.max(1)
        corr = (probs.argmax(1) == target_cash).astype(float)
        out.update({
            "cash_nll": float(np.mean(nll)),
            "cash_ece10": expected_calibration_error(conf, corr),
            "mean_cash_confidence": float(np.mean(conf)),
        })
    return out


def evaluate_neural(model, examples, batch: int = 128):
    model.eval()
    preds, cash_probs = [], []
    finite = True
    with torch.no_grad():
        for i in range(0, len(examples), batch):
            x = torch.stack([e["x"] for e in examples[i:i + batch]])
            logits = model(x)
            finite = bool(finite and torch.isfinite(logits).all().item())
            preds.append(logits.argmax(-1).numpy())
            cash_probs.append(torch.softmax(
                logits[:, CASH_FIELD], dim=-1).numpy())
    pred = np.concatenate(preds) if preds else np.zeros((0, N_STATE_FIELDS))
    probs = np.concatenate(cash_probs) if cash_probs else None
    out = metrics_from_predictions(pred, examples, probs)
    out["finite_predictions"] = finite
    return out


def fit_neural(seed: int, scale: int, arm: str, train_rows: list,
               eval_grouped: dict, epochs: int):
    spec = ARMS[arm]
    torch.manual_seed(seed)
    model = make_dynamics_forecaster(spec["kind"], spec["hidden"])
    params = sum(p.numel() for p in model.parameters())
    x_all = torch.stack([e["x"] for e in train_rows])
    y_all = torch.stack([e["target_bins"] for e in train_rows])
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3)
    gen = torch.Generator().manual_seed(seed)
    proc = psutil.Process()
    rss_before = proc.memory_info().rss
    wall_start = time.perf_counter()
    cpu_start = time.process_time()
    losses = []
    for _epoch in range(epochs):
        order = torch.randperm(len(train_rows), generator=gen)
        total, count = 0.0, 0
        for i in range(0, len(train_rows), 64):
            idx = order[i:i + 64]
            logits = model(x_all[idx])
            loss_all = F.cross_entropy(
                logits.reshape(-1, BINS_PER_FIELD), y_all[idx].reshape(-1))
            loss_cash = F.cross_entropy(
                logits[:, CASH_FIELD], y_all[idx][:, CASH_FIELD])
            loss = loss_all + loss_cash
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += float(loss.detach()) * len(idx)
            count += len(idx)
        losses.append(total / max(count, 1))
    train_wall = time.perf_counter() - wall_start
    train_cpu = time.process_time() - cpu_start
    rss_after = proc.memory_info().rss
    rec = {
        "seed": seed, "scale": scale, "arm": arm,
        "kind": spec["kind"], "hidden": spec["hidden"],
        "params": params,
        "parameter_memory_bytes_estimate": params * 4,
        "train_rows": len(train_rows),
        "train_wall_seconds": train_wall,
        "train_cpu_seconds": train_cpu,
        "rss_before_train_bytes": int(rss_before),
        "rss_after_train_bytes": int(rss_after),
        "rss_delta_train_bytes": int(rss_after - rss_before),
        "train_loss_final": losses[-1],
        "train_losses_finite": all(math.isfinite(x) for x in losses),
        "eval": {},
    }
    for cfg, rows in eval_grouped.items():
        rec["eval"][cfg] = evaluate_neural(model, rows)
    rec["numerically_stable"] = bool(rec["train_losses_finite"] and all(
        m["finite_predictions"] for m in rec["eval"].values()))
    return rec


def eval_persistence(scale: int, eval_grouped: dict):
    rec = {"scale": scale, "arm": "persistence", "kind": "deterministic",
           "params": 0, "train_cpu_seconds": 0.0, "eval": {}}
    for cfg, rows in eval_grouped.items():
        pred = torch.stack([e["current_bins"] for e in rows]).numpy()
        rec["eval"][cfg] = metrics_from_predictions(pred, rows)
        rec["eval"][cfg]["finite_predictions"] = True
    return rec


def eval_ridge(seed: int, scale: int, train_rows: list, eval_grouped: dict):
    proc = psutil.Process()
    rss_before = proc.memory_info().rss
    wall_start = time.perf_counter()
    cpu_start = time.process_time()
    ridge = RidgeTransition.fit([e["pair"] for e in train_rows])
    train_wall = time.perf_counter() - wall_start
    train_cpu = time.process_time() - cpu_start
    rec = {"seed": seed, "scale": scale, "arm": "ridge_current",
           "kind": "deterministic_ridge", "params": None,
           "train_wall_seconds": train_wall, "train_cpu_seconds": train_cpu,
           "rss_before_train_bytes": int(rss_before),
           "rss_after_train_bytes": int(proc.memory_info().rss),
           "eval": {}}
    for cfg, rows in eval_grouped.items():
        pred = np.stack([ridge.next_bins(*e["pair"][:3]) for e in rows])
        rec["eval"][cfg] = metrics_from_predictions(pred, rows)
        rec["eval"][cfg]["finite_predictions"] = True
    return rec


def paired_diff(record_a, record_b, cfg: str = "lag3"):
    a = record_a["eval"][cfg]
    b = record_b["eval"][cfg]
    diff = np.asarray(a["cash_misses"], dtype=float) - \
        np.asarray(b["cash_misses"], dtype=float)
    return {
        "mean_a_minus_b_cash_miss": float(np.mean(diff)),
        "cluster95": paired_cluster_bootstrap_diff(
            a["cash_misses"], b["cash_misses"], a["episode_ids"]),
    }


def summarize_scale(records, seeds, scale):
    out = {"scale": scale, "seeds": {}, "complete": True}
    for seed in seeds:
        seed_rows = [r for r in records if r.get("seed") == seed
                     and r.get("scale") == scale]
        ridge = next((r for r in seed_rows if r["arm"] == "ridge_current"), None)
        gru = next((r for r in seed_rows if r["arm"] == PRIMARY_GRU), None)
        ssm = next((r for r in seed_rows if r["arm"] == PRIMARY_SSM), None)
        if not ridge or not gru or not ssm:
            out["complete"] = False
            continue
        persistence = next((r for r in records if r.get("arm") == "persistence"
                            and r.get("scale") == scale), None)
        if not persistence:
            out["complete"] = False
            continue
        ridge_miss = ridge["eval"]["lag3"]["cash_miss"]
        persist_miss = persistence["eval"]["lag3"]["cash_miss"]
        simple = ridge if ridge_miss <= persist_miss else persistence
        simple_name = "ridge_current" if ridge_miss <= persist_miss else "persistence"
        simple_miss = min(ridge_miss, persist_miss)
        entry = {
            "ridge_cash_miss": ridge_miss,
            "persistence_cash_miss": persist_miss,
            "simple_baseline_arm": simple_name,
            "simple_baseline_cash_miss": simple_miss,
            "gru_cash_miss": gru["eval"]["lag3"]["cash_miss"],
            "ssm_cash_miss": ssm["eval"]["lag3"]["cash_miss"],
            "gru_simple_cash_improvement":
                simple_miss - gru["eval"]["lag3"]["cash_miss"],
            "ssm_simple_cash_improvement":
                simple_miss - ssm["eval"]["lag3"]["cash_miss"],
            "ssm_minus_gru_cash_improvement":
                gru["eval"]["lag3"]["cash_miss"] - ssm["eval"]["lag3"]["cash_miss"],
            "ssm_gru_all_field_miss_ratio":
                ssm["eval"]["lag3"]["all_field_miss"] / gru["eval"]["lag3"]["all_field_miss"],
            "ssm_gru_train_cpu_ratio":
                ssm["train_cpu_seconds"] / gru["train_cpu_seconds"],
            "ssm_vs_simple_paired": paired_diff(simple, ssm),
            "ssm_vs_gru_paired": paired_diff(gru, ssm),
        }
        out["seeds"][str(seed)] = entry
    if not out["seeds"]:
        return out
    entries = list(out["seeds"].values())
    mean = lambda key: float(np.mean([e[key] for e in entries]))
    ssm_simple_imp = [e["ssm_simple_cash_improvement"] for e in entries]
    gru_simple_imp = [e["gru_simple_cash_improvement"] for e in entries]
    ssm_gru_imp = [e["ssm_minus_gru_cash_improvement"] for e in entries]
    ratios = [e["ssm_gru_all_field_miss_ratio"] for e in entries]
    cpu_ratios = [e["ssm_gru_train_cpu_ratio"] for e in entries]
    first_ssm = next(r for r in records if r.get("arm") == PRIMARY_SSM
                     and r.get("scale") == scale)
    first_gru = next(r for r in records if r.get("arm") == PRIMARY_GRU
                     and r.get("scale") == scale)
    param_ratio = first_ssm["params"] / first_gru["params"]
    ssm_memory = mean("ssm_simple_cash_improvement") >= 0.05 and \
        sum(x >= 0.05 for x in ssm_simple_imp) >= 2
    gru_memory = mean("gru_simple_cash_improvement") >= 0.05 and \
        sum(x >= 0.05 for x in gru_simple_imp) >= 2
    accuracy_competitive = mean("ssm_minus_gru_cash_improvement") >= -0.02 and \
        min(ssm_gru_imp) >= -0.05 and all(r <= 1.10 for r in ratios)
    runtime_ok = float(np.mean(cpu_ratios)) <= 1.25
    if ssm_memory and mean("ssm_minus_gru_cash_improvement") >= 0.03 and \
            sum(x >= 0.03 for x in ssm_gru_imp) >= 2 and \
            all(r <= 1.10 for r in ratios):
        verdict = "SSM_DYNAMICS_ADVANTAGE_SCREEN"
    elif ssm_memory and accuracy_competitive and param_ratio <= 0.9 and runtime_ok:
        verdict = "SSM_DYNAMICS_RESOURCE_COMPETITIVE_SCREEN"
    elif ssm_memory and accuracy_competitive and param_ratio <= 0.9:
        verdict = "SSM_DYNAMICS_ACCURACY_COMPETITIVE_RUNTIME_UNSUPPORTED"
    elif gru_memory:
        verdict = "SEQUENCE_MEMORY_SUPPORTED_SSM_NOT_COMPETITIVE"
    else:
        verdict = "SEQUENCE_MEMORY_NOT_SUPPORTED_SCREEN"
    out.update({
        "mean_ssm_simple_cash_improvement": mean("ssm_simple_cash_improvement"),
        "mean_gru_simple_cash_improvement": mean("gru_simple_cash_improvement"),
        "mean_ssm_minus_gru_cash_improvement": mean("ssm_minus_gru_cash_improvement"),
        "ssm_gru_parameter_ratio": param_ratio,
        "mean_ssm_gru_train_cpu_ratio": float(np.mean(cpu_ratios)),
        "ssm_memory_supported": bool(ssm_memory),
        "gru_memory_supported": bool(gru_memory),
        "accuracy_competitive": bool(accuracy_competitive),
        "runtime_ok": bool(runtime_ok),
        "verdict": verdict,
    })
    return out


def arm_means(records, seeds, scale):
    out = {}
    for arm in ["persistence", "ridge_current"] + list(ARMS):
        rows = [r for r in records if r.get("arm") == arm
                and r.get("scale") == scale
                and (arm == "persistence" or r.get("seed") in seeds)]
        if not rows:
            continue
        out[arm] = {}
        for cfg in ["lag0", "lag3", "lag4_ood"]:
            if cfg not in rows[0]["eval"]:
                continue
            out[arm][cfg] = {
                "cash_miss_mean": float(np.mean([r["eval"][cfg]["cash_miss"] for r in rows])),
                "all_field_miss_mean": float(np.mean([r["eval"][cfg]["all_field_miss"] for r in rows])),
            }
            if "cash_nll" in rows[0]["eval"][cfg]:
                out[arm][cfg].update({
                    "cash_nll_mean": float(np.mean([r["eval"][cfg]["cash_nll"] for r in rows])),
                    "cash_ece10_mean": float(np.mean([r["eval"][cfg]["cash_ece10"] for r in rows])),
                })
        if rows[0].get("params") is not None:
            out[arm]["params"] = rows[0]["params"]
        if "train_cpu_seconds" in rows[0]:
            out[arm]["train_cpu_seconds_mean"] = float(np.mean(
                [r.get("train_cpu_seconds", 0.0) for r in rows]))
            out[arm]["train_wall_seconds_mean"] = float(np.mean(
                [r.get("train_wall_seconds", 0.0) for r in rows]))
    return out


def classify(records, seeds, scale_cells=None, primary_scale=PRIMARY_SCALE):
    scale_cells = list(scale_cells or SCALE_CELLS)
    scales = {}
    for scale in scale_cells:
        row = summarize_scale(records, seeds, scale)
        row["arm_means"] = arm_means(records, seeds, scale)
        scales[str(scale)] = row
    primary = scales[str(primary_scale)]
    return {
        "primary_scale": primary_scale,
        "scales": scales,
        "verdict": primary.get("verdict", "INCOMPLETE"),
        "sample_efficiency": {
            str(scale): {
                arm: vals.get("lag3", {}).get("cash_miss_mean")
                for arm, vals in scales[str(scale)]["arm_means"].items()
            } for scale in scale_cells
        },
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default=",".join(map(str, TRAIN_SEEDS)))
    ap.add_argument("--eval-seed", type=int, default=EVAL_SEED)
    ap.add_argument("--horizon", type=int, default=HORIZON)
    ap.add_argument("--history", type=int, default=HISTORY)
    ap.add_argument("--epochs", type=int, default=EPOCHS)
    ap.add_argument("--eval-episodes-per-cfg", type=int, default=8)
    ap.add_argument("--out", default="data/ssm_dynamics_hidden_lag.json")
    ap.add_argument("--checkpoint", default="data/ssm_dynamics_hidden_lag.checkpoint.json")
    ap.add_argument("--lock", default="data/research_locks/memory-heavy.lock")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args(argv)

    seeds = [int(s) for s in args.seeds.split(",") if s]
    scales = list(SCALE_CELLS)
    eval_eps = args.eval_episodes_per_cfg
    if args.smoke:
        seeds = seeds[:1]
        scales = [1]
        eval_eps = 1
        args.epochs = 1
        args.out = "data/ssm_dynamics_hidden_lag_smoke.json"
        args.checkpoint = "data/ssm_dynamics_hidden_lag_smoke.checkpoint.json"

    protocol = {
        "id": PROTOCOL_ID + ("-smoke" if args.smoke else ""),
        "frozen_before_results": "2026-12-11",
        "train_seeds": seeds,
        "eval_seed": args.eval_seed,
        "scale_cells": scales,
        "primary_scale": PRIMARY_SCALE if not args.smoke else 1,
        "eval_episodes_per_cfg": eval_eps,
        "horizon": args.horizon,
        "history": args.history,
        "epochs": args.epochs,
        "train_configs": ["lag0", "lag3"],
        "eval_configs": ["lag0", "lag3", "lag4_ood"],
        "arms": ARMS,
        "primary_endpoint": "heldout lag3 cash next-bin miss at primary scale",
        "acceptance_rule": "frozen in module docstring and EXPERIMENT_MANIFEST",
        "scope": "synthetic hidden-mechanism dynamics diagnostic; not formal qualification",
    }

    resource_report = preflight(
        min_ram_available_bytes=512 * 1024**2,
        min_disk_free_bytes=96 * 1024**2)
    if not resource_report["ok"]:
        print(json.dumps({"resource_preflight": resource_report}, indent=2))
        return 2
    memory_limit = set_process_memory_limit(3072 * 1024**2)
    started = time.perf_counter()
    cpu_started = time.process_time()
    with ResearchResourceLock(args.lock, PROTOCOL_ID):
        ckpt = JsonCheckpoint(args.checkpoint, protocol["id"])
        state = ckpt.load_state() if args.resume else {}
        records = list(state.get("records", []))
        done = {(r.get("seed"), r.get("scale"), r.get("arm")) for r in records}

        print("[eval] collecting heldout dynamics rows", flush=True)
        eval_grouped = collect_mixed(
            eval_eps, args.eval_seed, args.horizon, eval_configs(),
            args.history)
        print("  rows " + json.dumps(
            {k: len(v) for k, v in eval_grouped.items()}, sort_keys=True),
            flush=True)

        for scale in scales:
            for seed in seeds:
                print(f"[s{seed} n{scale}] collecting training rows", flush=True)
                train_grouped = collect_mixed(
                    scale, seed, args.horizon, lag_configs(), args.history)
                train_rows = flatten_examples(train_grouped)
                ridge_key = (seed, scale, "ridge_current")
                if ridge_key not in done:
                    rec = eval_ridge(seed, scale, train_rows, eval_grouped)
                    records.append(rec)
                    done.add(ridge_key)
                    ckpt.save({"protocol": protocol, "records": records},
                              complete=False)
                    print(f"  ridge lag3 cash miss {rec['eval']['lag3']['cash_miss']:.3f}",
                          flush=True)
                for arm in ARMS:
                    key = (seed, scale, arm)
                    if key in done:
                        print(f"  skip {arm} (checkpoint complete)", flush=True)
                        continue
                    print(f"  fit {arm}", flush=True)
                    rec = fit_neural(seed, scale, arm, train_rows,
                                     eval_grouped, args.epochs)
                    records.append(rec)
                    done.add(key)
                    ckpt.save({"protocol": protocol, "records": records},
                              complete=False)
                    print(f"    lag3 cash miss {rec['eval']['lag3']['cash_miss']:.3f} "
                          f"{rec['train_cpu_seconds']:.1f}s CPU", flush=True)

        # Persistence is data-only; one record per scale is enough because it
        # has no train seed or fitted parameters.
        for scale in scales:
            if not any(r.get("arm") == "persistence" and r.get("scale") == scale
                       for r in records):
                records.append(eval_persistence(scale, eval_grouped))

        summary = classify(
            records, seeds, scale_cells=scales,
            primary_scale=PRIMARY_SCALE if not args.smoke else 1)
        if args.smoke:
            summary["verdict"] = "SMOKE_NOT_EVIDENCE"
        report = {
            "protocol": protocol,
            "basis": "simulated",
            "ground_truth": False,
            "resource_governance": {
                "preflight": resource_report,
                "process_memory_limit": memory_limit,
                "memory_heavy_lock": args.lock,
            },
            "runtime_wall_seconds_measured": round(time.perf_counter() - started, 3),
            "runtime_cpu_seconds_measured": round(time.process_time() - cpu_started, 3),
            "final_resource_snapshot": resource_snapshot(),
            "records": records,
            "artifact_comparison": summary,
            "known_limitations": [
                "synthetic economy only; no real-world economic intelligence claim",
                "hidden settlement lag is a controlled mechanism diagnostic, not a complete economic world model",
                "forecasting accuracy does not imply closed-loop decision utility",
                "neural calibration metrics are quantized next-bin predictive calibration, not real outcome probability calibration",
                "lag4 is an interpolation/extrapolation diagnostic only and does not affect the verdict",
            ],
        }
        ckpt.save({"protocol": protocol, "records": records}, complete=True)
        atomic_write_json(args.out, report)
    print(json.dumps(summary, indent=2))
    print("wrote " + args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
