"""self_development -- print the self-development-v1 agenda.

Read-only scan composing venture viability, decision-corpus progress,
self-improvement debt and capability coverage into the machine's own
ranked next-work list. Never writes, never authorizes.

    PYTHONPATH=. python scripts/self_development.py \
        --ventures-dir data/ventures --kernel-db data/kernel-beta.sqlite
    PYTHONPATH=. python scripts/self_development.py --render
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops.self_development import agenda_trend, scan  # noqa: E402


def render(doc: dict) -> str:
    lines = [
        f"self-development scan — {doc.get('ventures_dir')}",
        f"kernel: {doc.get('kernel_db')}",
        "",
        "agenda:",
    ]
    for i, item in enumerate(doc.get("agenda", []), 1):
        lines.append(f"  {i}. [{item.get('priority')}] "
                     f"{item.get('summary', '')}")
        w = item.get("what_would_change_it")
        if w:
            lines.append(f"     -> {w}")
    lines += ["", "ventures:"]
    for v in doc.get("ventures", []):
        hist = " ".join(f"{t['stage']}@{t['as_of']}"
                        for t in v.get("stage_history") or [])
        lines.append(f"  {v['venture']}: {v['stage']} "
                     f"(next: {v.get('next_stage') or 'complete'})"
                     + (f"  [{hist}]" if hist else ""))
    imp = doc.get("improvement") or {}
    lines += ["",
              f"improvement: {'available' if imp.get('available') else 'unavailable'}"
              + (f" — {imp.get('pending_candidates')} pending / "
                 f"cap {imp.get('pending_cap')}" if imp.get("available")
                 else f" ({imp.get('reason', '')})")]
    corpus = doc.get("corpus") or {}
    g = corpus.get("gate") or {}
    lines.append(
        f"corpus: {corpus.get('decisions_with_outcomes')}/"
        f"{g.get('required_decisions_with_outcomes')} outcomes across "
        f"{corpus.get('ventures')}/{g.get('required_ventures')} ventures")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ventures-dir", default="data/ventures")
    ap.add_argument("--kernel-db", default="data/kernel-beta.sqlite")
    ap.add_argument("--marketplace", default="data/marketplace",
                    help="catalog dir for the ecosystem-hygiene "
                         "input (absent dir = skipped)")
    ap.add_argument("--render", action="store_true",
                    help="human-readable text instead of JSON")
    ap.add_argument("--trend", default=None, metavar="DIR",
                    help="read scan/sleep-report JSONs from DIR and "
                         "report agenda-item persistence instead of "
                         "a fresh scan")
    args = ap.parse_args(argv)
    if args.trend:
        import glob
        docs = []
        for path in sorted(glob.glob(
                os.path.join(args.trend, "*.json"))):
            try:
                docs.append(json.load(open(path, encoding="utf-8")))
            except (OSError, json.JSONDecodeError):
                continue
        out = agenda_trend(docs)
        if args.render:
            lines = [f"snapshots: {out['snapshots']}"]
            lines += [
                f"  [{i['status']}] {i['id']} "
                f"({i['sightings']}x, first {i['first_seen']}, "
                f"last {i['last_seen']})" for i in out["items"]]
            print("\n".join(lines))
        else:
            print(json.dumps(out, indent=1, default=str))
        return 0
    doc = scan(args.ventures_dir,
               kernel_db=(args.kernel_db
                          if os.path.exists(args.kernel_db) else None),
               marketplace_dir=args.marketplace)
    if args.render:
        print(render(doc))
    else:
        print(json.dumps(doc, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
