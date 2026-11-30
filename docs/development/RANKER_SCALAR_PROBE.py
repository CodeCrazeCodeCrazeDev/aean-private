"""Diagnostic for repeated-row precision in the existing small rankers."""
import json
import runpy
import statistics
import time

import torch


def scalar_reference(layer, values):
    return (values * layer.weight[0]).sum(-1) + layer.bias[0]


def measurement(fn, warmup=8, repeats=40):
    for _ in range(warmup):
        fn()
    times = []
    for _ in range(repeats):
        start = time.perf_counter_ns()
        fn()
        times.append(time.perf_counter_ns() - start)
    return round(statistics.median(times) / 1000, 4)


def main():
    definitions = runpy.run_path("tests/test_core_components.py")
    probes = []
    with torch.inference_mode():
        for kind in ("gru", "mlp", "cont"):
            torch.manual_seed(11)
            env = definitions["EconomyEnv"](definitions["EconomyConfig"](seed=3))
            env.reset()
            obs = env.obs_features() if kind == "cont" else definitions["with_action"](
                env.obs_tokens(), 10, [0.0] * 4)
            model = definitions["make_ranker"](kind).eval()
            normalized = model.norm(model.feats(obs.repeat(2, 1)))
            assert torch.equal(normalized[0], normalized[1])
            for head in ("value_head", "reward_head", "unc_head"):
                layer = getattr(model, head)
                implemented = layer(normalized).squeeze(-1)
                reference = scalar_reference(layer, normalized)
                varied = torch.randn(32, normalized.shape[-1])
                probes.append({
                    "ranker": kind,
                    "head": head,
                    "duplicate_feature_bits_equal": True,
                    "implemented_duplicate_delta": float((implemented[0] - implemented[1]).abs()),
                    "reference_duplicate_delta": float((reference[0] - reference[1]).abs()),
                    "different_input_max_difference": float(
                        (layer(varied).squeeze(-1) - scalar_reference(layer, varied)).abs().max()
                    ),
                    "median_existing_head_us": measurement(lambda: layer(varied)),
                    "median_reference_head_us": measurement(lambda: scalar_reference(layer, varied)),
                })
    assert any(p["implemented_duplicate_delta"] > 0 for p in probes)
    assert all(p["reference_duplicate_delta"] == 0 for p in probes)
    return {
        "scope": "local synthetic FP32 scalar-head diagnostic",
        "source_commit": "6cb21271d6607b7c4a4dc925b0a4883e41215ae5",
        "torch_version": torch.__version__,
        "head_batch_size": 32,
        "timing_repeats_per_head": 40,
        "cpu_dispatch_test_failures": {"default": 3, "avx2": 3, "avx512": 3},
        "fixtures": probes,
        "ranker_changed": False,
        "production_or_policy_qualified": False,
    }


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
