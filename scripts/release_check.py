"""release_check -- the beta-a gate (release-check-v1).

Verifies, in order:
  1. every venture ledger chain replays clean
  2. every kernel db has zero orphan receipts (a provider receipt
     not joined to an executed approval = unapproved external action)
  3. focused test tier green (fast) — or the full suite with --full
  4. dataroom claims lint clean (if docs/dataroom exists)

`--tag beta-a` tags only when every gate passes. Nothing here takes
an external action or pushes anywhere.

    PYTHONPATH=. python scripts/release_check.py
    PYTHONPATH=. python scripts/release_check.py --full --tag beta-a
"""

import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

FOCUSED = ["tests/test_ledger_read.py", "tests/test_cockpit.py",
           "tests/test_contacts.py", "tests/test_approvals.py",
           "tests/test_send_guard.py", "tests/test_inbound.py",
           "tests/test_landing_waitlist.py",
           "tests/test_metrics_tick.py", "tests/test_founder_bench.py",
           "tests/test_brain_redact_verify.py",
           "tests/test_audit_replay.py"]


def check_ledgers(ventures_dir: str) -> dict:
    from ops.ledger_read import list_ventures, load_venture
    out = {}
    for vid in list_ventures(ventures_dir):
        try:
            view = load_venture(ventures_dir, vid)
            out[vid] = {"ok": view.ok, "checked": view.chain["checked"],
                        "warnings": view.warnings}
        except Exception as exc:
            out[vid] = {"ok": False, "checked": 0,
                        "warnings": [f"load error: {exc}"]}
    return out


def check_orphans(db_paths: list[str]) -> dict:
    from ops.approvals import Approvals
    from ops.kernel import Operator
    out = {}
    for p in db_paths:
        if not os.path.exists(p):
            continue
        try:
            op = Operator(p)
            try:
                out[p] = Approvals(op).orphan_receipts()
            finally:
                op.db.close()
        except Exception as exc:
            out[p] = {"error": str(exc)}
    return out


def run_tests(repo: str, full: bool) -> dict:
    env = dict(os.environ, PYTHONPATH=repo, OMP_NUM_THREADS="1",
               MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
               PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    cmd = [sys.executable, "-m", "pytest", "-p", "pytest_timeout",
           "-q", "--timeout", "900"]
    cmd += ["tests"] if full else FOCUSED
    r = subprocess.run(cmd, cwd=repo, env=env,
                       capture_output=True, text=True, timeout=1200)
    tail = (r.stdout + r.stderr).strip().splitlines()[-1:]
    return {"cmd": " ".join(cmd[-len(FOCUSED):]) if not full
            else "pytest tests", "rc": r.returncode,
            "tail": tail}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true",
                    help="run the whole suite (minutes)")
    ap.add_argument("--ventures-dir", default="data/ventures")
    ap.add_argument("--db", action="append", default=[],
                    help="kernel dbs (default: auto-discover data/*.sqlite)")
    ap.add_argument("--tag", default=None)
    ap.add_argument("--skip-tests", action="store_true")
    args = ap.parse_args(argv)
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    report = {"gates": {}}
    ledgers = check_ledgers(os.path.join(repo, args.ventures_dir))
    report["gates"]["ledgers"] = ledgers
    ledgers_ok = all(v["ok"] for v in ledgers.values())

    dbs = args.db or [os.path.join(repo, "data", f)
                      for f in os.listdir(os.path.join(repo, "data"))
                      if f.endswith(".sqlite")]
    orphans = check_orphans(dbs)
    report["gates"]["orphan_receipts"] = orphans
    orphans_ok = all(not v for v in orphans.values())

    if args.skip_tests:
        tests = {"skipped": True}
        tests_ok = True
    else:
        tests = run_tests(repo, args.full)
        tests_ok = tests["rc"] == 0
    report["gates"]["tests"] = tests

    dataroom = os.path.join(repo, "docs/dataroom")
    if os.path.isdir(dataroom):
        from scripts.build_dataroom import claims_lint
        hits = claims_lint(dataroom)
        report["gates"]["claims_lint"] = hits
        lint_ok = not hits
    else:
        lint_ok = True
        report["gates"]["claims_lint"] = "no dataroom"

    ok = ledgers_ok and orphans_ok and tests_ok and lint_ok
    report["go"] = ok
    if ok and args.tag:
        r = subprocess.run(["git", "tag", "-a", args.tag, "-m",
                            f"release gate passed {args.tag}"],
                           cwd=repo, capture_output=True, text=True)
        report["tag"] = {"rc": r.returncode,
                         "stderr": r.stderr.strip()}
    print(json.dumps(report, indent=1, default=str))
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
