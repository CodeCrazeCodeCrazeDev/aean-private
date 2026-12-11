"""decision-corpus-v1 — real dated decision counting, time-safe."""
import datetime
import json

from aean.memory import VentureWorkspace
from ops.decision_corpus import collect

TODAY = datetime.date.today().isoformat()
PAST = "2026-01-01"


def _ws(path, name="v1"):
    return VentureWorkspace(str(path), name, business_type="svc")


def _decision(ws, with_result=True, with_outcomes=False):
    ev = ws.add_evidence("obs", "src-1", PAST, TODAY, basis="observed")
    prop = ws.draft_experiment(
        "h", "m", 0.5, 0.0, "stop", ["a"], [ev["id"]],
        what_would_change="x", failure_modes=["y"],
        permissions_needed=["p"])
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)
    if with_result:
        ws.record_result(prop["id"], 0.4, source_id="src-1",
                         observed_at=TODAY, known_at=TODAY)
    if with_outcomes:
        ws.record_outcomes(prop["id"], {"k": 1}, source_id="src-1",
                           observed_at=TODAY, known_at=TODAY)
    return prop


def test_collect_counts_decisions_and_outcomes(tmp_path):
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    ws = _ws(vdir / "alpha.jsonl", "alpha")
    _decision(ws)
    _decision(ws, with_result=False)   # approved, no outcome yet
    ws2 = _ws(vdir / "beta.jsonl", "beta")
    _decision(ws2, with_outcomes=True)
    _ws(vdir / "demo-synth.jsonl", "demo-synth")  # excluded

    out = collect(vdir)
    assert out["ventures"] == 2
    assert out["decisions"] == 3
    assert out["decisions_with_outcomes"] == 2
    assert out["per_venture"]["alpha"]["decisions_with_outcomes"] == 1
    assert "demo-synth" in out["excluded_ledgers"]
    assert out["gate"]["met"] is False
    assert out["mutates"] is False


def test_simulated_records_skipped(tmp_path):
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    ws = _ws(vdir / "gamma.jsonl", "gamma")
    ev = ws.add_evidence("premise", "src", PAST, TODAY,
                         basis="observed")
    prop = ws.draft_experiment(
        "h", "m", 0.5, 0.0, "s", ["a"], [ev["id"]],
        what_would_change="x", failure_modes=["y"],
        permissions_needed=["manual_operator_execution"])
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)
    ws._append("result", proposal_id=prop["id"], metric="m",
               metric_value=0.5, observed_at=TODAY, known_at=TODAY,
               source_id="src", basis="simulated")
    out = collect(vdir)
    assert out["decisions"] == 0
    assert out["simulated_records_skipped"] >= 1


def test_time_unsafe_result_makes_ledger_untrusted(tmp_path):
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    ws = _ws(vdir / "delta.jsonl", "delta")
    prop = _decision(ws)
    # hand-append an outcome dated before the proposal (time-unsafe)
    ws._append("result", proposal_id=prop["id"], metric="m",
               metric_value=0.9, observed_at="2020-01-01",
               known_at="2020-01-01", source_id="src",
               basis="reported_by_source")
    out = collect(vdir)
    assert out["ledgers_seen"] == 1
    assert out["ledgers_scanned"] == 0
    assert out["decisions"] == 0
    assert out["ordering_violations"] == 0
    assert out["untrusted_ledgers"][0]["semantic_ok"] is False


def test_outcome_composition_discloses_temporal_validity(tmp_path):
    """The S6 gate count is declared and stands — but how much of it
    is genuine forward prediction versus same-day measurement
    verification must be visible, or measurement verifications
    silently inflate the learned-model qualification evidence."""
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    ws = _ws(vdir / "alpha.jsonl", "alpha")
    _decision(ws)
    out = collect(vdir)
    assert "forward_window_outcomes" in out
    assert "same_day_verification_outcomes" in out
    total = (out["forward_window_outcomes"]
             + out["same_day_verification_outcomes"])
    assert total <= out["decisions_with_outcomes"]
    # the fixture closed same-day: it must not count as forward
    assert out["forward_window_outcomes"] == 0
    assert out["same_day_verification_outcomes"] == 1
