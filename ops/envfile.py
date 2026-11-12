"""envfile -- load KEY=VALUE lines from a dotenv file into os.environ.

Stdlib-only (python-dotenv is not a dependency). A variable that is
already set in the real environment always wins -- the file supplies
defaults, never overrides. The file lives at the repo root, is
gitignored (.env, .env.*), and must never be committed, copied into
an artifact, or printed: values are secrets.
"""
from __future__ import annotations

import os


def load(path: str = ".env") -> list[str]:
    """Set env vars from `path` for keys not already present.
    Returns the names it set (names are safe to log; values are not).
    A missing file is not an error: returns []."""
    if not os.path.isfile(path):
        return []
    loaded = []
    with open(path, encoding="utf-8-sig") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key, val = key.strip(), val.strip()
            if not key or key in os.environ:
                continue
            if len(val) >= 2 and val[0] == val[-1] \
                    and val[0] in "\"'":
                val = val[1:-1]
            os.environ[key] = val
            loaded.append(key)
    return loaded
