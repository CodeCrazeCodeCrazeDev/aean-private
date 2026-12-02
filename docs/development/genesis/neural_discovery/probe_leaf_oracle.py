"""Isolate leaf-value error from transition error on paired financing choices."""

import argparse
import hashlib
import json
import statistics
from pathlib import Path

import torch

from aean.ranker import make_ranker
from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import draw_axes, rules_policy
from scripts.k3loop_frozen_artifact_eval import REGIMES
from training.wm_pretrain import _cf_rollout

GAMMA = 0.95


def score_choice(env, snapshot, action, params, ranker):
    truth = _cf_rollout(env, snapshot, action, params, 6, rules_policy, gamma=GAMMA)[0]
    prefix, _, terminal = _cf_rollout(env, snapshot, action, params, 2, rules_policy, gamma=GAMMA)
    estimate = prefix if terminal else prefix + GAMMA**2 * ranker(env.obs_features())["value"].item()
    return truth, estimate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    torch.set_num_threads(1)
    manifest = json.loads(Path(__file__).with_name("CHECKPOINT_MANIFESTS")
                          .joinpath("ND001.json").read_text())
    path = Path(manifest["path"])
    if hashlib.sha256(path.read_bytes()).hexdigest() != manifest["sha256"]:
        raise ValueError("checkpoint digest mismatch")
    ranker = make_ranker("cont").eval()
    ranker.load_state_dict(torch.load(path, weights_only=True, map_location="cpu")["ranker"])
    evidence = {}
    with torch.inference_mode():
        for index, (name, cfg) in enumerate(REGIMES.items()):
            samples = []
            for j, axes in enumerate(draw_axes(48, 1015000 + index * 100)):
                seed = 995000 + index * 100 + j
                env = EconomyEnv(EconomyConfig(**(vars(cfg) | {"seed": seed})))
                env.reset(axes=axes)
                for month in range(24):
                    action, params = rules_policy(env)
                    if action == 5:
                        snap = env.snapshot()
                        raise_pair = score_choice(env, snap, action, params, ranker)
                        wait_pair = score_choice(env, snap, 10, [0.0] * 4, ranker)
                        chosen = max((raise_pair, wait_pair), key=lambda pair: pair[1])
                        oracle = max(raise_pair[0], wait_pair[0])
                        samples.append({"seed": seed, "month": month, "raise": raise_pair,
                                        "wait": wait_pair, "regret": oracle - chosen[0]})
                        break
                    _, _, done, _ = env.step(action, params)
                    if done:
                        break
            evidence[name] = {
                "worlds_with_opportunity": len(samples),
                "mean_regret": statistics.mean(s["regret"] for s in samples) if samples else None,
                "samples": samples,
            }
    result = {"regimes": evidence, "advance_to_leaf_training": all(
        evidence[r]["worlds_with_opportunity"] >= 20 and evidence[r]["mean_regret"] >= 0.05
        for r in ("shifted_citizens", "shifted_both")
    )}
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
