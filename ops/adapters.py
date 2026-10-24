"""Bounded tool adapters — the callables execute_tool() wraps. Each
returns the RetrieverAgent result shape. None of these send, spend,
or touch the network; the operator still gates them by permission.

file_read   — read a file under an approved root (saved pages,
              exported data); the honest substitute for live fetch
draft_write — write draft content into data/ventures/ only
"""
from __future__ import annotations

import hashlib
import os
import time


def _within(path: str, root: str) -> str:
    p = os.path.abspath(path)
    if not p.startswith(os.path.abspath(root) + os.sep):
        raise PermissionError(f"{p} outside approved root {root}")
    return p


def make_file_read(root: str):
    """Approved-root file reader — feeds RetrieverAgent as `fetch`.
    Excerpt = first ~400 chars so the verifier can ground claims."""
    def file_read(args: dict) -> dict:
        path = _within(args["path"], root)
        with open(path, encoding="utf-8", errors="replace") as f:
            content = f.read()
        return {
            "summary": args.get("summary", content[:200]),
            "source_id": os.path.basename(path),
            "content": content,
            "excerpt": content[:400],
            "locator": f"file://{path}",
            "observed_at": os.path.getmtime(path),
            "cost": 0.0,
            "confidence": args.get("confidence", 0.5),
        }
    return file_read


def make_draft_write(root: str):
    """Write a draft artifact under data/ventures/ (or another approved
    root). Never sends anything; the file IS the draft."""
    def draft_write(args: dict) -> dict:
        path = _within(args["path"], root)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(args["text"])
        return {"written": path,
                "bytes": len(args["text"].encode()),
                "sha": hashlib.sha256(
                    args["text"].encode()).hexdigest()[:16],
                "cost": 0.0}
    return draft_write
