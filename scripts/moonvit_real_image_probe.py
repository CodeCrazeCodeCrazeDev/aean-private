"""Real-image probe for the MoonViT-V2 pathway: Fashion-MNIST linear probe.

The synthetic texture probe is a pathway sanity check only. This script
asks a real question: do MoonViT's pretrained features carry class
signal on real photographs, vs (a) chance and (b) a linear probe on raw
pixels. It uses the published Fashion-MNIST test set (MIT-licensed IDX
files, parsed with stdlib only), a stratified subset to bound CPU cost,
the int8 weight-only model when the bf16 file is absent or RAM is
tight, and reports measured numbers only -- a good score is evidence
features transfer, not that AEAN has K3-level image understanding.
Grayscale caveat: channels are replicated; colour is untested here.

Feature extraction runs in per-chunk subprocesses checkpointed under
.tmp/: torch on this RAM-bound box has twice hard-crashed after
sustained forwards, so each chunk gets a fresh interpreter and a crash
loses at most one chunk of work.

    PYTHONPATH=. python scripts/moonvit_real_image_probe.py
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import struct
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

BASE = ("https://raw.githubusercontent.com/zalandoresearch/"
        "fashion-mnist/master/data/fashion/")
FILES = {"images": "t10k-images-idx3-ubyte.gz",
         "labels": "t10k-labels-idx1-ubyte.gz"}
OUT = os.path.join("data", "vision_probe_real_image.json")
CKPT_DIR = os.path.join(".tmp", "vision_probe_feats")


def _fetch(name, dest_dir):
    dest = os.path.join(dest_dir, name)
    if os.path.exists(dest):
        return dest
    os.makedirs(dest_dir, exist_ok=True)
    req = urllib.request.Request(BASE + name,
                                 headers={"User-Agent": "aean-probe"})
    with urllib.request.urlopen(req, timeout=120) as r, \
            open(dest + ".part", "wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
    os.replace(dest + ".part", dest)
    return dest


def _load_idx(path):
    import numpy as np
    with gzip.open(path, "rb") as f:
        magic, n = struct.unpack(">II", f.read(8))
        if magic == 2051:
            r, c = struct.unpack(">II", f.read(8))
            return np.frombuffer(f.read(), dtype=np.uint8).reshape(
                n, 1, r, c)
        if magic == 2049:
            return np.frombuffer(f.read(), dtype=np.uint8)
        raise ValueError(f"bad IDX magic {magic}")


def _prepare(args):
    """Deterministic subset -> upscaled image tensor + label array."""
    import numpy as np
    import torch
    d = os.path.join(".tmp", "fashion-mnist")
    x = _load_idx(_fetch(FILES["images"], d))
    y_np = _load_idx(_fetch(FILES["labels"], d))
    rng = np.random.default_rng(args.seed)
    keep = np.concatenate([
        rng.choice(np.flatnonzero(y_np == c), args.per_class,
                   replace=False) for c in range(10)])
    imgs = torch.from_numpy(
        x[keep].astype(np.float32) / 255.0).repeat(1, 3, 1, 1)
    imgs = torch.nn.functional.interpolate(
        imgs, size=(args.size, args.size),
        mode="bicubic", align_corners=False).clamp(0, 1)
    return imgs, y_np[keep]


def _load_model():
    int8_path = "data/moonvit_v2_int8.safetensors"
    bf16_path = "data/moonvit_v2.safetensors"
    if os.path.exists(int8_path):
        from aean.moonvit import load_moonvit_int8
        return load_moonvit_int8(int8_path), "int8 weight-only"
    if os.path.exists(bf16_path):
        import torch
        from aean.moonvit import load_moonvit
        prev = torch.get_default_dtype()
        torch.set_default_dtype(torch.bfloat16)
        try:
            return load_moonvit(bf16_path, out_dim=None), "bf16"
        finally:
            torch.set_default_dtype(prev)
    raise SystemExit("no moonvit weights on disk")


def _packed_features(moonvit, imgs, patch=14, pack=8, log=True):
    """Pack `pack` images into one MoonViT forward so the per-call int8
    dequant transient is amortized across the batch. Same mean-pool
    feature as eval.local_model_battery._moonvit_features."""
    import torch
    dtype = next(moonvit.parameters()).dtype
    feats, t0 = [], time.time()
    with torch.no_grad():
        for lo in range(0, len(imgs), pack):
            chunk = imgs[lo:lo + pack]
            patches, grids = [], []
            for img in chunk:
                gh, gw = img.shape[1] // patch, img.shape[2] // patch
                patches.append(torch.nn.functional.unfold(
                    img.unsqueeze(0), patch, stride=patch)
                    .transpose(1, 2).reshape(-1, 3, patch, patch))
                grids.append([1, gh, gw])
            out = moonvit(torch.cat(patches).to(dtype),
                          torch.tensor(grids))
            pre = 0
            for t, h, w in grids:
                n = t * h * w // (
                    moonvit.merge_kernel_size[0] *
                    moonvit.merge_kernel_size[1])
                feats.append(out[pre:pre + n].mean(0).float())
                pre += n
            if log:
                done = min(lo + pack, len(imgs))
                print(f"  features {done}/{len(imgs)} "
                      f"({(time.time()-t0)/done:.1f}s/img)", flush=True)
    return torch.stack(feats)


def _ckpt_path(args, lo, hi):
    return os.path.join(
        CKPT_DIR,
        f"s{args.size}_pc{args.per_class}_sd{args.seed}_{lo}_{hi}.pt")


def _child(args):
    import torch
    imgs, _ = _prepare(args)
    ck = _ckpt_path(args, args.lo, args.hi)
    if os.path.exists(ck):
        return
    moonvit, weights = _load_model()
    moonvit.eval()
    feats = _packed_features(moonvit, imgs[args.lo:args.hi],
                             pack=args.pack)
    os.makedirs(CKPT_DIR, exist_ok=True)
    torch.save(feats, ck + ".part")
    os.replace(ck + ".part", ck)
    print(f"  chunk {args.lo}:{args.hi} done ({weights})", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--per-class", type=int, default=30)
    ap.add_argument("--size", type=int, default=56,
                    help="side length after upscaling (multiple of 14)")
    ap.add_argument("--pack", type=int, default=8)
    ap.add_argument("--chunk", type=int, default=40,
                    help="images per extraction subprocess")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--min-free-gb", type=float, default=0.55)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--lo", type=int, default=None)
    ap.add_argument("--hi", type=int, default=None)
    args = ap.parse_args()

    if args.lo is not None:                      # extraction worker
        _child(args)
        return

    try:
        import psutil
        avail = psutil.virtual_memory().available / 1e9
    except Exception:
        avail = None
    if avail is not None and avail < args.min_free_gb:
        print(json.dumps({"evidence": "not_run",
                          "reason": f"{avail:.2f}GB free < "
                                    f"{args.min_free_gb}GB gate"}))
        return

    import numpy as np
    import torch
    from eval.local_model_battery import _train_probe

    t0 = time.time()
    imgs, y_np = _prepare(args)
    n = len(y_np)
    y = torch.from_numpy(y_np.astype(np.int64))
    perm = torch.randperm(n, generator=torch.Generator().manual_seed(
        args.seed))
    n_tr = int(n * 0.7)
    tr, te = perm[:n_tr], perm[n_tr:]

    # arm 1: linear probe on raw pixels (no pretrained features)
    pix = imgs.reshape(n, -1)
    net = _train_probe(pix[tr], y[tr], pix.shape[1], n_out=10,
                       seed=args.seed)
    pix_acc = (net(pix[te]).argmax(1) == y[te]).float().mean().item()
    print(f"  pixel probe {pix_acc:.4f}", flush=True)

    # arm 2: MoonViT features extracted in crash-isolated subprocesses
    weights = ("int8 weight-only" if os.path.exists(
        "data/moonvit_v2_int8.safetensors") else "bf16")
    cks = []
    for lo in range(0, n, args.chunk):
        hi = min(lo + args.chunk, n)
        ck = _ckpt_path(args, lo, hi)
        tries = 0
        while not os.path.exists(ck) and tries < 3:
            tries += 1
            rc = subprocess.call(
                [sys.executable, os.path.abspath(__file__),
                 "--lo", str(lo), "--hi", str(hi),
                 "--per-class", str(args.per_class),
                 "--size", str(args.size), "--pack", str(args.pack),
                 "--seed", str(args.seed)])
            if rc != 0 and tries < 3:
                print(f"  chunk {lo}:{hi} rc={rc}, retrying", flush=True)
        if not os.path.exists(ck):
            print(json.dumps({"evidence": "crashed",
                              "chunk": [lo, hi], "tries": tries}))
            return
        cks.append(ck)
    feats = torch.cat([torch.load(ck) for ck in cks])
    net = _train_probe(feats[tr], y[tr], feats.shape[1], n_out=10,
                       seed=args.seed)
    mv_acc = (net(feats[te]).argmax(1) == y[te]).float().mean().item()

    result = {
        "evidence": "measured",
        "task": "Fashion-MNIST test-set subset, linear probe "
                "(grayscale, channels replicated)",
        "weights": weights,
        "size": args.size, "per_class": args.per_class,
        "n_train": int(n_tr), "n_test": int(n - n_tr), "seed": args.seed,
        "chance": 0.10,
        "pixel_linear_probe": round(pix_acc, 4),
        "moonvit_feature_probe": round(mv_acc, 4),
        "seconds": round(time.time() - t0, 1),
        "verdict": "pretrained-feature transfer on real photos only -- "
                   "not K3-level understanding, not a product claim",
    }
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(result, f, indent=1)
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
