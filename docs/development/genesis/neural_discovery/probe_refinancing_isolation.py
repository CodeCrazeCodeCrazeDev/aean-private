"""Isolate root allocation, reward error and endpoint error on frozen K3Loop."""

import argparse
import hashlib
import inspect
import json
import resource
import time
from functools import partial
from pathlib import Path

import torch

import aean.planner as planner
from aean.ranker import make_ranker
from env.economy import EconomyConfig, EconomyEnv, with_action
from env.trace import action_grid
from eval.baselines import draw_axes, rules_policy
from ops.unified_core import K3LoopTransition, UnifiedCognitiveCore
from probe_refinancing_trajectory import GAMMA, instrument_choice
from scripts.k3loop_frozen_artifact_eval import REGIMES
from training.wm_pretrain import _cf_rollout


def root_coverage_variant():
    source = inspect.getsource(planner.puct_plan)
    loop = "for _ in range(n_sims if root_measurable else 0):"
    anchor = "            a, params = candidates[i]"
    tail = "    return PlanResult("
    assert all(source.count(token) == 1 for token in (loop, anchor, tail))
    source = source.replace(loop, loop.replace("for _ ", "for sim "))
    source = source.replace(anchor, """            if sim == 0 and _d == 0 and forced_root in choices:
                i = forced_root
""" + anchor)
    # Capture the unchanged visit accounting at return.
    source = source.replace(tail, "    observed_visits.update(visits)\n" + tail)
    namespace = dict(vars(planner))
    exec(compile(source, "<isolated-root-visit>", "exec"), namespace)
    return namespace


def force_one_visit(namespace, core, env, grid, target):
    visits = {}
    namespace.update(forced_root=target, observed_visits=visits)
    result = namespace["puct_plan"](
        core.ranker, env.obs_features(), grid, n_sims=8, depth=2, memo_edges=True,
        step_fn=partial(planner.persist_step_unc, transition=core.transition, unc_weight=1.0),
    )
    return result.action_idx, visits


def branch_scores(core, env, snapshot, choice):
    env.restore(snapshot)
    root = env.obs_features()
    _, reward, done, _ = env.step(choice[0], list(choice[1]))
    real = [(reward, env.obs_features(), done)]
    second = rules_policy(env)
    if not done:
        _, reward, done, _ = env.step(second[0], list(second[1]))
        real.append((reward, env.obs_features(), done))
    env.restore(snapshot)
    imagined, penalties = [], []
    obs = root
    for action, params in (choice, second):
        nxt, _, dead, raw_reward = planner.persist_step(
            core.ranker, obs, action, params, transition=core.transition)
        u = core.ranker(with_action(obs, action, params))["uncertainty"].item()
        penalties.append(u)
        imagined.append((raw_reward.item(), nxt, dead))
        obs = nxt
        if dead:
            break

    def score(rewards, endpoints, use_real_endpoints):
        total = 0.0
        for i, (_, state, terminal) in enumerate(endpoints):
            base = rewards[i][0] if i < len(rewards) else 0.0
            penalty = penalties[i] if i < len(penalties) else 0.0
            total += GAMMA**i * (base - penalty)
            if terminal or i == len(endpoints) - 1:
                leaf = ((0.0 if use_real_endpoints else -1.0) if terminal
                        else core.ranker(state)["value"].item())
                return total + GAMMA**(i + 1) * leaf

    truth = _cf_rollout(env, snapshot, *choice, 6, rules_policy, gamma=GAMMA)[0]
    env.restore(snapshot)
    return {
        "nominal": score(imagined, imagined, False),
        "reward_only": score(real, imagined, False),
        "endpoint_only": score(imagined, real, True),
        "both": score(real, real, True),
        "real_six_step": truth,
    }


def sample(core, variant, regime, base):
    records = []
    for offset, axes in enumerate(draw_axes(32, base + 20000)):
        seed = base + offset
        env = EconomyEnv(EconomyConfig(**(vars(REGIMES[regime]) | {"seed": seed})))
        env.reset(axes=axes)
        for month in range(24):
            if rules_policy(env)[0] == 5:
                chosen, original_visits = instrument_choice(core, env)
                if chosen[0] != 5:
                    grid = action_grid(env)
                    target = next(i for i, (action, _) in enumerate(grid) if action == 5)
                    final, forced_visits = force_one_visit(variant, core, env, grid, target)
                    snapshot = env.snapshot()
                    records.append({
                        "seed": seed, "month": month, "original_action": chosen[0],
                        "original_raise_visits": original_visits[target],
                        "forced_raise_visits": forced_visits[target], "forced_action": final,
                        "raise": branch_scores(core, env, snapshot, grid[target]),
                        "chosen": branch_scores(core, env, snapshot, chosen),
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
    variant = root_coverage_variant()
    with torch.inference_mode():
        records = {name: sample(core, variant, name, base) for name, base in
                   (("shifted_citizens", 999000), ("shifted_both", 999100))}
    result = {"checkpoint_sha256": digest, "source": manifest["source"], "records": records,
              "wall_seconds": time.perf_counter() - started,
              "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
