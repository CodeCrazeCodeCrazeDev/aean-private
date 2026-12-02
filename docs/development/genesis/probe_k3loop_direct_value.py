"""Train direct economic decision values from paired six-step simulator outcomes."""

import argparse
import json
import resource
import time
from pathlib import Path

import torch

from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import rules_policy
from ops.unified_core import K3LoopTransition
from probe_k3loop_paired_target import fit_neural, fit_ridge
from scripts.k3loop_powered4seed import REGIMES
from training.wm_pretrain import _cf_rollout


class DirectValue(K3LoopTransition):
    def __init__(self):
        super().__init__(19, 11, h=64, n_experts=3, loop_passes=1, hist_k=5, d=32)
        self.state_head = torch.nn.Linear(32, 1)
        for expert in self.experts:
            expert[-1] = torch.nn.Linear(64, 1)


def dataset(model, first_seed, worlds):
    data = {}
    for index, (name, cfg) in enumerate(REGIMES.items()):
        x, y = [], []
        start = first_seed + 100 * index
        for seed in range(start, start + worlds):
            env = EconomyEnv(EconomyConfig(**(vars(cfg) | {"seed": seed})))
            env.reset()
            for month in range(9):
                action, params = rules_policy(env)
                if month in (2, 5, 8):
                    snap = env.snapshot()
                    obs = env.obs_tokens()
                    model.set_history([(row["action"], row["params"][0]) for row in env.trace[-5:]])
                    menu = [(action, params), (10, [0.0] * 4)]
                    menu.extend((a, [0.2, 0.0, 0.0, 0.0]) for a in (0, 1, 6))
                    x.append(torch.stack([model._input(obs, a, p) for a, p in menu]))
                    values = torch.tensor([_cf_rollout(env, snap, a, p, 6, rules_policy)[0]
                                           for a, p in menu]).unsqueeze(-1)
                    y.append(values - values[:1])
                    env.restore(snap)
                _, _, done, _ = env.step(action, list(params))
                if done:
                    break
        data[name] = torch.stack(x), torch.stack(y)
    return data


def evaluate(data, prediction):
    report, pooled = {}, []
    with torch.inference_mode():
        for name, (x, y) in data.items():
            chosen = prediction(x.flatten(0, 1)).view_as(y).squeeze(-1).argmax(dim=1)
            returns = y.squeeze(-1)
            regret = returns.max(dim=1).values - returns[torch.arange(len(chosen)), chosen]
            pooled.append(regret)
            report[name] = regret.mean().item()
    report["pooled"] = torch.cat(pooled).mean().item()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    torch.set_num_threads(1)
    start = time.perf_counter()
    template = DirectValue()
    train = dataset(template, 978000, 32)
    holdout = dataset(template, 979000, 16)
    x, y = [torch.cat(group) for group in zip(*train.values(), strict=True)]
    rules = evaluate(holdout, lambda rows: rows.new_zeros((len(rows), 1)))
    ridge = evaluate(holdout, fit_ridge(x, y))
    neural = {}
    for seed in (71, 72, 73):
        torch.manual_seed(seed)
        model = DirectValue()
        fit_neural(model, x, y)
        neural[seed] = evaluate(holdout, model)
    passes = all(
        row["pooled"] <= 0.95 * min(rules["pooled"], ridge["pooled"])
        and all(row[r] <= min(rules[r], ridge[r]) + 0.01 for r in REGIMES)
        for row in neural.values()
    )
    result = {
        "training_snapshots": {r: len(x) for r, (x, _) in train.items()},
        "heldout_snapshots": {r: len(x) for r, (x, _) in holdout.items()},
        "mean_oracle_regret": {"rules": rules, "ridge": ridge, "neural": neural},
        "parameter_count": sum(p.numel() for p in template.parameters()),
        "advance_to_episode_evaluation": passes,
        "wall_seconds": time.perf_counter() - start,
        "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
