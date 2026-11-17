"""nanbeige_snapshot — explicit Phase-1 weight fetch + forward smoke.

    PYTHONPATH=. python scripts/nanbeige_snapshot.py status
    PYTHONPATH=. python scripts/nanbeige_snapshot.py fetch    # ~7.9GB!
    PYTHONPATH=. python scripts/nanbeige_snapshot.py smoke

`fetch` downloads the BF16 safetensors snapshot into
`data/nanbeige4_1/` (huggingface_hub snapshot_download, resumable) —
explicit operator action only; nothing auto-downloads. `smoke` loads
AEANHFModel on CPU and runs a tiny forward + head-dict shape check.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

FILES = ["config.json", "generation_config.json",
         "model.safetensors.index.json",
         "model-00001-of-00002.safetensors",
         "model-00002-of-00002.safetensors",
         "tokenizer_config.json", "tokenizer.json",
         "special_tokens_map.json", "added_tokens.json"]

# ~7.9GB of safetensors + HF cache duplication; require headroom so the
# fetch cannot fill the disk mid-download.
REQUIRED_FREE_BYTES = 10 * (1 << 30)


def _cfg():
    from aean.config import nanbeige4_1
    return nanbeige4_1()


def cmd_status() -> int:
    import shutil
    from aean import nanbeige as nb
    st = nb.weights_status(_cfg())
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
    from aean import nanbeige as nb
    cfg = _cfg()
    target = Path(cfg.hf_local_dir)
    free = shutil.disk_usage(target.anchor or ".").free
    # bytes already fetched count toward the requirement — a resumed
    # fetch only needs the remainder of the snapshot plus headroom
    already = _already_fetched(cfg, target)
    needed = max(0, REQUIRED_FREE_BYTES - already)
    if free < needed:
        print(json.dumps({
            "error": "insufficient disk space for the ~7.9GB snapshot",
            "free_bytes": free,
            "already_fetched_bytes": already,
            "required_free_bytes": needed,
            "hint": "free space, then rerun fetch — files already "
                    "downloaded are kept (resumable)"}, indent=2))
        return 1
    target.mkdir(parents=True, exist_ok=True)
    from huggingface_hub import hf_hub_download
    for f in FILES:
        print(f"fetch {f} ...", flush=True)
        p = hf_hub_download(cfg.hf_model_id, f)
        # move, not copy — the HF cache and target share the volume, so
        # this is a rename: the 7.9GB snapshot must not occupy both
        # cache and target on a disk with single-digit GB headroom
        import shutil
        shutil.move(p, target / f)
    drift = nb.verify_config_file(str(target / "config.json"))
    st = nb.weights_status(cfg)
    print(json.dumps({"config_drift": drift,
                      "weights_status": st}, indent=2, sort_keys=True))
    return 0 if st["status"] == "present" else 1


def cmd_smoke() -> int:
    import torch
    from aean import nanbeige as nb
    cfg = _cfg()
    model = nb.AEANHFModel(cfg).load_pretrained().eval()
    tok = nb.load_tokenizer(cfg)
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
    ap.add_argument("command", choices=("status", "fetch", "smoke"))
    args = ap.parse_args(argv)
    return {"status": cmd_status, "fetch": cmd_fetch,
            "smoke": cmd_smoke}[args.command]()


if __name__ == "__main__":
    raise SystemExit(main())
