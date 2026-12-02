"""Replay the continuous K3Loop research artifact without retraining."""

import argparse
import hashlib
import json
import resource
import statistics
import time
from pathlib import Path

import torch

from aean.ranker import make_ranker
from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import draw_axes, puct_ranker_cont_unc, rules_policy, run_episode
from ops.unified_core import K3LoopTransition, UnifiedCognitiveCore
from scripts.k3loop_frozen_artifact_eval import REGIMES


class ContinuousPersistence:
    def next_cont(self, obs, action, params):
        return obs.clone()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--executed-history", action="store_true")
    args = parser.parse_args()
    torch.set_num_threads(1)
    start = time.perf_counter()
    manifest = json.loads(Path(__file__).with_name("CHECKPOINT_MANIFESTS")
                          .joinpath("ND001.json").read_text())
    artifact = Path(manifest["path"])
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    if digest != manifest["sha256"]:
        raise ValueError("checkpoint digest mismatch")
    saved = torch.load(artifact, weights_only=True, map_location="cpu")
    core = UnifiedCognitiveCore(make_ranker("cont").eval())
    core.continuous = True
    core.unc_weight = 1.0
    core.transition = K3LoopTransition(19, 11, h=256, n_experts=3, loop_passes=2, hist_k=5).eval()
    core.ranker.load_state_dict(saved["ranker"], strict=True)
    core.transition.load_state_dict(saved["transition"], strict=True)
    arms = {
        "rules": rules_policy,
        "k3loop": core.decide,
        "persistence": puct_ranker_cont_unc(core.ranker, ContinuousPersistence(),
                                           n_sims=8, depth=2, unc_weight=1.0),
    }
    if args.executed_history:
        from transition_integrity import decision_with_executed_history
        arms["k3loop"] = lambda env: decision_with_executed_history(core, env)
    rows = {r: {name: [] for name in arms} for r in REGIMES}
    with torch.inference_mode():
        for group in range(2, 8):
            axes = draw_axes(3, 42 + group)
            for regime, config in REGIMES.items():
                for index, axis in enumerate(axes):
                    seed = 5000 + group * 100 + index
                    for name, policy in arms.items():
                        env = EconomyEnv(EconomyConfig(**(vars(config) | {"seed": seed})))
                        outcome = run_episode(env, axis, policy, 24)
                        rows[regime][name].append({
                            "seed": seed, "survived": not outcome.died, "return": outcome.total_reward,
                            "decision_ms": outcome.decision_seconds * 1000,
                        })
    summary = {r: {name: {key: statistics.mean(row[key] for row in group)
                          for key in ("survived", "return", "decision_ms")}
                   for name, group in table.items()} for r, table in rows.items()}
    result = {
        "executed_history": args.executed_history, "checkpoint_sha256": digest, "torch": torch.__version__, "regimes": summary,
        "worlds": rows, "transition_parameters": sum(p.numel() for p in core.transition.parameters()),
        "ranker_parameters": sum(p.numel() for p in core.ranker.parameters()),
        "wall_seconds": time.perf_counter() - start,
        "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
