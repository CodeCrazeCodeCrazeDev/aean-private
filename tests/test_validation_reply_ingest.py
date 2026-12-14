"""validation-reply-ingest-v1: operator-coded, alias-only, correction-safe."""
import json
from datetime import date
from pathlib import Path

import pytest

from aean.memory import VentureWorkspace
from ops import metrics
from scripts.ingest_validation_replies import (
    ReplyInputError, ingest, main, parse_replies)

TODAY = date.today().isoformat()


def _workspace(tmp_path):
    return VentureWorkspace(str(tmp_path / "aean-beta.jsonl"),
                            "aean-beta", business_type="svc")


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return str(path)


def _send(ws, alias, n, day=TODAY):
    src = f"send-{alias}"
    return ws.add_evidence(f"send to {alias}", src, day, day,
                           basis="observed",
                           fields={
                               "send_completed": {
                                   "value": "sent", "basis": "observed",
                                   "known_at": day, "source_id": src},
                               "to_alias": {
                                   "value": alias, "basis": "observed",
                                   "known_at": day, "source_id": src}})


def test_parse_operator_codings_and_optional_table_fields(tmp_path):
    private = tmp_path / "private"
    path = _write(private / "replies.txt",
                  "r1 | repeated costly validation workflow | contact=c01 "
                  "| problem=yes | pilot=no | interview=yes "
                  "| commitment=verbal_interest | workaround=manual spreadsheets "
                  "| cost_time=two weekends | notes=deidentified note\n")
    rows = parse_replies(path)
    assert len(rows) == 1
    row = rows[0]
    assert row["problem_confirmed"] is True
    assert row["pilot_optin"] is False
    assert row["interview_completed"] is True
    assert row["commitment_type"] == "verbal_interest"
    assert row["workaround"] == "manual spreadsheets"


@pytest.mark.parametrize("line", [
    "r1 | write me at person@example.com | contact=c01",
    "r1 | call 555-123-4567 please | contact=c01",
    "r1 | summary | contact=person@example.com",
    "r1 | summary | contact=c01 | problem=maybe",
    "r1 | summary | contact=c01 | commitment=paid_in_full",
    "r1 | summary | contact=c01 | amount=29",
    "bad source | summary | contact=c01",
])
def test_parse_rejects_private_or_invalid_rows(tmp_path, line):
    path = _write(tmp_path / "private" / "replies.txt", line + "\n")
    with pytest.raises(ReplyInputError):
        parse_replies(path)


def test_ingest_appends_registry_compatible_evidence(tmp_path):
    ws = _workspace(tmp_path)
    _send(ws, "c01", 1)
    _send(ws, "c02", 2)
    replies = [
        {"source_id": "r1", "summary": "costly repeated workflow",
         "contact_alias": "c01", "problem_confirmed": True,
         "pilot_optin": False, "interview_completed": True,
         "commitment_type": "verbal_interest", "amount": None,
         "currency": None, "workaround": "spreadsheet",
         "cost_time": "two weekends", "notes": ""},
        {"source_id": "r2", "summary": "not a repeated problem",
         "contact_alias": "c02", "problem_confirmed": False,
         "pilot_optin": True, "interview_completed": False,
         "commitment_type": "payment_commitment", "amount": 29.0,
         "currency": "USD", "workaround": "", "cost_time": "",
         "notes": "deidentified"},
    ]
    out = ingest(ws, replies, TODAY, TODAY)
    assert len(out["appended"]) == 2 and not out["skipped"]
    assert out["payment_recorded"] is False
    ev = [e for e in ws.events if e.get("kind") == "evidence"
          and e.get("source_id") == "r2"][0]
    fields = ev["fields"]
    assert fields["reply_class"]["value"] == "human"
    assert fields["problem_confirmed"]["basis"] == "inferred"
    assert fields["commitment_amount"]["value"] == 29.0
    assert fields["commitment_currency"]["value"] == "USD"

    specs = {
        "reply_rate": {"field": "reply_class", "value": "human"},
        "problem_confirm_rate": {"field": "problem_confirmed", "value": True},
        "pilot_optin_rate": {"field": "pilot_optin", "value": True},
    }
    for metric, numerator in specs.items():
        comp = metrics.compute(ws.events, {
            "id": metric, "proposal_id": "p", "numerator": numerator,
            "denominator": {"field": "send_completed", "value": "sent"}
            if metric == "reply_rate" else
            {"field": "reply_class", "value": "human"}})
        assert comp["n"] == 2
        assert comp["k"] == (2 if metric == "reply_rate" else 1)


def test_row_observed_date_overrides_batch_observed_date(tmp_path):
    ws = _workspace(tmp_path)
    _send(ws, "c01", 1, day="2026-11-30")
    row = {"source_id": "r1", "summary": "deidentified reply",
           "contact_alias": "c01", "problem_confirmed": True,
           "pilot_optin": False, "interview_completed": True,
           "commitment_type": "none", "amount": None, "currency": None,
           "workaround": "", "cost_time": "", "notes": "",
           "observed_at": "2026-12-01"}
    out = ingest(ws, [row], TODAY, TODAY)
    assert len(out["appended"]) == 1
    ev = [e for e in ws.events if e.get("kind") == "evidence"
          and e.get("source_id") == "r1"][0]
    assert ev["observed_at"] == "2026-12-01"
    assert ev["fields"]["observed_time_basis"]["value"] == (
        "row_observed_at")


def test_parse_row_observed_date(tmp_path):
    path = _write(tmp_path / "private" / "replies.txt",
                  "r1 | deidentified summary | contact=c01 "
                  "| observed_at=2026-12-01\n")
    row = parse_replies(path)[0]
    assert row["observed_at"] == "2026-12-01"
    bad = _write(tmp_path / "private" / "bad.txt",
                 "r1 | deidentified summary | contact=c01 "
                 "| observed_at=not-a-date\n")
    with pytest.raises(ReplyInputError, match="observed_at"):
        parse_replies(bad)


def test_invalid_row_observed_date_fails_before_any_append(tmp_path):
    ws = _workspace(tmp_path)
    _send(ws, "c01", 1)
    _send(ws, "c02", 2)
    base = {"source_id": "r1", "summary": "deidentified reply",
            "contact_alias": "c01", "problem_confirmed": True,
            "pilot_optin": False, "interview_completed": True,
            "commitment_type": "none", "amount": None, "currency": None,
            "workaround": "", "cost_time": "", "notes": "",
            "observed_at": "2026-12-01"}
    bad = dict(base, source_id="r2", contact_alias="c02",
               observed_at="2026-12-03")
    before = len(ws.events)
    with pytest.raises(ReplyInputError, match="observed_at"):
        ingest(ws, [base, bad], "2026-12-01", "2026-12-02")
    assert len(ws.events) == before


def test_reply_observed_before_first_send_fails_before_any_append(tmp_path):
    ws = _workspace(tmp_path)
    _send(ws, "c01", 1, day="2026-12-10")
    row = {"source_id": "r1", "summary": "deidentified reply",
           "contact_alias": "c01", "problem_confirmed": True,
           "pilot_optin": False, "interview_completed": True,
           "commitment_type": "none", "amount": None, "currency": None,
           "workaround": "", "cost_time": "", "notes": "",
           "observed_at": "2026-12-09"}
    before = len(ws.events)
    with pytest.raises(ReplyInputError, match="precede"):
        ingest(ws, [row], TODAY, TODAY)
    assert len(ws.events) == before


def test_superseded_send_does_not_qualify_reply_alias(tmp_path):
    ws = _workspace(tmp_path)
    send = _send(ws, "c01", 1)
    ws.add_evidence("send correction", "send-c01-correction", TODAY, TODAY,
                    basis="reported_by_source",
                    fields={"supersedes": {
                        "value": send["id"], "basis": "reported_by_source",
                        "known_at": TODAY,
                        "source_id": "send-c01-correction"}})
    row = {"source_id": "r1", "summary": "deidentified reply",
           "contact_alias": "c01", "problem_confirmed": True,
           "pilot_optin": False, "interview_completed": True,
           "commitment_type": "none", "amount": None, "currency": None,
           "workaround": "", "cost_time": "", "notes": ""}
    out = ingest(ws, [row], TODAY, TODAY)
    assert out["appended"] == []
    assert "send_completed" in out["skipped"][0]["reason"]


def test_multiple_active_reply_rows_fail_closed_for_correction(tmp_path):
    ws = _workspace(tmp_path)
    _send(ws, "c01", 1)
    for source in ("old-r1", "old-r2"):
        ws.add_evidence("existing reply", source, TODAY, TODAY,
                        basis="reported_by_source",
                        fields={
                            "reply_class": {
                                "value": "human",
                                "basis": "reported_by_source",
                                "known_at": TODAY, "source_id": source},
                            "to_alias": {
                                "value": "c01", "basis": "observed",
                                "known_at": TODAY, "source_id": source}})
    row = {"source_id": "r1", "summary": "corrected coding",
           "contact_alias": "c01", "problem_confirmed": False,
           "pilot_optin": False, "interview_completed": True,
           "commitment_type": "none", "amount": None, "currency": None,
           "workaround": "", "cost_time": "", "notes": ""}
    before = len(ws.events)
    out = ingest(ws, [row], TODAY, TODAY, correct=True)
    assert out["appended"] == []
    assert "multiple active" in out["skipped"][0]["reason"]
    assert len(ws.events) == before


def test_ingest_requires_a_real_send_for_the_coded_alias(tmp_path):
    ws = _workspace(tmp_path)
    _send(ws, "c01", 1)
    ws.add_evidence("rehearsal send to c02", "send-c02", TODAY, TODAY,
                    basis="observed",
                    fields={
                        "send_completed": {
                            "value": "dry_run", "basis": "observed",
                            "known_at": TODAY, "source_id": "send-c02"},
                        "to_alias": {
                            "value": "c02", "basis": "observed",
                            "known_at": TODAY, "source_id": "send-c02"}})
    row = {"source_id": "r1", "summary": "deidentified reply",
           "contact_alias": "c02", "problem_confirmed": True,
           "pilot_optin": False, "interview_completed": True,
           "commitment_type": "none", "amount": None, "currency": None,
           "workaround": "", "cost_time": "", "notes": ""}
    out = ingest(ws, [row], TODAY, TODAY)
    assert out["appended"] == []
    assert out["skipped"][0]["contact_alias"] == "c02"
    assert "send_completed" in out["skipped"][0]["reason"]
    assert len(ws.events) == 3


def test_correction_supersedes_prior_coding_without_double_counting(tmp_path):
    ws = _workspace(tmp_path)
    _send(ws, "c01", 1)
    base = {"source_id": "r1", "summary": "initial coding",
            "contact_alias": "c01", "problem_confirmed": True,
            "pilot_optin": False, "interview_completed": True,
            "commitment_type": "verbal_interest", "amount": None,
            "currency": None, "workaround": "", "cost_time": "",
            "notes": ""}
    out = ingest(ws, [dict(base)], TODAY, TODAY)
    first_id = out["appended"][0]["id"]
    correction = dict(base, source_id="r1-correction",
                      summary="corrected coding",
                      problem_confirmed=False)
    out = ingest(ws, [correction], TODAY, TODAY, correct=False)
    assert len(ws.events) == 3 and out["skipped"]

    out = ingest(ws, [correction], TODAY, TODAY, correct=True)
    assert len(out["appended"]) == 1
    correction_id = out["appended"][0]["id"]
    assert out["appended"][0]["supersedes"] == first_id
    comp = metrics.compute(ws.events, {
        "id": "problem_confirm_rate", "proposal_id": "p",
        "numerator": {"field": "problem_confirmed", "value": True},
        "denominator": {"field": "reply_class", "value": "human"}})
    assert comp["n"] == 1 and comp["k"] == 0
    denom_comp = metrics.compute(ws.events, {
        "id": "reply_rate", "proposal_id": "p",
        "numerator": {"field": "reply_class", "value": "human"},
        "denominator": {"field": "reply_class", "value": "human"}})
    assert denom_comp["matched_evidence"] == [correction_id]
    reloaded = VentureWorkspace(str(tmp_path / "aean-beta.jsonl"),
                                "aean-beta")
    assert len(reloaded.events) == len(ws.events)


def test_cli_dry_run_and_private_input_guard(tmp_path, capsys):
    private = tmp_path / "private"
    ventures = tmp_path / "ventures"
    ventures.mkdir()
    _write(private / "replies.txt",
           "r1 | deidentified summary | contact=c01 | problem=yes\n")
    ws = VentureWorkspace(str(ventures / "aean-beta.jsonl"),
                          "aean-beta", business_type="svc")
    _send(ws, "c01", 1)
    registry_src = (Path(__file__).resolve().parents[1] /
                    "data" / "ventures" / "aean-beta-metrics.json")
    (ventures / "aean-beta-metrics.json").write_text(
        registry_src.read_text(encoding="utf-8"), encoding="utf-8")
    assert len(ws.events) == 2
    rc = main(["--venture", "aean-beta", "--dir", str(ventures),
               "--private-dir", str(private),
               "--replies", str(private / "replies.txt"),
               "--observed-at", TODAY, "--known-at", TODAY,
               "--dry-run"])
    assert rc == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["protocol_id"] == "validation-reply-ingest-v1"
    assert doc["mutates_ledger"] is False
    assert doc["preview_events_are_hypothetical"] is True
    assert doc["pack_rows"][0].startswith("| c01 | yes |")
    preview = {m["id"]: m for m in doc["metric_preview"]}
    assert preview["reply_rate"]["value"] == 1.0
    assert preview["problem_confirm_rate"]["k"] == 1
    reloaded = VentureWorkspace(str(ventures / "aean-beta.jsonl"),
                                "aean-beta")
    assert len(reloaded.events) == 2

    outside = _write(tmp_path / "outside.txt",
                     "r2 | deidentified summary | contact=c02\n")
    rc = main(["--venture", "aean-beta", "--dir", str(ventures),
               "--private-dir", str(private), "--replies", outside])
    assert rc == 2
    assert "private" in json.loads(capsys.readouterr().out)["error"]


def test_committed_aean_beta_registry_selectors_match_ingested_fields(tmp_path):
    ws = _workspace(tmp_path)
    _send(ws, "c01", 1)
    ingest(ws, [{"source_id": "r1", "summary": "costly repeated workflow",
                 "contact_alias": "c01", "problem_confirmed": True,
                 "pilot_optin": True, "interview_completed": True,
                 "commitment_type": "scheduled_paid_start", "amount": 29.0,
                 "currency": "USD", "workaround": "", "cost_time": "",
                 "notes": ""}], TODAY, TODAY)
    registry = (Path(__file__).resolve().parents[1] /
                "data" / "ventures" / "aean-beta-metrics.json")
    specs = {s["id"]: s for s in metrics.load_registry(str(registry))}
    assert metrics.compute(ws.events, specs["reply_rate"])["value"] == 1.0
    assert metrics.compute(ws.events, specs["problem_confirm_rate"])["k"] == 1
    assert metrics.compute(ws.events, specs["pilot_optin_rate"])["k"] == 1
