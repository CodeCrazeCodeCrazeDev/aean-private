"""Compare observable adaptive opening selectors with fixed, ridge and rules."""

import argparse
import json
import time
from pathlib import Path

import torch

from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import draw_axes, rules_policy
from ops.unified_core import K3LoopTransition
from probe_k3loop_opening_ceiling import MENU
from probe_k3loop_paired_target import fit_neural, fit_ridge
from scripts.k3loop_powered4seed import REGIMES
from training.wm_pretrain import _cf_rollout


class OpeningValue(K3LoopTransition):
    def __init__(self):
        super().__init__(19, 11, n_params=4 + len(MENU), h=64,
                         n_experts=3, loop_passes=1, d=32)
        self.state_head = torch.nn.Linear(32, 1)
        for expert in self.experts:
            expert[-1] = torch.nn.Linear(64, 1)


def dataset(first_seed, worlds):
    contexts = {}
    for index, (regime, cfg) in enumerate(REGIMES.items()):
        start = first_seed + index * 100
        features, returns, survival = [], [], []
        for i, axes in enumerate(draw_axes(worlds, start + 20000)):
            env = EconomyEnv(EconomyConfig(**(vars(cfg) | {"seed": start + i})))
            env.reset(axes=axes)
            snap = env.snapshot()
            obs = env.obs_features()[0]
            menu = [rules_policy(env) if spec is None else (spec[0], [spec[1], 0.0, 0.0, 0.0])
                    for _, spec in MENU]
            features.append(torch.stack([
                torch.cat((obs, torch.nn.functional.one_hot(torch.tensor(a), 11).float(),
                           torch.tensor(p), torch.eye(len(MENU))[j]))
                for j, (a, p) in enumerate(menu)
            ]))
            scores, alive = [], []
            for action, params in menu:
                scores.append(_cf_rollout(env, snap, action, params, 24, rules_policy, gamma=1)[0])
                alive.append(env.state.cash > 0 and not env.trace[-1]["death"])
            returns.append(scores)
            survival.append(alive)
        contexts[regime] = torch.stack(features), torch.tensor(returns), torch.tensor(survival)
    return contexts


def interaction_features(rows):
    state = rows[..., :19]
    action_indicators = rows[..., -len(MENU):]
    products = state.unsqueeze(-2) * action_indicators.unsqueeze(-1)
    return torch.cat((rows, products.flatten(-2)), dim=-1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--holdout-seed", type=int, default=987000)
    parser.add_argument("--interaction-control", action="store_true")
    args = parser.parse_args()
    torch.set_num_threads(1)
    start = time.perf_counter()
    train = dataset(986000, 64)
    heldout = dataset(args.holdout_seed, 48)
    x = torch.cat([row[0] for row in train.values()])
    y = torch.cat([row[1] for row in train.values()]).unsqueeze(-1)
    fixed = y.mean(0).argmax().item()
    rankers = {"ridge": fit_ridge(x, y)}
    baselines = ["rules", "fixed", "ridge"]
    if args.interaction_control:
        interaction = fit_ridge(interaction_features(x), y)
        rankers["interaction_ridge"] = lambda rows: interaction(interaction_features(rows))
        baselines.append("interaction_ridge")
    for seed in (71, 72, 73):
        torch.manual_seed(seed)
        model = OpeningValue()
        fit_neural(model, x, y)
        rankers[f"neural_{seed}"] = model
    rows, aggregates = {}, {}
    for regime, (features, scores, survival) in heldout.items():
        picks = {"rules": torch.zeros(len(scores), dtype=torch.long),
                 "fixed": torch.full((len(scores),), fixed)}
        with torch.inference_mode():
            for name, ranker in rankers.items():
                picks[name] = ranker(features.flatten(0, 1)).view_as(scores).argmax(1)
        rows[regime] = {}
        aggregates[regime] = {}
        for arm, choices in picks.items():
            ids = torch.arange(len(scores))
            returns = scores[ids, choices]
            survived = survival[ids, choices]
            rows[regime][arm] = {"choices": choices.tolist(), "returns": returns.tolist(),
                                 "survived": survived.tolist()}
            aggregates[regime][arm] = {"return": returns.mean().item(),
                                       "survival": survived.float().mean().item()}

    draws = torch.randint(48, (4, 10000, 48), generator=torch.Generator().manual_seed(71))
    comparisons = {}
    for arm in ("neural_71", "neural_72", "neural_73"):
        comparisons[arm] = {}
        for baseline in baselines:
            delta = torch.tensor([group[arm]["returns"] for group in rows.values()]) - torch.tensor(
                [group[baseline]["returns"] for group in rows.values()]
            )
            lower = torch.gather(delta[:, None].expand(-1, 10000, -1), 2, draws).mean(
                dim=(0, 2)
            ).quantile(0.05 / (3 * len(baselines))).item()
            safe = all(group[arm]["survival"] >= group[baseline]["survival"] - 0.05
                       and group[arm]["return"] >= group[baseline]["return"] - 0.10
                       for group in aggregates.values())
            mean = delta.mean().item()
            comparisons[arm][baseline] = {"delta": mean, "lower_bound": lower,
                                           "screen": safe, "passed": mean >= 0.05 and lower > 0 and safe}
    result = {"holdout_seed": args.holdout_seed, "baselines": baselines, "fixed_action": MENU[fixed][0], "regimes": aggregates, "comparisons": comparisons,
              "passed": all(c["passed"] for group in comparisons.values() for c in group.values()),
              "worlds_by_regime_and_arm": rows, "wall_seconds": time.perf_counter() - start}
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
