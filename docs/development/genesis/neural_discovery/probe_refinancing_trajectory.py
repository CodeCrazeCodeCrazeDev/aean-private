"""Trace financing coverage and simulated versus realized edges without training."""

import argparse
import hashlib
import json
import resource
import sys
import time
from pathlib import Path

import torch

from aean.planner import persist_step_unc, puct_plan
from aean.ranker import make_ranker
from env.economy import EconomyConfig, EconomyEnv, with_action
from env.trace import action_grid
from eval.baselines import draw_axes, rules_policy
from ops.unified_core import K3LoopTransition, UnifiedCognitiveCore
from scripts.k3loop_frozen_artifact_eval import REGIMES
from training.wm_pretrain import _cf_rollout

GAMMA = 0.95


def instrument_choice(core, env):
    visits = {}

    def profile(frame, event, _arg):
        if event == "return" and frame.f_code is puct_plan.__code__:
            visits.update(frame.f_locals.get("visits", {}))

    previous = sys.getprofile()
    sys.setprofile(profile)
    try:
        choice = core.decide(env)
    finally:
        sys.setprofile(previous)
    return choice, visits


def compare_edge(core, env, snapshot, choice):
    action, params = choice
    env.restore(snapshot)
    root = env.obs_features()
    nxt, _, dead, penalized = persist_step_unc(core.ranker, root, action, params,
                                               transition=core.transition, unc_weight=1.0)
    raw_reward = core.ranker(with_action(root, action, params))["reward_pred"].item()
    _, actual_reward, terminal, info = env.step(action, list(params))
    actual_next = env.obs_features()
    actual_second = rules_policy(env)
    imagined = penalized.item()
    exact = actual_reward
    if not dead:
        nxt2, _, dead2, reward2 = persist_step_unc(
            core.ranker, nxt, *actual_second, transition=core.transition, unc_weight=1.0)
        leaf2 = -1.0 if dead2 else core.ranker(nxt2)["value"].item()
        imagined += GAMMA * (reward2.item() + GAMMA * leaf2)
    else:
        imagined -= GAMMA
    if not terminal:
        _, reward2, terminal2, _ = env.step(actual_second[0], list(actual_second[1]))
        leaf2 = 0.0 if terminal2 else core.ranker(env.obs_features())["value"].item()
        exact += GAMMA * (reward2 + GAMMA * leaf2)
    truth = _cf_rollout(env, snapshot, action, params, 6, rules_policy, gamma=GAMMA)[0]
    env.restore(snapshot)
    return {
        "choice": choice,
        "approved": info.get("raise"),
        "imagined": imagined,
        "exact": exact,
        "actual_six_step_return": truth,
        "reward_error": raw_reward - actual_reward,
        "cash_feature_error": (nxt[0, 0] - actual_next[0, 0]).item(),
    }


def run(core, regime, first):
    records = []
    for offset, axis in enumerate(draw_axes(32, first + 20000)):
        seed = first + offset
        env = EconomyEnv(EconomyConfig(**(vars(REGIMES[regime]) | {"seed": seed})))
        env.reset(axes=axis)
        for month in range(24):
            rules = rules_policy(env)
            if rules[0] == 5:
                chosen, visits = instrument_choice(core, env)
                if chosen[0] != 5:
                    grid = action_grid(env)
                    index = next(i for i, candidate in enumerate(grid) if candidate[0] == 5)
                    saved_history = core._ephist[:]
                    # Avoid letting the extra search use the new proposal as past action.
                    core._ephist = saved_history[:-1]
                    # The existing transition holds exactly the original root history.
                    from functools import partial
                    large = puct_plan(core.ranker, env.obs_features(), grid, n_sims=32,
                                      depth=2, memo_edges=True, step_fn=partial(
                                          persist_step_unc, transition=core.transition, unc_weight=1.0
                                      ))
                    core._ephist = saved_history
                    snap = env.snapshot()
                    records.append({
                        "seed": seed, "month": month,
                        "raise_visits": visits.get(index, 0),
                        "rules_terms_in_grid": rules in grid,
                        "large_budget_action": large.action_idx,
                        "grid_raise": compare_edge(core, env, snap, grid[index]),
                        "rules_raise": compare_edge(core, env, snap, rules),
                        "chosen": compare_edge(core, env, snap, chosen),
                    })
                    break
            else:
                chosen = core.decide(env)
            _, _, done, _ = env.step(chosen[0], list(chosen[1]))
            if done:
                break
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    started = time.perf_counter()
    torch.set_num_threads(1)
    manifest = json.loads(Path(__file__).with_name("CHECKPOINT_MANIFESTS")
                          .joinpath("ND001.json").read_text())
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
    with torch.inference_mode():
        records = {r: run(core, r, n) for r, n in (
            ("shifted_citizens", 996000), ("shifted_both", 996100))}
    result = {"source": manifest["source"], "checkpoint": digest, "records": records,
              "wall_seconds": time.perf_counter() - started,
              "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
