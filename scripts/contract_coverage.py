"""contract-coverage-v1 — verify the contract index is honest.

Checks that every path referenced in docs/24_CONTRACT_INDEX.md
(backticked repo paths) exists, and that every audit/*.json with a
``protocol_id`` appears in the index. Read-only; exits nonzero when a
declared path is missing or an audit contract is unindexed.

    PYTHONPATH=. python scripts/contract_coverage.py verify
    PYTHONPATH=. python scripts/contract_coverage.py show
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

INDEX = "docs/24_CONTRACT_INDEX.md"
AUDIT_DIR = "audit"

_BACKTICK = re.compile(r"`([^`]+)`")
_ROW = re.compile(r"^\|(.+)\|$")
_PATHISH = re.compile(r"^(?:[\w.\-]+/)+[\w.\-]+$|^[\w.\-]+\."
                      r"(?:py|json|jsonl|md|sqlite|ipynb)$")


def _index_rows(text: str) -> list[tuple[str, list[str]]]:
    """(row_label, [declared paths]) for every markdown table row."""
    out = []
    for line in text.splitlines():
        m = _ROW.match(line.strip())
        if not m:
            continue
        cells = [c.strip() for c in m.group(1).split("|")]
        label = cells[0].strip("` ")
        paths = [tok for cell in cells for tok in _BACKTICK.findall(cell)
                 if _PATHISH.match(tok)]
        out.append((label, paths))
    return out


def audit_protocols(root: Path) -> dict[str, str]:
    """protocol_id -> audit path for every readable audit JSON."""
    out = {}
    for p in sorted((root / AUDIT_DIR).glob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            out[p.name] = "UNREADABLE"
            continue
        pid = d.get("protocol_id") or p.stem
        out[pid] = p.relative_to(root).as_posix()
    return out


def scan(root: Path | None = None) -> dict:
    root = root or Path(__file__).resolve().parents[1]
    text = (root / INDEX).read_text(encoding="utf-8")
    rows = _index_rows(text)
    missing = []
    for label, paths in rows:
        for path in paths:
            candidates = [root / path]
            # index convention: bare `test_x.py` names live in tests/
            if "/" not in path and path.startswith("test_"):
                candidates.append(root / "tests" / path)
            if not any(c.exists() for c in candidates):
                missing.append({"row": label, "path": path})
    audits = audit_protocols(root)
    unindexed = [{"protocol_id": pid, "audit": path}
                 for pid, path in audits.items()
                 if pid not in text]
    return {"protocol": "contract-coverage-v1",
            "index": INDEX,
            "rows": len(rows),
            "declared_paths": sum(len(p) for _, p in rows),
            "missing_declared_paths": missing,
            "audit_contracts": len(audits),
            "unindexed_audit_contracts": unindexed,
            "mutates": False, "authorizes": False}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=("verify", "show"))
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    doc = scan()
    if args.json or args.command == "show":
        print(json.dumps(doc, indent=2, sort_keys=True))
    else:
        print(f"rows={doc['rows']} declared_paths={doc['declared_paths']} "
              f"audits={doc['audit_contracts']}")
        for m in doc["missing_declared_paths"]:
            print(f"  MISSING {m['path']} (row: {m['row']})")
        for u in doc["unindexed_audit_contracts"]:
            print(f"  UNINDEXED {u['audit']} ({u['protocol_id']})")
        if not doc["missing_declared_paths"] and \
                not doc["unindexed_audit_contracts"]:
            print("all declared paths exist; all audit contracts indexed")
    ok = (not doc["missing_declared_paths"]
          and not doc["unindexed_audit_contracts"])
    return 0 if (args.command == "show" or ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())
