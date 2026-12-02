"""Train on paired simulator intervention effects under a frozen protocol."""

import argparse
import json
import resource
import time
from pathlib import Path

import torch

from ops.unified_core import K3LoopTransition
from probe_k3loop_action_effect import paired_cases, score


def make_model(passes):
    return K3LoopTransition(19, 11, h=256, n_experts=3, loop_passes=passes, hist_k=5)


def arrays(model, cases):
    features, labels = [], []
    for group in cases.values():
        for obs, hist, outcomes in group:
            model.set_history(hist)
            features.append(torch.stack([model._input(obs, a, p) for a, p, _ in outcomes]))
            labels.append(torch.stack([model._bins(y) - model._bins(obs) for _, _, y in outcomes]))
    return torch.stack(features), torch.stack(labels)


def effects(values):
    return values[:, 1:] - values[:, :1]


def fit_ridge(x, y):
    x = torch.cat([x, x.new_ones((*x.shape[:2], 1))], dim=-1)
    flat_x, flat_y = x.flatten(0, 1), y.flatten(0, 1)
    effect_x, effect_y = effects(x).flatten(0, 1), effects(y).flatten(0, 1)
    effect_scale = flat_x.shape[0] / effect_x.shape[0]
    penalty = torch.eye(flat_x.shape[1])
    penalty[-1, -1] = 0
    weights = torch.linalg.solve(
        flat_x.T @ flat_x + effect_scale * effect_x.T @ effect_x + penalty,
        flat_x.T @ flat_y + effect_scale * effect_x.T @ effect_y,
    )
    return lambda rows: rows @ weights[:-1] + weights[-1]


def fit_neural(model, x, y):
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.002)
    for _ in range(35):
        for batch in torch.randperm(len(x)).split(32):
            residual = model(x[batch].flatten(0, 1)).view_as(y[batch]) - y[batch]
            loss = residual.square().mean() + effects(residual).square().mean()
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    torch.set_num_threads(1)
    start = time.perf_counter()
    training = paired_cases(973000, 20)
    heldout = paired_cases(974000, 8)
    model = make_model(1)
    x, y = arrays(model, training)
    results = {
        "persistence": score(model, lambda rows: rows.new_zeros((len(rows), 19)), heldout),
        "ridge": score(model, fit_ridge(x, y), heldout),
    }
    for seed in (71, 72, 73):
        for passes in (1, 2):
            torch.manual_seed(seed)
            model = make_model(passes)
            fit_neural(model, x, y)
            results[f"seed_{seed}_pass_{passes}"] = score(model, model, heldout)
    result = {
        "train_snapshots": {name: len(group) for name, group in training.items()},
        "holdout_snapshots": {name: len(group) for name, group in heldout.items()},
        "torch": torch.__version__,
        "wall_seconds": time.perf_counter() - start,
        "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "rmse": results,
        "two_pass_advance": all(
            results[f"seed_{s}_pass_2"]["pooled"]["effects"] <= 0.95 * min(
                results["ridge"]["pooled"]["effects"], results[f"seed_{s}_pass_1"]["pooled"]["effects"]
            )
            for s in (71, 72, 73)
        ),
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
