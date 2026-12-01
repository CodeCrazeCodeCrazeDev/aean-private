"""Compare existing scalar heads and a row-wise reduction in frozen rankers."""

import argparse
import copy
import json
from pathlib import Path

import torch

from aean.planner import persist_step, puct_plan
from aean.ranker import make_ranker
from aean.weights import trusted_torch_load
from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import rules_policy


def rowwise_head(layer):
    def forward(inputs):
        return (inputs * layer.weight[0]).sum(dim=-1, keepdim=True) + layer.bias
    return forward


def compare(checkpoint):
    saved = trusted_torch_load(checkpoint)
    control = make_ranker("gru").eval()
    control.load_state_dict(saved["ranker_state"], strict=True)
    candidate = copy.deepcopy(control)
    for name in ("value_head", "reward_head", "unc_head"):
        head = getattr(candidate, name)
        head.forward = rowwise_head(head)

    report = {
        "checkpoint": str(checkpoint),
        "window": saved.get("window", 1),
        "cases": 0,
        "action_changes": 0,
        "escalation_changes": 0,
        "score_max_abs_delta": 0.0,
        "score_vectors_changed": 0,
        "duplicate_row_failures": {"existing": 0, "rowwise": 0},
    }
    choices = [(action, [0.1, 0.0, 0.0, 0.0]) for action in range(11)]
    with torch.inference_mode():
        for seed in range(961000, 961032):
            env = EconomyEnv(EconomyConfig(seed=seed))
            env.reset()
            frames = [env.obs_tokens()]
            for _ in range(report["window"] - 1):
                action, params = rules_policy(env)
                _, _, done, _ = env.step(action, params)
                frames.append(env.obs_tokens())
                if done:
                    frames.extend([frames[-1]] * (report["window"] - len(frames)))
                    break
            obs = torch.cat(frames, dim=1)
            for name, model in (("existing", control), ("rowwise", candidate)):
                output = model(obs.repeat(2, 1))
                report["duplicate_row_failures"][name] += any(
                    not torch.equal(value[0], value[1]) for value in output.values()
                )
            before, after = [
                puct_plan(model, obs, choices, n_sims=16, depth=1,
                          step_fn=persist_step, memo_edges=True)
                for model in (control, candidate)
            ]
            report["cases"] += 1
            report["action_changes"] += before.action_idx != after.action_idx
            report["escalation_changes"] += before.escalate != after.escalate
            report["score_vectors_changed"] += before.scores != after.scores
            report["score_max_abs_delta"] = max(
                report["score_max_abs_delta"],
                max(abs(a - b) for a, b in zip(before.scores, after.scores, strict=True)),
            )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    torch.set_num_threads(1)
    torch.manual_seed(71)
    results = {
        "scope": "Synthetic numerical diagnostic; no training or policy promotion",
        "torch": torch.__version__,
        "case_seeds": [961000, 961031],
        "sims": 16,
        "depth": 1,
        "checkpoints": [compare(Path(f"data/ranker_v{version}.pt")) for version in (2, 3)],
    }
    args.output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
