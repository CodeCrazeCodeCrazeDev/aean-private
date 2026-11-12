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

    PYTHONPATH=. python scripts/moonvit_real_image_probe.py
"""

from __future__ import annotations

import argparse
import gzip
import io
import json
import os
import struct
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
            for i, (t, h, w) in enumerate(grids):
                n = h * w
                feats.append(out[i * n:(i + 1) * n].mean(0).float())
            if log:
                done = min(lo + pack, len(imgs))
                print(f"  features {done}/{len(imgs)} "
                      f"({(time.time()-t0)/done:.1f}s/img)", flush=True)
    return torch.stack(feats)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--per-class", type=int, default=30)
    ap.add_argument("--size", type=int, default=56,
                    help="side length after upscaling (multiple of 14)")
    ap.add_argument("--pack", type=int, default=8)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--min-free-gb", type=float, default=0.55)
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args()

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
    d = os.path.join(".tmp", "fashion-mnist")
    x = _load_idx(_fetch(FILES["images"], d))
    y_np = _load_idx(_fetch(FILES["labels"], d))
    rng = np.random.default_rng(args.seed)
    keep = np.concatenate([
        rng.choice(np.flatnonzero(y_np == c), args.per_class,
                   replace=False) for c in range(10)])
    x, y_np = x[keep], y_np[keep]
    n = len(y_np)
    imgs = torch.from_numpy(
        x.astype(np.float32) / 255.0).repeat(1, 3, 1, 1)
    imgs = torch.nn.functional.interpolate(
        imgs, size=(args.size, args.size),
        mode="bicubic", align_corners=False).clamp(0, 1)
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

    # arm 2: linear probe on MoonViT features
    int8_path = "data/moonvit_v2_int8.safetensors"
    bf16_path = "data/moonvit_v2.safetensors"
    if os.path.exists(int8_path):
        from aean.moonvit import load_moonvit_int8
        moonvit = load_moonvit_int8(int8_path)
        weights = "int8 weight-only"
    elif os.path.exists(bf16_path):
        from aean.moonvit import load_moonvit
        prev = torch.get_default_dtype()
        torch.set_default_dtype(torch.bfloat16)
        try:
            moonvit = load_moonvit(bf16_path, out_dim=None)
        finally:
            torch.set_default_dtype(prev)
        weights = "bf16"
    else:
        print(json.dumps({"evidence": "not_run",
                          "reason": "no moonvit weights on disk"}))
        return
    moonvit.eval()
    feats = _packed_features(moonvit, imgs, pack=args.pack)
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
