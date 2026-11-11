"""Range-download ONLY the MoonViT-V2 + projector tensors from K3.

The 2.8T checkpoint spans 96 safetensors shards; all vision_tower.* and
mm_projector.* keys live in shards 95 and 96 (~16 GB each). Instead of
whole shards this script reads each shard's safetensors header over HTTP,
computes the byte range of every wanted tensor, and range-downloads just
those ~168 tensors (~400-800 MB total).

Usage:  python scripts/download_moonvit.py [--out data/moonvit_v2.safetensors]
"""

import json
import struct
import sys
import urllib.request

BASE = "https://huggingface.co/moonshotai/Kimi-K3/resolve/main/"
SHARDS = ["model-00095-of-000096.safetensors",
          "model-00096-of-000096.safetensors"]
WANT = ("vision_tower.", "mm_projector.")


def _get(url, rng=None):
    req = urllib.request.Request(url)
    if rng:
        req.add_header("Range", f"bytes={rng[0]}-{rng[1]}")
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def main(out="data/moonvit_v2.safetensors"):
    import os
    from safetensors.torch import save_file
    from safetensors import safe_open
    import torch
    import io

    tensors = {}
    total = 0
    for shard in SHARDS:
        url = BASE + shard
        hlen = struct.unpack("<Q", _get(url, (0, 7)))[0]
        header = json.loads(_get(url, (8, 8 + hlen - 1)))
        data_base = 8 + hlen
        for name, info in header.items():
            if name == "__metadata__" or not name.startswith(WANT):
                continue
            s, e = info["data_offsets"]
            print(f"{shard}: {name} [{e - s} bytes]")
            raw = _get(url, (data_base + s, data_base + e - 1))
            tensors[name] = (info["dtype"], info["shape"], raw)
            total += e - s
            print(f"  downloaded {total / 1e6:.0f} MB so far")
    # repack into a single safetensors file
    dtmap = {"BF16": torch.bfloat16, "F16": torch.float16,
             "F32": torch.float32, "U8": torch.uint8}
    out_sd = {}
    for name, (dt, shape, raw) in tensors.items():
        out_sd[name] = torch.frombuffer(
            bytearray(raw), dtype=dtmap[dt]).reshape(shape).clone()
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    save_file(out_sd, out)
    print(f"saved {len(out_sd)} tensors ({total / 1e6:.0f} MB) -> {out}")


if __name__ == "__main__":
    main(*sys.argv[1:])
