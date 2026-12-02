"""Forecast paired six-step economic effects from observable history."""

import argparse
import json
import resource
import time
from collections import deque
from pathlib import Path

import torch
from torch import nn

from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import draw_axes, rules_policy
from scripts.k3loop_powered4seed import REGIMES
from training.wm_pretrain import _cf_rollout

ACTIONS = ((10, 0.0), (0, 0.2), (1, 0.2), (6, 0.2))
TARGET_FIELDS = (0, 1, 6)


def collect(first_seed, worlds):
    data = {}
    for i, (regime, cfg) in enumerate(REGIMES.items()):
        base = first_seed + 100 * i
        features, targets = [], []
        for index, axes in enumerate(draw_axes(worlds, base + 20000)):
            env = EconomyEnv(EconomyConfig(**(vars(cfg) | {"seed": base + index})))
            env.reset(axes=axes)
            history = deque(maxlen=6)
            for month in range(12):
                executed = torch.zeros(15)
                if env.trace:
                    previous = env.trace[-1]
                    executed[previous["action"]] = 1
                    executed[11:] = torch.tensor(previous["params"])
                history.append(torch.cat((env.obs_features()[0], executed)))
                if month in (5, 8, 11):
                    start = env.snapshot()
                    effects = []
                    for action, parameter in ACTIONS:
                        _cf_rollout(env, start, action, [parameter, 0, 0, 0], 6, rules_policy)
                        effects.append(env.obs_features()[0, list(TARGET_FIELDS)].clamp(0, 1))
                    actual = torch.stack(effects)
                    features.append(torch.stack(tuple(history)))
                    targets.append((actual[1:] - actual[0]).flatten())
                    env.restore(start)
                _, _, done, _ = env.step(*rules_policy(env))
                if done:
                    break
        data[regime] = torch.stack(features), torch.stack(targets)
    return data


class SequenceForecaster(nn.Module):
    def __init__(self):
        super().__init__()
        self.history = nn.GRU(34, 32, batch_first=True)
        self.readouts = nn.ModuleList(nn.Linear(32, 3) for _ in ACTIONS[1:])

    def forward(self, sequence):
        _, hidden = self.history(sequence)
        return torch.cat([head(hidden[-1]) for head in self.readouts], dim=-1)


def flatten(features):
    return features.flatten(1)


def latest_action_interactions(features):
    state = features[:, -1, :19]
    action = features[:, -1, 19:30]
    interaction = (state.unsqueeze(-1) * action.unsqueeze(-2)).flatten(1)
    return torch.cat((flatten(features), interaction), dim=1)


def compact_history(features):
    return torch.cat((features[:, -1, :19], features[:, :, :19].mean(1),
                      features[:, :, 19:].flatten(1)), dim=1)


def fit_ridge(features, targets, transform=flatten):
    flat = transform(features)
    x_mean, y_mean = flat.mean(0), targets.mean(0)
    x = flat - x_mean
    coef = torch.linalg.solve(x.T @ x + torch.eye(x.shape[1]), x.T @ (targets - y_mean))
    return lambda seq: (transform(seq) - x_mean) @ coef + y_mean


def score(heldout, predict):
    with torch.inference_mode():
        residuals = {r: (predict(x) - y).square() for r, (x, y) in heldout.items()}
    report = {r: e.mean().sqrt().item() for r, e in residuals.items()}
    report["pooled"] = torch.cat(tuple(residuals.values())).mean().sqrt().item()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--data-dose", action="store_true")
    args = parser.parse_args()
    torch.set_num_threads(1)
    start = time.perf_counter()
    train_seed, train_worlds, test_seed, test_worlds = (
        (991000, 96, 992000, 32) if args.data_dose else (989000, 24, 990000, 16)
    )
    train = collect(train_seed, train_worlds)
    heldout = collect(test_seed, test_worlds)
    x, y = [torch.cat(items) for items in zip(*train.values(), strict=True)]
    baselines = {"zero": score(heldout, lambda rows: rows.new_zeros((len(rows), 9))),
                 "ridge": score(heldout, fit_ridge(x, y))}
    if args.data_dose:
        baselines["ridge_interactions"] = score(heldout, fit_ridge(x, y, latest_action_interactions))
        baselines["ridge_compact"] = score(heldout, fit_ridge(x, y, compact_history))
    seeds = {}
    for seed in (71, 72, 73):
        torch.manual_seed(seed)
        model = SequenceForecaster()
        optimizer = torch.optim.AdamW(model.parameters(), lr=0.002)
        for _ in range(35):
            for batch in torch.randperm(len(x)).split(32):
                loss = (model(x[batch]) - y[batch]).square().mean()
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
        seeds[seed] = score(heldout, model.eval())
    limits = {r: min(c[r] for c in baselines.values()) if args.data_dose else baselines["ridge"][r]
              for r in REGIMES}
    advances = all(
        report["pooled"] <= 0.95 * min(c["pooled"] for c in baselines.values())
        and all(report[r] <= 1.02 * limits[r] for r in REGIMES)
        for report in seeds.values()
    )
    report = {"heldout_snapshots": {r: len(y) for r, (_, y) in heldout.items()},
              "train_snapshots": len(x), "baselines": baselines, "neural_by_seed": seeds,
              "advances": advances, "parameters": sum(p.numel() for p in model.parameters()),
              "wall_seconds": time.perf_counter() - start,
              "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
