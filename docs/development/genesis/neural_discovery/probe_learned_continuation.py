"""Compare a small leaf regressor with ridge on shared imagined endpoints."""

import argparse
import hashlib
import json
import resource
import statistics
import time
from pathlib import Path

import torch
from torch import nn

import aean.planner as planner
from aean.ranker import make_ranker
from env.economy import EconomyConfig, EconomyEnv
from env.trace import action_grid
from eval.baselines import draw_axes, rules_policy
from ops.unified_core import K3LoopTransition, UnifiedCognitiveCore
from probe_ordered_comparisons import ridge
from scripts.k3loop_frozen_artifact_eval import REGIMES

GAMMA = 0.95
SLOW = ("shifted_citizens", "shifted_both")
WAIT = (10, [0.0] * 4)


def branch(core, env, snapshot, first):
    env.restore(snapshot)
    obs = env.obs_features()
    imagined, raw = [], 0.0
    for j, (action, params) in enumerate((first, WAIT)):
        obs, _, dead, reward = planner.persist_step(core.ranker, obs, action, params,
                                                    transition=core.transition)
        raw += GAMMA**j * reward.item()
        imagined.append(obs)
        if dead:
            raw -= GAMMA**(j + 1)
            break
    real_return, target = 0.0, 0.0
    for j in range(6):
        action, params = (first, WAIT)[j] if j < 2 else rules_policy(env)
        _, reward, done, _ = env.step(action, list(params))
        real_return += GAMMA**j * reward
        if j >= 2:
            target += GAMMA**(j - 2) * reward
        if done:
            break
    env.restore(snapshot)
    return {
        "action": first[0], "obs": imagined[-1], "prefix": raw, "eligible": not dead,
        "target": target, "real_return": real_return,
    }


@torch.inference_mode()
def collect(core, base, count):
    cases = {}
    for j, regime in enumerate(SLOW):
        cases[regime] = []
        start = base + 100 * j
        for i, axes in enumerate(draw_axes(count, start + 20000)):
            env = EconomyEnv(EconomyConfig(**(vars(REGIMES[regime]) | {"seed": start + i})))
            env.reset(axes=axes)
            for _ in range(24):
                pick = core.decide(env)
                if rules_policy(env)[0] == 5 and pick[0] != 5:
                    snap = env.snapshot()
                    cases[regime].append([branch(core, env, snap, option) for option in action_grid(env)])
                    break
                _, _, done, _ = env.step(pick[0], list(pick[1]))
                if done:
                    break
    return cases


def examples(cases):
    rows = [row for worlds in cases.values() for world in worlds for row in world if row["eligible"]]
    return torch.cat([row["obs"] for row in rows]), torch.tensor([row["target"] for row in rows])


@torch.inference_mode()
def evaluate(test, predict, original):
    result = {}
    for regime, worlds in test.items():
        regrets, errors, harms = [], [], 0
        for world in worlds:
            obs = torch.cat([r["obs"] for r in world])
            estimate = predict(obs).flatten()
            baseline = original(obs).flatten()
            def choose(values):
                return max(range(len(world)), key=lambda i: world[i]["prefix"] + (
                    GAMMA**2 * values[i].item() if world[i]["eligible"] else 0.0))
            selected, default = world[choose(estimate)], world[choose(baseline)]
            regrets.append(max(r["real_return"] for r in world) - selected["real_return"])
            harms += selected["action"] == 5 and default["real_return"] - selected["real_return"] >= 0.05
            errors.extend((estimate[i].item() - r["target"])**2 for i, r in enumerate(world) if r["eligible"])
        result[regime] = {"worlds": len(worlds), "regret": statistics.mean(regrets),
                          "harmful_raise": harms, "rmse": statistics.mean(errors)**0.5}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    start = time.perf_counter()
    torch.set_num_threads(1)
    manifest = json.loads(Path(__file__).with_name("CHECKPOINT_MANIFESTS").joinpath("ND001.json").read_text())
    path = Path(manifest["path"])
    if hashlib.sha256(path.read_bytes()).hexdigest() != manifest["sha256"]:
        raise ValueError("checkpoint digest mismatch")
    saved = torch.load(path, weights_only=True, map_location="cpu")
    core = UnifiedCognitiveCore(make_ranker("cont").eval())
    core.transition = K3LoopTransition(19, 11, h=256, n_experts=3, loop_passes=2, hist_k=5).eval()
    core.transition.load_state_dict(saved["transition"], strict=True)
    core.ranker.load_state_dict(saved["ranker"], strict=True)
    core.continuous, core.unc_weight = True, 1.0
    train, test = collect(core, 1000200, 48), collect(core, 1000400, 32)
    x, y = examples(train)
    # Materialize ordinary tensors for autograd after inference-only collection.
    x, y = x.clone(), y.clone()
    frozen = lambda x: core.ranker(x)["value"]
    fit_ridge = ridge(x, y)
    controls = {"frozen": evaluate(test, frozen, frozen), "ridge": evaluate(test, fit_ridge, frozen)}
    neural = {}
    for seed in (71, 72, 73):
        torch.manual_seed(seed)
        head = nn.Sequential(nn.Linear(19, 16), nn.SiLU(), nn.Linear(16, 1))
        optimizer = torch.optim.AdamW(head.parameters(), lr=0.002)
        for _ in range(25):
            for indices in torch.randperm(len(x)).split(32):
                loss = (head(x[indices]).flatten() - y[indices]).square().mean()
                if not loss.isfinite():
                    raise ValueError("non-finite leaf loss")
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
        neural[seed] = evaluate(test, head, frozen)
    passes = all(m[r]["worlds"] >= 20 and all(
        c[r]["regret"] - m[r]["regret"] >= 0.025
        and m[r]["harmful_raise"] <= c[r]["harmful_raise"] for c in controls.values()
    ) for m in neural.values() for r in SLOW)
    result = {"controls": controls, "neural": neural, "passes": passes,
              "train_examples": len(x), "parameters": sum(p.numel() for p in head.parameters()),
              "wall_seconds": time.perf_counter() - start,
              "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
