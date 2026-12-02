"""Replicate frozen and conservatively selected arrears thresholds."""

import argparse
import json
import resource
import time
from pathlib import Path

import torch

from probe_arrears_persistence import PATTERNS, calibrated_predictions, merged, simulate
from probe_arrears_threshold import PROTECTED, budget_against_tracker, counts, summarize, threshold_for

MODELS = ("persistence_tracker", "persistence_ridge")
FROZEN = {"tracker": 0.5, MODELS[0]: 0.770, MODELS[1]: 0.787}


def evaluate(scores, labels, thresholds):
    metrics = summarize(scores, labels, thresholds)
    alarms = {model: budget_against_tracker(metrics, model) for model in MODELS}
    qualified = {model: max(values.values()) <= 25 for model, values in alarms.items()}
    both = all(qualified.values())
    catch_delta = metrics["persistent"][MODELS[1]]["caught"] - metrics["persistent"][MODELS[0]]["caught"]
    return {"thresholds": thresholds, "metrics": metrics, "extra_false_alarms": alarms,
            "qualifies": qualified, "jointly_comparable": both,
            "descriptive_ridge_minus_tracker_catches": catch_delta,
            "ridge_matches_or_beats": both and catch_delta >= 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    start = time.perf_counter()
    torch.set_num_threads(1)
    parts = [merged(20400, 2048), merged(20410, 512)]
    for base in (20520, 20530):
        parts.extend(simulate(base + i, 1024, pattern) for i, pattern in enumerate(PATTERNS))
    all_scores, labels = calibrated_predictions(parts)
    selection = {name: all_scores[name][:3] for name in FROZEN}
    protected = {pattern: counts(selection["tracker"][i], labels[i], 0.5)["false_alarms"] + 20
                 for i, pattern in enumerate(PATTERNS) if pattern in PROTECTED}
    conservative = {"tracker": 0.5, **{
        model: threshold_for(selection[model], labels[:3], protected) for model in MODELS
    }}
    selected_counts = summarize(selection, labels[:3], conservative)
    assert all(selected_counts[p][m]["false_alarms"] <= protected[p]
               for p in PROTECTED for m in MODELS)
    holdout = {name: all_scores[name][3:] for name in FROZEN}
    arms = {"frozen": evaluate(holdout, labels[3:], FROZEN),
            "conservative": evaluate(holdout, labels[3:], conservative)}
    result = {"calibration_limits": protected, "calibration_counts": selected_counts,
              "arms": arms, "tracker_and_ridge_compared": any(r["jointly_comparable"] for r in arms.values()),
              "ridge_challenger_supported": any(r["ridge_matches_or_beats"] for r in arms.values()),
              "neural_training": False, "wall_seconds": time.perf_counter() - start,
              "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
