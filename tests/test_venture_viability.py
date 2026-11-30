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
        "id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,"
        "case_id TEXT, offer_id TEXT,"
        "kind TEXT, payload TEXT, created_at REAL)")
    for i in range(2):
        op.db.execute(
            "INSERT INTO commercial_events(venture_id,case_id,offer_id,"
            "kind,payload,created_at) VALUES(?,'c','o','payment',?,0)",
            (vid, json.dumps({"amount_minor": 10000})))
    op.db.commit()
    op.db.close()
    out = evaluate(vdir, "vx", kernel_db=kdb)
    assert out["stage"] == "self_funding", out
    assert out["evidence"]["payments_recorded"] == 2
    assert STAGES[out["stage_index"]] == "self_funding"


def test_payments_do_not_bleed_across_ventures(tmp_path):
    """A payment recorded for one venture must not advance another
    venture's ladder — kernel-beta holds all ventures in one db, so
    commercial_events rows are venture-scoped rows, not venture
    revenue for everyone."""
    vdir = tmp_path / "v"
    vdir.mkdir()
    for name in ("payer", "bystander"):
        ws = _ws(vdir / f"{name}.jsonl", name)
        ev = ws.add_evidence("obs", "src", PAST, TODAY, basis="observed")
        prop = ws.draft_experiment("h", "m", 0.5, 0.0, "stop", ["a"],
                                   [ev["id"]], what_would_change="x",
                                   failure_modes=["y"],
                                   permissions_needed=["p"])
        ws.review_experiment(prop["id"], "operator", approve=True,
                             approved_budget=0.0)
        ws.record_result(prop["id"], 0.4, source_id="src",
                         observed_at=TODAY, known_at=TODAY)
    kdb = tmp_path / "k.sqlite"
    op = Operator(str(kdb))
    vid_payer = op.create_venture("payer")
    vid_bystander = op.create_venture("bystander")
    op.db.execute(
        "CREATE TABLE IF NOT EXISTS commercial_events("
        "id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,"
        "case_id TEXT, offer_id TEXT,"
        "kind TEXT, payload TEXT, created_at REAL)")
    for i in range(2):
        op.db.execute(
            "INSERT INTO commercial_events(venture_id,case_id,offer_id,"
            "kind,payload,created_at) VALUES(?,'c','o','payment',?,0)",
            (vid_payer, json.dumps({"amount_minor": 10000})))
    op.db.commit()

    from ops.autonomy import self_funding_snapshot
    snap = self_funding_snapshot(op.db, vid_bystander)
    assert snap["revenue_minor"] == 0
    assert snap["self_funding_candidate"] is False
    snap_payer = self_funding_snapshot(op.db, vid_payer)
    assert snap_payer["revenue_minor"] == 20000
    op.db.close()

    payer = evaluate(vdir, "payer", kernel_db=kdb)
    bystander = evaluate(vdir, "bystander", kernel_db=kdb)
    assert payer["stage"] == "self_funding"
    assert bystander["stage"] == "outcome_measured"
    assert bystander["evidence"]["payments_recorded"] == 0


def _created(day):
    return f"{day}T00:00:00+00:00"


def _event(kind, day, previous=None, **kw):
    event = {"kind": kind, "created_at": _created(day),
             "previous_hash": previous, **kw}
    body = {k: v for k, v in event.items()
            if k not in ("id", "hash")}
    event["id"] = VentureWorkspace._hash(body)[:16]
    event["hash"] = VentureWorkspace._hash(
        {k: v for k, v in event.items() if k != "hash"})
    return event


def _canonical_ladder(path, *, include_result=True,
                      proposal_day="2026-01-02"):
    events = [_event("venture", "2026-01-01",
                     venture_id=path.stem, business_type="svc",
                     basis="operator_input")]
    evidence = _event(
        "evidence", "2026-01-01", events[-1]["hash"],
        claim="observed demand", source_id="src", basis="observed",
        observed_at="2026-01-01", known_at="2026-01-01", fields={})
    proposal = _event(
        "proposal", proposal_day, evidence["hash"],
        hypothesis="offer will validate", metric="reply_rate",
        stop_rule="stop on no replies", predicted_value=0.5,
        cost_cap=0.0, evidence_ids=[evidence["id"]],
        alternatives=["defer"], basis="draft",
        permissions_needed=["manual_operator_execution"])
    events += [evidence, proposal]
    events.append(_event(
        "review", proposal_day, events[-1]["hash"],
        proposal_id=proposal["id"], reviewer="operator",
        approved=True, approved_budget=0.0,
        basis="operator_input"))
    if include_result:
        events.append(_event(
            "result", "2026-01-03", events[-1]["hash"],
            proposal_id=proposal["id"], metric="reply_rate",
            metric_value=0.4, source_id="src", basis="observed",
            observed_at="2026-01-03", known_at="2026-01-03"))
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n",
                    encoding="utf-8")


def test_trend_records_stage_progression(tmp_path):
    vdir = tmp_path / "v"
    vdir.mkdir()
    _canonical_ladder(vdir / "vx.jsonl")
    out = trend(vdir, "vx")
    stages = [(t["as_of"], t["stage"]) for t in out["transitions"]]
    assert stages == [
        ("2026-01-01", "problem_identified"),
        ("2026-01-02", "hypothesis_tested"),
        ("2026-01-03", "outcome_measured"),
    ], stages
    assert out["trusted"] is True
    assert out["mutates"] is False


def test_trend_as_of_excludes_later_events(tmp_path):
    vdir = tmp_path / "v"
    vdir.mkdir()
    _canonical_ladder(vdir / "vx.jsonl", include_result=False,
                      proposal_day="2026-03-01")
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


def test_untrusted_ledger_cannot_advance_ladder(tmp_path):
    vdir = tmp_path / "v"
    vdir.mkdir()
    path = vdir / "vx.jsonl"
    _canonical_ladder(path)
    events = [json.loads(line) for line in
              path.read_text(encoding="utf-8").splitlines()]
    events[-1]["metric"] = "different_metric"
    body = {k: v for k, v in events[-1].items()
            if k not in ("id", "hash")}
    events[-1]["id"] = VentureWorkspace._hash(body)[:16]
    events[-1]["hash"] = VentureWorkspace._hash(
        {k: v for k, v in events[-1].items() if k != "hash"})
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n",
                    encoding="utf-8")

    out = evaluate(vdir, "vx")
    assert out["trusted"] is False
    assert out["ledger"]["chain_ok"] is True
    assert out["ledger"]["semantic_ok"] is False
    assert out["stage"] == "no_evidence"
    assert out["evidence"]["evidence_records"] == 0

    history = trend(vdir, "vx")
    assert history["trusted"] is False
    assert history["transitions"] == [
        {"as_of": "now", "stage": "no_evidence",
         "stage_index": 0}]


def test_evaluate_and_trend_reject_invalid_venture_id(tmp_path):
    """evaluate/trend interpolate the id into the ledger path; a
    traversal id must produce a bounded untrusted doc, not a read."""
    for bad in ("../escape", "..\\escape", "a/b", "x" * 65):
        out = evaluate(tmp_path, bad)
        assert out["trusted"] is False
        assert out["stage_index"] == 0
        assert "invalid venture id" in out["blocking_gap"]
        assert "invalid venture id" in \
            out["ledger"]["verification_error"]
        history = trend(tmp_path, bad)
        assert history["trusted"] is False
        assert "invalid venture id" in \
            history["ledger"]["verification_error"]
        assert history["transitions"][-1]["stage_index"] == 0
