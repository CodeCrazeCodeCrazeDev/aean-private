"""Compare fresh synthetic cash warnings with dated cleared invoice value."""

import argparse
import json
import resource
import time
from pathlib import Path

import numpy as np
import torch

from probe_arrears_persistence import (
    PATTERNS, calibrated_predictions, cohort_bin, fit_joint, simulate,
)
from probe_arrears_threshold import budget_against_tracker, counts, summarize, threshold_for
from probe_cash_shortfall import calibrate, features, fit_tracker, fitted_ridge
from probe_dated_payment_warning import fit_components, normalize, shared_cash, warning_bin


def cleared_value(due, payment_asof, invoice_value):
    before = (due <= -3) & (~np.isfinite(payment_asof) | (payment_asof > -3))
    cleared = before & np.isfinite(payment_asof) & (payment_asof <= 0)
    overdue = (before * invoice_value).sum(1)
    recovered = (cleared * invoice_value).sum(1)
    return recovered / np.where(overdue > 0, overdue, 1), overdue == 0


def build(base, worlds, *, combine=False):
    entries = []
    for i, pattern in enumerate(PATTERNS):
        part, monitoring = simulate(base + i, worlds, pattern, include_monitoring=True)
        entries.append((part, *cleared_value(*monitoring)))
    if not combine:
        return entries
    data = {key: np.concatenate([item[0][0][key] for item in entries])
            for key in entries[0][0][0]}
    shared = tuple(np.concatenate([item[0][j] for item in entries]) for j in (1, 2, 3))
    return ((data, *shared), *(np.concatenate([item[j] for item in entries]) for j in (1, 2)))


def indices(part, cleared, absent):
    _, warning, remaining, empty = part
    previous = 5 * warning_bin(warning) + cohort_bin(remaining, empty)
    added = np.where(absent, 4, warning_bin(cleared))
    return 5 * previous + added


def new_mixture(item, prior):
    part, cleared, empty = item
    data = part[0]
    due = data["due"] <= 7
    target = (due & (data["pay"] > 14)).sum(1) / due.sum(1).clip(min=1) > 0.6
    idx = indices(part, cleared, empty)
    n = 8 * np.repeat(prior, 5)
    denominator = np.full(100, 8.0)
    np.add.at(n, idx, target)
    np.add.at(denominator, idx, 1)
    return n / denominator


def extended_features(item, ordinary, components, mixture, seed):
    part, cleared, absent = item
    data, warning, remaining, empty = part
    observed = {k: v for k, v in data.items() if k not in ("pay", "targets")}
    raw, _ = features(observed, ordinary, seed)
    margins, risks = shared_cash(observed, warning, components, mixture, seed + 10,
                                 mixture_index=indices(part, cleared, absent))
    summary = np.column_stack((warning, remaining, empty, cleared, absent, margins, risks))
    return torch.cat((raw, torch.from_numpy(summary).float()), 1), torch.from_numpy(risks).float()


def matched_comparison(holdout, name, incumbent):
    alarm_delta = holdout["recovering"][incumbent]["false_alarms"] - holdout["recovering"][name]["false_alarms"]
    catch_loss = holdout["persistent"][incumbent]["caught"] - holdout["persistent"][name]["caught"]
    alarms = budget_against_tracker(holdout, name)
    return {
        "recovering_alarms_prevented": alarm_delta,
        "persistent_catches_lost": catch_loss,
        "extra_false_alarms": alarms,
        "incumbent_extra_false_alarms": budget_against_tracker(holdout, incumbent),
        "passed": alarm_delta >= 10 and catch_loss <= 10 and max(alarms.values()) <= 25,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--matched-calibration", action="store_true")
    args = parser.parse_args()
    torch.set_num_threads(1)
    start = time.perf_counter()
    items = [build(20400, 2048, combine=True), build(20410, 512, combine=True)]
    calibration_base, holdout_base = (20560, 20570) if args.matched_calibration else (20540, 20550)
    items.extend(build(calibration_base, 1024))
    items.extend(build(holdout_base, 1024))
    parts = [p for p, _, _ in items]
    original, labels = calibrated_predictions(parts)
    data, warning, remaining, empty = parts[0]
    tracker = fit_tracker(data)
    components, mixture = fit_components(data, warning)
    prior = fit_joint(data, warning, remaining, empty, mixture)
    joint = new_mixture(items[0], prior)
    x, risk = zip(*(extended_features(item, tracker, components, joint, 920 + i)
                    for i, item in enumerate(items)))
    x = normalize(x)
    y_train = torch.from_numpy(data["targets"]).float()
    y_cal = torch.from_numpy(parts[1][0]["targets"]).float()
    ridge = fitted_ridge(x[0], y_train)
    raw = {"clearance_tracker": [r.logit(eps=0.01) for r in risk[1:]],
           "clearance_ridge": [ridge(row) for row in x[1:]]}
    controls = ("tracker", "persistence_tracker", "persistence_ridge")
    predictions = {name: original[name] for name in controls}
    predictions.update({name: calibrate(vals[0], y_cal, vals[1:]) for name, vals in raw.items()})
    limits = {p: counts(predictions["tracker"][i], labels[i], 0.5)["false_alarms"] + 20
              for i, p in enumerate(PATTERNS) if p != "persistent"}
    thresholds = dict(zip(controls, (0.5, 0.770, 0.787), strict=True))
    to_calibrate = tuple(predictions)[1:] if args.matched_calibration else tuple(raw)
    thresholds.update({name: threshold_for(predictions[name][:3], labels[:3], limits)
                       for name in to_calibrate})
    if args.matched_calibration:
        receipt = {"thresholds": thresholds, "calibration_base": calibration_base, "limits": limits,
                   "calibration_counts": summarize(
                       {name: scores[:3] for name, scores in predictions.items()}, labels[:3], thresholds)}
        args.output.with_suffix(".thresholds.json").write_text(json.dumps(receipt, indent=2) + "\n")
    holdout = summarize({name: preds[3:] for name, preds in predictions.items()}, labels[3:], thresholds)
    comparisons = {}
    for name, incumbent in (("clearance_tracker", "persistence_tracker"),
                            ("clearance_ridge", "persistence_ridge")):
        if args.matched_calibration:
            comparisons[name] = matched_comparison(holdout, name, incumbent)
            continue
        alarms = budget_against_tracker(holdout, name)
        persistent = holdout["persistent"]
        base = persistent["tracker"]["caught"]
        gain = persistent[name]["caught"] - base
        incumbent_gain = persistent[incumbent]["caught"] - base
        reduced = holdout["recovering"][name]["false_alarms"] < holdout["recovering"][incumbent]["false_alarms"]
        comparisons[name] = {"preserved_gain": gain, "incumbent_gain": incumbent_gain,
                             "recovering_alarms_decreased": reduced, "extra_false_alarms": alarms,
                             "passed": reduced and gain >= 0.8 * max(0, incumbent_gain)
                             and max(alarms.values()) <= 25}
    result = {"thresholds": thresholds, "holdout": holdout, "comparisons": comparisons,
              "passes": any(c["passed"] for c in comparisons.values()), "neural_training": False,
              "wall_seconds": time.perf_counter() - start,
              "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
