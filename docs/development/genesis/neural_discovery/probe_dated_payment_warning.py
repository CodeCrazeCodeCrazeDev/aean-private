"""Test a dated arrears signal on a structural synthetic cash-flow forecast."""

import argparse
import json
import resource
import time
from pathlib import Path

import numpy as np
import torch

from probe_cash_shortfall import (HORIZONS, buckets, calibrate, features,
                                 fit_tracker, fitted_ridge, generate, measurements)


def create(seed, count, mode):
    rng = np.random.default_rng(seed + 10000)
    data = generate(seed, count, 0)
    started = rng.random(count) < 0.38
    persistent = (started if mode == "correlated" else
                  np.where(started, rng.random(count) < 0.65, rng.random(count) < 0.15)
                  if mode == "partial" else np.zeros(count, dtype=bool))
    # Recent invoices are a disjoint monitoring cohort, not part of cash forecast balances.
    due = rng.integers(-7, 0, size=(count, 12))
    pay = due + rng.poisson(3, size=due.shape) + 12 * started[:, None]
    warning = (pay > 0).mean(1)
    data["pay"] += persistent[:, None] * 18
    receipts = (data["amount"][..., None] * (data["pay"][..., None] <= HORIZONS)).sum(1)
    data["targets"] = (data["cash"][:, None] + receipts < data["obligations"]).any(1)
    return data, warning


def warning_bin(warning):
    return np.minimum((warning * 4).astype(int), 3)


def fit_components(data, warning):
    near = data["due"] <= 7
    shares = (near & (data["pay"] > 14)).sum(1) / near.sum(1).clip(min=1)
    delayed = shares > 0.6
    estimates = []
    for mask in (~delayed, delayed):
        estimates.append(fit_tracker({k: v[mask] for k, v in data.items()}))
    counts = np.ones((4, 2))
    np.add.at(counts, (warning_bin(warning), delayed.astype(int)), 1)
    return np.stack(estimates), counts[:, 1] / counts.sum(1)


def shared_cash(data, warning, components, mixture, seed, *, mixture_index=None):
    rng = np.random.default_rng(seed)
    cadence = components[:, buckets(data)]
    index = warning_bin(warning) if mixture_index is None else mixture_index
    posterior = mixture[index]
    shared = rng.random((len(warning), 64)) < posterior[:, None]
    paths = np.where(shared[:, :, None, None], cadence[1, :, None], cadence[0, :, None])
    draws = rng.random((len(warning), 64, data["due"].shape[1], 1))
    arrivals = draws < paths.cumsum(-1)[..., :3]
    initial = data["cash"][:, None] - data["obligations"]
    margins = initial[:, None] + (data["amount"][:, None, :, None] * arrivals).sum(2)
    return margins.mean(1), (margins < 0).any(2).mean(1)


def prepare(data, warning, tracker, components, mixture, seed):
    observed = {k: v for k, v in data.items() if k not in ("pay", "targets")}
    plain, flow = features(observed, tracker, seed)
    margins, shared = shared_cash(observed, warning, components, mixture, seed + 100)
    signal = torch.from_numpy(np.column_stack((warning, margins, shared))).float()
    return plain, torch.cat((plain, signal), dim=1), flow, torch.from_numpy(shared).float()


def normalize(rows):
    center, scale = rows[0].mean(0), rows[0].std(0).clamp_min(1)
    return [(x - center) / scale for x in rows]


def gate(metrics):
    primary = metrics["correlated"]
    old, new = primary["tracker"], primary["warning_tracker"]
    return (
        old["missed_shortfalls"] - new["missed_shortfalls"] >= 25
        and new["false_alarms"] - old["false_alarms"] <= 25
        and new["brier"] < old["brier"]
        and all(metrics[p]["warning_tracker"][m] - metrics[p]["tracker"][m] <= 25
                for p in ("partial", "ordinary") for m in ("missed_shortfalls", "false_alarms"))
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    start = time.perf_counter()
    torch.set_num_threads(1)
    names = ("correlated", "partial", "ordinary")
    sets = [create(20361, 4096, "correlated"), create(20362, 1024, "correlated")]
    sets.extend(create(20363 + i, 1024, mode) for i, mode in enumerate(names))
    train, train_signal = sets[0]
    tracker = fit_tracker(train)
    components, mixture = fit_components(train, train_signal)
    plain, extended, flow, shared = zip(*(prepare(data, s, tracker, components, mixture, 900 + i)
                                          for i, (data, s) in enumerate(sets)))
    y = [torch.from_numpy(data["targets"]).float() for data, _ in sets]
    plain, extended = normalize(plain), normalize(extended)
    ridge_base, ridge_extra = fitted_ridge(plain[0], y[0]), fitted_ridge(extended[0], y[0])
    candidates = {
        "tracker": [x.logit(eps=0.01) for x in flow[1:]],
        "warning_tracker": [x.logit(eps=0.01) for x in shared[1:]],
        "ridge": [ridge_base(x) for x in plain[1:]],
        "warning_ridge": [ridge_extra(x) for x in extended[1:]],
    }
    calibrated = {arm: calibrate(raw[0], y[1], raw[1:]) for arm, raw in candidates.items()}
    metrics, deltas = {}, {}
    for i, name in enumerate(names):
        t = y[i + 2]
        metrics[name] = {arm: measurements(pred[i], t) for arm, pred in calibrated.items()}
        draws = torch.randint(len(t), (3000, len(t)), generator=torch.Generator().manual_seed(71 + i))
        deltas[name] = {}
        for a, b in (("tracker", "warning_tracker"), ("ridge", "warning_ridge")):
            delta = (calibrated[a][i] - t).square() - (calibrated[b][i] - t).square()
            resampled = delta[draws].mean(1)
            deltas[name][b] = {"brier_improvement": delta.mean().item(),
                               "paired_95_interval": resampled.quantile(torch.tensor([0.025, 0.975])).tolist()}
    report = {"metrics": metrics, "paired": deltas, "component_weights_by_warning_bin": mixture.tolist(),
              "warning_pass": gate(metrics), "neural_training": False,
              "wall_seconds": time.perf_counter() - start,
              "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
