"""NBI: neural weight/tokenizer integrity + resource measurement.

Inventories every committed .pt checkpoint (sha256, finite tensors,
param count, weights_only compatibility), then measures the
construct-and-infer resource profile of the two neural routes the
repository actually has: AEANModel(aean_tiny()) world model and the
compact action-ranker head set.

Synthetic latency inputs are used for resource profiling only — no
capability claim is derived from this artifact.
"""
import argparse, hashlib, json, os, time
from glob import glob

import torch

import psutil


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def tensor_stats(obj, out):
    """Walk a checkpoint object, count tensors, check finiteness."""
    if torch.is_tensor(obj):
        out["n_tensors"] += 1
        out["n_params"] += obj.numel()
        if obj.is_floating_point() and not torch.isfinite(obj).all():
            out["non_finite"] += 1
        return
    if isinstance(obj, dict):
        for v in obj.values():
            tensor_stats(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            tensor_stats(v, out)


def inventory_checkpoints():
    rows = []
    for path in sorted(glob("data/*.pt")):
        t0 = time.time()
        try:
            ck = torch.load(path, map_location="cpu", weights_only=True)
            wo = True
        except Exception as e:
            ck, wo = None, False
            row = {"path": path, "error": f"{type(e).__name__}: {e}"}
        load_s = time.time() - t0
        if ck is not None:
            st = {"n_tensors": 0, "n_params": 0, "non_finite": 0}
            tensor_stats(ck, st)
            meta = {}
            if isinstance(ck, dict):
                for k, v in ck.items():
                    if not torch.is_tensor(v) and not (
                            isinstance(v, dict)
                            and any(torch.is_tensor(x) for x in v.values())):
                        meta[k] = v if isinstance(v, (int, float, str, bool,
                                                      type(None))) else type(v).__name__
            row = {"path": path, "weights_only_ok": wo,
                   "bytes": os.path.getsize(path), "sha256": sha256(path),
                   "load_seconds": round(load_s, 3),
                   "top_keys": list(ck.keys()) if isinstance(ck, dict) else [],
                   "metadata": meta, **st}
        rows.append(row)
    return rows


def bench_forward(model, make_input, iters=60, warmup=5):
    model.eval()
    lat = []
    with torch.no_grad():
        x = make_input()
        for _ in range(warmup):
            model(x)
        for _ in range(iters):
            x = make_input()
            t0 = time.perf_counter()
            model(x)
            lat.append((time.perf_counter() - t0) * 1000)
    lat.sort()
    n = len(lat)
    return {"iters": n,
            "median_ms": round(lat[n // 2], 3),
            "p95_ms": round(lat[int(n * 0.95)], 3),
            "mean_ms": round(sum(lat) / n, 3),
            "throughput_per_s": round(1000.0 / (sum(lat) / n), 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/nbi_inventory_v1.json")
    ap.add_argument("--iters", type=int, default=60)
    args = ap.parse_args()

    proc = psutil.Process(os.getpid())
    rss0 = proc.memory_info().rss
    out = {"run_config": vars(args),
           "checkpoints": inventory_checkpoints()}

    # --- world model: construct + forward profile ---------------------
    from aean.config import aean_tiny
    from aean.model import AEANModel
    t0 = time.time()
    cfg = aean_tiny()
    torch.manual_seed(0)
    model = AEANModel(cfg)
    out["world_model"] = {
        "config": {k: getattr(cfg, k) for k in
                   ("vocab_size", "d_model", "n_layers", "max_seq_len")
                   if hasattr(cfg, k)},
        "n_params": sum(p.numel() for p in model.parameters()),
        "construct_seconds": round(time.time() - t0, 3),
        "tokenizer": "none — integer-coded token ids [REPO]",
        "forward_note": "random in-vocab token ids; resource profile only",
    }
    rss1 = proc.memory_info().rss
    out["world_model"]["rss_delta_mb"] = round((rss1 - rss0) / 1e6, 1)

    def wm_input():
        return torch.randint(0, cfg.vocab_size, (8, 24))
    out["world_model"]["forward"] = bench_forward(model, wm_input,
                                                  iters=args.iters)
    out["world_model"]["peak_rss_mb"] = round(
        proc.memory_info().rss / 1e6, 1)

    # --- ranker: load committed weights + forward profile -------------
    from aean.ranker import make_ranker
    for ckpt, kind in [("data/ranker_v2.pt", "gru"),
                       ("data/ranker_v3.pt", "gru")]:
        if not os.path.exists(ckpt):
            continue
        ck = torch.load(ckpt, map_location="cpu", weights_only=True)
        rk = make_ranker(kind)
        rk.load_state_dict(ck["ranker_state"])
        rk.eval()
        key = os.path.basename(ckpt).replace(".pt", "")
        from aean.ranker import VOCAB

        def rk_input():
            return torch.randint(0, VOCAB, (16, 24))
        out[key] = {
            "n_params": sum(p.numel() for p in rk.parameters()),
            "train_seed": ck.get("train_seed"),
            "forward": bench_forward(rk, rk_input, iters=args.iters),
            "forward_note": "random in-vocab tokens; resource profile only",
        }

    out["peak_process_rss_mb"] = round(proc.memory_info().rss / 1e6, 1)
    with open(args.out, "w") as f:
        json.dump(out, f, indent=1, default=str)
    print(f"-> {args.out}")
    for r in out["checkpoints"]:
        print(r.get("path"), r.get("n_params"), "params",
              "non_finite:", r.get("non_finite"), r.get("error", ""))


if __name__ == "__main__":
    main()
