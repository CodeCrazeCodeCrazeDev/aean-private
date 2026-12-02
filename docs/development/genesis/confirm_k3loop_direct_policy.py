"""Evaluate direct-value policies on frozen paired full simulator episodes."""

import argparse
import json
import resource
import time
from pathlib import Path

import torch

from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import draw_axes, rules_policy, run_episode
from probe_k3loop_direct_value import DirectValue, dataset
from probe_k3loop_paired_target import fit_neural, fit_ridge
from scripts.k3loop_powered4seed import REGIMES


def policy(model, predict, *, first_month_only=False):
    @torch.inference_mode()
    def choose(env):
        if first_month_only and env.state.month > 0:
            return rules_policy(env)
        menu = [rules_policy(env), (10, [0.0] * 4)]
        menu.extend((a, [0.2, 0.0, 0.0, 0.0]) for a in (0, 1, 6))
        obs = env.obs_tokens()
        model.set_history([(row["action"], row["params"][0]) for row in env.trace[-5:]])
        features = torch.stack([model._input(obs, a, p) for a, p in menu])
        return menu[predict(features).flatten().argmax().item()]
    return choose


def average(records):
    return {
        "return": sum(row["return"] for row in records) / len(records),
        "survival": sum(row["survived"] for row in records) / len(records),
        "mean_decision_ms": sum(row["decision_ms"] for row in records) / len(records),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--first-month-only", action="store_true")
    parser.add_argument("--world-seed", type=int, default=980000)
    parser.add_argument("--axes-seed", type=int, default=981000)
    args = parser.parse_args()
    torch.set_num_threads(1)
    start = time.perf_counter()
    template = DirectValue()
    x, y = [torch.cat(group) for group in zip(*dataset(template, 978000, 32).values(), strict=True)]
    selection = {"first_month_only": args.first_month_only}
    arms = {"rules": rules_policy, "ridge": policy(template, fit_ridge(x, y), **selection)}
    for seed in (71, 72, 73):
        torch.manual_seed(seed)
        model = DirectValue()
        fit_neural(model, x, y)
        arms[f"neural_{seed}"] = policy(model, model, **selection)

    rows = {}
    for index, (name, cfg) in enumerate(REGIMES.items()):
        rows[name] = {arm: [] for arm in arms}
        for i, axes in enumerate(draw_axes(48, args.axes_seed + 100 * index)):
            seed = args.world_seed + 100 * index + i
            for label, select in arms.items():
                env = EconomyEnv(EconomyConfig(**(vars(cfg) | {"seed": seed})))
                outcome = run_episode(env, axes, select, 24)
                rows[name][label].append({
                    "world_seed": seed, "return": outcome.total_reward,
                    "survived": not outcome.died, "decision_ms": outcome.decision_seconds * 1000,
                })

    agg = {r: {arm: average(group[arm]) for arm in arms} for r, group in rows.items()}
    comparisons = {}
    rng = torch.Generator().manual_seed(71)
    draws = torch.randint(48, (4, 10000, 48), generator=rng)
    for label in arms.keys() - {"rules", "ridge"}:
        comparisons[label] = {}
        for base in ("rules", "ridge"):
            differences = torch.tensor([
                [a["return"] - b["return"] for a, b in zip(group[label], group[base], strict=True)]
                for group in rows.values()
            ], dtype=torch.float64)
            sampled = torch.gather(differences[:, None].expand(-1, 10000, -1), 2, draws)
            lower = sampled.mean(dim=(0, 2)).quantile(0.05 / 6).item()
            diff = differences.mean().item()
            screened = all(
                score[label]["survival"] >= score[base]["survival"] - 0.05
                and score[label]["return"] >= score[base]["return"] - 0.10
                for score in agg.values()
            )
            comparisons[label][base] = {
                "paired_mean_return_delta": diff,
                "bonferroni_lower_return_delta": lower,
                "per_regime_screen_passed": screened,
                "passed": diff >= 0.05 and lower > 0 and screened,
            }
    result = {
        "protocol": {"world_seed": args.world_seed, "axes_seed": args.axes_seed, **selection},
        "regime_aggregates": agg,
        "per_world": rows,
        "comparisons": comparisons,
        "passed": all(r["passed"] for arm in comparisons.values() for r in arm.values()),
        "wall_seconds": time.perf_counter() - start,
        "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
