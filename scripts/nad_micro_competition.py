"""nad-micro-competition-v1 -- Level-1 architecture interface smoke screen.

This is a controlled synthetic diagnostic for NAD-02..NAD-06 plumbing. It
checks that materially different small sequence architectures can be trained
through one interface and compared against simple baselines under matched
information. It is not real-economic evidence, not architecture qualification,
and not a release of AEAN's neural-training suspension.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import psutil
import torch

from aean.nad import ARCHITECTURE_FAMILIES, make_model, parameter_count
from aean.nad.architectures import nll_loss
from ops.research_resources import atomic_write_json, preflight, resource_snapshot

torch.set_num_threads(1)

PROTOCOL_ID = "nad-micro-competition-v1"
TASKS = ("lagged_interaction", "regime_switch", "cross_leadlag", "noise_control")
MODEL_KINDS = tuple(ARCHITECTURE_FAMILIES)
DEFAULT_SEEDS = (11,)
INPUT_DIM = 4
OUTPUT_DIM = 1
SEQ_LEN = 16
HIDDEN = 32


def _driver_series(n: int, input_dim: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    eps = rng.normal(size=(n, input_dim)).astype(np.float32)
    x = np.zeros_like(eps)
    rho = np.linspace(0.25, 0.75, input_dim, dtype=np.float32)
    for t in range(1, n):
        x[t] = rho * x[t - 1] + np.sqrt(1.0 - rho**2) * eps[t]
    return x


def _raw_target(task: str, x: np.ndarray, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed + 991)
    n = len(x)
    y = np.zeros(n, dtype=np.float32)
    if task == "lagged_interaction":
        for t in range(6, n):
            y[t] = (0.55 * x[t - 3, 0] + 0.35 * x[t - 5, 1]
                    + 0.65 * x[t - 3, 0] * x[t - 5, 1])
    elif task == "regime_switch":
        for t in range(9, n):
            regime = 1.0 if x[t - 8:t, 0].mean() > 0.0 else -1.0
            y[t] = regime * 0.75 * x[t - 1, 1] + 0.25 * x[t - 4, 2]
    elif task == "cross_leadlag":
        for t in range(5, n):
            y[t] = 0.8 * x[t - 4, 2] - 0.35 * x[t - 2, 1] + 0.2 * x[t - 1, 0]
    elif task == "noise_control":
        y = rng.normal(size=n).astype(np.float32)
    else:
        raise ValueError(f"unknown synthetic task {task!r}")
    if task != "noise_control":
        y += rng.normal(scale=0.08, size=n).astype(np.float32)
    return y


def chronological_windows(x: np.ndarray, y: np.ndarray, seq_len: int) -> tuple[np.ndarray, np.ndarray]:
    xs, ys = [], []
    for t in range(seq_len, len(x)):
        xs.append(x[t - seq_len:t])
        ys.append([y[t]])
    return np.asarray(xs, dtype=np.float32), np.asarray(ys, dtype=np.float32)


def make_dataset(task: str, n: int, seq_len: int, input_dim: int, seed: int) -> dict:
    x = _driver_series(n + seq_len + 8, input_dim, seed)
    y = _raw_target(task, x, seed)
    xs, ys = chronological_windows(x, y, seq_len)
    count = len(xs)
    train_end = max(1, int(count * 0.60))
    val_end = max(train_end + 1, int(count * 0.80))
    embargo = min(seq_len, max(1, count // 20))
    train_idx = np.arange(0, train_end)
    val_idx = np.arange(train_end + embargo, val_end)
    test_idx = np.arange(val_end + embargo, count)
    if len(val_idx) == 0 or len(test_idx) == 0:
        raise ValueError("dataset too small for embargoed train/validation/test split")

    x_mean = xs[train_idx].mean(axis=(0, 1), keepdims=True)
    x_std = xs[train_idx].std(axis=(0, 1), keepdims=True) + 1e-5
    y_mean = ys[train_idx].mean(axis=0, keepdims=True)
    y_std = ys[train_idx].std(axis=0, keepdims=True) + 1e-5
    xs = (xs - x_mean) / x_std
    ys = (ys - y_mean) / y_std
    return {
        "x": xs.astype(np.float32), "y": ys.astype(np.float32),
        "train_idx": train_idx, "val_idx": val_idx, "test_idx": test_idx,
        "normalization": {
            "x_mean": x_mean.flatten().tolist(), "x_std": x_std.flatten().tolist(),
            "y_mean": y_mean.flatten().tolist(), "y_std": y_std.flatten().tolist(),
            "fit_rows": "train_only", "embargo_rows": int(embargo),
        },
    }


def _tensors(data: dict, idx: np.ndarray) -> tuple[torch.Tensor, torch.Tensor]:
    return torch.from_numpy(data["x"][idx]), torch.from_numpy(data["y"][idx])


def ridge_fit_predict(train_x: np.ndarray, train_y: np.ndarray,
                      eval_x: np.ndarray, alpha: float = 1.0) -> np.ndarray:
    xf = train_x.reshape(len(train_x), -1)
    xe = eval_x.reshape(len(eval_x), -1)
    xb = np.concatenate([xf, np.ones((len(xf), 1), dtype=np.float32)], axis=1)
    eb = np.concatenate([xe, np.ones((len(xe), 1), dtype=np.float32)], axis=1)
    reg = alpha * np.eye(xb.shape[1], dtype=np.float32)
    w = np.linalg.solve(xb.T @ xb + reg, xb.T @ train_y)
    return eb @ w


def regression_metrics(pred: np.ndarray, target: np.ndarray) -> dict:
    pred = np.asarray(pred, dtype=np.float64)
    target = np.asarray(target, dtype=np.float64)
    err = pred - target
    return {
        "mse": float(np.mean(err**2)),
        "mae": float(np.mean(np.abs(err))),
        "sign_accuracy": float(np.mean(np.sign(pred) == np.sign(target))),
        "target_variance": float(np.var(target)),
    }


def fit_neural(kind: str, data: dict, seed: int, epochs: int, batch: int,
               lr: float, hidden: int) -> tuple[torch.nn.Module, dict]:
    torch.manual_seed(seed)
    seq_len = int(data["x"].shape[1])
    input_dim = int(data["x"].shape[2])
    output_dim = int(data["y"].shape[1])
    model = make_model(kind, input_dim=input_dim, output_dim=output_dim,
                       seq_len=seq_len, hidden=hidden)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    xtr, ytr = _tensors(data, data["train_idx"])
    xval, yval = _tensors(data, data["val_idx"])
    rng = np.random.default_rng(seed)
    start = time.process_time()
    train_nll_curve = []
    val_mse_curve = []
    for _ in range(int(epochs)):
        order = rng.permutation(len(xtr))
        epoch_losses = []
        for pos in range(0, len(order), batch):
            idx = torch.from_numpy(order[pos:pos + batch])
            out = model(xtr[idx])
            loss = nll_loss(out, ytr[idx])
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            opt.step()
            epoch_losses.append(float(loss.detach()))
        train_nll_curve.append(float(np.mean(epoch_losses)))
        model.eval()
        with torch.no_grad():
            val_pred = model(xval)["prediction"]
            val_mse_curve.append(float((val_pred - yval).square().mean()))
        model.train()
    cpu_seconds = time.process_time() - start
    return model, {
        "model_init_seed": int(seed),
        "train_cpu_seconds": float(cpu_seconds),
        "train_nll_curve": train_nll_curve,
        "val_mse_curve": val_mse_curve,
        "initial_train_nll": train_nll_curve[0] if train_nll_curve else None,
        "final_train_nll": train_nll_curve[-1] if train_nll_curve else None,
        "parameter_count": parameter_count(model),
    }


def predict_neural(model: torch.nn.Module, x: np.ndarray, batch: int = 256) -> tuple[np.ndarray, np.ndarray]:
    model.eval()
    preds, variances = [], []
    with torch.no_grad():
        for pos in range(0, len(x), batch):
            out = model(torch.from_numpy(x[pos:pos + batch]))
            preds.append(out["prediction"].numpy())
            variances.append(torch.exp(out["log_variance"]).numpy())
    return np.concatenate(preds), np.concatenate(variances)


def evaluate_neural(model: torch.nn.Module, data: dict, split: str) -> dict:
    idx = data[f"{split}_idx"]
    start = time.process_time()
    pred, var = predict_neural(model, data["x"][idx])
    inference_cpu_seconds = time.process_time() - start
    out = regression_metrics(pred, data["y"][idx])
    out["inference_cpu_seconds"] = float(inference_cpu_seconds)
    target = data["y"][idx]
    nll = 0.5 * ((target - pred)**2 / np.clip(var, 1e-8, None) + np.log(np.clip(var, 1e-8, None)))
    out["gaussian_nll"] = float(np.mean(nll))
    out["mean_predictive_variance"] = float(np.mean(var))
    out["finite"] = bool(np.isfinite(pred).all() and np.isfinite(var).all())
    return out


def run_competition(tasks= TASKS, kinds=MODEL_KINDS, seeds=DEFAULT_SEEDS,
                    n: int = 640, seq_len: int = SEQ_LEN, input_dim: int = INPUT_DIM,
                    epochs: int = 12, batch: int = 64, hidden: int = HIDDEN) -> dict:
    rows = []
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
                for name, pred in (("zero_mean", zero), ("persistence_last_channel", persistence),
                                   ("ridge_flat", ridge)):
                    rows.append({
                        "task": task, "seed": int(seed), "arm": name, "split": split,
                        "role": "simple baseline", **regression_metrics(pred, target),
                    })
            for model_pos, kind in enumerate(kinds):
                model, train_meta = fit_neural(kind, data, seed=seed * 1000 + model_pos,
                                               epochs=epochs, batch=batch, lr=3e-3,
                                               hidden=hidden)
                for split in ("val", "test"):
                    metrics = evaluate_neural(model, data, split)
                    rows.append({
                        "task": task, "seed": int(seed), "arm": kind, "split": split,
                        "role": "neural candidate",
                        "family": ARCHITECTURE_FAMILIES[kind]["family"],
                        **train_meta, **metrics,
                    })
                del model
    return rows


def summarize(rows: list[dict]) -> dict:
    neural = [r for r in rows if r["role"] == "neural candidate" and r["split"] == "test"]
    summary = {}
    for task in sorted({r["task"] for r in rows}):
        arms = {}
        for arm in sorted({r["arm"] for r in rows if r["task"] == task}):
            sel = [r for r in rows if r["task"] == task and r["arm"] == arm and r["split"] == "test"]
            if sel:
                arms[arm] = {
                    "mean_test_mse": float(np.mean([r["mse"] for r in sel])),
                    "mean_test_mae": float(np.mean([r["mae"] for r in sel])),
                    "seeds": len({r["seed"] for r in sel}),
                }
        if arms:
            leader = min(arms, key=lambda a: arms[a]["mean_test_mse"])
            summary[task] = {"leader_by_mean_test_mse": leader, "arms": arms}
    finite = all(r.get("finite", True) for r in neural)
    return {
        "leaderboard_descriptive": summary,
        "all_neural_predictions_finite": bool(finite),
        "qualification_status": "NO_QUALIFIED_ARCHITECTURE",
        "diagnostic_scope": "synthetic interface smoke only; no real-economic or architecture-superiority claim",
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="NEURAL_ARCHITECTURE_RESEARCH/nad_micro_competition_smoke.json")
    ap.add_argument("--n", type=int, default=640)
    ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--hidden", type=int, default=HIDDEN)
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    tasks = TASKS
    n = 224 if args.smoke else args.n
    epochs = 2 if args.smoke else args.epochs
    pre = preflight(".", min_ram_available_bytes=128 * 1024**2,
                    min_disk_free_bytes=64 * 1024**2)
    if not pre["ok"]:
        print(json.dumps({"out": args.out, "preflight_ok": False,
                          "violations": pre["violations"],
                          "qualification_status": "NO_RUN_RESOURCE_PREFLIGHT_FAILED"},
                         sort_keys=True))
        return 2
    process = psutil.Process()
    rss_before = int(process.memory_info().rss)
    started = time.time()
    rows = run_competition(tasks=tasks, n=n, epochs=epochs,
                           batch=args.batch, hidden=args.hidden)
    rss_after = int(process.memory_info().rss)
    payload = {
        "schema": "nad-micro-competition-v1-result",
        "protocol_id": PROTOCOL_ID,
        "evidence_label": "MEASURED",
        "diagnostic_only": True,
        "training_authorization": "bounded synthetic diagnostic; real-data neural training remains suspended",
        "tasks": list(tasks),
        "model_kinds": list(MODEL_KINDS),
        "architecture_families": ARCHITECTURE_FAMILIES,
        "config": {
            "n": n, "seq_len": SEQ_LEN, "input_dim": INPUT_DIM,
            "output_dim": OUTPUT_DIM, "epochs": epochs, "batch": args.batch,
            "hidden": args.hidden, "seeds": list(DEFAULT_SEEDS),
            "optimizer": "adam lr=0.003", "objective": "heteroscedastic gaussian nll",
            "compute_matching": "same epochs/batch/optimizer/input across arms; per-step cost and parameter counts differ and are reported rather than FLOP-matched",
        },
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
        **summarize(rows),
    }
    sha = atomic_write_json(Path(args.out), payload, checkout_crlf=True)
    print(json.dumps({"out": args.out, "sha256": sha,
                      "wall_seconds": payload["wall_seconds"],
                      "rows": len(rows),
                      "qualification_status": payload["qualification_status"]},
                     sort_keys=True))
    return 0 if pre["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
