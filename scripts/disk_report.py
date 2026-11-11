"""Read-only disk inventory for the megaplan cleanup gate (disk-report-v1).

Lists large files in the repo and the Hugging Face cache, .git size and
free space, and writes docs/disk-inventory.md with a proposed-action
column. It NEVER deletes or moves anything; each row's action is a
proposal for the operator to approve or reject.

    PYTHONPATH=. python scripts/disk_report.py [--min-mb 10] \
        [--out docs/disk-inventory.md]
"""
import argparse
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

# (substr -> proposal) — first match wins; default is "keep".
PROPOSALS = [
    (".git" + os.sep, "keep (git object store)"),
    ("moonvit_v2.safetensors", "delete — needs approval "
     "(re-downloadable: scripts/download_moonvit.py)"),
    (".tmp" + os.sep, "delete — needs approval (scratch index)"),
    ("nul", "delete — needs approval (0-byte redirect artifact)"),
    (".safetensors", "review — needs approval"),
    (".ckpt", "review — needs approval (checkpoint; check "
     "docs/CHECKPOINT_INVENTORY.md first)"),
    (".pt", "review — needs approval (checkpoint; check "
     "docs/CHECKPOINT_INVENTORY.md first)"),
    (".log", "delete — needs approval (log)"),
]


def _proposal(path: str) -> str:
    norm = path.replace("/", os.sep)
    for needle, action in PROPOSALS:
        if needle in norm:
            return action
    return "keep"


def _tracked(path: str) -> bool:
    r = subprocess.run(["git", "ls-files", "--error-unmatch", path],
                       capture_output=True)
    return r.returncode == 0


def scan(root: str, min_bytes: int) -> list[dict]:
    rows = []
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            p = os.path.join(dirpath, name)
            try:
                size = os.path.getsize(p)
            except OSError:
                continue
            if size >= min_bytes:
                rel = os.path.relpath(p, root).replace(os.sep, "/")
                rows.append({"path": rel, "bytes": size,
                             "tracked": _tracked(rel),
                             "action": _proposal(rel)})
    return sorted(rows, key=lambda r: -r["bytes"])


def dir_size(path: str) -> int:
    total = 0
    for dirpath, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(dirpath, name))
            except OSError:
                pass
    return total


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--min-mb", type=float, default=10.0)
    ap.add_argument("--out", default="docs/disk-inventory.md")
    a = ap.parse_args()
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    rows = scan(root, int(a.min_mb * 1e6))
    hf = os.path.expanduser("~/.cache/huggingface")
    hf_bytes = dir_size(hf) if os.path.isdir(hf) else 0
    git_bytes = dir_size(os.path.join(root, ".git"))
    free = shutil.disk_usage(root).free
    lines = ["# Disk inventory (disk-report-v1)", "",
             f"Generated: {time.strftime('%Y-%m-%d %H:%M')} — read-only; "
             "no deletions performed. Each proposed action needs "
             "explicit operator approval.", "",
             f"- Free space: **{free/1e9:.2f} GB**",
             f"- `.git` size: {git_bytes/1e6:.1f} MB",
             f"- HF cache (`~/.cache/huggingface`): {hf_bytes/1e6:.1f} MB",
             "", "## Files >= "
             f"{a.min_mb:g} MB (largest first)", "",
             "| MB | path | tracked | proposed action |",
             "|---:|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['bytes']/1e6:.1f} | `{r['path']}` | "
                     f"{'yes' if r['tracked'] else 'no'} | "
                     f"{r['action']} |")
    if not rows:
        lines.append("| — | none | — | — |")
    lines += ["", "## Operator dispositions", "",
              "For each `needs approval` row: reply keep / delete. "
              "Approved deletions land in a separate commit — the "
              "agent never bulk-deletes."]
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"wrote {a.out}: {len(rows)} files >= {a.min_mb:g} MB, "
          f"free={free/1e9:.2f} GB, .git={git_bytes/1e6:.0f} MB, "
          f"hf={hf_bytes/1e6:.0f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
