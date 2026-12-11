"""validation-sprint-v1: the operator's validation decision inputs are
counted conservatively from real send receipts + coded reply evidence."""

import json
from datetime import date

from aean.memory import VentureWorkspace
from ops.validation_sprint import applies, format_text, load_report, report


def _entry(value, basis="observed", source_id="src"):
    return {"value": value, "basis": basis, "known_at": "2026-11-01",
            "source_id": source_id}


def _evidence(eid, fields, observed_at="2026-11-01", source_id=None):
    return {"kind": "evidence", "id": eid,
            "source_id": source_id or eid,
            "observed_at": observed_at,
            "known_at": observed_at,
            "basis": "reported_by_source",
            "fields": {k: _entry(v, source_id=source_id or eid)
                       if not isinstance(v, dict) else v
                       for k, v in fields.items()}}


def _send(alias, eid=None, status="sent", day="2026-11-01"):
    return _evidence(eid or f"send-{alias}", {
        "send_completed": status, "to_alias": alias}, observed_at=day,
        source_id=f"kernel-receipt:{alias}")


def _reply(alias, eid=None, day="2026-11-02", **kw):
    fields = {"reply_class": "human", "to_alias": alias,
              "problem_confirmed": kw.pop("problem", "unclear"),
              "pilot_optin": kw.pop("pilot", "unclear"),
              "interview_completed": kw.pop("interview", "unclear"),
              "commitment_type": kw.pop("commitment", "unclear")}
    fields.update(kw)
    return _evidence(eid or f"reply-{alias}", fields, observed_at=day)


def test_empty_history_is_not_started_and_read_only():
    doc = report([], today="2026-11-15")
    assert doc["counts"]["contacted_aliases"] == 0
    assert doc["decision_rule"]["recommendation"] == "not_started"
    assert doc["mutates"] is False and doc["authorizes"] is False
    assert doc["payment_recorded"] is False


def test_dry_run_and_unknown_sends_never_count_as_contacted():
    doc = report([
        _send("c01", status="dry_run"),
        _send("c02", status="unknown"),
    ], today="2026-11-02")
    assert doc["counts"]["contacted_aliases"] == 0
    assert doc["counts"]["send_events"] == {
        "sent": 0, "dry_run": 1, "unknown": 1}
    assert doc["decision_rule"]["recommendation"] == "not_started"


def test_pre_horizon_counts_coded_reply_and_stays_collecting():
    doc = report([
        _send("c01"),
        _reply("c01", problem=True, interview=True,
               pilot=False, commitment="verbal_interest",
               workaround="manual spreadsheets", cost_time="two weekends"),
    ], today="2026-11-10")
    c = doc["counts"]
    assert c["contacted_aliases"] == 1
    assert c["replied_aliases"] == 1
    assert c["interviews_completed"] == 1
    assert c["problem_confirming_interviews"] == 1
    assert c["problem_interviews_with_cost_or_workaround"] == 1
    assert c["verbal_interest_only"] == 1
    assert doc["horizon"]["due"] is False
    assert doc["decision_rule"]["recommendation"] == "collecting_evidence"
    assert "collecting_evidence" in format_text(doc)


def test_day_horizon_triggers_weak_access_first_without_inventing_demand():
    doc = report([_send("c01", day="2026-11-01")], today="2026-11-20")
    rule = doc["decision_rule"]
    assert doc["horizon"]["due"] is True
    assert doc["horizon"]["days_since_first_sent"] == 19
    assert rule["triggered_stop_screens"] == [
        "weak_access_or_weak_pain", "wrong_problem", "no_demand"]
    assert rule["recommendation"] == "stop_or_change_segment"


def test_continue_signal_requires_three_problem_interviews_and_commitment():
    events = []
    for i in (1, 2, 3):
        alias = f"c{i:02d}"
        events.append(_send(alias, day="2026-11-01"))
        events.append(_reply(
            alias, day="2026-11-03", problem=True, interview=True,
            pilot=i == 1,
            commitment="payment_commitment" if i == 1 else "none",
            commitment_amount=29.0 if i == 1 else None,
            commitment_currency="USD" if i == 1 else None))
    doc = report(events, today="2026-11-20")
    c = doc["counts"]
    assert c["problem_confirming_interviews"] == 3
    assert c["strong_commitments_after_problem_confirm"] == 1
    assert doc["reported_commitment_totals"] == {"USD": 29.0}
    assert doc["decision_rule"]["continue_signal_met"] is True
    assert doc["decision_rule"]["recommendation"] == (
        "continue_signal_only_not_product_market_fit")
    assert doc["payment_recorded"] is False
    assert doc["financial_receipt"] is False


def test_superseded_reply_is_replaced_by_correction_not_double_counted():
    old = _reply("c01", eid="old-reply", problem=False,
                 interview=True, commitment="none")
    correction = _reply("c01", eid="new-reply", problem=True,
                        interview=True, commitment="none",
                        supersedes={"value": "old-reply", "basis": "observed",
                                    "known_at": "2026-11-04",
                                    "source_id": "correction"})
    doc = report([_send("c01"), old, correction], today="2026-11-04")
    assert doc["counts"]["replied_aliases"] == 1
    assert doc["counts"]["problem_confirming_interviews"] == 1
    assert doc["input_quality"]["superseded_evidence_ids"] == 1
    assert doc["input_quality"]["ambiguous_reply_aliases"] == []


def test_multiple_active_replies_use_latest_coded_and_report_ambiguity():
    first = _reply("c01", eid="r1", day="2026-11-02", problem=False,
                   interview=True)
    second = _reply("c01", eid="r2", day="2026-11-03", problem=True,
                    interview=True)
    doc = report([_send("c01"), first, second], today="2026-11-04")
    row = doc["contacts"][0]
    assert row["reply_evidence_id"] == "r2"
    assert doc["counts"]["problem_confirming_interviews"] == 1
    assert doc["input_quality"]["ambiguous_reply_aliases"] == ["c01"]


def test_uncoded_and_unclear_replies_are_visible_not_silent_zeroes():
    uncoded = _evidence("raw-reply", {
        "reply_class": "human", "to_alias": "c01"})
    doc = report([_send("c01"), uncoded], today="2026-11-04")
    c = doc["counts"]
    assert c["replied_aliases"] == 1
    assert c["uncoded_replies"] == 1
    assert c["interviews_completed"] == 0
    assert doc["input_quality"]["unclear_counts"]["commitment_type"] == 1
    assert "uncoded" in format_text(doc)


def test_reply_without_send_is_excluded_from_funnel_and_flagged():
    doc = report([
        _send("c01"),
        _reply("c01", problem=True, interview=True),
        _reply("c99", problem=True, interview=True),
    ], today="2026-11-04")
    assert doc["counts"]["contacted_aliases"] == 1
    assert doc["counts"]["problem_confirming_interviews"] == 1
    assert doc["input_quality"]["reply_without_send_aliases"] == ["c99"]


def test_aliasless_send_and_reply_rows_are_reported_not_silently_dropped():
    send = _evidence("send-no-alias", {"send_completed": "sent"})
    reply = _evidence("reply-no-alias", {"reply_class": "human"})
    doc = report([send, reply], today="2026-11-04")
    iq = doc["input_quality"]
    assert iq["ignored_send_evidence_ids"] == ["send-no-alias"]
    assert iq["ignored_reply_evidence_ids"] == ["reply-no-alias"]
    assert doc["counts"]["contacted_aliases"] == 0


def test_load_report_surfaces_broken_chain_without_counting_rows(tmp_path):
    path = tmp_path / "v.jsonl"
    rows = [{"kind": "venture", "id": "g", "venture_id": "v"}, _send("c01")]
    path.write_text("".join(json.dumps(r) + "\n" for r in rows),
                    encoding="utf-8")
    doc = load_report(str(tmp_path), "v", today="2026-11-04")
    assert doc["trusted"] is False
    assert doc["ledger"]["ok"] is False
    assert doc["ledger"]["chain_ok"] is False
    assert doc["ledger"]["semantic_ok"] is False
    assert doc["counts"]["contacted_aliases"] == 0
    assert doc["decision_rule"]["recommendation"] == \
        "ledger_repair_required"
    assert "ledger untrusted" in format_text(doc)


def test_load_report_hash_valid_semantic_failure_does_not_count(tmp_path):
    path = tmp_path / "v.jsonl"
    ws = VentureWorkspace(str(path), "v", business_type="svc")
    today = date.today().isoformat()
    ws._append("result", proposal_id="missing", metric_value=1.0,
               source_id="bad", observed_at=today, known_at=today)

    doc = load_report(str(tmp_path), "v", today="2026-11-04")
    assert doc["trusted"] is False
    assert doc["ledger"]["chain_ok"] is True
    assert doc["ledger"]["semantic_ok"] is False
    assert doc["ledger"]["verification_error"]
    assert doc["decision_rule"]["recommendation"] == \
        "ledger_repair_required"


def test_malformed_or_idless_rows_do_not_count_or_crash():
    malformed = {"kind": "evidence", "id": "bad-fields", "fields": []}
    idless = _send("c01", eid=None)
    idless.pop("id")
    doc = report([malformed, idless], today="2026-11-04")
    assert doc["counts"]["contacted_aliases"] == 0
    assert doc["counts"]["send_events"] == {
        "sent": 0, "dry_run": 0, "unknown": 0}
    assert doc["input_quality"]["ignored_send_evidence_ids"] == []


def test_applies_only_to_validation_outreach_registries():
    validation = [{"numerator": {"field": "reply_class", "value": "human"},
                   "denominator": {"field": "send_completed",
                                   "value": "sent"}}]
    unrelated = [{"numerator": {"field": "signup_rate", "value": True},
                  "denominator": None}]
    assert applies(validation) is True
    assert applies(unrelated) is False
    assert applies([]) is False and applies(None) is False


def test_uncoded_active_reply_is_not_hidden_by_an_earlier_coded_row():
    coded = _reply("c01", eid="coded-r1", day="2026-11-02",
                   problem=True, interview=True)
    uncoded = _evidence("raw-r2", {
        "reply_class": "human", "to_alias": "c01"},
        observed_at="2026-11-03")
    doc = report([_send("c01"), coded, uncoded], today="2026-11-04")
    assert doc["counts"]["replied_aliases"] == 1
    assert doc["counts"]["uncoded_replies"] == 1
    assert doc["input_quality"]["uncoded_reply_aliases"] == ["c01"]
    assert doc["contacts"][0]["uncoded_reply_rows"] == 1
    assert doc["contacts"][0]["uncoded_reply_evidence_ids"] == ["raw-r2"]


def test_hard_bounce_is_not_counted_as_contacted_but_send_receipt_stays_visible():
    bounce = _evidence("bounce-c01", {
        "reply_class": "bounce", "to_alias": "c01"},
        observed_at="2026-11-02")
    doc = report([
        _send("c01", day="2026-11-01"),
        _send("c02", day="2026-11-03"),
        bounce,
    ], today="2026-11-04")
    c = doc["counts"]
    assert c["send_receipt_aliases"] == 2
    assert c["hard_bounce_aliases"] == 1
    assert c["contacted_aliases"] == 1
    rows = {r["alias"]: r for r in doc["contacts"]}
    assert rows["c01"]["send_receipt"] is True
    assert rows["c01"]["bounced"] is True
    assert rows["c01"]["contacted"] is False
    assert rows["c02"]["contacted"] is True
    assert doc["horizon"]["first_sent"] == "2026-11-03"
    assert "1 hard bounce" in format_text(doc)


def test_bounce_without_send_is_input_quality_not_funnel_evidence():
    bounce = _evidence("bounce-c99", {
        "reply_class": "bounce", "to_alias": "c99"})
    doc = report([bounce], today="2026-11-04")
    assert doc["counts"]["hard_bounce_aliases"] == 0
    assert doc["counts"]["contacted_aliases"] == 0
    assert doc["input_quality"]["bounce_without_send_aliases"] == ["c99"]


def test_momentum_reports_accumulation_facts_without_verdict():
    """The funnel is a snapshot; the operator also needs to know whether
    evidence is accumulating or the pipeline has gone quiet. Momentum is
    reconstructed from append-only ledger dates — facts only, since no
    new ledger evidence is not proof that nothing happened."""
    doc = report([
        _send("c1", day="2026-11-01"),
        _send("c2", day="2026-11-05"),
        _reply("c1", day="2026-11-04"),
    ], today="2026-11-10")
    m = doc["momentum"]
    assert m["first_evidence_day"] == "2026-11-01"
    assert m["last_evidence_day"] == "2026-11-05"
    assert m["days_since_last_evidence"] == 5
    assert m["sends_last_7d"] >= 1
    assert m["as_of"] == "2026-11-10"
    assert "not proof" in m["note"]


def test_momentum_empty_history_is_honest():
    doc = report([], today="2026-11-15")
    m = doc["momentum"]
    assert m["first_evidence_day"] is None
    assert m["days_since_last_evidence"] is None


def test_inbox_coverage_distinguishes_measured_silence_from_unmeasured():
    """0 replies means nothing if nobody looked at the mailbox. Inbound
    evidence (a bounce or a reply) is proof the mailbox was inspected
    up to that day — so coverage separates measured silence (real
    signal) from an unmeasured window (noise)."""
    bounce = _evidence("b-c1", {"reply_class": "bounce",
                                "to_alias": "c1"},
                       observed_at="2026-11-05")
    doc = report([
        _send("c1", day="2026-11-01"),
        _send("c2", day="2026-11-02"),
        bounce,
    ], today="2026-11-10")
    cov = doc["inbox_coverage"]
    assert cov["last_inbound_evidence_day"] == "2026-11-05"
    assert cov["days_since_inbound_evidence"] == 5
    assert "measured" in cov["note"] or "unmeasured" in cov["note"]


def test_inbox_coverage_never_inspected_is_honest():
    doc = report([_send("c1", day="2026-11-01")], today="2026-11-10")
    cov = doc["inbox_coverage"]
    assert cov["last_inbound_evidence_day"] is None
    assert cov["days_since_inbound_evidence"] is None


def test_main_rejects_invalid_venture_id_and_today():
    import pytest
    from scripts import validation_sprint
    with pytest.raises(SystemExit):
        validation_sprint.main(["--venture", "../escape"])
    with pytest.raises(SystemExit):
        validation_sprint.main(["--venture", "v1", "--today", "13/40/2026"])
