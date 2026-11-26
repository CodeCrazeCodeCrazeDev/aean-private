"""venture-viability-v1 — stage ladder from recorded receipts only."""
import datetime
import json

from aean.memory import VentureWorkspace
from ops.kernel import Operator
from ops.venture_viability import evaluate, trend, STAGES

TODAY = datetime.date.today().isoformat()
PAST = "2026-01-01"


def _ws(path, name="vx"):
    return VentureWorkspace(str(path), name, business_type="svc")


def test_empty_venture_is_no_evidence(tmp_path):
    vdir = tmp_path / "v"
    vdir.mkdir()
    _ws(vdir / "empty.jsonl", "empty")
    out = evaluate(vdir, "empty")
    assert out["stage"] == "no_evidence"
    assert out["blocking_gap"] == "no observed/reported evidence recorded"
    assert out["mutates"] is False


def test_ladder_progresses_with_receipts(tmp_path):
    vdir = tmp_path / "v"
    vdir.mkdir()
    ws = _ws(vdir / "vx.jsonl", "vx")
    ev = ws.add_evidence("obs", "src", PAST, TODAY, basis="observed")
    prop = ws.draft_experiment("h", "m", 0.5, 0.0, "stop", ["a"],
                               [ev["id"]], what_would_change="x",
                               failure_modes=["y"],
                               permissions_needed=["p"])
    assert evaluate(vdir, "vx")["stage"] == "problem_identified"
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)
    assert evaluate(vdir, "vx")["stage"] == "hypothesis_tested"
    ws.record_result(prop["id"], 0.4, source_id="src",
                     observed_at=TODAY, known_at=TODAY)
    assert evaluate(vdir, "vx")["stage"] == "outcome_measured"


def test_paid_and_self_funding_stages(tmp_path):
    vdir = tmp_dir = tmp_path / "v"
    vdir.mkdir()
    ws = _ws(vdir / "vx.jsonl", "vx")
    ev = ws.add_evidence("obs", "src", PAST, TODAY, basis="observed")
    prop = ws.draft_experiment("h", "m", 0.5, 0.0, "stop", ["a"],
                               [ev["id"]], what_would_change="x",
                               failure_modes=["y"],
                               permissions_needed=["p"])
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)
    ws.record_result(prop["id"], 0.4, source_id="src",
                     observed_at=TODAY, known_at=TODAY)
    # kernel side: venture + two payments, no costs
    kdb = tmp_path / "k.sqlite"
    op = Operator(str(kdb))
    vid = op.create_venture("vx")
    op.db.execute(
        "CREATE TABLE IF NOT EXISTS commercial_events("
        "id INTEGER PRIMARY KEY, case_id TEXT, offer_id TEXT,"
        "kind TEXT, payload TEXT, created_at REAL)")
    for i in range(2):
        op.db.execute(
            "INSERT INTO commercial_events(case_id,offer_id,kind,"
            "payload,created_at) VALUES('c','o','payment',?,0)",
            (json.dumps({"amount_minor": 10000}),))
    op.db.commit()
    op.db.close()
    out = evaluate(vdir, "vx", kernel_db=kdb)
    assert out["stage"] == "self_funding", out
    assert out["evidence"]["payments_recorded"] == 2
    assert STAGES[out["stage_index"]] == "self_funding"


def _raw_ledger(path, events):
    with open(path, "w", encoding="utf-8") as f:
        for e in events:
            f.write(json.dumps(e) + "\n")


def _ev(kind, day, **kw):
    return dict(kind=kind, created_at=day, **kw)


def test_trend_records_stage_progression(tmp_path):
    vdir = tmp_path / "v"
    vdir.mkdir()
    _raw_ledger(vdir / "vx.jsonl", [
        _ev("venture", "2026-01-01"),
        _ev("evidence", "2026-01-01", basis="observed", id="e1"),
        _ev("proposal", "2026-01-02", id="p1"),
        _ev("review", "2026-01-02", proposal_id="p1", approved=True),
        _ev("result", "2026-01-03", proposal_id="p1"),
    ])
    out = trend(vdir, "vx")
    stages = [(t["as_of"], t["stage"]) for t in out["transitions"]]
    assert stages == [
        ("2026-01-01", "problem_identified"),
        ("2026-01-02", "hypothesis_tested"),
        ("2026-01-03", "outcome_measured"),
    ], stages
    assert out["mutates"] is False


def test_trend_as_of_excludes_later_events(tmp_path):
    vdir = tmp_path / "v"
    vdir.mkdir()
    _raw_ledger(vdir / "vx.jsonl", [
        _ev("evidence", "2026-01-01", basis="observed", id="e1"),
        _ev("proposal", "2026-03-01", id="p1"),
        _ev("review", "2026-03-01", proposal_id="p1", approved=True),
    ])
    early = evaluate(vdir, "vx", as_of="2026-02-01")
    assert early["stage"] == "problem_identified"
    late = evaluate(vdir, "vx", as_of="2026-03-01")
    assert late["stage"] == "hypothesis_tested"


def test_trend_empty_ledger_is_honest(tmp_path):
    vdir = tmp_path / "v"
    vdir.mkdir()
    out = trend(vdir, "vx")
    assert out["transitions"] == [
        {"as_of": "now", "stage": "no_evidence",
         "stage_index": 0}]
