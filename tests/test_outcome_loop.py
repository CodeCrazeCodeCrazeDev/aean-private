"""outcome-loop-v1: typed attribution + reopen recommendations for the
preregistered-prediction -> approved-action -> realized-outcome loop.

The review is read-only; --apply records hash-chained reopen events.
Synthetic ledgers only -- nothing here touches a real venture file.
"""
import json
import os
import tempfile
from datetime import date, datetime, timezone
from unittest.mock import patch

import pytest

from aean.memory import VentureWorkspace
from scripts.outcome_loop import main as loop_main
from scripts.outcome_loop import run as loop_run

START = datetime(2024, 1, 3, tzinfo=timezone.utc).timestamp()
LATER = datetime(2024, 2, 3, tzinfo=timezone.utc).timestamp()


def _ws(tmp, name="w.jsonl"):
    os.makedirs(tmp, exist_ok=True)
    return VentureWorkspace(os.path.join(tmp, name), "v", "service")


def _evidence(ws, claim="reported pain", n=1):
    return [ws.add_evidence(claim, f"int-{i}", "2024-01-01",
                            "2024-01-02", "reported_by_source")["id"]
            for i in range(n)]


def _proposal(ws, ev_ids, predicted=0.4, metric="reply_rate",
              hypothesis="customers reply"):
    return ws.draft_experiment(
        hypothesis, metric, predicted, 0.0, "stop after 40 sends",
        ["do nothing"], ev_ids, what_would_change="rate below 0.05",
        failure_modes=["sample too small"], permissions_needed=[])


def _approved_closed(tmp, realized, predicted=0.4):
    with patch("aean.memory.time.time", return_value=START):
        ws = _ws(tmp)
        p = _proposal(ws, _evidence(ws), predicted=predicted)
        ws.review_experiment(p["id"], "op", approve=True,
                             approved_budget=0)
    with patch("aean.memory.time.time", return_value=LATER):
        r = ws.record_result(p["id"], realized, "log", "2024-02-01",
                             "2024-02-02")
    return ws, p, r


def test_lifecycle_states(tmp_path):
    with patch("aean.memory.time.time", return_value=START):
        ws = _ws(str(tmp_path))
        ev = _evidence(ws, n=3)
        p_draft = _proposal(ws, [ev[0]])
        p_pend = _proposal(ws, [ev[1]])
        ws.review_experiment(p_pend["id"], "op", approve=True,
                             approved_budget=0)
        p_rej = _proposal(ws, [ev[2]])
        ws.review_experiment(p_rej["id"], "op", approve=False)
    rev = ws.outcome_review(today=date(2024, 3, 1))
    states = {p["id"]: p["state"] for p in rev["proposals"]}
    assert states[p_draft["id"]] == "drafted"
    assert states[p_pend["id"]] == "approved_pending"
    assert states[p_rej["id"]] == "rejected"
    assert rev["awaiting_outcome"][0]["proposal_id"] == p_pend["id"]
    assert rev["awaiting_outcome"][0]["days_open"] > 0
    assert rev["reopen_recommendations"] == []


def test_bands_and_calibration(tmp_path):
    ws1, _, _ = _approved_closed(str(tmp_path / "a"), 0.38)   # err -0.02
    b1 = ws1.outcome_review()["proposals"][0]
    assert b1["band"] == "confirmed" and b1["error"] == -0.02
    ws2, _, _ = _approved_closed(str(tmp_path / "b"), 0.55)   # +0.15
    assert ws2.outcome_review()["proposals"][0]["band"] == "off_target"
    ws3, _, _ = _approved_closed(str(tmp_path / "c"), 0.10)   # -0.30
    r3 = ws3.outcome_review()
    assert r3["proposals"][0]["band"] == "miss"
    assert r3["proposals"][0]["days_to_result"] > 0
    assert r3["calibration"]["miss"] == 1
    assert r3["calibration"]["mean_signed_error"] == -0.3


def test_miss_recommends_reopen_linking_result(tmp_path):
    ws, p, r = _approved_closed(str(tmp_path), 0.05)
    (rec,) = ws.outcome_review()["reopen_recommendations"]
    assert rec["trigger"] == "prediction_miss"
    assert rec["proposal_id"] == p["id"]
    assert rec["outcome_id"] == r["id"]


def test_harm_outcome_recommends_reopen(tmp_path):
    with patch("aean.memory.time.time", return_value=START):
        ws = _ws(str(tmp_path))
        p = _proposal(ws, _evidence(ws))
        ws.review_experiment(p["id"], "op", approve=True,
                             approved_budget=0)
    with patch("aean.memory.time.time", return_value=LATER):
        out = ws.record_outcomes(p["id"], {"bookings": 2,
                                           "cancellations": 3},
                                 "log", "2024-02-01", "2024-02-02")
    (rec,) = ws.outcome_review()["reopen_recommendations"]
    assert rec["trigger"] == "harm_outcome:cancellation"
    assert rec["outcome_id"] == out["id"]


def test_reopen_on_result_event_and_cross_link_guard(tmp_path):
    ws, p, r = _approved_closed(str(tmp_path / "first"), 0.05)
    ev = ws.reopen_on_outcome(p["id"], r["id"],
                              trigger="prediction_miss")
    assert ev["kind"] == "reopen" and ev["outcome_id"] == r["id"]
    assert ws.is_reopened(p["id"])
    # a second review no longer recommends it
    assert ws.outcome_review()["reopen_recommendations"] == []
    # cannot link another proposal's outcome
    ws2, p2, r2 = _approved_closed(str(tmp_path / "other"), 0.05)
    with pytest.raises(ValueError):
        ws2.reopen_on_outcome(_proposal(ws2, _evidence(ws2))["id"],
                              r2["id"], trigger="x")


def test_apply_records_reopens(tmp_path):
    path = str(tmp_path / "w.jsonl")
    with patch("aean.memory.time.time", return_value=START):
        ws = _ws(str(tmp_path))
        p = _proposal(ws, _evidence(ws))
        ws.review_experiment(p["id"], "op", approve=True,
                             approved_budget=0)
    with patch("aean.memory.time.time", return_value=LATER):
        ws.record_result(p["id"], 0.05, "log", "2024-02-01",
                         "2024-02-02")

    class A:
        jsonl = path; db = None; confirm_tol = 0.10
        miss_tol = 0.25; apply = True; out = None
    rep = loop_run(A())
    assert len(rep["reopens_applied"]) == 1
    assert rep["recommendation"] == "operator_review"
    # ledger stays hash-consistent and the reopen persists on reload
    ws2 = VentureWorkspace(path, "v", "service")
    assert ws2.is_reopened(p["id"])
    assert ws2.events[-1]["kind"] == "reopen"


def test_premise_bases_and_corrected_premise(tmp_path):
    with patch("aean.memory.time.time", return_value=START):
        ws = _ws(str(tmp_path))
        ev1 = ws.add_evidence("pain", "int-1", "2024-01-01",
                              "2024-01-02", "observed")
        ev2 = ws.add_evidence("guess", "int-2", "2024-01-01",
                              "2024-01-02", "inferred")
        p = _proposal(ws, [ev1["id"], ev2["id"]])
        ws.correct_evidence(ev2["id"], "guess was wrong",
                            replacement_claim="revised")
        ws.review_experiment(p["id"], "op", approve=True,
                             approved_budget=0, acknowledge_stale=True)
    row = ws.outcome_review()["proposals"][0]
    assert row["premise_bases"] == {"observed": 1, "inferred": 1}
    assert row["corrected_premise"] is True


def test_falsifier_parsed_and_crossed(tmp_path):
    # "reply_rate below 0.05" is the real reply-time falsifier shape
    ws, p, r = _approved_closed(str(tmp_path / "f"), 0.04)
    row = ws.outcome_review()["proposals"][0]
    fc = row["falsifier_check"]
    assert fc["threshold"] == 0.05 and fc["direction"] == "below"
    assert fc["crossed"] is True
    (rec,) = ws.outcome_review()["reopen_recommendations"]
    assert rec["trigger"] == "falsifier_crossed"
    # realized ABOVE the falsifier: parsed, not crossed, no reopen
    ws2, _, _ = _approved_closed(str(tmp_path / "g"), 0.35)
    fc2 = ws2.outcome_review()["proposals"][0]["falsifier_check"]
    assert fc2["crossed"] is False
    assert ws2.outcome_review()["reopen_recommendations"] == []


def test_falsifier_fraction_grammar(tmp_path):
    ws = VentureWorkspace(
        os.path.join(str(tmp_path), "w.jsonl"), "v", "service")
    f = ws._parse_falsifier(
        "fewer than 1 in 4 replying owners report lost work")
    assert f["direction"] == "below" and f["threshold"] == 0.25
    assert ws._parse_falsifier(
        "the vibes feel off") is None
    assert ws._parse_falsifier(None) is None


def test_main_smoke(tmp_path, capsys):
    path = str(tmp_path / "w.jsonl")
    with patch("aean.memory.time.time", return_value=START):
        ws = _ws(str(tmp_path))
        p = _proposal(ws, _evidence(ws))
        ws.review_experiment(p["id"], "op", approve=True,
                             approved_budget=0)
    with patch("aean.memory.time.time", return_value=LATER):
        ws.record_result(p["id"], 0.4, "log", "2024-02-01", "2024-02-02")
    assert loop_main(["--jsonl", path]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["protocol"] == "outcome-loop-v1"
    assert rep["recommendation"] == "no_action"
    assert rep["review"]["proposals"][0]["band"] == "confirmed"


def test_db_path_closes_kernel_handles(tmp_path):
    path = str(tmp_path / "w.jsonl")
    _ws(str(tmp_path))
    kernel = tmp_path / "kernel.sqlite"

    class A:
        jsonl = path; db = str(kernel); confirm_tol = 0.10
        miss_tol = 0.25; apply = False; out = None

    rep = loop_run(A())
    assert "import" in rep["reconcile"]
    assert "check" in rep["reconcile"]
    # On Windows an open SQLite handle makes this unlink fail.
    kernel.unlink()


def _args(path, **kw):
    import argparse
    d = dict(jsonl=path, db=None, confirm_tol=0.10, miss_tol=0.25,
             apply=False, out=None)
    d.update(kw)
    return argparse.Namespace(**d)


def test_untrusted_ledger_returns_bounded_report(tmp_path):
    path = str(tmp_path / "w.jsonl")
    _ws(str(tmp_path))
    with open(path, "a", encoding="utf-8") as f:
        f.write("{not-json\n")
    rep = loop_run(_args(path, apply=True))
    assert rep["ledger"]["ok"] is False
    assert rep["ledger"]["chain_ok"] is False
    assert rep["review"] is None
    assert rep["reopens_applied"] == []
    assert rep["recommendation"] == "operator_review"
    assert "untrusted" in rep["reasons"][0]


def test_lifecycle_invalid_ledger_is_bounded(tmp_path):
    path = str(tmp_path / "w.jsonl")
    ws = _ws(str(tmp_path))
    ws._append("review", proposal_id="ghost", reviewer="op",
               approved=True, approved_budget=0.0,
               basis="operator_input")
    rep = loop_run(_args(path))
    assert rep["ledger"]["ok"] is False
    assert rep["ledger"]["chain_ok"] is True
    assert rep["ledger"]["semantic_ok"] is False
    assert rep["recommendation"] == "operator_review"


def test_trusted_ledger_reports_ledger_block(tmp_path):
    path = str(tmp_path / "w.jsonl")
    _ws(str(tmp_path))
    rep = loop_run(_args(path))
    assert rep["ledger"]["ok"] is True
    assert rep["ledger"]["venture"] == "v"
    assert rep["ledger"]["chain_ok"] is True
