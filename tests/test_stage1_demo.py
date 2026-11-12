"""stage1-workflow-demo-v1: the Stage-1 exit — one package through an
entirely replayable synthetic workflow. Subprocess-level: the CLI is
the contract."""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "stage1_workflow_demo.py")


def _run(*args):
    return subprocess.run([sys.executable, SCRIPT, *args],
                          capture_output=True, text=True,
                          cwd=ROOT, timeout=120)


def test_demo_runs_and_replays(tmp_path):
    out = str(tmp_path / "demo")
    r = _run("--out", out)
    assert r.returncode == 0, r.stderr
    rep = json.load(open(os.path.join(out, "workflow-report.json"),
                         encoding="utf-8"))
    assert rep["synthetic"] is True
    assert rep["quote_idempotent"] is True
    wo = rep["final"]["work_orders"]
    assert len(wo) == 1
    assert next(iter(wo.values()))["state"] == "settled"
    assert rep["final"]["packages"]["callback-plan-v1"] == \
        {"1": "listed"}
    assert rep["final"]["tool_receipts"] == 1

    ops = [json.loads(l) for l in open(
        os.path.join(out, "ops.jsonl"), encoding="utf-8")]
    assert len(ops) == rep["ops_executed"] == 21

    r2 = _run("--replay", out)
    assert r2.returncode == 0, r2.stderr + r2.stdout
    rp = json.load(open(os.path.join(out, "replay-report.json"),
                        encoding="utf-8"))
    assert rp["match"] is True and rp["ops_replayed"] == 21
