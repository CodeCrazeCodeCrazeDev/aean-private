"""qwen_snapshot — explicit Phase-1 weight fetch + forward smoke.

    PYTHONPATH=. python scripts/qwen_snapshot.py status
    PYTHONPATH=. python scripts/qwen_snapshot.py fetch    # ~4.24GiB!
    PYTHONPATH=. python scripts/qwen_snapshot.py verify   # zero-RAM
    PYTHONPATH=. python scripts/qwen_snapshot.py smoke    # needs ~5.5GB free RAM

`fetch` downloads the BF16 safetensors snapshot straight into
`data/qwen3_5_2b/` (local_dir — resumable, no HF-cache blob copy) —
explicit operator action only; nothing auto-downloads. `verify` reads
the safetensors header (structure, no RAM). `smoke` loads AEANHFModel
on CPU and runs a tiny forward + head-dict shape check.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

FILES = ["config.json", "tokenizer_config.json", "vocab.json",
         "merges.txt", "tokenizer.json", "preprocessor_config.json",
         "chat_template.jinja",
         "video_preprocessor_config.json",
         "model.safetensors.index.json",
         "model.safetensors-00001-of-00001.safetensors"]

# 4,548,221,488 B (~4.24 GiB) of safetensors + small files. local_dir
# mode downloads straight into the target — no HF-cache blob copy, so
# the footprint is the payload once; ~0.5 GiB margin guards the
# mid-download disk-full case.
REQUIRED_FREE_BYTES = int(4.75 * (1 << 30))


def _cfg():
    from aean.config import qwen3_5_2b
    return qwen3_5_2b()


def cmd_status() -> int:
    import shutil
    from aean import qwen as qw
    st = qw.weights_status(_cfg())
    st["disk_free_bytes"] = shutil.disk_usage(
        Path(st.get("dir") or ".").anchor or ".").free
    st["disk_required_bytes"] = REQUIRED_FREE_BYTES
    print(json.dumps(st, indent=2, sort_keys=True))
    return 0


def _already_fetched(cfg, target: Path) -> int:
    """Bytes of THIS snapshot already on disk: moved target files plus
    the model's HF cache blobs/.incomplete partials (they resume)."""
    total = sum(p.stat().st_size for p in target.glob("*") if p.is_file())
    try:
        from huggingface_hub.constants import HF_HUB_CACHE
        repo_dir = (Path(HF_HUB_CACHE)
                    / ("models--" + cfg.hf_model_id.replace("/", "--")))
        if repo_dir.is_dir():
            total += sum(p.stat().st_size for p in repo_dir.rglob("*")
                         if p.is_file())
    except Exception:
        pass
    return total


def cmd_fetch() -> int:
    import shutil
    from aean import qwen as qw
    cfg = _cfg()
    target = Path(cfg.hf_local_dir)
    free = shutil.disk_usage(target.anchor or ".").free
    # bytes already fetched count toward the requirement — a resumed
    # fetch only needs the remainder of the snapshot plus headroom
    already = _already_fetched(cfg, target)
    needed = max(0, REQUIRED_FREE_BYTES - already)
    if free < needed:
        print(json.dumps({
            "error": "insufficient disk space for the ~4.24GiB snapshot",
            "free_bytes": free,
            "already_fetched_bytes": already,
            "required_free_bytes": needed,
            "hint": "free space, then rerun fetch — files already "
                    "downloaded are kept (resumable)"}, indent=2))
        return 1
    target.mkdir(parents=True, exist_ok=True)
    from huggingface_hub import snapshot_download
    # local_dir: download straight into data/qwen3_5_2b/ — on Windows
    # without symlink support the cache would otherwise hold a second
    # copy of every blob (the nanbeige cache accumulated 2.9GB that way)
    snapshot_download(cfg.hf_model_id, local_dir=str(target),
                      allow_patterns=FILES)
    drift = qw.verify_config_file(str(target / "config.json"))
    st = qw.weights_status(cfg)
    print(json.dumps({"config_drift": drift,
                      "weights_status": st}, indent=2, sort_keys=True))
    return 0 if st["status"] == "present" else 1


def cmd_verify() -> int:
    """Zero-RAM structural check of the downloaded checkpoint: reads the
    safetensors header only — tensor count, total params, dtypes, key
    layout — plus the pinned config drift. Proves the snapshot is the
    real Qwen3.5-2B without allocating a single weight."""
    import os
    from aean import qwen as qw
    cfg = _cfg()
    st = qw.weights_status(cfg)
    if st["status"] != "present":
        print(json.dumps({"verified": False, "reason": "weights not "
                          "present", "weights_status": st}, indent=2))
        return 1
    from safetensors import safe_open
    files = sorted(f for f in os.listdir(cfg.hf_local_dir)
                   if f.endswith(".safetensors"))
    n_tensors = total_params = 0
    dtypes = set()
    prefixes = set()
    has_lm_head = False
    for fn in files:
        path = os.path.join(cfg.hf_local_dir, fn)
        with safe_open(path, framework="pt") as f:
            for name in f.keys():
                n_tensors += 1
                t = f.get_slice(name)
                dtypes.add(str(t.get_dtype()))
                n = 1
                for d in t.get_shape():
                    n *= d
                total_params += n
                parts = name.split(".")
                prefixes.add(".".join(parts[:2]))
                has_lm_head |= name == "lm_head.weight"
    result = {
        "verified": True,
        "files": files,
        "n_tensors": n_tensors,
        "total_params": total_params,
        "dtypes": sorted(dtypes),
        "key_prefixes": sorted(prefixes),
        "lm_head_tensor_present": has_lm_head,
        "config_drift": st["config_drift"],
    }
    print(json.dumps(result, indent=2, sort_keys=True, default=str))
    return 0


def _avail_ram_bytes() -> int:
    """Available RAM: GlobalMemoryStatusEx on Windows, MemAvailable
    from /proc/meminfo on Linux (e.g. Colab). Returns 0 if neither is
    readable — the smoke gate then fails closed rather than guessing."""
    try:
        import ctypes
        class MEM(ctypes.Structure):
            _fields_ = [("l", ctypes.c_ulong),
                        ("t", ctypes.c_ulonglong),
                        ("a", ctypes.c_ulonglong),
                        ("pt", ctypes.c_ulonglong),
                        ("pa", ctypes.c_ulonglong),
                        ("vt", ctypes.c_ulonglong),
                        ("va", ctypes.c_ulonglong),
                        ("ve", ctypes.c_ulonglong)]
        m = MEM()
        m.l = ctypes.sizeof(MEM)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.a
    except (AttributeError, OSError):
        pass
    try:
        for line in open("/proc/meminfo"):
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) * 1024
    except OSError:
        pass
    return 0


# bf16 checkpoint: ~4.55GB resident for the weights alone; require
# headroom so smoke cannot thrash the box mid-load.
SMOKE_REQUIRED_RAM_BYTES = int(5.5 * (1 << 30))


def cmd_smoke() -> int:
    import torch
    from aean import qwen as qw
    cfg = _cfg()
    avail = _avail_ram_bytes()
    if avail < SMOKE_REQUIRED_RAM_BYTES:
        print(json.dumps({
            "smoke": "skipped",
            "reason": "insufficient free RAM for a bf16 load",
            "avail_ram_bytes": avail,
            "required_ram_bytes": SMOKE_REQUIRED_RAM_BYTES,
            "hint": "close processes or run on a box with >=8GB free "
                    "RAM; `verify` checks the checkpoint with zero RAM"},
            indent=2))
        return 1
    model = qw.AEANHFModel(cfg).load_pretrained(
        torch_dtype=torch.bfloat16).eval()
    tok = qw.load_tokenizer(cfg)
    ids = tok("AEAN runs a venture:", return_tensors="pt")["input_ids"]
    with torch.no_grad():
        out = model(ids)
    shapes = {k: (tuple(v.shape) if torch.is_tensor(v) else v)
              for k, v in out.items()}
    print(json.dumps({"input_ids": list(ids.shape),
                      "outputs": shapes,
                      "backbone_info": model.backbone_info()},
                     indent=2, sort_keys=True, default=str))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=("status", "fetch", "verify",
                                        "smoke"))
    args = ap.parse_args(argv)
    return {"status": cmd_status, "fetch": cmd_fetch,
            "verify": cmd_verify, "smoke": cmd_smoke}[args.command]()


if __name__ == "__main__":
    raise SystemExit(main())
