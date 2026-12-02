"""Run four isolated synthetic screens with shared, partitioned worlds."""

import argparse
import json
import random
import resource
import time
from pathlib import Path

import torch
from torch import nn

from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import draw_axes, rules_policy
from ops.unified_core import K3LoopTransition
from scripts.k3loop_frozen_artifact_eval import REGIMES
from training.wm_pretrain import _cf_rollout
from transition_integrity import executed_history, record_step, training_features

SEEDS = (71, 72, 73)
MENU = ((10, (0.0,) * 4), (5, (0.4, 0.2, 0.0, 0.0)), (1, (0.2, 0.0, 0.0, 0.0)))


def collect(base, worlds):
    groups = {}
    for i, (regime, cfg) in enumerate(REGIMES.items()):
        start = base + 100 * i
        linear, legacy, snapshots = [], [], []
        for j, axes in enumerate(draw_axes(worlds, start + 20000)):
            rng = random.Random(start + j)
            env = EconomyEnv(EconomyConfig(**(vars(cfg) | {
                "seed": start + j, "settle_delay_months": (0, 2, 4, 6)[j % 4],
            })))
            env.reset(axes=axes)
            for month in range(12):
                if month in (5, 8, 11):
                    snap = env.snapshot()
                    obs = env.obs_features()
                    history = executed_history(env.trace, 5)
                    short, long, settlement = [], [], []
                    for a, params in MENU:
                        value, first, _ = _cf_rollout(env, snap, a, params, 6, rules_policy)
                        cash_delta = env.obs_features()[0, 0].item() - obs[0, 0].item()
                        env.restore(snap)
                        _, _, _, info = env.step(a, list(params))
                        settlement.append((cash_delta, float(info.get("raise", False))))
                        short.append(first)
                        long.append(value)
                    env.restore(snap)
                    snapshots.append((obs, history, short, long, settlement))
                action, params = rules_policy(env)
                if rng.random() < 0.35:
                    action = rng.choice((0, 1, 3, 5, 6, 10))
                    params = [rng.uniform(0.1, 0.8), 0.2, 0.0, 0.0]
                row = record_step(env, action, params, 5)
                linear.append(row)
                legacy.append((row.observation, action, params, row.reward, row.done, row.next_observation))
                if row.done:
                    break
        groups[regime] = linear, legacy, snapshots
    return groups


def train(model, x, y):
    start = time.perf_counter()
    optim = torch.optim.AdamW(model.parameters(), lr=0.002)
    first_loss = final_loss = None
    for _ in range(20):
        epoch_losses = []
        for ids in torch.randperm(len(x)).split(32):
            loss = (model(x[ids]).reshape_as(y[ids]) - y[ids]).square().mean()
            if not loss.isfinite():
                raise ValueError("invalid training loss")
            optim.zero_grad()
            loss.backward()
            optim.step()
            epoch_losses.append(loss.item())
        final_loss = sum(epoch_losses) / len(epoch_losses)
        if first_loss is None:
            first_loss = final_loss
    return {"seconds": time.perf_counter() - start, "first_epoch_loss": first_loss,
            "last_epoch_loss": final_loss, "params": sum(p.numel() for p in model.parameters())}


def transition():
    return K3LoopTransition(19, 11, h=32, d=16, n_experts=3, loop_passes=1, hist_k=5)


def provenance(groups, model, clean):
    rows = [r for actual, _, _ in groups.values() for r in actual]
    original = [r for _, legacy, _ in groups.values() for r in legacy]
    if clean:
        x = training_features(model, rows)
    else:
        histories = model._reconstruct_histories(original)
        x = torch.stack([model._input(o, a, p, h)
                         for (o, a, p, _, _, _), h in zip(original, histories, strict=True)])
    y = torch.stack([model._bins(r.next_observation) - model._bins(r.observation) for r in rows])
    return x, y


def snapshot_arrays(groups, model):
    results = {}
    for regime, (_, _, cases) in groups.items():
        x, immediate, delayed, settlement = [], [], [], []
        for obs, history, short, long, settle in cases:
            model.set_history(history)
            x.append(torch.stack([model._input(obs, a, list(p)) for a, p in MENU]))
            immediate.append(short)
            delayed.append(long)
            settlement.append(settle[1])
        results[regime] = torch.stack(x), torch.tensor(immediate), torch.tensor(delayed), torch.tensor(settlement)
    return results


class ValueScorer(nn.Module):
    def __init__(self, width, tied):
        super().__init__()
        self.input = nn.Linear(width, 32)
        self.block = nn.Linear(32, 32)
        self.second = None if tied else nn.Linear(32, 32)
        self.head = nn.Linear(32, 1)

    def forward(self, x):
        x = torch.nn.functional.silu(self.input(x))
        x = x + torch.nn.functional.silu(self.block(x))
        x = x + torch.nn.functional.silu((self.block if self.second is None else self.second)(x))
        return self.head(x).squeeze(-1)


def ridge(x, y):
    x = torch.cat((x, x.new_ones((len(x), 1))), dim=1)
    penalty = torch.eye(x.shape[1])
    penalty[-1, -1] = 0
    w = torch.linalg.solve(x.T @ x + penalty, x.T @ y)
    return lambda states: states @ w[:-1] + w[-1]


@torch.inference_mode()
def eval_provenance(model, data):
    errors = {r: (model(x) - y).square() for r, (x, y) in data.items()}
    errors["pooled"] = torch.cat(list(errors.values()))
    return {r: v.mean().sqrt().item() for r, v in errors.items()}


@torch.inference_mode()
def eval_value(predict, heldout):
    start = time.perf_counter()
    errors = {}
    for r, (x, _, y, _) in heldout.items():
        result = predict(x)
        chosen = result.argmax(1)
        errors[r] = y.max(1).values - y.gather(1, chosen[:, None]).squeeze(1)
    errors["pooled"] = torch.cat(list(errors.values()))
    return {"regret": {r: e.mean().item() for r, e in errors.items()},
            "inference_seconds": time.perf_counter() - start}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    start = time.perf_counter()
    torch.set_num_threads(1)
    raw_train, raw_test = collect(997000, 24), collect(998000, 16)
    template = transition()
    corrected_test = {r: provenance({r: group}, template, True) for r, group in raw_test.items()}
    report = {"provenance": {}, "settlement_refinancing": {}, "value": {}}
    for clean in (False, True):
        x, y = provenance(raw_train, template, clean)
        results = {}
        for seed in SEEDS:
            torch.manual_seed(seed)
            model = transition()
            results[seed] = {"fit": train(model, x, y), "rmse": eval_provenance(model, corrected_test)}
        report["provenance"]["executed_history" if clean else "legacy"] = results
    train_data = snapshot_arrays(raw_train, template)
    test_data = snapshot_arrays(raw_test, template)
    x, immediate, delayed, finance = [torch.cat(items) for items in zip(*train_data.values(), strict=True)]
    for name, width in (("state", 19), ("state_history", x.shape[-1])):
        predict = ridge(x[:, 1, :width], finance)
        report["settlement_refinancing"][name] = {}
        for r, (xx, _, _, actual) in test_data.items():
            output = predict(xx[:, 1, :width])
            report["settlement_refinancing"][name][r] = {
                "cash_rmse": (output[:, 0] - actual[:, 0]).square().mean().sqrt().item(),
                "approval_brier": (output[:, 1].clamp(0, 1) - actual[:, 1]).square().mean().item(),
                "snapshots": len(actual), "approved": int(actual[:, 1].sum()),
            }
    ridge_value = ridge(x.flatten(0, 1), delayed.reshape(-1, 1))
    report["value"]["ridge_delayed"] = eval_value(lambda rows: ridge_value(rows).squeeze(-1), test_data)
    report["value"]["wait"] = eval_value(lambda rows: rows.new_zeros(rows.shape[:2]), test_data)
    for name, target, tied in (("ordinary_forecast", immediate, False),
                               ("ordinary_delayed", delayed, False), ("shared_delayed", delayed, True)):
        report["value"][name] = {}
        for seed in SEEDS:
            torch.manual_seed(seed)
            model = ValueScorer(x.shape[-1], tied)
            fit = train(model, x, target)
            report["value"][name][seed] = {"fit": fit, **eval_value(model, test_data)}
    report["counts"] = {
        "train_transitions": sum(len(group[0]) for group in raw_train.values()),
        "test_transitions": sum(len(group[0]) for group in raw_test.values()),
        "mismatched_legacy_actions_train": sum(
            row.proposed_action != row.executed_action for group in raw_train.values() for row in group[0]
        ),
        "train_snapshots": len(x),
        "test_snapshots": {r: len(group[0]) for r, group in test_data.items()},
    }
    report["wall_seconds"] = time.perf_counter() - start
    report["peak_rss_kib_linux"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
