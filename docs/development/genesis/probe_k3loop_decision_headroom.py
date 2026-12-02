"""Measure exact paired simulator headroom over rules for a fixed action set."""

import argparse
import json
import resource
import statistics
import time
from pathlib import Path

from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import rules_policy
from scripts.k3loop_powered4seed import REGIMES
from training.wm_pretrain import _cf_rollout


def summarized(values):
    return {
        "mean": statistics.mean(values),
        "median": statistics.median(values),
        "fraction_above_0_05": sum(x > 0.05 for x in values) / len(values),
    }


def compare_regime(config, seeds):
    gains = {1: [], 6: []}
    changed = 0
    for seed in seeds:
        env = EconomyEnv(EconomyConfig(**(vars(config) | {"seed": seed})))
        env.reset()
        for month in range(9):
            action, params = rules_policy(env)
            if month in (2, 5, 8):
                snapshot = env.snapshot()
                candidates = [(action, params), (10, [0.0] * 4)]
                candidates.extend((a, [0.2, 0.0, 0.0, 0.0]) for a in (0, 1, 6))
                winners = []
                for depth in (1, 6):
                    returns = [_cf_rollout(env, snapshot, a, p, depth, rules_policy)[0]
                               for a, p in candidates]
                    winner = max(range(len(returns)), key=returns.__getitem__)
                    winners.append(winner)
                    gains[depth].append(returns[winner] - returns[0])
                changed += winners[0] != winners[1]
                env.restore(snapshot)
            _, _, done, _ = env.step(action, list(params))
            if done:
                break
    count = len(gains[6])
    return {
        "snapshots": count,
        "gain_by_horizon": {str(depth): summarized(values) for depth, values in gains.items()},
        "different_action_by_horizon": changed / count,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    start = time.perf_counter()
    result = {}
    for index, (name, cfg) in enumerate(REGIMES.items()):
        first = 977000 + index * 100
        result[name] = compare_regime(cfg, range(first, first + 16))

    report = {
        "regimes": result,
        "eligible_for_direct_value_research": all(
            row["gain_by_horizon"]["6"]["mean"] >= 0.05 for row in result.values()
        ),
        "wall_seconds": time.perf_counter() - start,
        "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
