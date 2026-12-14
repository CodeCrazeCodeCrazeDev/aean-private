"""metrics-v1 + founder-tick-v1 + approval_exec path: selectors,
Wilson, close guards, recommendation-only cards, and the end-to-end
request -> decide -> execute -> ledger-sync flow proving no external
action happens without an approved item."""
import datetime
import json
import os

import pytest

from aean.memory import VentureWorkspace
from ops import founder_tick, metrics
from ops.approvals import Approvals
from ops.contacts import ContactBook
from ops.kernel import Operator
from ops.ledger_read import load
from ops.providers.email_smtp import send_email

# ledger stamps created_at with the real run date; dates must track it
# or record_result rejects observed_at < created_at (date-rollover bug)
_TODAY = datetime.date.today()
TODAY = _TODAY.isoformat()
STOP = (_TODAY + datetime.timedelta(days=30)).isoformat()
AFTER_STOP = (_TODAY + datetime.timedelta(days=31)).isoformat()
TPL = {"version": 1}


def _ws(tmp_path):
    ws = VentureWorkspace(str(tmp_path / "v.jsonl"), "v",
                          business_type="svc")
    ev = ws.add_evidence("prior", "src", TODAY, TODAY,
                         basis="observed")
    prop = ws.draft_experiment(
        "replies come", "reply_rate", 0.2, 0.0, "stop",
        ["alt"], [ev["id"]], what_would_change="x",
        failure_modes=["y"], permissions_needed=["email_send"])
    return ws, ev, prop


def _registry(prop_id):
    return [{"id": "reply_rate", "proposal_id": prop_id,
             "numerator": {"field": "reply_class", "value": "human"},
             "denominator": {"field": "send_completed",
                             "value": "sent"},
             "support_above": 0.3, "weaken_below": 0.05,
             "min_n": 2, "stop_after": STOP}]


def test_compute_selectors_and_wilson(tmp_path):
    ws, ev, prop = _ws(tmp_path)
    ws.add_evidence("Reply from contact-001: hi", "mailbox:1",
                    TODAY, TODAY, basis="reported_by_source",
                    fields={"reply_class": {"value": "human",
                                            "basis": "observed",
                                            "known_at": TODAY,
                                            "source_id": "mailbox:1"}})
    for i in range(3):
        ws.add_evidence(f"send {i}", f"r:{i}", TODAY, TODAY,
                        basis="observed",
                        fields={"send_completed": {
                            "value": "sent", "basis": "observed",
                            "known_at": TODAY, "source_id": f"r:{i}"}})
    comp = metrics.compute(ws.events, _registry(prop["id"])[0])
    assert comp["k"] == 1 and comp["n"] == 3
    assert abs(comp["value"] - 1 / 3) < 1e-9
    assert comp["wilson_lo"] < comp["value"] < comp["wilson_hi"]
    assert comp["underpowered"] is False      # min_n=2, n=3


def test_compute_as_of_censors_evidence_known_later(tmp_path):
    ws, ev, prop = _ws(tmp_path)
    def send(src, day):
        ws.add_evidence(f"send {src}", src, day, day,
                        basis="observed",
                        fields={"send_completed": {
                            "value": "sent", "basis": "observed",
                            "known_at": day, "source_id": src}})
    send("r:early", "2026-01-01")
    send("r:late", "2026-01-02")
    spec = _registry(prop["id"])[0]

    uncensored = metrics.compute(ws.events, spec)
    censored = metrics.compute(ws.events, spec, as_of="2026-01-01")

    assert uncensored["n"] == 2
    assert censored["n"] == 1
    assert censored["evidence_as_of"] == "2026-01-01"
    assert censored["censored_ledger_evidence_count"] == 2
    assert censored["evidence_censoring_scope"] == (
        "evidence_rows_only_not_lifecycle_reconstruction")


def test_compute_as_of_applies_only_corrections_visible_then(tmp_path):
    ws, ev, prop = _ws(tmp_path)
    first = ws.add_evidence("send first", "r:1", "2026-01-01",
                            "2026-01-01", basis="observed",
                            fields={"send_completed": {
                                "value": "sent", "basis": "observed",
                                "known_at": "2026-01-01",
                                "source_id": "r:1"}})
    ws.add_evidence("send second", "r:2", "2026-01-02",
                    "2026-01-02", basis="observed",
                    fields={"send_completed": {
                        "value": "sent", "basis": "observed",
                        "known_at": "2026-01-02", "source_id": "r:2"}})
    ws.add_evidence("operator correction", "corr:1", "2026-01-03",
                    "2026-01-03", basis="reported_by_source",
                    fields={"supersedes": {
                        "value": first["id"],
                        "basis": "reported_by_source",
                        "known_at": "2026-01-03", "source_id": "corr:1"}})
    spec = _registry(prop["id"])[0]

    before_correction = metrics.compute(ws.events, spec,
                                        as_of="2026-01-02")
    after_correction = metrics.compute(ws.events, spec,
                                       as_of="2026-01-03")

    assert before_correction["n"] == 2
    assert after_correction["n"] == 1


def test_events_known_by_fails_closed_on_malformed_provenance():
    visible, censored = metrics.events_known_by([
        {"kind": "evidence", "id": "bad", "known_at": "not-a-date"},
        {"kind": "evidence", "id": "empty", "known_at": ""},
        {"kind": "evidence", "id": "append-only",
         "created_at": "2026-01-01T12:00:00+00:00"},
        {"kind": "proposal", "id": "lifecycle-pass-through"},
    ], "2026-01-01")
    assert [e["id"] for e in visible] == [
        "append-only", "lifecycle-pass-through"]
    assert censored == 2


def test_compute_as_of_rejects_invalid_cutoff(tmp_path):
    ws, ev, prop = _ws(tmp_path)
    with pytest.raises(ValueError, match="as_of"):
        metrics.compute(ws.events, _registry(prop["id"])[0],
                        as_of="not-a-date")


def test_compute_ignores_malformed_evidence_rows(tmp_path):
    ws, ev, prop = _ws(tmp_path)
    ws.add_evidence("Reply from contact-001: hi", "mailbox:1",
                    TODAY, TODAY, basis="reported_by_source",
                    fields={"reply_class": {"value": "human",
                                            "basis": "observed",
                                            "known_at": TODAY,
                                            "source_id": "mailbox:1"}})
    malformed = [
        {"kind": "evidence", "fields": ["not", "an", "object"]},
        {"kind": "evidence",
         "fields": {"reply_class": {"value": "human"}}},
        {"kind": "evidence", "id": "bad-fields", "fields": []},
    ]
    events = ws.events + malformed

    comp = metrics.compute(events, _registry(prop["id"])[0])

    assert comp["k"] == 1
    assert comp["matched_evidence"] == [
        e["id"] for e in ws.events
        if e.get("fields", {}).get("reply_class", {}).get("value") == "human"]
    assert metrics.superseded_ids(events) == set()


def test_denominator_missing_counts_only(tmp_path):
    ws, ev, prop = _ws(tmp_path)
    spec = dict(_registry(prop["id"])[0])
    spec["denominator"] = None
    ws.add_evidence("signup", "w:1", TODAY, TODAY,
                    basis="reported_by_source",
                    fields={"waitlist_signup": {
                        "value": True, "basis": "reported_by_source",
                        "known_at": TODAY, "source_id": "w:1"}})
    spec["numerator"] = {"field": "waitlist_signup", "value": True}
    comp = metrics.compute(ws.events, spec)
    assert comp["k"] == 1 and comp["n"] is None
    assert comp["value"] is None and comp["denominator_missing"]
    out = metrics.close_if_due(ws, spec, comp,
                               AFTER_STOP, AFTER_STOP)
    assert out["status"] == "blocked"          # no rate, no close


def test_close_blocked_until_operator_reviews(tmp_path):
    ws, ev, prop = _ws(tmp_path)
    for i in range(2):
        ws.add_evidence(f"send {i}", f"r:{i}", TODAY, TODAY,
                        basis="observed",
                        fields={"send_completed": {
                            "value": "sent", "basis": "observed",
                            "known_at": TODAY, "source_id": f"r:{i}"}})
    spec = _registry(prop["id"])[0]
    comp = metrics.compute(ws.events, spec)
    out = metrics.close_if_due(ws, spec, comp, TODAY, TODAY)
    assert out["status"] == "blocked"          # needs a review first
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)
    out = metrics.close_if_due(ws, spec, comp, TODAY, TODAY)
    assert out["status"] == "closed" and out["value"] == 0.0
    # idempotent — second call sees the result
    out = metrics.close_if_due(ws, spec, comp, TODAY, TODAY)
    assert out["already"] is True


def test_due_respects_min_n_and_stop(tmp_path):
    spec = {"min_n": 5, "stop_after": "2026-12-01"}
    assert metrics.due(spec, {"n": 5, "value": 0}, "2026-11-01")
    assert not metrics.due(spec, {"n": 2, "value": 0}, "2026-11-01")
    assert metrics.due(spec, {"n": 2, "value": 0}, "2026-12-01")


def _approved_exec_env(tmp_path):
    """kernel + approvals + contact book + ws, one sent item executed
    through the real provider in dry-run (no smtp cfg)."""
    op = Operator(str(tmp_path / "k.sqlite"))
    vid = op.create_venture("v")
    appr = Approvals(op)
    book = ContactBook(str(tmp_path / "contacts.sqlite"))
    book.add("v", "w@x.com", "warm_operator",
             operator_assertion=True)
    ws, ev, prop = _ws(tmp_path)
    ctx = {"contact_book": book, "smtp": None,
           "private_dir": str(tmp_path / "private"),
           "outbox": str(tmp_path / "private" / "outbox")}
    return op, vid, appr, book, ws, ctx, prop


def test_execute_then_sync_marks_dry_run_not_sent(tmp_path):
    op, vid, appr, book, ws, ctx, prop = _approved_exec_env(tmp_path)
    item = appr.request(vid, "email_send",
                        {"to_alias": "contact-001", "subject": "s",
                         "body": "b"}, requested_by="system")
    appr.decide(item, True, decided_by="operator")
    reg = {"email_send": lambda p, _c: send_email(p, ctx)}
    out = appr.execute(item, reg)
    assert out["status"] == "executed"
    n = metrics.sync_send_evidence(ws, op)
    assert n == 1
    assert metrics.sync_send_evidence(ws, op) == 0   # idempotent
    comp = metrics.compute(ws.events, _registry(prop["id"])[0])
    assert comp["n"] == 0        # dry_run never feeds the denominator
    assert appr.orphan_receipts() == []


def test_sync_send_evidence_uses_receipt_completion_date(tmp_path):
    op, vid, appr, book, ws, ctx, prop = _approved_exec_env(tmp_path)
    item = appr.request(vid, "email_send",
                        {"to_alias": "contact-001", "subject": "s",
                         "body": "b"}, requested_by="system")
    appr.decide(item, True, decided_by="operator")
    reg = {"email_send": lambda p, _c: send_email(p, ctx)}
    assert appr.execute(item, reg)["status"] == "executed"
    receipt_id = op.db.execute(
        "SELECT id FROM tool_receipts ORDER BY id DESC LIMIT 1"
    ).fetchone()["id"]
    import time
    completed = time.time() - 86400
    op.db.execute("UPDATE tool_receipts SET completed_at=? WHERE id=?",
                  (completed, receipt_id))
    op.db.commit()

    assert metrics.sync_send_evidence(ws, op) == 1

    synced = [e for e in ws.events
              if e.get("source_id") == f"kernel-receipt:{receipt_id}"]
    assert len(synced) == 1
    expected_day = datetime.datetime.utcfromtimestamp(completed).date()
    assert synced[0]["observed_at"] == expected_day.isoformat()
    assert synced[0]["fields"]["observed_time_basis"]["value"] == (
        "tool_receipt_completed_at")


def test_sync_send_evidence_invalid_future_receipt_time_uses_disclosed_fallback(
        tmp_path):
    op, vid, appr, book, ws, ctx, prop = _approved_exec_env(tmp_path)
    item = appr.request(vid, "email_send",
                        {"to_alias": "contact-001", "subject": "s",
                         "body": "b"}, requested_by="system")
    appr.decide(item, True, decided_by="operator")
    reg = {"email_send": lambda p, _c: send_email(p, ctx)}
    assert appr.execute(item, reg)["status"] == "executed"
    receipt_id = op.db.execute(
        "SELECT id FROM tool_receipts ORDER BY id DESC LIMIT 1"
    ).fetchone()["id"]
    import time
    future = time.time() + 2 * 86400
    op.db.execute(
        "UPDATE tool_receipts SET started_at=?, completed_at=? WHERE id=?",
        (future, future, receipt_id))
    op.db.commit()

    assert metrics.sync_send_evidence(ws, op) == 1

    synced = [e for e in ws.events
              if e.get("source_id") == f"kernel-receipt:{receipt_id}"]
    from ops.inbound import today
    assert synced[0]["observed_at"] == today()
    basis = synced[0]["fields"]["observed_time_basis"]
    assert basis["value"] == "sync_date_fallback_invalid_receipt_timestamp"
    assert basis["basis"] == "inferred"


def test_metric_registry_rejects_malformed_stop_after(tmp_path):
    spec = _registry("p")
    spec[0]["stop_after"] = "not-a-date"
    path = tmp_path / "metrics.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    with pytest.raises(ValueError, match="stop_after"):
        metrics.load_registry(str(path))


def test_sync_send_evidence_scopes_to_ledger_venture(tmp_path):
    op, vid, appr, book, ws, ctx, prop = _approved_exec_env(tmp_path)
    book.add("v", "other@x.com", "inbound_optin")
    other_vid = op.create_venture("other")
    reg = {"email_send": lambda p, _c: send_email(p, ctx)}

    for item_vid, alias in ((vid, "contact-001"),
                            (other_vid, "contact-002")):
        item = appr.request(item_vid, "email_send",
                            {"to_alias": alias, "subject": "s",
                             "body": "b"}, requested_by="system")
        appr.decide(item, True, decided_by="operator")
        assert appr.execute(item, reg)["status"] == "executed"

    assert metrics.sync_send_evidence(ws, op) == 1
    synced = [e for e in ws.events
              if e.get("source_id", "").startswith("kernel-receipt:")]
    assert [e["fields"]["to_alias"]["value"] for e in synced] == [
        "contact-001"]


def test_sync_send_evidence_excludes_mailbox_selftest(tmp_path):
    """Operational self-test receipts prove mailbox plumbing only; they
    must never enter the customer-validation denominator when a later
    approval execution syncs venture send evidence."""
    op, vid, appr, book, ws, ctx, prop = _approved_exec_env(tmp_path)
    reg = {"email_send": lambda p, _c: {
        "status": "completed", "dry_run": False, "sent": True,
        "to_alias": p["to_alias"]}}
    for alias, template in (("contact-001", "warm-research-v2"),
                            ("selftest-001", "mailbox-self-test-v1")):
        item = appr.request(
            vid, "email_send",
            {"to_alias": alias, "subject": "s", "body": "b",
             "template_id": template,
             "auto_submitted": ("auto-generated" if "selftest" in template
                                else None)},
            requested_by="system")
        appr.decide(item, True, decided_by="operator")
        assert appr.execute(item, reg)["status"] == "executed"

    assert metrics.sync_send_evidence(ws, op) == 1
    synced = [e for e in ws.events
              if e.get("source_id", "").startswith("kernel-receipt:")]
    assert [e["fields"]["to_alias"]["value"] for e in synced] == [
        "contact-001"]


def test_no_receipt_without_approval(tmp_path):
    op, vid, appr, book, ws, ctx, prop = _approved_exec_env(tmp_path)
    item = appr.request(vid, "email_send",
                        {"to_alias": "contact-001", "subject": "s",
                         "body": "b"}, requested_by="system")
    reg = {"email_send": lambda p, _c: send_email(p, ctx)}
    with pytest.raises(PermissionError):
        appr.execute(item, reg)          # pending, not approved
    # tamper with the stored payload after approval
    appr.decide(item, True, decided_by="operator")
    op.db.execute("UPDATE pending_items SET payload_json=? WHERE id=?",
                  (json.dumps({"to_alias": "contact-001",
                               "subject": "EVIL", "body": "b"}),
                   item))
    op.db.commit()
    with pytest.raises(PermissionError, match="diverged"):
        appr.execute(item, reg)


def test_tick_cards(tmp_path):
    ws, ev, prop = _ws(tmp_path)
    view = load(str(tmp_path / "v.jsonl"))
    ctx = {"ledger": view, "registry": _registry(prop["id"]),
           "today": TODAY,
           "contacts": {"eligible": 3},
           "pending": [{"id": 9}]}
    out = founder_tick.tick(ctx)
    kinds = [c["kind"] for c in out["cards"]]
    assert "review_experiment" in kinds       # drafted proposal
    assert "operator_decision" in kinds       # pending approval
    assert "begin_outreach" in kinds          # no sends, contacts exist
    # approve -> continue_experiment (underpowered)
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)
    out = founder_tick.tick({**ctx,
                             "ledger": load(str(tmp_path / "v.jsonl"))})
    assert "continue_experiment" in [c["kind"] for c in out["cards"]]
    # 2 opt-outs -> pause_sends at priority 0
    for i in range(2):
        ws.add_evidence(f"Opt-out {i}", f"m:{i}", TODAY, TODAY,
                        basis="observed",
                        fields={"reply_class": {
                            "value": "opt_out", "basis": "observed",
                            "known_at": TODAY, "source_id": f"m:{i}"}})
    out = founder_tick.tick({**ctx,
                             "ledger": load(str(tmp_path / "v.jsonl"))})
    assert out["cards"][0]["kind"] == "pause_sends"


def test_tick_lifecycle_card(tmp_path):
    ws, ev, prop = _ws(tmp_path)
    view = load(str(tmp_path / "v.jsonl"))
    ctx = {"ledger": view, "registry": [],
           "lifecycle": {"position": "validate",
                         "next_step": "validate exit gate: g",
                         "skipped_stages": []}}
    cards = founder_tick.tick(ctx)["cards"]
    lc = [c for c in cards if c["kind"] == "advance_lifecycle"]
    assert lc and lc[0]["position"] == "validate"
    assert "validate exit gate" in lc[0]["detail"]
    cards2 = founder_tick.tick({"ledger": view, "registry": []})["cards"]
    assert not [c for c in cards2 if c["kind"] == "advance_lifecycle"]


def test_tick_iterate_or_pivot_and_design_partner(tmp_path):
    ws, ev, prop = _ws(tmp_path)
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)
    ws.record_result(prop["id"], 0.0, source_id="close", 
                     observed_at=TODAY, known_at=TODAY)
    out = founder_tick.tick({
        "ledger": load(str(tmp_path / "v.jsonl")),
        "registry": _registry(prop["id"]), "today": TODAY})
    assert "iterate_or_pivot" in [c["kind"] for c in out["cards"]]


def test_registry_requires_denominator_caveat(tmp_path):
    spec = {"id": "signup_rate", "proposal_id": "p",
            "numerator": {"field": "waitlist_signup", "value": True},
            "denominator": None, "min_n": 1, "stop_after": STOP}
    path = tmp_path / "v-metrics.json"
    path.write_text(json.dumps([spec]), encoding="utf-8")
    with pytest.raises(ValueError, match="denominator"):
        metrics.load_registry(str(path))
    spec["denominator_caveat"] = "count only"
    path.write_text(json.dumps([spec]), encoding="utf-8")
    assert metrics.load_registry(str(path))[0]["id"] == "signup_rate"


def _alias_ev(ws, src, fields):
    return ws.add_evidence("x", src, TODAY, TODAY,
                           basis="reported_by_source", fields=fields)


def _f(value, src):
    return {"value": value, "basis": "observed",
            "known_at": TODAY, "source_id": src}


def test_join_on_excludes_orphan_numerator(tmp_path):
    """join_on declares the numerator event must share a field value
    with a denominator event -- a 'reply' from an alias that was never
    sent cannot inflate k (same class fixed in venture_metric_close)."""
    ws, ev, prop = _ws(tmp_path)
    for i in range(3):
        _alias_ev(ws, f"r:{i}", {
            "send_completed": _f("sent", f"r:{i}"),
            "to_alias": _f(f"contact-{i}", f"r:{i}")})
    for i in (0, 1):
        _alias_ev(ws, f"m:{i}", {
            "reply_class": _f("human", f"m:{i}"),
            "to_alias": _f(f"contact-{i}", f"m:{i}")})
    orphan = _alias_ev(ws, "m:9", {
        "reply_class": _f("human", "m:9"),
        "to_alias": _f("contact-9", "m:9")})

    spec = dict(_registry(prop["id"])[0])
    plain = metrics.compute(ws.events, spec)
    assert plain["k"] == 3 and plain["n"] == 3  # undeclared: unchanged

    spec["join_on"] = "to_alias"
    comp = metrics.compute(ws.events, spec)
    assert comp["k"] == 2 and comp["n"] == 3
    assert abs(comp["value"] - 2 / 3) < 1e-9
    assert comp["orphaned_numerator"] == [orphan["id"]]

    # a numerator event missing the join field cannot be verified
    bare = _alias_ev(ws, "m:10", {"reply_class": _f("human", "m:10")})
    comp2 = metrics.compute(ws.events, spec)
    assert comp2["k"] == 2
    assert bare["id"] in comp2["orphaned_numerator"]
