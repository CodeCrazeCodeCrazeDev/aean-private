"""brain_worker -- run queued brain_jobs so model inference never
blocks the console.

    PYTHONPATH=. python scripts/brain_worker.py \
        --db data/kernel-beta.sqlite --once
    PYTHONPATH=. python scripts/brain_worker.py \
        --db data/kernel-beta.sqlite --watch --interval 10
"""

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops import envfile  # noqa: E402
from ops.brain import BrainClient  # noqa: E402
from ops.brain_jobs import run_pending  # noqa: E402
from ops.kernel import Operator  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="data/kernel-beta.sqlite")
    ap.add_argument("--venture", default=None,
                    help="venture name; required on tenant-managed kernels")
    ap.add_argument("--actor", default="operator",
                    help="principal executing queued jobs")
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--watch", action="store_true")
    ap.add_argument("--interval", type=float, default=10.0)
    ap.add_argument("--env", default=".env")
    args = ap.parse_args(argv)
    envfile.load(args.env)   # AEAN_REMOTE_LLM, AEAN_LLM_* if opted in
    op = Operator(args.db)
    try:
        venture_id = None
        if args.venture:
            row = op.db.execute(
                "SELECT id FROM ventures WHERE name=?",
                (args.venture,)).fetchone()
            if row is None:
                raise SystemExit(
                    f"venture not found in kernel: {args.venture!r}")
            venture_id = row["id"]
        brain = BrainClient(op)
        if args.once:
            print(run_pending(op, brain, args.limit,
                              venture_id=venture_id,
                              actor=args.actor))
            return 0
        if not args.watch:
            print("pass --once or --watch")
            return 1
        try:
            while True:
                done = run_pending(op, brain, args.limit,
                                   venture_id=venture_id,
                                   actor=args.actor)
                if done:
                    print(f"completed {done}", flush=True)
                time.sleep(args.interval)
        except KeyboardInterrupt:
            return 0
    finally:
        op.db.close()


if __name__ == "__main__":
    sys.exit(main())
