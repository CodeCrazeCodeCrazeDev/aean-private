"""long_horizon_agent -- bounded advisory-only long-horizon AgentLoop run.

Runs repeated AgentLoop ticks under runtime self-checks and writes a
hash-chained journal. It never advances action stages, sends messages,
executes approvals, spends money, deploys code, or otherwise acts externally.

Example:
    PYTHONPATH=. python scripts/long_horizon_agent.py \
        --venture aean-beta --db data/kernel-beta.sqlite --steps 12 \
        --candidates-json '[{"kind":"investigate","info_gain":0.8,"cost":0.1}]'
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops import AgentLoop, Operator  # noqa: E402
from ops.long_horizon import HorizonConfig, LongHorizonAgentRunner  # noqa: E402


def _load_candidates(raw: str | None) -> list[dict]:
    if not raw:
        return [{"kind": "investigate", "info_gain": 0.8, "cost": 0.1,
                 "domain": "general", "desc": "investigate next uncertainty"}]
    text = open(raw, encoding="utf-8").read() if os.path.exists(raw) else raw
    data = json.loads(text)
    if not isinstance(data, list) or not all(isinstance(c, dict) for c in data):
        raise ValueError("candidates JSON must be a list of objects")
    return data


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--venture", required=True, help="venture name in kernel db")
    ap.add_argument("--db", default="data/kernel-beta.sqlite")
    ap.add_argument("--steps", type=int, default=24)
    ap.add_argument("--journal", default=None,
                    help="default: data/private/long_horizon/<venture>.jsonl")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--stop-file", default=None)
    ap.add_argument("--max-wall-clock-s", type=float, default=None)
    ap.add_argument("--uncertainty", type=float, default=0.0)
    ap.add_argument("--candidates-json", default=None,
                    help="JSON list literal or path to a JSON file")
    ap.add_argument("--principal", default=None,
                    help="executing principal id — required on "
                         "tenant-owned ventures")
    args = ap.parse_args(argv)

    if not os.path.exists(args.db):
        raise SystemExit(f"kernel db not found: {args.db}")
    op = Operator(args.db)
    try:
        row = op.db.execute("SELECT id FROM ventures WHERE name=?",
                            (args.venture,)).fetchone()
        if row is None:
            raise SystemExit(f"venture not found in kernel db: {args.venture}")

        from ops.ledger_read import VID_RE
        if not VID_RE.match(args.venture or ""):
            raise SystemExit(f"invalid venture id: {args.venture!r}")
        journal = args.journal or os.path.join(
            "data", "private", "long_horizon", f"{args.venture}.jsonl")
        cfg = HorizonConfig(
            max_steps=args.steps,
            max_wall_clock_s=args.max_wall_clock_s,
            journal_path=journal,
            stop_file=args.stop_file,
            run_id=args.run_id,
            resume=args.resume)
        report = LongHorizonAgentRunner(cfg).run(
            AgentLoop(op, row["id"], principal_id=args.principal),
            candidates=_load_candidates(args.candidates_json),
            context={"uncertainty": args.uncertainty})
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0
    finally:
        op.db.close()


if __name__ == "__main__":
    raise SystemExit(main())
