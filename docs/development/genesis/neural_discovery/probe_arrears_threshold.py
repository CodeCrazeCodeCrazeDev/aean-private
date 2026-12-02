"""Choose common alert thresholds on tuning worlds, then test once on fresh worlds."""

import argparse
import json
import resource
import time
from pathlib import Path

import torch

from probe_arrears_persistence import PATTERNS, calibrated_predictions, merged, simulate
from probe_cash_shortfall import measurements

PROTECTED = ("recovering", "ordinary")
CANDIDATES = ("unpaid_tracker", "persistence_tracker", "unpaid_ridge", "persistence_ridge")


def counts(probs, labels, threshold):
    alerts = probs >= threshold
    truth = labels.bool()
    return {
        "misses": int((~alerts & truth).sum()),
        "false_alarms": int((alerts & ~truth).sum()),
        "caught": int((alerts & truth).sum()),
        "positive": int(truth.sum()),
    }


def threshold_for(probs, labels, limits):
    grid = torch.arange(1002) / 1000
    misses = torch.zeros(len(grid), dtype=torch.long)
    alarms = misses.clone()
    valid = torch.ones(len(grid), dtype=torch.bool)
    for pattern, values, target in zip(PATTERNS, probs, labels, strict=True):
        alert = values[None, :] >= grid[:, None]
        truth = target.bool()
        fp = (alert & ~truth).sum(1)
        misses += (~alert & truth).sum(1)
        alarms += fp
        if pattern in limits:
            valid &= fp <= limits[pattern]
    indices = valid.nonzero().flatten().tolist()
    chosen = min(indices, key=lambda i: (int(misses[i]), int(alarms[i]), -i))
    return chosen / 1000


def summarize(predictions, labels, thresholds):
    return {p: {arm: counts(scores[i], labels[i], thresholds[arm])
                for arm, scores in predictions.items()} for i, p in enumerate(PATTERNS)}


def budget_against_tracker(metrics, arm):
    return {p: metrics[p][arm]["false_alarms"] - metrics[p]["tracker"]["false_alarms"]
            for p in PROTECTED}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    start = time.perf_counter()
    torch.set_num_threads(1)
    parts = [merged(20400, 2048), merged(20410, 512)]
    parts.extend(simulate(20500 + i, 1024, p) for i, p in enumerate(PATTERNS))
    parts.extend(simulate(20510 + i, 1024, p) for i, p in enumerate(PATTERNS))
    predicted, labels = calibrated_predictions(parts)
    calibration = {name: scores[:3] for name, scores in predicted.items()}
    limits = {p: counts(calibration["tracker"][i], labels[i], 0.5)["false_alarms"] + 25
              for i, p in enumerate(PATTERNS) if p in PROTECTED}
    thresholds = {"tracker": 0.5, **{
        arm: threshold_for(calibration[arm], labels[:3], limits) for arm in CANDIDATES}}
    selected = summarize(calibration, labels[:3], thresholds)

    final = {name: scores[3:] for name, scores in predicted.items()}
    holdout = summarize(final, labels[3:], thresholds)
    fixed = summarize(final, labels[3:], dict.fromkeys(final, 0.5))
    probabilistic = {p: {arm: measurements(scores[i], labels[i + 3])
                         for arm, scores in final.items()} for i, p in enumerate(PATTERNS)}
    primary = holdout["persistent"]
    budgets = {arm: budget_against_tracker(holdout, arm) for arm in CANDIDATES}
    eligible = [arm for arm in CANDIDATES if arm != "persistence_tracker"
                and max(budgets[arm].values()) <= 25]
    preserved = primary["tracker"]["misses"] - primary["persistence_tracker"]["misses"]
    fixed_gain = fixed["persistent"]["tracker"]["misses"] - fixed["persistent"]["persistence_tracker"]["misses"]
    best = min((primary[arm]["misses"] for arm in eligible), default=None)
    checks = {
        "persistence_budget_pass": max(budgets["persistence_tracker"].values()) <= 25,
        "persistent_gain_at_least_25": preserved >= 25,
        "at_least_half_fixed_threshold_gain_preserved": preserved >= 0.5 * max(0, fixed_gain),
        "wins_by_25_vs_best_eligible_challenger": best is not None
        and best - primary["persistence_tracker"]["misses"] >= 25,
    }
    report = {"thresholds": thresholds, "calibration_limits": limits, "calibration_counts": selected,
              "holdout": holdout, "holdout_fixed_threshold_reference": fixed,
              "holdout_probabilistic_metrics": probabilistic,
              "holdout_extra_false_alarms": budgets, "eligible_challengers": eligible,
              "persistent_gain": preserved, "fixed_threshold_gain": fixed_gain, "checks": checks,
              "passes": all(checks.values()), "neural_training": False,
              "wall_seconds": time.perf_counter() - start,
              "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
