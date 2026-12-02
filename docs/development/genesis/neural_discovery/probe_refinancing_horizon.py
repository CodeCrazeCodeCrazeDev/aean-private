"""Frozen K3Loop reward-penalty and continuation factorial using exact simulation."""

import argparse
import hashlib
import inspect
import json
import math
import resource
import statistics
import time
from functools import lru_cache, partial
from pathlib import Path

import torch

import aean.planner as planner
from aean.ranker import make_ranker
from env.economy import EconomyConfig, EconomyEnv
from env.trace import action_grid
from eval.baselines import draw_axes, rules_policy
from ops.unified_core import K3LoopTransition, UnifiedCognitiveCore
from scripts.k3loop_frozen_artifact_eval import REGIMES
from training.wm_pretrain import _cf_rollout

ARMS = ("on_frozen", "off_frozen", "on_exact", "off_exact")


def make_isolated_planner():
    source = inspect.getsource(planner.puct_plan)
    anchor = "        G = leaf"
    assert source.count(anchor) == 1
    source = source.replace(anchor, """        if continuation is not None and not dead and len(path) == 2 and math.isfinite(leaf):
            leaf = continuation(path[0][1], path[1][1])
""" + anchor)
    namespace = dict(vars(planner))
    exec(compile(source, "<isolated-horizon>", "exec"), namespace)
    return namespace


def choices(core, env, namespace, original):
    grid, snapshot = action_grid(env), env.snapshot()
    obs = env.obs_features()

    @lru_cache(maxsize=None)
    def continuation(first, second):
        env.restore(snapshot)
        try:
            for index in (first, second):
                action, params = grid[index]
                _, _, done, _ = env.step(action, list(params))
                if done:
                    return 0.0
            total = 0.0
            for i in range(4):
                action, params = rules_policy(env)
                _, reward, done, _ = env.step(action, list(params))
                total += 0.95**i * reward
                if done:
                    break
            return total
        finally:
            env.restore(snapshot)

    scores = {}
    for arm in ARMS:
        namespace["continuation"] = continuation if arm.endswith("exact") else None
        weight = 1.0 if arm.startswith("on") else 0.0
        result = namespace["puct_plan"](
            core.ranker, obs, grid, n_sims=8, depth=2, memo_edges=True,
            step_fn=partial(planner.persist_step_unc, transition=core.transition, unc_weight=weight),
        )
        scores[arm] = (result.action_idx, list(result.params))
    assert scores["on_frozen"] == (original[0], list(original[1]))
    truth = {i: _cf_rollout(env, snapshot, action, params, 6, rules_policy)[0]
             for i, (action, params) in enumerate(grid)}
    env.restore(snapshot)
    best = max(truth.values())
    baseline = truth[grid.index(scores["on_frozen"])]
    data = {}
    for arm, choice in scores.items():
        value = truth[grid.index(choice)]
        data[arm] = {"action": choice[0], "regret": best - value, "return": value,
                     "harmful_raise": choice[0] == 5 and baseline - value >= 0.05}
    return data


def sample(core, namespace, regime, base):
    records = []
    axes = draw_axes(32, base + 20000)
    for i, axis in enumerate(axes):
        seed = base + i
        env = EconomyEnv(EconomyConfig(**(vars(REGIMES[regime]) | {"seed": seed})))
        env.reset(axes=axis)
        for month in range(24):
            choice = core.decide(env)
            if rules_policy(env)[0] == 5 and choice[0] != 5:
                records.append({"seed": seed, "month": month, "arms": choices(core, env, namespace, choice)})
                break
            _, _, done, _ = env.step(choice[0], list(choice[1]))
            if done:
                break
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    start = time.perf_counter()
    torch.set_num_threads(1)
    manifest = json.loads(Path(__file__).with_name("CHECKPOINT_MANIFESTS").joinpath("ND001.json").read_text())
    path = Path(manifest["path"])
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != manifest["sha256"]:
        raise ValueError("checkpoint digest mismatch")
    saved = torch.load(path, weights_only=True, map_location="cpu")
    core = UnifiedCognitiveCore(make_ranker("cont").eval())
    core.transition = K3LoopTransition(19, 11, h=256, n_experts=3, loop_passes=2, hist_k=5).eval()
    core.transition.load_state_dict(saved["transition"], strict=True)
    core.ranker.load_state_dict(saved["ranker"], strict=True)
    core.continuous = True
    core.unc_weight = 1.0
    namespace = make_isolated_planner()
    with torch.inference_mode():
        rows = {r: sample(core, namespace, r, base) for r, base in
                (("shifted_citizens", 1000000), ("shifted_both", 1000100))}
    summary = {}
    for regime, group in rows.items():
        summary[regime] = {
            arm: {"regret": statistics.mean(row["arms"][arm]["regret"] for row in group) if group else None,
                  "harmful_raise": sum(row["arms"][arm]["harmful_raise"] for row in group),
                  "raise_count": sum(row["arms"][arm]["action"] == 5 for row in group)}
            for arm in ARMS
        }

    def clears(candidate, control):
        return all(len(rows[r]) >= 20
                   and stats[control]["regret"] - stats[candidate]["regret"] >= 0.025
                   and stats[candidate]["harmful_raise"] <= stats[control]["harmful_raise"]
                   for r, stats in summary.items())

    result = {"source": manifest["source"], "checkpoint_sha256": digest, "rows": rows,
              "summary": summary, "continuation_pass": {w: clears(w + "_exact", w + "_frozen")
                                                         for w in ("on", "off")},
              "penalty_off_pass": {h: clears("off_" + h, "on_" + h) for h in ("frozen", "exact")},
              "wall_seconds": time.perf_counter() - start,
              "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
