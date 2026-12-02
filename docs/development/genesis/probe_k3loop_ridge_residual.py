"""Bounded comparison of a one-pass neural correction to paired ridge."""

import argparse
import json
import resource
import time
from pathlib import Path

import torch

from ops.unified_core import K3LoopTransition
from probe_k3loop_action_effect import paired_cases, score
from probe_k3loop_paired_target import arrays, fit_neural, fit_ridge, make_model

SEEDS = (71, 72, 73)


class RidgeCorrection(K3LoopTransition):
    def __init__(self):
        super().__init__(19, 11, h=32, n_experts=3, loop_passes=1, hist_k=5, d=16)
        for layer in (self.state_head, *(expert[-1] for expert in self.experts)):
            torch.nn.init.zeros_(layer.weight)
            torch.nn.init.zeros_(layer.bias)

    def forward(self, x):
        return 0.5 * super().forward(x)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    start = time.perf_counter()
    torch.set_num_threads(1)
    train = paired_cases(975000, 20)
    heldout = paired_cases(976000, 16)
    template = make_model(1)
    x, y = arrays(template, train)
    ridge = fit_ridge(x, y)
    residuals = y - ridge(x)
    result = {
        "train_snapshots": {name: len(group) for name, group in train.items()},
        "holdout_snapshots": {name: len(group) for name, group in heldout.items()},
        "torch": torch.__version__,
        "baseline_rmse": {
            "persistence": score(template, lambda rows: rows.new_zeros((len(rows), 19)), heldout),
            "ridge": score(template, ridge, heldout),
        },
        "per_seed": {},
        "parameter_counts": {"standalone": sum(p.numel() for p in template.parameters())},
    }
    ridge_scores = result["baseline_rmse"]["ridge"]
    for seed in SEEDS:
        torch.manual_seed(seed)
        model = make_model(1)
        fit_neural(model, x, y)
        standalone = score(model, model, heldout)

        torch.manual_seed(seed)
        correction = RidgeCorrection()
        fit_neural(correction, x, residuals)
        hybrid = score(correction, lambda rows: ridge(rows) + correction(rows), heldout)
        effect_gate = hybrid["pooled"]["effects"] <= 0.95 * min(
            ridge_scores["pooled"]["effects"], standalone["pooled"]["effects"]
        )
        forecast_gate = all(hybrid[r]["absolute"] <= 1.02 * ridge_scores[r]["absolute"]
                            for r in heldout)
        result["per_seed"][seed] = {
            "standalone": standalone, "ridge_plus_neural": hybrid,
            "effect_gate": effect_gate, "forecast_gate": forecast_gate,
        }
    result["parameter_counts"]["correction"] = sum(p.numel() for p in correction.parameters())
    result["advance_to_policy"] = all(s["effect_gate"] and s["forecast_gate"]
                                      for s in result["per_seed"].values())
    result["wall_seconds"] = time.perf_counter() - start
    result["peak_rss_kib_linux"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
