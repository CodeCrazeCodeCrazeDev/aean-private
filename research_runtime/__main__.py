"""Minimal operator CLI for Stage 1 queue administration."""

from __future__ import annotations

import argparse
import json

from .queue import ResearchQueue


def main() -> int:
    parser = argparse.ArgumentParser(prog="research-runtime")
    parser.add_argument("--db", required=True, help="Path to the SQLite database")
    parser.add_argument("action", choices=("status", "pause", "resume"))
    args = parser.parse_args()
    queue = ResearchQueue(args.db)
    if args.action == "pause":
        queue.pause()
    elif args.action == "resume":
        queue.resume()
    print(json.dumps(queue.status(), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
