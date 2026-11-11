"""Gate-2 draft-only adapters: read/draft-only over local stores,
consent-gated CRM/support drafts, no provider wiring anywhere."""
import json
import os

import pytest

from ops import Operator
from aean.toolcall import gate2_registry, run_calls


def _reg(tmp_path, ledger=None):
    op = Operator(":memory:")
    vid = op.create_venture("v")
    return op, vid, gate2_registry(str(tmp_path), operator=op,
                                   ledger=ledger)


def test_registry_is_draft_or_read_only(tmp_path):
    op, vid, reg = _reg(tmp_path)
    assert set(reg.names()) == {"analytics_snapshot", "crm_draft",
                                "support_draft"}
    assert not any(t["side_effect"] for t in reg.tools.values())


def test_analytics_snapshot_counts(tmp_path):
    op, vid, reg = _reg(tmp_path)
    op.register_agent("a", "worker")
    op.submit_report(vid, "a", "claim", "observed")
    tid = op.spawn_task(vid, "research")
    op.record_cost(tid, 0.5)
    out = run_calls([{"name": "analytics_snapshot",
                      "args": {"venture_id": vid}}], reg)[0]
    assert out["status"] == "executed"
    r = out["result"]
    assert r["reports"] == [{"status": "draft",
                            "provenance": "observed", "n": 1}]
    assert r["tasks_by_status"]["queued"] == 1
    assert r["cost_incurred_total"] == 0.5


def test_crm_draft_requires_consent_and_writes(tmp_path):
    op, vid, reg = _reg(tmp_path)
    bad = run_calls([{"name": "crm_draft", "args": {"note": "hi"}}], reg)[0]
    assert bad["status"] == "error"
    ok = run_calls([{"name": "crm_draft",
                     "args": {"name": "lead-1", "contact": "owner@x",
                              "note": "replied", "consent_ref": "opt-in-1"}}],
                   reg)[0]
    assert ok["status"] == "executed" and ok["result"]["draft_only"]
    with open(ok["result"]["written"], encoding="utf-8") as f:
        rec = json.load(f)
    assert rec["consent_ref"] == "opt-in-1" and rec["note"] == "replied"


def test_support_draft_never_sends(tmp_path):
    op, vid, reg = _reg(tmp_path)
    out = run_calls([{"name": "support_draft",
                      "args": {"ticket": "t-7", "text": "we will fix it",
                               "consent_ref": "ticket-7"}}], reg)[0]
    assert out["status"] == "executed"
    assert out["result"]["sent"] is False


def test_finance_snapshot_reads_reply_time_ledger(tmp_path):
    ledger = os.path.join(os.path.dirname(__file__), os.pardir,
                          "data", "ventures", "reply-time.jsonl")
    if not os.path.exists(ledger):
        pytest.skip("reply-time ledger not present")
    op, vid, reg = _reg(tmp_path, ledger=ledger)
    out = run_calls([{"name": "finance_snapshot", "args": {}}], reg)[0]
    r = out["result"]
    assert r["events"]["proposals"] == 3 and r["events"]["results"] == 1
    assert r["metric_latest"]["responsiveness_mention_rate"] == 0.55
    assert r["runway_months"] is None  # missing, not fabricated
