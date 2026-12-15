"""nad-multiseed-screen-v1 -- validation-only successive-halving screen.

Frozen contract: NEURAL_ARCHITECTURE_RESEARCH/NAD_MULTISEED_SCREEN_V1.md.
Synthetic screening only: no real-data training, no real-evidence credit,
no production authority and no architecture qualification.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from pathlib import Path

import numpy as np
import psutil
import torch

from aean.nad import ARCHITECTURE_FAMILIES, make_model, parameter_count
from aean.nad.architectures import nll_loss
from ops.research_resources import atomic_write_json, preflight, resource_snapshot
from scripts.nad_micro_competition import (
    INPUT_DIM, MODEL_KINDS, OUTPUT_DIM, SEQ_LEN, TASKS, _tensors,
    evaluate_neural, make_dataset, regression_metrics, ridge_fit_predict)

torch.set_num_threads(1)

PROTOCOL_ID = "nad-multiseed-screen-v1"
CONTRACT_PATH = Path("NEURAL_ARCHITECTURE_RESEARCH/NAD_MULTISEED_SCREEN_V1.md")
SEEDS = (11, 22, 33)
RUNGS = (4, 8)
DESIGNED_CELLS = ("lagged_interaction", "regime_switch", "cross_leadlag")
BASELINE_ARMS = ("zero_mean", "persistence_last_channel", "ridge_flat")
HIDDEN = 32


def train_epochs(model, opt, data, rng, epochs, batch):
    xtr, ytr = _tensors(data, data["train_idx"])
    xval, yval = _tensors(data, data["val_idx"])
    start = time.process_time()
    nll_curve, val_curve = [], []
    for _ in range(int(epochs)):
        order = rng.permutation(len(xtr))
        losses = []
        for pos in range(0, len(order), batch):
            idx = torch.from_numpy(order[pos:pos + batch])
            out = model(xtr[idx])
            loss = nll_loss(out, ytr[idx])
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            opt.step()
            losses.append(float(loss.detach()))
        nll_curve.append(float(np.mean(losses)))
        model.eval()
        with torch.no_grad():
            val_curve.append(float((model(xval)["prediction"] - yval).square().mean()))
        model.train()
    return nll_curve, val_curve, time.process_time() - start


def run_screen(tasks=TASKS, kinds=MODEL_KINDS, seeds=SEEDS, rungs=RUNGS,
               n=384, seq_len=SEQ_LEN, input_dim=INPUT_DIM,
               batch=64, hidden=HIDDEN, checkpoint_dir=None):
    rows = []
    states = {}
    rung1_val = {kind: [] for kind in kinds}
    for task in tasks:
        for seed in seeds:
            data = make_dataset(task, n=n, seq_len=seq_len, input_dim=input_dim, seed=seed)
            for split in ("val", "test"):
                idx = data[f"{split}_idx"]
                target = data["y"][idx]
                zero = np.zeros_like(target)
                persistence = data["x"][idx][:, -1, :1]
                ridge = ridge_fit_predict(data["x"][data["train_idx"]], data["y"][data["train_idx"]],
                                          data["x"][idx])
                for name, pred in zip(BASELINE_ARMS, (zero, persistence, ridge)):
                    rows.append({
                        "task": task, "seed": int(seed), "arm": name, "split": split,
                        "role": "simple baseline", **regression_metrics(pred, target),
                    })
            for arm_pos, kind in enumerate(kinds):
                init_seed = seed * 1000 + arm_pos
                torch.manual_seed(init_seed)
                model = make_model(kind, input_dim=input_dim, output_dim=OUTPUT_DIM,
                                   seq_len=seq_len, hidden=hidden)
                opt = torch.optim.Adam(model.parameters(), lr=3e-3)
                rng = np.random.default_rng(init_seed)
                nll1, val1, cpu1 = train_epochs(model, opt, data, rng, rungs[0], batch)
                states[(task, seed, kind)] = {
                    "model": model, "opt": opt, "rng": rng, "data": data,
                    "init_seed": init_seed, "nll_curve": list(nll1), "val_curve": list(val1),
                    "train_cpu": float(cpu1), "params": parameter_count(model),
                }
                val_metrics = evaluate_neural(model, data, "val")
                if task in DESIGNED_CELLS:
                    rung1_val[kind].append(float(val_metrics["mse"]))

    scores = {kind: float(np.mean(vals)) if vals else float("inf")
              for kind, vals in rung1_val.items()}
    ranking = sorted(scores, key=lambda k: scores[k])
    n_survive = int(math.ceil(len(kinds) / 2))
    survivors = ranking[:n_survive]
    eliminated = [k for k in kinds if k not in survivors]

    for (task, seed, kind), st in states.items():
        if kind in survivors:
            nll2, val2, cpu2 = train_epochs(st["model"], st["opt"], st["data"], st["rng"],
                                            rungs[1], batch)
            st["nll_curve"].extend(nll2)
            st["val_curve"].extend(val2)
            st["train_cpu"] += float(cpu2)

    if checkpoint_dir is not None:
        checkpoint_dir = Path(checkpoint_dir)
        checkpoint_dir.mkdir(parents=True, exist_ok=True)
    for (task, seed, kind), st in sorted(states.items()):
        rung_reached = 2 if kind in survivors else 1
        ckpt_rel, ckpt_sha = None, None
        if checkpoint_dir is not None:
            ckpt = checkpoint_dir / f"{task}_s{seed}_{kind}.pt"
            torch.save(st["model"].state_dict(), ckpt)
            ckpt_sha = hashlib.sha256(ckpt.read_bytes()).hexdigest()
            ckpt_rel = str(ckpt).replace("\\", "/")
        model = st["model"]
        data = st["data"]
        train_meta = {
            "model_init_seed": int(st["init_seed"]),
            "train_cpu_seconds": float(st["train_cpu"]),
            "train_nll_curve": st["nll_curve"],
            "val_mse_curve": st["val_curve"],
            "initial_train_nll": st["nll_curve"][0] if st["nll_curve"] else None,
            "final_train_nll": st["nll_curve"][-1] if st["nll_curve"] else None,
            "parameter_count": int(st["params"]),
            "rung_reached": int(rung_reached),
            "eliminated_after_rung1": bool(kind in eliminated),
            "checkpoint_sha256": ckpt_sha,
            "checkpoint_path": ckpt_rel,
        }
        for split in ("val", "test"):
            metrics = evaluate_neural(model, data, split)
            rows.append({
                "task": task, "seed": int(seed), "arm": kind, "split": split,
                "role": "neural candidate",
                "family": ARCHITECTURE_FAMILIES[kind]["family"],
                **train_meta, **metrics,
            })
        del model
    halving = {
        "rungs_epochs": list(rungs),
        "selection_metric": "mean validation MSE across designed cells and seeds",
        "selection_cells": list(DESIGNED_CELLS),
        "rung1_scores": scores,
        "ranking": ranking,
        "survivors": survivors,
        "eliminated": eliminated,
    }
    return rows, halving

def summarize_screen(rows, halving):
    table = {}
    for row in rows:
        key = (row["task"], row["arm"])
        entry = table.setdefault(key, {"val_mse": [], "test_mse": []})
        entry[row["split"] + "_mse"].append(float(row["mse"]))
    means = {key: {split: float(np.mean(vals[split])) if vals[split] else float("nan") for split in ("val_mse", "test_mse")}
             for key, vals in table.items()}

    arms = sorted({row["arm"] for row in rows if row["role"] == "neural candidate"})
    advancement = {}
    for arm in arms:
        passed_designed, passed_noise = [], False
        for task in sorted({row["task"] for row in rows}):
            base_vals = [means[(task, b)]["val_mse"] for b in BASELINE_ARMS if (task, b) in means]
            if not base_vals or (task, arm) not in means:
                continue
            beats = means[(task, arm)]["val_mse"] < min(base_vals)
            if task in DESIGNED_CELLS and beats:
                passed_designed.append(task)
            if task == "noise_control" and beats:
                passed_noise = True
        noise_only = passed_noise and not passed_designed
        advancement[arm] = {
            "validation_advancement": bool(passed_designed),
            "passed_designed_cells": passed_designed,
            "noise_control_only_no_advance": bool(noise_only),
            "rung_reached": 2 if arm in halving["survivors"] else 1,
        }
    any_advance = any(a["validation_advancement"] for a in advancement.values())

    summary_lb = {}
    for task in sorted({row["task"] for row in rows}):
        arms_m = {}
        for (t, arm), m in means.items():
            if t == task:
                arms_m[arm] = {"mean_test_mse": m["test_mse"], "mean_val_mse": m["val_mse"]}
        leader = min(arms_m, key=lambda a: arms_m[a]["mean_test_mse"])
        summary_lb[task] = {"leader_by_mean_test_mse": leader, "arms": arms_m}
    neural = [r for r in rows if r["role"] == "neural candidate"]
    finite = all(r.get("finite", True) for r in neural)
    return {
        "leaderboard_descriptive": summary_lb,
        "advancement_validation_only": advancement,
        "any_validation_advancement": bool(any_advance),
        "all_neural_predictions_finite": bool(finite),
        "qualification_status": "NO_QUALIFIED_ARCHITECTURE",
        "diagnostic_scope": "multi-seed synthetic validation-only screen; advancement is not confirmation, not real evidence and not qualification",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="NEURAL_ARCHITECTURE_RESEARCH/nad_multiseed_screen.json")
    ap.add_argument("--checkpoints", default="NEURAL_ARCHITECTURE_RESEARCH/nad_checkpoints")
    ap.add_argument("--n", type=int, default=384)
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--hidden", type=int, default=HIDDEN)
    args = ap.parse_args()

    pre = preflight(".", min_ram_available_bytes=128 * 1024**2,
                    min_disk_free_bytes=64 * 1024**2)
    if not pre["ok"]:
        print(json.dumps({"out": args.out, "preflight_ok": False,
                          "violations": pre["violations"],
                          "qualification_status": "NO_RUN_RESOURCE_PREFLIGHT_FAILED"},
                         sort_keys=True))
        return 2
    contract_sha = hashlib.sha256(CONTRACT_PATH.read_bytes()).hexdigest()
    process = psutil.Process()
    rss_before = int(process.memory_info().rss)
    started = time.time()
    rows, halving = run_screen(n=args.n, batch=args.batch, hidden=args.hidden,
                               checkpoint_dir=Path(args.checkpoints))
    rss_after = int(process.memory_info().rss)
    payload = {
        "schema": "nad-multiseed-screen-v1-result",
        "protocol_id": PROTOCOL_ID,
        "contract_sha256": contract_sha,
        "evidence_label": "MEASURED",
        "diagnostic_only": True,
        "training_authorization": "frozen synthetic validation screen; real-data neural training remains suspended",
        "tasks": list(TASKS),
        "model_kinds": list(MODEL_KINDS),
        "architecture_families": ARCHITECTURE_FAMILIES,
        "config": {
            "n": args.n, "seq_len": SEQ_LEN, "input_dim": INPUT_DIM,
            "output_dim": OUTPUT_DIM, "rungs_epochs": list(RUNGS), "batch": args.batch,
            "hidden": args.hidden, "seeds": list(SEEDS),
            "optimizer": "adam lr=0.003", "objective": "heteroscedastic gaussian nll",
            "compute_matching": "same epochs/batch/optimizer/input across arms within each rung; survivors receive more total compute by design; per-step cost and parameter counts differ and are reported rather than FLOP-matched",
        },
        "successive_halving": halving,
        "resource_preflight": pre,
        "resource_snapshot": resource_snapshot("."),
        "process_memory": {
            "rss_before_bytes": rss_before,
            "rss_after_bytes": rss_after,
            "rss_increase_bytes": rss_after - rss_before,
            "measurement_scope": "endpoint RSS only, not true peak memory",
        },
        "wall_seconds": float(time.time() - started),
        "rows": rows,
        **summarize_screen(rows, halving),
    }
    sha = atomic_write_json(Path(args.out), payload, checkout_crlf=True)
    print(json.dumps({"out": args.out, "sha256": sha,
                      "wall_seconds": payload["wall_seconds"],
                      "rows": len(rows),
                      "survivors": halving["survivors"],
                      "eliminated": halving["eliminated"],
                      "any_validation_advancement": payload["any_validation_advancement"],
                      "qualification_status": payload["qualification_status"]},
                     sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
