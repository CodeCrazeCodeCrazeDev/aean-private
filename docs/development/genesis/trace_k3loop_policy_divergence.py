"""Diagnose first policy disagreement on already exposed confirmation worlds."""

import argparse
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from unittest.mock import patch

from eval.baselines import rules_policy
from training.wm_pretrain import _cf_rollout

import confirm_k3loop_direct_policy as confirmation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    original = confirmation.run_episode
    traces = []

    def trace_episode(env, axes, policy, horizon):
        first = None

        def observe(current):
            nonlocal first
            pick = policy(current)
            rules = rules_policy(current)
            if first is None and pick != rules:
                snapshot = current.snapshot()
                first = {
                    "month": current.state.month,
                    "chosen": pick,
                    "rules": rules,
                    "return_delta": {},
                }
                for depth in (1, 6, horizon - current.state.month):
                    chosen = _cf_rollout(current, snapshot, *pick, depth, rules_policy)[0]
                    baseline = _cf_rollout(current, snapshot, *rules, depth, rules_policy)[0]
                    first["return_delta"][str(depth)] = chosen - baseline
                current.restore(snapshot)
            return pick

        outcome = original(env, axes, observe, horizon)
        traces.append({
            "first": first,
            "actual_return": outcome.total_reward,
            "actual_survived": not outcome.died,
            "actions": dict(Counter(row["action"] for row in env.trace)),
        })
        return outcome

    raw = args.output.with_suffix(".replay.json")
    with (patch.object(confirmation, "run_episode", trace_episode),
          patch("sys.argv", [__file__, str(raw)])):
        confirmation.main()

    replay = json.loads(raw.read_text())
    arms = ("rules", "ridge", "neural_71", "neural_72", "neural_73")
    rows = defaultdict(list)
    for index, trace in enumerate(traces):
        rows[arms[index % len(arms)]].append(trace)
    summary = {}
    for label, episodes in rows.items():
        firsts = [row["first"] for row in episodes if row["first"] is not None]
        counts = Counter()
        for row in episodes:
            counts.update(row["actions"])
        summary[label] = {
            "episodes": len(episodes),
            "diverged": len(firsts),
            "median_first_month": statistics.median(r["month"] for r in firsts) if firsts else None,
            "first_choice_counts": dict(Counter(r["chosen"][0] for r in firsts)),
            "executed_action_counts": dict(counts),
            "mean_first_delta_6": statistics.mean(r["return_delta"]["6"] for r in firsts) if firsts else None,
            "negative_first_delta_6": sum(r["return_delta"]["6"] < 0 for r in firsts),
        }
    report = {
        "scope": "exposed simulation worlds; diagnostic only",
        "episode_verdict": replay["passed"],
        "summary": summary,
        "per_world_action_trace": dict(rows),
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
