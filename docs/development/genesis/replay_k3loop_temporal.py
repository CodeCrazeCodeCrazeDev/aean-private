"""Replay pinned K3Loop control or trace-derived history in an isolated checkout."""

import argparse
import json
import random
import resource
from pathlib import Path
from unittest.mock import patch

import torch

from ops.unified_core import NeuralTransitionModel, UnifiedCognitiveCore
from scripts import k3loop_powered4seed as runner
from training import wm_pretrain


def trace_actions(env):
    return [(row["action"], row["params"][0]) for row in env.trace[-5:]]


def replay_trace_history():
    observed_histories = {}
    collect = wm_pretrain.collect_pairs
    reconstruct = NeuralTransitionModel._reconstruct_histories
    decide = UnifiedCognitiveCore.decide
    audit = {"rows": 0, "original_history_differs": 0}

    def collect_with_history(*args, **kwargs):
        if kwargs.get("obs_fn") is not None:
            raise ValueError("frozen replay expects the standard observation encoder")

        def capture(env):
            obs = env.obs_tokens()
            observed_histories[id(obs)] = trace_actions(env)
            return obs

        return collect(*args, **dict(kwargs, obs_fn=capture))

    def verified_histories(model, pairs):
        original = reconstruct(model, pairs)
        verified = []
        for i, (obs, *_rest) in enumerate(pairs):
            model.set_history(observed_histories[id(obs)])
            history = model._hist_feat
            verified.append(history)
            audit["rows"] += 1
            audit["original_history_differs"] += not torch.equal(original[i], history)
        model.set_history([])
        return verified

    def decide_with_history(core, env, *args, **kwargs):
        core._ephist = trace_actions(env)
        return decide(core, env, *args, **kwargs)

    with (patch.object(wm_pretrain, "collect_pairs", collect_with_history),
          patch.object(runner, "collect_pairs", collect_with_history),
          patch.object(NeuralTransitionModel, "_reconstruct_histories", verified_histories),
          patch.object(UnifiedCognitiveCore, "decide", decide_with_history)):
        runner.main()
    return audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm", choices=["original", "trace"])
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    random.seed(71)
    torch.manual_seed(71)
    if args.arm == "trace":
        audit = replay_trace_history()
    else:
        runner.main()
        audit = None
    out = json.loads(Path("data/k3loop_powered4seed_v1.json").read_text())
    out["independent_replay"] = {
        "arm": args.arm,
        "seed": 71,
        "torch": torch.__version__,
        "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "history_audit": audit,
    }
    args.output.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
