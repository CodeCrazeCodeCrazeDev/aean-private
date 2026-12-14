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
    assert steps["metric"]["close"] == "closed", steps["metric"]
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


def test_orphan_check_survives_bad_db(tmp_path):
    """A corrupt kernel db must fail that db's gate, not crash the
    whole release report -- and must not leak a handle."""
    good = str(tmp_path / "good.sqlite")
    op = Operator(good)
    op.db.close()
    bad = tmp_path / "bad.sqlite"
    bad.write_bytes(b"not a sqlite database")
    out = check_orphans([good, str(bad)])
    assert out[good] == []
    assert "error" in out[str(bad)]
    bad.unlink()


def test_ledger_check_survives_bad_venture(tmp_path):
    """A broken ledger fails its own gate row without hiding a healthy
    sibling's result."""
    from aean.memory import VentureWorkspace
    VentureWorkspace(str(tmp_path / "good.jsonl"), "good",
                     business_type="svc")
    bad = tmp_path / "broken.jsonl"
    bad.write_text('{"kind":"venture","venture_id":"broken"}\n',
                   encoding="utf-8")
    out = check_ledgers(str(tmp_path))
    assert out["broken"]["ok"] is False
    assert out["good"]["ok"] is True


def test_brain_jobs_carry_venture_id_into_llm_cost_log(tmp_path):
    """Cost attribution gap found by economic-evidence-v1: enqueue stores
    venture_id, but run_pending dropped it before brain.complete, so every
    async brain job logged llm_calls with venture_id NULL and per-venture
    economics could never attribute model cost."""
    op = Operator(str(tmp_path / "k.sqlite"))
    brain = BrainClient(op, scripts={"draft": "scripted reply"})
    jid = enqueue(op, "draft", "write something", backend="scripted",
                  venture_id=7)
    run_pending(op, brain)
    row = op.db.execute(
        "SELECT venture_id FROM llm_calls ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert row is not None
    assert row[0] == 7
    op.db.close()
