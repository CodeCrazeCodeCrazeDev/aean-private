"""founder_bench_v2 -- run FounderBench v2 arms and score them
against the SAME predeclared thresholds as v1 (imported verbatim
from scripts/founder_bench — case content is identical, only the
Message-ID encoding is deterministic).

    PYTHONPATH=. python scripts/founder_bench_v2.py --arms rules
    PYTHONPATH=. python scripts/founder_bench_v2.py \
        --arms rules --out data/founder_bench_v2.json

Use this for any NEW FounderBench run: founder-bench-v1's raw fixture
bytes vary per process (salted hash()), so v1 reports cannot pin the
bytes they scored. v1 stays frozen for its historical artifacts
(`data/founder_bench_v1*.json`, the Colab bake-off).

`qwen_raw`/`hybrid` currently refuse — the local assist backend is
retired pending AEAN model v1; `--arms rules` is the fast offline
check.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from scripts.founder_bench import THRESHOLDS  # predeclared, shared



# Benchmarks must never write into the live venture kernel: llm rows
# from evals are not venture operating cost, and mixing them corrupts
# the economics measurement store (observed live: 408 unattributed
# bench rows in kernel-beta). The bench gets its own scratch kernel,
# same pattern as scripts/improvement_experiment.py.
DEFAULT_BENCH_DB = "data/founder-bench.sqlite"


def open_bench_brain(kernel_db, scripts=None):
    from ops.brain import BrainClient
    from ops.kernel import Operator
    op = Operator(kernel_db)
    return BrainClient(op, scripts=scripts or {}), op

def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", default="rules")
    ap.add_argument("--out", default="data/founder_bench_v2.json")
    ap.add_argument("--kernel-db", default=DEFAULT_BENCH_DB,
                        help="bench scratch kernel; never the live kernel")
    ap.add_argument("--max-new", type=int, default=160)
    args = ap.parse_args(argv)
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(
        __file__)))

    opened = []

    def brain_factory(arm):
        brain, op = open_bench_brain(
            os.path.join(repo_root, args.kernel_db))
        opened.append(op)
        return brain                    # default backend: local

    try:
        from eval.founder_bench_v2 import run
        from eval.founder_bench import verdict
        report = run(arms, repo_root, brain_factory=brain_factory)
        report["thresholds"] = THRESHOLDS
        report["verdict"] = verdict(report["arms"], THRESHOLDS)
        # summary: which arms may assist which skill
        report["ship"] = {arm: [s for s, v in vs.items() if v == "pass"]
                          for arm, vs in report["verdict"].items()}
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1, default=str)
        print(json.dumps({"caseset": report["caseset"],
                          "caseset_fingerprint":
                              report["caseset_fingerprint"],
                          "verdict": report["verdict"],
                          "ship": report["ship"]}, indent=1))
        print(f"wrote {args.out}")
        return 0
    finally:
        for op in opened:
            op.db.close()


if __name__ == "__main__":
    sys.exit(main())
