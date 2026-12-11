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
    private_root = tmp_path / "data" / "private"
    return op, vid, gate2_registry(str(private_root), operator=op,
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
                     "args": {"name": "lead-1", "contact": "contact-07",
                              "note": "replied", "consent_ref": "opt-in-1"}}],
                   reg)[0]
    assert ok["status"] == "executed" and ok["result"]["draft_only"]
    with open(ok["result"]["written"], encoding="utf-8") as f:
        rec = json.load(f)
    assert rec["consent_ref"] == "opt-in-1" and rec["note"] == "replied"
    assert rec["contact_alias"] == "contact-07" and "contact" not in rec


def test_support_draft_never_sends(tmp_path):
    op, vid, reg = _reg(tmp_path)
    out = run_calls([{"name": "support_draft",
                      "args": {"ticket": "t-7", "text": "we will fix it",
                               "consent_ref": "ticket-7"}}], reg)[0]
    assert out["status"] == "executed"
    assert out["result"]["sent"] is False


def test_crm_draft_rejects_raw_contact_identifiers(tmp_path):
    op, vid, reg = _reg(tmp_path)
    for contact in ("owner@example.test", "Jane Owner", "+15555550100"):
        out = run_calls([{"name": "crm_draft",
                          "args": {"name": "lead-raw", "contact": contact,
                                   "note": "replied",
                                   "consent_ref": "opt-in-1"}}], reg)[0]
        assert out["status"] == "error"
    assert not list(tmp_path.rglob("lead-raw.json"))


def test_contact_drafts_require_private_data_root(tmp_path):
    op = Operator(":memory:")
    reg = gate2_registry(str(tmp_path), operator=op)
    crm = run_calls([{"name": "crm_draft",
                      "args": {"name": "lead-1", "contact": "contact-07",
                               "note": "replied", "consent_ref": "opt-in-1"}}],
                    reg)[0]
    support = run_calls([{"name": "support_draft",
                          "args": {"ticket": "t-7", "text": "reply",
                                   "consent_ref": "ticket-7"}}], reg)[0]
    assert crm["status"] == support["status"] == "error"
    assert "private" in crm["error"].lower()
    assert "private" in support["error"].lower()
    assert not list(tmp_path.rglob("lead-1.json"))
    assert not list(tmp_path.rglob("t-7.txt"))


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
    assert r["metric_basis"]["responsiveness_mention_rate"] == "reported_by_source"
    assert r["runway_months"] is None  # missing, not fabricated


def test_file_read_symlink_cannot_escape_approved_root(tmp_path):
    from ops.adapters import make_file_read
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    link = root / "linked-secret.txt"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable on this host")
    reader = make_file_read(str(root))
    with pytest.raises(PermissionError):
        reader({"path": link.name})


def test_crm_and_support_drafts_do_not_clobber_or_escape_type_dirs(tmp_path):
    op, vid, reg = _reg(tmp_path)
    args = {"name": "lead-1", "contact": "contact-07", "note": "first",
            "consent_ref": "opt-in-1"}
    first = run_calls([{"name": "crm_draft", "args": args}], reg)[0]
    assert first["status"] == "executed"
    original = open(first["result"]["written"], encoding="utf-8").read()
    second = run_calls([{"name": "crm_draft",
                         "args": {**args, "note": "overwrite"}}], reg)[0]
    assert second["status"] == "error"
    assert open(first["result"]["written"], encoding="utf-8").read() == original

    escape = run_calls([{"name": "crm_draft",
                         "args": {**args, "name": "../lead-2"}}], reg)[0]
    assert escape["status"] == "error"
    assert not list(tmp_path.rglob("lead-2.json"))

    ticket = {"ticket": "t-7", "text": "first", "consent_ref": "ticket-7"}
    one = run_calls([{"name": "support_draft", "args": ticket}], reg)[0]
    assert one["status"] == "executed"
    text0 = open(one["result"]["written"], encoding="utf-8").read()
    two = run_calls([{"name": "support_draft",
                      "args": {**ticket, "text": "overwrite"}}], reg)[0]
    assert two["status"] == "error"
    assert open(one["result"]["written"], encoding="utf-8").read() == text0
    bad_ticket = run_calls([{"name": "support_draft",
                             "args": {**ticket, "ticket": "../t-8"}}], reg)[0]
    assert bad_ticket["status"] == "error"
    assert not list(tmp_path.rglob("t-8.txt"))


def test_finance_snapshot_refuses_broken_hash_chain(tmp_path):
    from aean.memory import VentureWorkspace
    ledger = tmp_path / "v.jsonl"
    ws = VentureWorkspace(str(ledger), "v", business_type="service")
    ws.add_evidence("observed demand", source_id="s", basis="observed",
                    observed_at="2026-01-01", known_at="2026-01-01")
    lines = ledger.read_text(encoding="utf-8").splitlines()
    row = json.loads(lines[-1])
    row["claim"] = "tampered demand"
    lines[-1] = json.dumps(row, sort_keys=True)
    ledger.write_text("\n".join(lines) + "\n", encoding="utf-8")
    op, vid, reg = _reg(tmp_path, ledger=str(ledger))
    out = run_calls([{"name": "finance_snapshot", "args": {}}], reg)[0]
    assert out["status"] == "error"
    assert "hash" in out["error"].lower() or "chain" in out["error"].lower()


def test_finance_snapshot_refuses_empty_or_genesisless_ledger(tmp_path):
    ledger = tmp_path / "empty.jsonl"
    ledger.write_text("", encoding="utf-8")
    op, vid, reg = _reg(tmp_path, ledger=str(ledger))
    out = run_calls([{"name": "finance_snapshot", "args": {}}], reg)[0]
    assert out["status"] == "error"
    assert ("empty" in out["error"].lower()
            or "genesis" in out["error"].lower()
            or "no events" in out["error"].lower())


def test_finance_snapshot_verifies_event_id_binding(tmp_path):
    import hashlib
    from aean.memory import VentureWorkspace
    ledger = tmp_path / "v.jsonl"
    ws = VentureWorkspace(str(ledger), "v", business_type="service")
    ws.add_evidence("observed demand", source_id="s", basis="observed",
                    observed_at="2026-01-01", known_at="2026-01-01")
    lines = ledger.read_text(encoding="utf-8").splitlines()
    row = json.loads(lines[-1])
    row["id"] = "bad-id-binding"
    body = {k: v for k, v in row.items() if k != "hash"}
    row["hash"] = hashlib.sha256(json.dumps(
        body, sort_keys=True, allow_nan=False).encode()).hexdigest()
    lines[-1] = json.dumps(row, sort_keys=True)
    ledger.write_text("\n".join(lines) + "\n", encoding="utf-8")
    op, vid, reg = _reg(tmp_path, ledger=str(ledger))
    out = run_calls([{"name": "finance_snapshot", "args": {}}], reg)[0]
    assert out["status"] == "error"
    assert "id" in out["error"].lower() or "chain" in out["error"].lower()


def test_analytics_snapshot_refuses_cross_venture_reads(tmp_path):
    op = Operator(":memory:")
    vid = op.create_venture("owned")
    foreign = op.create_venture("foreign")
    private_root = tmp_path / "data" / "private"
    unscoped = gate2_registry(str(private_root), operator=op)
    out = run_calls([{"name": "analytics_snapshot",
                      "args": {"venture_id": vid}}], unscoped)[0]
    assert out["status"] == "error"
    assert "venture" in out["error"].lower()

    scoped = gate2_registry(str(private_root), operator=op, venture_id=vid)
    own = run_calls([{"name": "analytics_snapshot",
                      "args": {"venture_id": vid}}], scoped)[0]
    assert own["status"] == "executed"
    foreign_read = run_calls([{"name": "analytics_snapshot",
                               "args": {"venture_id": foreign}}], scoped)[0]
    assert foreign_read["status"] == "error"
    assert "scope" in foreign_read["error"].lower()


def test_finance_snapshot_rejects_invalid_numeric_ledger_fields(tmp_path):
    from aean.memory import VentureWorkspace
    ledger = tmp_path / "v.jsonl"
    ws = VentureWorkspace(str(ledger), "v", business_type="service")
    ws._append("review", approved=True, approved_budget=-1.0,
               proposal_id="p", reviewer="operator")
    op, vid, reg = _reg(tmp_path, ledger=str(ledger))
    out = run_calls([{"name": "finance_snapshot", "args": {}}], reg)[0]
    assert out["status"] == "error"
    assert "approved_budget" in out["error"]


def test_finance_snapshot_rejects_invalid_metric_values(tmp_path):
    from aean.memory import VentureWorkspace
    ledger = tmp_path / "v.jsonl"
    ws = VentureWorkspace(str(ledger), "v", business_type="service")
    ws._append("result", proposal_id="p", metric="reply_rate",
               metric_value="not-a-number", observed_at="2026-01-01",
               known_at="2026-01-01", source_id="s", basis="observed")
    op, vid, reg = _reg(tmp_path, ledger=str(ledger))
    out = run_calls([{"name": "finance_snapshot", "args": {}}], reg)[0]
    assert out["status"] == "error"
    assert "metric_value" in out["error"].lower()


def test_finance_snapshot_rejects_malformed_and_nonfinite_rows(tmp_path):
    from aean.memory import VentureWorkspace
    for text, needle in (("{bad json", "malformed"),
                         ("[]\n", "not an object"),
                         ("NaN\n", "non-finite")):
        ledger = tmp_path / f"{needle}.jsonl"
        if text in ("[]\n", "NaN\n"):
            ws = VentureWorkspace(str(ledger), "v",
                                  business_type="service")
            with open(ledger, "a", encoding="utf-8") as f:
                f.write(text)
        else:
            ledger.write_text(text, encoding="utf-8")
        op, vid, reg = _reg(tmp_path / needle, ledger=str(ledger))
        out = run_calls([{"name": "finance_snapshot", "args": {}}], reg)[0]
        assert out["status"] == "error"
        assert needle in out["error"].lower()


def test_finance_snapshot_rejects_invalid_lifecycle_references(tmp_path):
    from aean.memory import VentureWorkspace
    ledger = tmp_path / "v.jsonl"
    ws = VentureWorkspace(str(ledger), "v", business_type="service")
    ws._append("result", proposal_id="missing", metric="reply_rate",
               metric_value=0.4, observed_at="2026-01-01",
               known_at="2026-01-01", source_id="s", basis="observed")
    op, vid, reg = _reg(tmp_path, ledger=str(ledger))
    out = run_calls([{"name": "finance_snapshot", "args": {}}], reg)[0]
    assert out["status"] == "error"
    assert "missing proposal" in out["error"].lower()
