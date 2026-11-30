"""self-development-v1 — read-only self-development agenda."""
import datetime
import json

from aean.memory import VentureWorkspace
from ops import founder_tick
from ops.kernel import Operator
from ops.ledger_read import load
from ops.self_development import agenda_trend, scan, PROTOCOL
from ops.self_improve import SelfImproveLoop

TODAY = datetime.date.today().isoformat()
PAST = "2026-01-01"


def _ws(path, name="vx"):
    return VentureWorkspace(str(path), name, business_type="svc")


def _venture_with_outcome(vdir, name="vx"):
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
    return prop


def test_missing_inputs_are_honest(tmp_path):
    out = scan(tmp_path / "no-such-dir",
               kernel_db=tmp_path / "no-such.sqlite")
    assert out["protocol_id"] == PROTOCOL
    assert out["ventures"] == []
    assert out["improvement"]["available"] is False
    assert out["kernel_db"] == "unavailable"
    assert out["mutates"] is False
    assert out["authorizes"] is False
    assert out["self_promotion"] is False
    # corpus + capability items are still emitted from declared
    # constants — absence of ventures is reported, not hidden
    kinds = {i["kind"] for i in out["agenda"]}
    assert {"corpus_gate", "capability_coverage"} <= kinds


def test_venture_next_stage_item(tmp_path):
    vdir = tmp_path / "v"
    vdir.mkdir()
    _venture_with_outcome(vdir, "vx")
    out = scan(vdir)
    v = next(r for r in out["ventures"] if r["venture"] == "vx")
    assert v["stage"] == "outcome_measured"
    assert v["next_stage"] == "paid_validation"
    assert v["stage_history"][-1]["stage"] == "outcome_measured"
    item = next(i for i in out["agenda"]
                if i["id"] == "venture:vx:paid_validation")
    assert item["priority"] == "p1"
    assert item["authority"] is False
    assert "payment" in item["what_would_change_it"]


def test_untrusted_venture_gets_repair_item_not_next_stage(tmp_path):
    vdir = tmp_path / "v"
    vdir.mkdir()
    path = vdir / "vx.jsonl"
    _venture_with_outcome(vdir, "vx")
    events = [json.loads(line) for line in
              path.read_text(encoding="utf-8").splitlines()]
    events[-1]["claim"] = "tampered"
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n",
                    encoding="utf-8")

    out = scan(vdir)
    v = next(r for r in out["ventures"] if r["venture"] == "vx")
    assert v["trusted"] is False
    assert v["ledger"]["chain_ok"] is False
    assert v["stage"] == "no_evidence"
    item = next(i for i in out["agenda"]
                if i["id"] == "venture:vx:ledger_untrusted")
    assert item["kind"] == "ledger_repair"
    assert item["priority"] == "p0"
    assert not any(i["kind"] == "venture_next_stage"
                   for i in out["agenda"])


def test_self_funding_stage_emits_no_next_item(tmp_path):
    vdir = tmp_path / "v"
    vdir.mkdir()
    _venture_with_outcome(vdir, "vx")
    kdb = tmp_path / "k.sqlite"
    op = Operator(str(kdb))
    vid = op.create_venture("vx")
    op.db.execute(
        "CREATE TABLE IF NOT EXISTS commercial_events("
        "id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,"
        "case_id TEXT, offer_id TEXT,"
        "kind TEXT, payload TEXT, created_at REAL)")
    for _ in range(2):
        op.db.execute(
            "INSERT INTO commercial_events(venture_id,case_id,offer_id,"
            "kind,payload,created_at) VALUES(?,'c','o','payment',?,0)",
            (vid, json.dumps({"amount_minor": 10000}),))
    op.db.commit()
    op.db.close()
    out = scan(vdir, kernel_db=kdb)
    v = next(r for r in out["ventures"] if r["venture"] == "vx")
    assert v["stage"] == "self_funding"
    assert v["self_funding"]["revenue_minor"] == 20000
    assert not any(i["kind"] == "venture_next_stage"
                   for i in out["agenda"])


def test_improvement_debt_p0_at_cap(tmp_path):
    vdir = tmp_path / "v"
    vdir.mkdir()
    kdb = tmp_path / "k.sqlite"
    op = Operator(str(kdb))
    si = SelfImproveLoop(op)
    gid = si.record_capability("retrieval", 0.2, 0.8)
    for _ in range(SelfImproveLoop.MAX_PENDING):
        si.propose(gid, "try a better ranker")
    op.db.close()
    out = scan(vdir, kernel_db=kdb)
    imp = out["improvement"]
    assert imp["available"] is True
    assert imp["pending_candidates"] == SelfImproveLoop.MAX_PENDING
    top = out["agenda"][0]
    assert top["id"] == "improvement-debt"
    assert top["priority"] == "p0"
    assert "operator" in top["what_would_change_it"]


def test_pending_below_cap_is_p1(tmp_path):
    vdir = tmp_path / "v"
    vdir.mkdir()
    kdb = tmp_path / "k.sqlite"
    op = Operator(str(kdb))
    si = SelfImproveLoop(op)
    gid = si.record_capability("retrieval", 0.2, 0.8)
    si.propose(gid, "one candidate")
    op.db.close()
    out = scan(vdir, kernel_db=kdb)
    item = next(i for i in out["agenda"]
                if i["id"] == "improvement-debt")
    assert item["priority"] == "p1"
    assert out["improvement"]["open_capability_gaps"] == 1


def test_capability_coverage_counts(tmp_path):
    out = scan(tmp_path / "empty")
    cap = out["capabilities"]
    assert cap["total"] == 20
    assert len(cap["human_dependent_unimplemented"]) == 3
    item = next(i for i in out["agenda"]
                if i["id"] == "capability-coverage")
    assert item["priority"] == "p2"
    assert "human assessment" in item["what_would_change_it"]


def test_capability_coverage_carries_measured_layer(tmp_path):
    """Declared coverage and capability-map-v1 measured levels in one
    surface — a declared workflow with zero evidence is a different
    gap than a measured one."""
    out = scan(tmp_path / "empty")
    meas = out["capabilities"]["measured"]
    assert meas["available"] is True
    assert meas["measured_n"] == 0 and meas["outcome_measured"] == 0
    assert len(meas["levels"]) == 20
    item = next(i for i in out["agenda"]
                if i["id"] == "capability-coverage")
    assert "measured layer" in item["summary"]
    assert item["evidence"]["measured_levels"] == meas["levels"]


def test_corpus_gate_progress(tmp_path):
    vdir = tmp_path / "v"
    vdir.mkdir()
    _venture_with_outcome(vdir, "vx")
    out = scan(vdir)
    assert out["corpus"]["decisions_with_outcomes"] == 1
    assert out["corpus"]["ventures"] == 1
    item = next(i for i in out["agenda"] if i["id"] == "corpus-gate")
    assert item["evidence"]["decisions_with_outcomes"] == 1
    assert item["evidence"]["gate_met"] is False


def test_demo_ventures_excluded(tmp_path):
    vdir = tmp_path / "v"
    vdir.mkdir()
    _venture_with_outcome(vdir, "demo-synth")
    _venture_with_outcome(vdir, "real-v")
    out = scan(vdir)
    names = {v["venture"] for v in out["ventures"]}
    assert names == {"real-v"}
    assert "demo-synth" in out["corpus"]["excluded_ledgers"]
    assert not any("demo-synth" in i["id"] for i in out["agenda"])


def test_kernel_db_is_not_mutated(tmp_path):
    vdir = tmp_path / "v"
    vdir.mkdir()
    _venture_with_outcome(vdir, "vx")
    kdb = tmp_path / "k.sqlite"
    op = Operator(str(kdb))
    op.create_venture("vx")
    op.db.close()
    before = kdb.read_bytes()
    out = scan(vdir, kernel_db=kdb)
    assert kdb.read_bytes() == before
    assert out["kernel_db"] == "available"


def _tick_ctx(tmp_path):
    vdir = tmp_path / "v"
    vdir.mkdir()
    _venture_with_outcome(vdir, "vx")
    return {"ledger": load(str(vdir / "vx.jsonl")), "registry": []}


def test_founder_tick_self_development_card(tmp_path):
    ctx = _tick_ctx(tmp_path)
    sd = scan(tmp_path / "v")
    ctx["self_development"] = sd
    cards = founder_tick.tick(ctx)["cards"]
    card = [c for c in cards if c["kind"] == "self_development"]
    assert card and card[0]["agenda_id"] == sd["agenda"][0]["id"]
    # p0 band would escalate to priority 1; real scan tops out at p1
    assert card[0]["priority"] == 2
    assert card[0]["agenda_size"] == len(sd["agenda"])
    # absent ctx -> no card (backward compatible)
    ctx.pop("self_development")
    cards2 = founder_tick.tick(ctx)["cards"]
    assert not [c for c in cards2 if c["kind"] == "self_development"]


def test_founder_tick_self_development_p0_escalates(tmp_path):
    ctx = _tick_ctx(tmp_path)
    ctx["self_development"] = {"agenda": [{
        "id": "improvement-debt", "priority": "p0",
        "summary": "8 candidates await verdict",
        "what_would_change_it": "operator decides"}]}
    cards = founder_tick.tick(ctx)["cards"]
    card = [c for c in cards if c["kind"] == "self_development"]
    assert card and card[0]["priority"] == 1


def test_marketplace_input_skipped_and_empty(tmp_path):
    out = scan(tmp_path / "v", marketplace_dir=tmp_path / "no-mkt")
    assert out["marketplace"]["present"] is False
    assert not any(i["kind"] == "marketplace_health"
                   for i in out["agenda"])
    mdir = tmp_path / "mkt"
    mdir.mkdir()
    out2 = scan(tmp_path / "v", marketplace_dir=mdir)
    assert out2["marketplace"]["present"] is True
    assert out2["marketplace"]["total"] == 0
    assert not any(i["kind"] == "marketplace_health"
                   for i in out2["agenda"])


def test_agenda_trend_tracks_emissions():
    s1 = {"agenda": [{"id": "a", "kind": "k", "priority": "p1",
                      "summary": "one"},
                     {"id": "b", "kind": "k", "priority": "p2",
                      "summary": "two"}]}
    s2 = {"agenda": [{"id": "a", "kind": "k", "priority": "p1",
                      "summary": "one"},
                     {"id": "c", "kind": "k", "priority": "p2",
                      "summary": "three"}]}
    s3 = {"stages": {"self_development": {"agenda": [
        {"id": "a", "kind": "k", "priority": "p1", "summary": "one"},
        {"id": "c", "kind": "k", "priority": "p2",
         "summary": "three"},
        {"id": "d", "kind": "k", "priority": "p1",
         "summary": "four"}]}}}
    out = agenda_trend([s1, s2, s3])
    by_id = {i["id"]: i for i in out["items"]}
    assert by_id["a"]["status"] == "still_emitted"
    assert by_id["b"]["status"] == "no_longer_emitted"
    assert by_id["c"]["status"] == "still_emitted"
    assert by_id["c"]["new_in_latest"] is False
    assert by_id["d"]["new_in_latest"] is True
    assert out["snapshots"] == 3
    assert out["mutates"] is False


def test_agenda_trend_empty_is_honest():
    out = agenda_trend([])
    assert out["items"] == [] and out["snapshots"] == 0


def test_improvement_uninitialized_item(tmp_path):
    vdir = tmp_path / "v"
    vdir.mkdir()
    _venture_with_outcome(vdir, "vx")
    kdb = tmp_path / "k.sqlite"
    op = Operator(str(kdb))
    op.create_venture("vx")
    op.db.close()   # no SelfImproveLoop -> schema absent
    out = scan(vdir, kernel_db=kdb)
    item = next(i for i in out["agenda"]
                if i["id"] == "improvement-uninitialized")
    assert item["priority"] == "p2"
    assert item["authority"] is False


def test_improvement_debt_breakdown_distinguishes_evidence_bootstrap(tmp_path):
    """The p0 debt signal must say what kind of verdict is blocking the
    loop: a real-basis-evidence bootstrap placeholder is different from
    a contracted model/system experiment awaiting measurement."""
    vdir = tmp_path / "v"
    vdir.mkdir()
    kdb = tmp_path / "k.sqlite"
    op = Operator(str(kdb))
    si = SelfImproveLoop(op)
    gid = si.record_capability("pricing_and_economics", 0.0, 0.75)
    si.propose(
        gid,
        "Produce the first real-basis record for pricing_and_economics: "
        "run CommercialCycle on one scoped, operator-approved task",
        falsifiers="a real-basis ledger row attributable to "
                   "pricing_and_economics is recorded")
    op.db.close()

    out = scan(vdir, kernel_db=kdb)
    review = out["improvement"]["pending_review"]
    assert review["total"] == 1
    assert review["evidence_bootstrap"] == 1
    assert review["missing_eval_contract"] == 1
    assert review["with_delta_report"] == 0
    assert review["with_canary_result"] == 0
    assert review["capabilities"] == ["pricing_and_economics"]
    item = next(i for i in out["agenda"]
                if i["id"] == "improvement-debt")
    assert "evidence-bootstrap" in item["summary"]
    assert "real customer/operator workflow" in item["what_would_change_it"]


def test_pending_candidates_carry_upstream_dependency(tmp_path):
    """Each evidence-bootstrap placeholder must say what business
    milestone its first real-basis record depends on, and whether live
    evidence says that milestone is met — 'verdict the candidates' is
    a different decision when half of them cannot produce evidence
    before the first customer exists either way."""
    vdir = tmp_path / "v"
    vdir.mkdir()
    kdb = tmp_path / "k.sqlite"
    op = Operator(str(kdb))
    si = SelfImproveLoop(op)
    gid = si.record_capability("sales", 0.0, 0.75)
    si.propose(
        gid,
        "Produce the first real-basis record for sales: run "
        "CommercialCycle on one scoped, operator-approved task",
        falsifiers="a real-basis ledger row attributable to sales "
                   "is recorded")
    gid2 = si.record_capability("cash_and_cost_control", 0.0, 0.75)
    si.propose(
        gid2,
        "Produce the first real-basis record for cash_and_cost_control",
        falsifiers="a real-basis ledger row attributable to "
                   "cash_and_cost_control is recorded")
    op.db.close()

    out = scan(vdir, kernel_db=kdb)
    rows = out["improvement"]["pending_review"]["rows"]
    sales = next(r for r in rows if r["capability"] == "sales")
    assert "upstream_dependency" in sales
    assert sales["upstream_dependency"]
    assert sales["upstream_met"] is False  # no customers in fixture
    cash = next(r for r in rows
                if r["capability"] == "cash_and_cost_control")
    assert cash["upstream_dependency"]
    summary = out["improvement"]["pending_review"]
    assert "upstream_unmet" in summary
    assert summary["upstream_unmet"] >= 1


def test_real_spend_counts_actual_cost_columns(tmp_path):
    """real_spend must read the schema's actual columns (llm_calls.
    cost_usd, tool_receipts.actual_cost). A SUM over a nonexistent
    'cost' column silently zeroed real spend — exactly the
    under-count the broad except was hiding."""
    from ops.self_development import _milestone_facts
    kdb = tmp_path / "k.sqlite"
    op = Operator(str(kdb))
    vid = op.create_venture("vx")
    op.db.execute(
        "INSERT INTO tool_receipts(task_id,venture_id,tool,"
        "estimated_cost,actual_cost,status,started_at) "
        "VALUES(1,?,'t',5.0,7.5,'done',0)", (vid,))
    op.db.commit()
    facts = _milestone_facts(tmp_path / "v", op.db)
    assert facts["real_spend"] == 7.5
    op.db.close()


def test_real_spend_missing_tables_is_honest_zero(tmp_path):
    """A kernel db without cost tables is an honest zero, not an
    error — absent evidence means unmet, never assumed."""
    from ops.self_development import _milestone_facts
    kdb = tmp_path / "k.sqlite"
    op = Operator(str(kdb))
    op.create_venture("vx")
    op.db.execute("DROP TABLE tool_receipts")
    op.db.commit()
    facts = _milestone_facts(tmp_path / "v", op.db)
    assert facts["real_spend"] == 0.0
    op.db.close()


def _cell(value):
    return {"value": value, "basis": "observed",
            "known_at": TODAY, "source_id": "src"}


def test_milestone_facts_count_trusted_ledgers_only(tmp_path):
    """Malformed and lifecycle-invalid ledgers must not contribute
    milestone counts — and must stay visible as diagnostics."""
    from ops.self_development import _milestone_facts
    vdir = tmp_path / "v"
    vdir.mkdir()
    ws = _ws(vdir / "vx.jsonl", "vx")
    ws.add_evidence("reply", "src", PAST, TODAY, basis="observed",
                    fields={"reply_class": _cell("human")})
    with open(vdir / "broken.jsonl", "w", encoding="utf-8") as f:
        f.write('{"kind":"venture","venture_id":"broken",'
                '"business_type":"svc","id":"x","hash":"h",'
                '"previous_hash":null}\n{"bad\n')
    ghost = _ws(vdir / "ghost.jsonl", "ghost")
    ghost._append("review", proposal_id="missing", reviewer="op",
                  approved=True, approved_budget=0.0,
                  basis="operator_input")
    facts = _milestone_facts(vdir, None)
    assert facts["customer_conversation"] == 1
    assert facts["ledgers_seen"] == 3
    assert facts["ledgers_scanned"] == 1
    assert {u["file"] for u in facts["untrusted_ledgers"]} == \
        {"broken.jsonl", "ghost.jsonl"}
    bad = {u["file"]: u for u in facts["untrusted_ledgers"]}
    assert bad["broken.jsonl"]["chain_ok"] is False
    assert bad["ghost.jsonl"]["chain_ok"] is True
    assert bad["ghost.jsonl"]["semantic_ok"] is False


def test_milestone_facts_excludes_demo_by_signed_id(tmp_path):
    """Demo/synthetic ventures are excluded by the signed genesis
    venture_id, not by filename."""
    from ops.self_development import _milestone_facts
    vdir = tmp_path / "v"
    vdir.mkdir()
    ws = _ws(vdir / "real.jsonl", "demo-sim")
    ws.add_evidence("reply", "src", PAST, TODAY, basis="observed",
                    fields={"reply_class": _cell("human")})
    facts = _milestone_facts(vdir, None)
    assert facts["customer_conversation"] == 0
    assert facts["ledgers_seen"] == 1
    assert facts["ledgers_scanned"] == 0
    assert facts["untrusted_ledgers"] == []
