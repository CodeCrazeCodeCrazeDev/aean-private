"""Separate unresolved arrears from the level of arrears at forecast time."""

import argparse
import json
import resource
import time
from pathlib import Path

import numpy as np
import torch

from probe_cash_shortfall import (HORIZONS, calibrate, features, fit_tracker,
                                 fitted_ridge, generate, measurements)
from probe_dated_payment_warning import fit_components, normalize, shared_cash, warning_bin

PATTERNS = ("persistent", "recovering", "ordinary")


def persistence_signal(due, payment):
    overdue = (due < -7) & (payment > -7)
    remains = overdue & (payment > 0)
    count = overdue.sum(1)
    return remains.sum(1) / count.clip(min=1), count == 0


def simulate(seed, n, pattern, *, include_monitoring=False):
    rng = np.random.default_rng(seed + 30000)
    data = generate(seed, n, 0)
    affected = rng.random(n) < {"persistent": 0.48, "recovering": 0.55, "ordinary": 0.12}[pattern]
    unresolved = affected & (rng.random(n) < (0.90 if pattern == "persistent" else 0.24))
    duration = {"persistent": 0.90, "recovering": 0.64, "ordinary": 0.0}[pattern]
    future = (unresolved & (rng.random(n) < duration)) | (
        ~unresolved & (rng.random(n) < (0.05 if pattern != "ordinary" else 0.0))
    )
    old_due = rng.integers(-18, -7, size=(n, 16))
    regular_pay = old_due + rng.poisson(4, size=old_due.shape)
    recovery = rng.integers(-6, 3, size=old_due.shape)
    disruption_pay = np.where(unresolved[:, None], rng.integers(-2, 13, size=old_due.shape), recovery)
    old_pay = np.where(affected[:, None], np.maximum(regular_pay, disruption_pay), regular_pay)
    remain, empty = persistence_signal(old_due, old_pay)

    recent_due = rng.integers(-7, 0, size=(n, 12))
    recent_pay = recent_due + rng.poisson(3, size=recent_due.shape)
    recent_pay += affected[:, None] * rng.integers(0, 11, size=recent_due.shape)
    warning = (recent_pay > 0).mean(1)
    data["pay"] += 18 * future[:, None]
    receipts = (data["amount"][..., None] * (data["pay"][..., None] <= HORIZONS)).sum(1)
    data["targets"] = (data["cash"][:, None] + receipts < data["obligations"]).any(1)
    result = (data, warning, remain, empty)
    if include_monitoring:
        # Retain only payments observable as of day zero.
        paid_asof = np.where(old_pay <= 0, old_pay, np.nan)
        return result, (old_due, paid_asof, rng.lognormal(2.2, 0.55, size=old_due.shape))
    return result


def merged(base, n):
    rows = [simulate(base + i, n, p) for i, p in enumerate(PATTERNS)]
    combined = {k: np.concatenate([row[0][k] for row in rows]) for k in rows[0][0]}
    return combined, *(np.concatenate([row[i] for row in rows]) for i in (1, 2, 3))


def cohort_bin(remain, empty):
    return np.where(empty, 4, warning_bin(remain))


def fit_joint(data, warning, remain, empty, prior):
    due = data["due"] <= 7
    label = (due & (data["pay"] > 14)).sum(1) / due.sum(1).clip(min=1) > 0.6
    levels = warning_bin(warning)
    index = 5 * levels + cohort_bin(remain, empty)
    numerator = 8 * np.repeat(prior, 5)
    denominator = np.full(20, 8.0)
    np.add.at(numerator, index, label.astype(float))
    np.add.at(denominator, index, 1)
    return numerator / denominator


def prepare(item, tracker, components, single, joint, seed):
    data, warning, remain, empty = item
    obs = {k: v for k, v in data.items() if k not in ("pay", "targets")}
    raw, base = features(obs, tracker, seed)
    margins, share = shared_cash(obs, warning, components, single, seed + 10)
    index = 5 * warning_bin(warning) + cohort_bin(remain, empty)
    mixed, persist = shared_cash(obs, warning, components, joint, seed + 10, mixture_index=index)
    single_x = torch.cat((raw, torch.from_numpy(np.column_stack((warning, margins, share))).float()), 1)
    joint_x = torch.cat((raw, torch.from_numpy(np.column_stack((warning, remain, empty, mixed, persist))).float()), 1)
    return single_x, joint_x, base, torch.from_numpy(share).float(), torch.from_numpy(persist).float()


def calibrated_predictions(parts):
    data, warning, remain, empty = parts[0]
    tracker = fit_tracker(data)
    components, single = fit_components(data, warning)
    joint = fit_joint(data, warning, remain, empty, single)
    xs, xj, base, old, new = zip(*(prepare(item, tracker, components, single, joint, 920 + i)
                                 for i, item in enumerate(parts)))
    y = [torch.from_numpy(item[0]["targets"]).float() for item in parts]
    xs, xj = normalize(xs), normalize(xj)
    sr, jr = fitted_ridge(xs[0], y[0]), fitted_ridge(xj[0], y[0])
    raw = {"tracker": [p.logit(eps=0.01) for p in base[1:]],
           "unpaid_tracker": [p.logit(eps=0.01) for p in old[1:]],
           "persistence_tracker": [p.logit(eps=0.01) for p in new[1:]],
           "unpaid_ridge": [sr(x) for x in xs[1:]], "persistence_ridge": [jr(x) for x in xj[1:]]}
    predictions = {k: calibrate(values[0], y[1], values[1:]) for k, values in raw.items()}
    return predictions, y[2:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    torch.set_num_threads(1)
    start = time.perf_counter()
    parts = [merged(20400, 2048), merged(20410, 512)]
    parts.extend(simulate(20420 + i, 1024, p) for i, p in enumerate(PATTERNS))
    predictions, truth = calibrated_predictions(parts)
    metrics = {p: {k: measurements(values[i], truth[i]) for k, values in predictions.items()}
               for i, p in enumerate(PATTERNS)}
    primary = metrics["persistent"]
    misses = lambda arm: primary[arm]["missed_shortfalls"]
    limits = {p: metrics[p]["persistence_tracker"]["false_alarms"] - metrics[p]["tracker"]["false_alarms"]
              for p in ("recovering", "ordinary")}
    checks = {"prevented_misses": misses("tracker") - misses("persistence_tracker"),
              "extra_misses_vs_unpaid": misses("persistence_tracker") - misses("unpaid_tracker"),
              "extra_false_alarms": limits}
    report = {"metrics": metrics, "checks": checks, "passes": (
        checks["prevented_misses"] >= 25 and checks["extra_misses_vs_unpaid"] <= 15
        and max(limits.values()) <= 25), "trained_neural": False,
        "wall_seconds": time.perf_counter() - start,
        "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
