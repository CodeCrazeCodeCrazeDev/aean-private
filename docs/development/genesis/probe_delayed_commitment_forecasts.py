"""Test whether observable commitment features justify a neural readout."""

import argparse
import json
import resource
import time
from pathlib import Path

import torch
from torch import nn

from probe_delayed_sequence_forecasts import collect, compact_history, fit_ridge, score
from scripts.k3loop_powered4seed import REGIMES


def commitment_features(rows):
    state = rows[..., :19]
    prior_cash = state[:, :-1, :1]
    events = rows[:, 1:, 19:30][..., [1, 2, 3, 6]]
    fraction = rows[:, 1:, 30:31]
    commitments = prior_cash * events * fraction
    return torch.cat((state[:, -1], state.mean(1), commitments.flatten(1)), dim=1)


def channel_scores(data, predict):
    with torch.inference_mode():
        e = torch.cat([(predict(x) - y).square() for x, y in data.values()])
        y = torch.cat([y for _, y in data.values()])
    return {
        "rmse": e.mean(0).sqrt().tolist(),
        "mean_square_error_share": (e.sum(0) / e.sum()).tolist(),
        "nonzero_target_fraction": y.ne(0).float().mean(0).tolist(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--channel-diagnostic", action="store_true")
    args = parser.parse_args()
    torch.set_num_threads(1)
    start = time.perf_counter()
    train = collect(993000, 96)
    test = collect(994000, 32)
    x, y = [torch.cat(group) for group in zip(*train.values(), strict=True)]
    baselines = {
        "ridge_flat": score(test, fit_ridge(x, y)),
        "ridge_compact": score(test, fit_ridge(x, y, compact_history)),
        "ridge_commitments": score(test, fit_ridge(x, y, commitment_features)),
    }
    transformed = commitment_features(x)
    neural = {}
    channels = {}
    if args.channel_diagnostic:
        channels["ridge_compact"] = channel_scores(test, fit_ridge(x, y, compact_history))
    for seed in (71, 72, 73):
        torch.manual_seed(seed)
        model = nn.Sequential(nn.Linear(transformed.shape[1], 32), nn.SiLU(),
                              nn.Linear(32, 32), nn.SiLU(), nn.Linear(32, 9))
        optimizer = torch.optim.AdamW(model.parameters(), lr=0.002)
        for _ in range(35):
            for batch in torch.randperm(len(x)).split(32):
                loss = (model(transformed[batch]) - y[batch]).square().mean()
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
        def predict(observed):
            return model(commitment_features(observed))

        neural[seed] = score(test, predict)
        if args.channel_diagnostic:
            channels[f"neural_{seed}"] = channel_scores(test, predict)
    limits = {r: min(scores[r] for scores in baselines.values()) for r in (*REGIMES, "pooled")}
    result = {
        "train_snapshots": len(x),
        "heldout_snapshots": {r: len(y) for r, (_, y) in test.items()},
        "baselines": baselines,
        "neural": neural,
        "passed": all(s["pooled"] <= 0.95 * limits["pooled"]
                      and all(s[r] <= 1.02 * limits[r] for r in REGIMES)
                      for s in neural.values()),
        "parameter_count": sum(p.numel() for p in model.parameters()),
        "wall_seconds": time.perf_counter() - start,
        "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }
    if args.channel_diagnostic:
        result["channel_order"] = [
            f"{action}_{target}"
            for action in ("price", "build", "spend")
            for target in ("cash", "quality", "revenue")
        ]
        result["channels"] = channels
        result["diagnostic_scope"] = "Exposed worlds; no new acceptance or training selection."
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
