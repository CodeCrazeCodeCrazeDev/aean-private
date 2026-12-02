"""Bound possible gains from adaptive opening choices over a fitted fixed action."""

import argparse
import json
import statistics
from collections import Counter
from pathlib import Path

from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import draw_axes, rules_policy
from scripts.k3loop_powered4seed import REGIMES
from training.wm_pretrain import _cf_rollout

MENU = [
    ("rules", None),
    ("price_0.20", (0, 0.2)),
    ("wait", (10, 0.0)),
    ("price_0.35", (0, 0.35)),
    ("price_0.50", (0, 0.5)),
    ("price_0.65", (0, 0.65)),
    ("build_0.15", (1, 0.15)),
    ("spend_0.08", (6, 0.08)),
]


def evaluate(first_seed):
    result = {}
    for index, (regime, cfg) in enumerate(REGIMES.items()):
        start = first_seed + index * 100
        values = []
        for i, axes in enumerate(draw_axes(32, start + 20000)):
            env = EconomyEnv(EconomyConfig(**(vars(cfg) | {"seed": start + i})))
            env.reset(axes=axes)
            snap = env.snapshot()
            menu = [rules_policy(env) if spec is None else (spec[0], [spec[1], 0.0, 0.0, 0.0])
                    for _, spec in MENU]
            values.append([_cf_rollout(env, snap, a, p, 24, rules_policy, gamma=1)[0]
                           for a, p in menu])
        result[regime] = values
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    development = evaluate(984000)
    dev_means = [statistics.mean(row[i] for group in development.values() for row in group)
                 for i in range(len(MENU))]
    best = max(range(len(MENU)), key=dev_means.__getitem__)
    heldout = evaluate(985000)
    summary = {}
    for name, rows in heldout.items():
        winners = [max(range(len(row)), key=row.__getitem__) for row in rows]
        gains = [row[w] - row[best] for row, w in zip(rows, winners, strict=True)]
        summary[name] = {
            "worlds": len(rows),
            "mean_oracle_headroom": statistics.mean(gains),
            "fraction_gain_above_0_05": sum(g > 0.05 for g in gains) / len(rows),
            "oracle_choices": dict(Counter(MENU[w][0] for w in winners)),
        }
    pooled = statistics.mean(max(row) - row[best] for group in heldout.values() for row in group)
    report = {
        "fixed_opening": MENU[best][0],
        "development_returns": dict(zip((name for name, _ in MENU), dev_means, strict=True)),
        "heldout_by_regime": summary,
        "pooled_oracle_headroom": pooled,
        "headroom_gate": pooled >= 0.05,
        "scope": "privileged simulation ceiling only",
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
