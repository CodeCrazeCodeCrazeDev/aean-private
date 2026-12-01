"""Measure randomly initialized, CPU-only KL-EFM baseline routes."""

import argparse
import json
import math
import platform
import statistics
import subprocess
import time
from pathlib import Path

import torch

from aean.config import kimi_k3_compact
from aean.loop_transformer import LoopTransformer, loop_tf_tiny
from aean.model import build_model


def peak_bytes():
    if platform.system() == "Windows":
        import psutil
        return psutil.Process().memory_info().peak_wset
    import resource
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if platform.system() == "Darwin" else peak * 1024


def tensor_storage_bytes(obj):
    storages = {}

    def visit(value):
        if isinstance(value, torch.Tensor):
            storage = value.untyped_storage()
            storages[storage.data_ptr()] = storage.nbytes()
        elif isinstance(value, dict):
            for item in value.values():
                visit(item)
        elif isinstance(value, (tuple, list)):
            for item in value:
                visit(item)

    visit(obj)
    return sum(storages.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("route", choices=("kimi", "loop"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    torch.set_num_threads(1)
    torch.manual_seed(71)
    peak_before = peak_bytes()
    start = time.perf_counter()
    if args.route == "kimi":
        cfg = kimi_k3_compact("tiny")
        model = build_model(cfg).eval()
    else:
        cfg = loop_tf_tiny()
        model = LoopTransformer(cfg).eval()
    init_ms = (time.perf_counter() - start) * 1000
    peak_after_init = peak_bytes()
    tokens = torch.randint(cfg.vocab_size, (1, 32))
    changed = tokens.clone()
    changed[:, 16:] = (changed[:, 16:] + 1) % cfg.vocab_size
    with torch.inference_mode():
        if args.route == "kimi":
            output = model(tokens)
            logits = output["logits"]
            changed_logits = model(changed)["logits"]
            cache = model.new_cache(1)
            prefix = model(tokens[:, :-1], cache=cache, use_cache=True)["logits"]
            step = model(tokens[:, -1:], cache=cache, use_cache=True)["logits"]
            cache_bytes = tensor_storage_bytes(cache.layers)
            shapes = {k: list(v.shape) for k, v in output.items() if v is not None}
        else:
            logits = model(tokens)
            changed_logits = model(changed)
            prefix = model.prefill(tokens[:, :-1])
            step = model.step(tokens[:, -1:])
            cache_bytes = tensor_storage_bytes(model._cache)
            shapes = {"logits": list(logits.shape)}
        latency = []
        for _ in range(20):
            start = time.perf_counter()
            model(tokens)
            latency.append((time.perf_counter() - start) * 1000)
        reference = torch.cat((prefix[:, -1:], step), dim=1)
        result = {
            "route": args.route,
            "weights": "random_init",
            "source_commit": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], text=True
            ).strip(),
            "python": platform.python_version(),
            "platform": platform.platform(),
            "torch": torch.__version__,
            "seed": 71,
            "batch": 1,
            "tokens": 32,
            "forward_samples": len(latency),
            "parameter_count": sum(p.numel() for p in model.parameters()),
            "parameter_bytes": sum(p.numel() * p.element_size() for p in model.parameters()),
            "init_ms": init_ms,
            "process_peak_before_model_bytes": peak_before,
            "process_peak_after_init_bytes": peak_after_init,
            "process_peak_after_inference_bytes": peak_bytes(),
            "median_forward_ms": statistics.median(latency),
            "p95_forward_ms": sorted(latency)[math.ceil(0.95 * len(latency)) - 1],
            "output_shapes": shapes,
            "cache_tensor_bytes_after_32_tokens": cache_bytes,
            "cached_vs_full_max_abs_delta": (reference - logits[:, -2:]).abs().max().item(),
            "causal_prefix_max_abs_delta": (
                changed_logits[:, :16] - logits[:, :16]
            ).abs().max().item(),
        }
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
