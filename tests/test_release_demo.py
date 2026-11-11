"""release-check-v1 gates + demo_rehearse golden path + brain_jobs
queue. The demo is the integration test: every Phase-B/C module on
the synthetic venture must compose cleanly."""
import os

import pytest

from ops.brain import BrainClient
from ops.brain_jobs import enqueue, get, run_pending
from ops.kernel import Operator
from scripts.demo_rehearse import run as demo_run
from scripts.release_check import (check_ledgers, check_orphans,
                                   FOCUSED)


def test_demo_golden_path(tmp_path):
    log = demo_run(str(tmp_path / "demo"))
    assert log["ok"] is True and log["synthetic"] is True
    steps = {s["step"]: s for s in log["steps"]}
    assert steps["send"]["status"] == "executed"
    assert steps["inbound"]["kind"] == "human"
    assert steps["metric"]["close"] == "closed"
    assert steps["audit"]["orphan_receipts"] == []


def test_demo_artifacts_stay_inside_dir(tmp_path):
    demo_dir = str(tmp_path / "demo")
    log = demo_run(demo_dir)
    assert os.path.exists(os.path.join(
        demo_dir, "ventures", "demo-synth.jsonl"))
    assert os.path.exists(os.path.join(demo_dir, "kernel.sqlite"))
    assert os.path.exists(os.path.join(
        demo_dir, "private", "contacts.sqlite"))
    # and nothing synthetic leaked into the real ventures dir
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert not os.path.exists(
        os.path.join(repo, "data", "ventures", "demo-synth.jsonl"))


def test_brain_jobs_roundtrip(tmp_path):
    op = Operator(str(tmp_path / "k.sqlite"))
    brain = BrainClient(op, scripts={"draft": "scripted reply"})
    jid = enqueue(op, "draft", "write something", backend="scripted")
    assert get(op, jid)["status"] == "queued"
    done = run_pending(op, brain)
    assert done == [jid]
    import json
    res = json.loads(get(op, jid)["result_json"])
    assert res["status"] == "completed"
    assert res["text"] == "scripted reply"


def test_release_gates_on_repo():
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ledgers = check_ledgers(os.path.join(repo, "data/ventures"))
    assert ledgers and all(v["ok"] for v in ledgers.values())
    for f in FOCUSED:
        assert os.path.exists(os.path.join(repo, f)), f
