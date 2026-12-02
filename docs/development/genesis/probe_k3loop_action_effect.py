"""Frozen synthetic action-effect diagnostic against pinned Devin source."""

import argparse
import json
import resource
import time
from pathlib import Path

import torch

from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import rules_policy
from ops.unified_core import K3LoopTransition
from scripts.k3loop_powered4seed import REGIMES
from training.wm_pretrain import collect_pairs


def history(env):
    return [(row["action"], row["params"][0]) for row in env.trace[-5:]]


def training_data():
    histories = {}
    pairs = []
    for index, cfg in enumerate(REGIMES.values()):
        def observe(env):
            obs = env.obs_tokens()
            histories[id(obs)] = history(env)
            return obs

        pairs.extend(collect_pairs(
            10, seed=2101 + index, horizon=24, cfg=cfg, explore_frac=0.55,
            policy_fn=rules_policy, obs_fn=observe,
        ))
    return pairs, histories


def paired_cases(first_seed=972000, worlds=8):
    cases = {}
    actions = [(10, [0.0] * 4)] + [(a, [0.2, 0.0, 0.0, 0.0]) for a in (0, 1, 6)]
    for index, (regime, cfg) in enumerate(REGIMES.items()):
        cases[regime] = []
        for seed in range(first_seed + 100 * index, first_seed + 100 * index + worlds):
            env = EconomyEnv(EconomyConfig(**(vars(cfg) | {"seed": seed})))
            env.reset()
            for month in range(9):
                if month in (2, 5, 8):
                    snapshot = env.snapshot()
                    obs = env.obs_tokens()
                    hist = history(env)
                    outcomes = []
                    for action, params in actions:
                        env.restore(snapshot)
                        env.step(action, list(params))
                        outcomes.append((action, params, env.obs_tokens()))
                    env.restore(snapshot)
                    cases[regime].append((obs, hist, outcomes))
                _, _, done, _ = env.step(*rules_policy(env))
                if done:
                    break
    return cases


def score(model, predict, grouped):
    errors = {}
    pooled = {"absolute": [], "effects": []}
    with torch.inference_mode():
        for regime, cases in grouped.items():
            regime_errors = {"absolute": [], "effects": []}
            for obs, hist, outcomes in cases:
                model.set_history(hist)
                x = torch.stack([model._input(obs, a, p) for a, p, _ in outcomes])
                actual = torch.stack([model._bins(y) for _, _, y in outcomes])
                pred = model._bins(obs) + predict(x)
                regime_errors["absolute"].append((pred - actual).square().flatten())
                regime_errors["effects"].append(
                    ((pred[1:] - pred[0]) - (actual[1:] - actual[0])).square().flatten()
                )
            errors[regime] = rmse(regime_errors)
            for key in pooled:
                pooled[key].extend(regime_errors[key])
    errors["pooled"] = rmse(pooled)
    return errors


def rmse(errors):
    return {key: torch.cat(values).mean().sqrt().item() for key, values in errors.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    start = time.perf_counter()
    torch.set_num_threads(1)
    pairs, histories = training_data()
    cases = paired_cases()
    model = K3LoopTransition(19, 11, h=256, n_experts=3, hist_k=5)

    def verified_histories(items):
        features = []
        for obs, *_rest in items:
            model.set_history(histories[id(obs)])
            features.append(model._hist_feat)
        model.set_history([])
        return features

    hists = verified_histories(pairs)
    x = torch.stack([model._input(obs, action, params, hist)
                     for (obs, action, params, *_rest), hist in zip(pairs, hists, strict=True)])
    y = torch.stack([model._bins(nxt) - model._bins(obs)
                     for obs, _, _, _, _, nxt in pairs])
    x_mean, y_mean = x.mean(0), y.mean(0)
    centered = x - x_mean
    weights = torch.linalg.solve(
        centered.T @ centered + torch.eye(x.shape[1]),
        centered.T @ (y - y_mean),
    )
    results = {
        "persistence": score(model, lambda rows: rows.new_zeros((len(rows), 19)), cases),
        "ridge": score(model, lambda rows: (rows - x_mean) @ weights + y_mean, cases),
    }
    for seed in (71, 72, 73):
        for passes in (1, 2):
            torch.manual_seed(seed)
            model = K3LoopTransition(19, 11, h=256, n_experts=3,
                                     loop_passes=passes, hist_k=5)
            model._reconstruct_histories = verified_histories
            model.train_pairs(pairs, epochs=35)
            results[f"seed_{seed}_pass_{passes}"] = score(model, model, cases)

    result = {
        "train_rows": len(pairs),
        "holdout_snapshots": {name: len(items) for name, items in cases.items()},
        "neural_parameters": sum(p.numel() for p in model.parameters()),
        "torch": torch.__version__,
        "wall_seconds": time.perf_counter() - start,
        "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "rmse": results,
        "two_pass_advance": all(
            results[f"seed_{seed}_pass_2"]["pooled"]["effects"] <= 0.95 * min(
                results["ridge"]["pooled"]["effects"],
                results[f"seed_{seed}_pass_1"]["pooled"]["effects"],
            )
            for seed in (71, 72, 73)
        ),
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
