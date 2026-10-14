"""Device + throughput benchmark.

Runs on whatever hardware is present: reports the device, model forward
tokens/sec, KDA chunked-vs-recurrent wall time, and VectorizedRunner
rollout throughput. On a CUDA box the same script exercises the GPU path;
on CPU it still verifies device plumbing is clean.
"""

import time

import torch

from aean import AEANModel, aean_tiny


def bench_forward(model, T: int = 64, iters: int = 10,
                  device: str = "cpu") -> float:
    x = torch.randint(0, model.cfg.vocab_size, (1, T), device=device)
    with torch.no_grad():
        model(x)                                          # warmup
        t0 = time.time()
        for _ in range(iters):
            model(x)
    dt = (time.time() - t0) / iters
    return T / dt                                         # tokens/sec


def bench_kda(model, T: int = 256, device: str = "cpu") -> dict:
    """Wall-time of recurrent vs chunked KDA on a single sequence."""
    from aean.attention import KimiDeltaAttention
    kda = next(m for m in model.modules()
               if isinstance(m, KimiDeltaAttention)).to(device)
    x = torch.randn(1, T, model.cfg.d_model, device=device)
    res = {}
    for mode, chunk in (("recurrent", 0), ("chunked", 32)):
        kda.chunk_size = chunk
        with torch.no_grad():
            kda(x)                                        # warmup
            t0 = time.time()
            for _ in range(3):
                kda(x)
        res[mode] = round((time.time() - t0) / 3 * 1000, 1)   # ms
    return res


def bench_rollouts(model, n_envs: int = 4, horizon: int = 8,
                   device: str = "cpu") -> dict:
    from training.collect import VectorizedRunner
    t0 = time.time()
    vr = VectorizedRunner(model, n_envs=n_envs, horizon=horizon,
                          device=device)
    events, outcomes = vr.run()
    dt = time.time() - t0
    return {"env_steps": len(events), "wall_s": round(dt, 2),
            "env_steps_per_s": round(len(events) / max(dt, 1e-6), 1)}


if __name__ == "__main__":
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"device: {device}  (cuda available: {torch.cuda.is_available()})")
    model = AEANModel(aean_tiny()).to(device).eval()
    print(f"forward: {bench_forward(model, device=device):.0f} tok/s")
    print(f"kda: {bench_kda(model, device=device)} ms/seq")
    print(f"rollouts: {bench_rollouts(model, device=device)}")
