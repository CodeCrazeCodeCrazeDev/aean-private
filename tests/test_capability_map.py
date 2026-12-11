"""capability-map-v1 — measured layer over the declared capability
catalog + self-taught intake.

Tests pin:
- attribution uses REAL_BASIS only; draft rows are activity, not
  evidence
- the evidence ladder (no_evidence -> outcome_measured) computes
  correctly including review/outcome lifting
- scan() mutates nothing (kernel db untouched)
- file_intake() files gaps + DRAFT candidates only, diagnoses the
  mechanism, dedupes on rerun, respects the pending-cap
- excluded (demo/synthetic) ventures never leak into measurement
"""
import datetime
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aean.memory import VentureWorkspace  # noqa: E402
from ops import Operator  # noqa: E402
from ops.capability_map import (EVIDENCE_MAP, LEVELS, TARGET_LEVEL,
                                file_intake, measure_capability,
                                scan)  # noqa: E402


TODAY = datetime.date.today().isoformat()


def _ws(d: Path, name: str) -> VentureWorkspace:
    d.mkdir(parents=True, exist_ok=True)
    return VentureWorkspace(str(d / f"{name}.jsonl"), name,
                            business_type="svc")


def _evidence(ws: VentureWorkspace, basis: str = "observed") -> dict:
    return ws.add_evidence("premise", "src", TODAY, TODAY, basis=basis)


def _proposal(ws: VentureWorkspace) -> dict:
    ev = _evidence(ws)
    return ws.draft_experiment(
        "h", "responsiveness_mention_rate", 0.5, 0.0, "stop",
        ["a", "b"], [ev["id"]], what_would_change="x",
        failure_modes=["y"], permissions_needed=["manual_operator_execution"])


def _kernel_db(path: Path) -> Path:
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE events(id INTEGER PRIMARY KEY, kind TEXT)")
    con.execute("CREATE TABLE customer_events(id INTEGER PRIMARY KEY)")
    con.execute("INSERT INTO customer_events(id) VALUES (1),(2)")
    con.execute("INSERT INTO events(kind) VALUES "
                "('venture_created'),('approval_requested'),"
                "('approval_expired'),('llm_call')")
    con.commit()
    con.close()
    return path


def _cap(doc, name):
    return next(c for c in doc["capabilities"] if c["capability"] == name)


def test_scan_attributes_real_rows_and_ladder(tmp_path):
    vd = tmp_path / "ventures"
    ws = _ws(vd, "acme")
    prop = _proposal(ws)
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)
    ws.record_result(prop["id"], 0.5, source_id="src",
                     observed_at=TODAY, known_at=TODAY,
                     basis="reported_by_source")
    ws.draft_artifact(prop["id"], "crm_note", "customer note",
                      request_id="crm-note-1")
    doc = scan(vd, _kernel_db(tmp_path / "k.sqlite"))
    assert doc["mutates"] is False and doc["authorizes"] is False

    assert _cap(doc, "opportunity_discovery")["level"] >= 2
    cu = _cap(doc, "customer_understanding")
    assert cu["has_outcome"] is True and cu["level"] == 4
    assert cu["produced_n"] >= 1  # draft crm_note = activity not evidence
    mr = _cap(doc, "market_and_competitor_research")
    assert mr["evidence_n"] >= 1 and mr["has_review"] is True
    ex = _cap(doc, "experimentation")
    assert ex["evidence_n"] >= 1  # proposal is draft; review is real
    lo = _cap(doc, "learning_from_outcomes")
    assert lo["has_outcome"] is True
    risk = _cap(doc, "ethical_and_operational_risk")
    assert risk["evidence_n"] >= 2  # approval kernel events
    assert _cap(doc, "negotiation")["level"] == 0
    assert _cap(doc, "negotiation")["gap_score"] == 1.0


def test_draft_only_rows_are_level_1_not_evidence(tmp_path):
    vd = tmp_path / "ventures"
    ws = _ws(vd, "acme")
    prop = _proposal(ws)
    ws.draft_artifact(prop["id"], "crm_note", "customer note",
                      request_id="crm-note-1")
    doc = scan(vd, None)
    cu = _cap(doc, "customer_understanding")
    assert cu["level"] == 1 and cu["level_name"] == "draft_activity"
    assert cu["evidence_n"] == 0 and cu["produced_n"] == 1


def test_review_without_real_rows_does_not_lift(tmp_path):
    vd = tmp_path / "ventures"
    ws = _ws(vd, "acme")
    prop = _proposal(ws)
    ws.draft_artifact(prop["id"], "crm_note", "customer note",
                      request_id="crm-note-1")
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)
    doc = scan(vd, None)
    assert _cap(doc, "customer_understanding")["level"] == 1


def test_simulated_and_proxy_basis_never_count(tmp_path):
    vd = tmp_path / "ventures"
    ws = _ws(vd, "acme")
    for basis in ("simulated", "proxy"):
        prop = _proposal(ws)
        ws.review_experiment(prop["id"], "operator", approve=True,
                             approved_budget=0.0)
        ws.record_result(prop["id"], 0.2, source_id="sim",
                         observed_at=TODAY, known_at=TODAY, basis=basis)
    doc = scan(vd, None)
    assert _cap(doc, "customer_understanding")["level"] == 0
    assert _cap(doc, "learning_from_outcomes")["level"] == 0


def test_excluded_ventures_never_contribute(tmp_path):
    vd = tmp_path / "ventures"
    ws = _ws(vd, "demo-synth-x")
    _evidence(ws)
    doc = scan(vd, None)
    assert doc["ledgers_seen"] == 1
    assert doc["ledgers_scanned"] == 0
    assert _cap(doc, "opportunity_discovery")["level"] == 0
    assert _cap(doc, "market_and_competitor_research")["level"] == 0


def test_untrusted_ledger_does_not_contribute_rows(tmp_path):
    vd = tmp_path / "ventures"
    ws = _ws(vd, "bad")
    with open(ws.path, "a", encoding="utf-8") as f:
        f.write("{not-json\n")
    doc = scan(vd, None)
    assert doc["ledgers_seen"] == 1
    assert doc["ledgers_scanned"] == 0
    bad = doc["untrusted_ledgers"][0]
    assert bad["venture"] == "bad"
    assert bad["chain_ok"] is False
    assert _cap(doc, "opportunity_discovery")["level"] == 0


def test_lifecycle_invalid_ledger_does_not_contribute_rows(tmp_path):
    vd = tmp_path / "ventures"
    ws = _ws(vd, "bad")
    ws._append("review", proposal_id="ghost", reviewer="operator",
               approved=True, approved_budget=0.0,
               basis="operator_input")
    doc = scan(vd, None)
    assert doc["ledgers_seen"] == 1
    assert doc["ledgers_scanned"] == 0
    bad = doc["untrusted_ledgers"][0]
    assert bad["chain_ok"] is True
    assert bad["semantic_ok"] is False
    assert "missing proposal" in bad["verification_error"]
    assert _cap(doc, "opportunity_discovery")["level"] == 0


def test_scan_mutates_nothing(tmp_path):
    kd = _kernel_db(tmp_path / "k.sqlite")
    before = Path(kd).read_bytes()
    vd = tmp_path / "ventures"
    _ws(vd, "acme")
    scan(vd, kd)
    assert Path(kd).read_bytes() == before


def test_intake_files_gaps_and_draft_candidates(tmp_path):
    vd = tmp_path / "ventures"
    _ws(vd, "acme")
    doc = scan(vd, None)
    op = Operator(str(tmp_path / "ops.db"))
    out = file_intake(op, doc, max_candidates=5)
    assert out["authorizes"] is False and out["executes"] is False
    assert len(out["gaps_filed"]) >= 15  # most catalog is unmeasured
    assert len(out["candidates_drafted"]) == 5
    rows = op.db.execute(
        "SELECT status, mechanism FROM capability_gaps").fetchall()
    assert rows and all(r["status"] == "open" for r in rows)
    assert all(r["mechanism"] for r in rows)
    cands = op.db.execute(
        "SELECT status, falsifiers FROM improvement_candidates").fetchall()
    assert len(cands) == 5
    assert all(c["status"] == "proposed" for c in cands)
    assert all(c["falsifiers"] for c in cands)


def test_intake_dedupes_on_rerun(tmp_path):
    vd = tmp_path / "ventures"
    _ws(vd, "acme")
    doc = scan(vd, None)
    op = Operator(str(tmp_path / "ops.db"))
    first = file_intake(op, doc, max_candidates=8)
    gaps1 = op.db.execute(
        "SELECT COUNT(*) c FROM capability_gaps").fetchone()["c"]
    cand1 = op.db.execute(
        "SELECT COUNT(*) c FROM improvement_candidates").fetchone()["c"]
    second = file_intake(op, doc, max_candidates=8)
    gaps2 = op.db.execute(
        "SELECT COUNT(*) c FROM capability_gaps").fetchone()["c"]
    cand2 = op.db.execute(
        "SELECT COUNT(*) c FROM improvement_candidates").fetchone()["c"]
    assert first["gaps_filed"] and not second["gaps_filed"]
    assert gaps2 == gaps1  # no duplicate gap piles on rerun
    assert cand2 <= cand1 + 8  # pending-cap respected


def test_unimplemented_capabilities_get_gaps_not_candidates(tmp_path):
    """implementation=None means nothing to run — the gap is real and
    filed, but a draft candidate whose falsifier can never be satisfied
    by a system-executable path would just clog MAX_PENDING."""
    vd = tmp_path / "ventures"
    _ws(vd, "acme")
    doc = scan(vd, None)
    op = Operator(str(tmp_path / "ops.db"))
    file_intake(op, doc, max_candidates=20)
    cand_caps = {r["capability"] for r in op.db.execute(
        "SELECT DISTINCT g.capability FROM improvement_candidates c "
        "JOIN capability_gaps g ON g.id=c.gap_id")}
    gaps = {r["capability"] for r in op.db.execute(
        "SELECT capability FROM capability_gaps")}
    assert "leadership_and_team_building" in gaps
    assert "leadership_and_team_building" not in cand_caps
    assert "partnerships_and_fundraising" not in cand_caps
    assert "relationships_and_trust" not in cand_caps


def test_intake_rejects_foreign_doc(tmp_path):
    op = Operator(str(tmp_path / "ops.db"))
    try:
        file_intake(op, {"protocol_id": "other"})
        assert False
    except ValueError:
        pass


def test_gap_history_is_the_sim_problem_view(tmp_path):
    """SIM record m_i = (c_i, [(a,o,p)]_j): the recurring problem plus
    ordered attempts with predicted/observed outcomes."""
    from ops import SelfImproveLoop
    op = Operator(str(tmp_path / "ops.db"))
    loop = SelfImproveLoop(op)
    gid = loop.record_capability("negotiation", current=0.0, target=1.0)
    cid = loop.propose(gid, hypothesis="run bounded offer versions",
                       expected_gain=1.0)
    loop.report_delta(cid, deltas={"negotiation": 0.0}, collateral={},
                      notes="no counterparty")
    h = loop.gap_history("negotiation")
    assert h["n_attempts"] == 1 and len(h["gaps"]) == 1
    a = h["attempts"][0]
    assert a["expected_gain"] == 1.0           # predicted
    assert a["observed"]["decision"] == "reject"
    assert a["observed"]["deltas"] == {"negotiation": 0.0}  # observed
    assert loop.gap_history("nonexistent")["n_attempts"] == 0


def test_prediction_calibration_pairs_expected_with_realized(tmp_path):
    import json as _json
    op = Operator(str(tmp_path / "ops.db"))
    from ops import SelfImproveLoop
    loop = SelfImproveLoop(op)
    gid = loop.record_capability("sales", current=0.5, target=1.0)
    cid = loop.propose(gid, hypothesis="h", expected_gain=0.4)
    op.db.execute(
        "INSERT INTO delta_reports(candidate_id,deltas,collateral,"
        "decision,created_at) VALUES(?,?,?,?,?)",
        (cid, _json.dumps({"sales": 0.1}), "{}", "evaluated", 1.0))
    op.db.commit()
    cal = loop.prediction_calibration()
    assert cal["n"] == 1 and cal["mean_expected"] == 0.4
    assert cal["mean_realized"] == 0.1
    assert cal["mean_abs_error"] == 0.3
    # empty store -> machinery reports n=0, not a fabricated number
    op2 = Operator(str(tmp_path / "ops2.db"))
    SelfImproveLoop(op2)
    assert SelfImproveLoop(op2).prediction_calibration()["n"] == 0


def test_intake_never_redrafts_a_rejected_hypothesis(tmp_path):
    """Anti-repeat: once a drafted hypothesis is rejected, a rerun of
    the intake must not propose the identical attempt again."""
    from ops import SelfImproveLoop
    vd = tmp_path / "ventures"
    _ws(vd, "acme")
    doc = scan(vd, None)
    op = Operator(str(tmp_path / "ops.db"))
    file_intake(op, doc, max_candidates=8)
    loop = SelfImproveLoop(op)
    rows = op.db.execute(
        "SELECT id, hypothesis FROM improvement_candidates").fetchall()
    for r in rows:  # reject everything
        loop.report_delta(r["id"], deltas={}, collateral={},
                          notes="triage")
    file_intake(op, doc, max_candidates=8)   # rerun
    fresh = {r["hypothesis"] for r in op.db.execute(
        "SELECT hypothesis FROM improvement_candidates WHERE "
        "status != 'rejected'")}
    rejected = loop.rejected_hypotheses()
    assert rejected == {r["hypothesis"] for r in rows}
    assert not (fresh & rejected)  # no rejected attempt re-drafted


def test_commercial_event_kinds_evidence_the_business_loop(tmp_path):
    """The falsifiers for sales/payment/delivery/retention become
    reachable when CommercialCycle writes real rows — the kind-filtered
    matcher must see them, and absent tables must read as zero."""
    kd = tmp_path / "k.sqlite"
    con = sqlite3.connect(kd)
    con.execute("CREATE TABLE commercial_events"
                "(id INTEGER PRIMARY KEY, kind TEXT)")
    con.execute("INSERT INTO commercial_events(kind) VALUES "
                "('acceptance'),('payment'),('delivery'),"
                "('support'),('followup')")
    con.commit()
    con.close()
    doc = scan(tmp_path / "ventures", kd)
    assert _cap(doc, "sales")["evidence_n"] == 1
    assert _cap(doc, "payment_reconciliation")["evidence_n"] == 1
    assert _cap(doc, "delivery_and_quality")["evidence_n"] == 1
    assert _cap(doc, "customer_support")["evidence_n"] == 1
    assert _cap(doc, "retention")["evidence_n"] == 1
    # commercial_offers absent -> negotiation's falsifier stays open
    assert _cap(doc, "negotiation")["level"] == 0
    for m in doc["capabilities"]:
        assert m["level"] <= 2  # kernel rows alone can't review/outcome


def test_every_catalog_capability_has_a_declared_map():
    from ops.entrepreneur_capabilities import capability_catalog
    names = {c["capability"] for c in capability_catalog()}
    assert names == set(EVIDENCE_MAP), \
        f"catalog/map drift: {names ^ set(EVIDENCE_MAP)}"
    assert len(LEVELS) - 1 == TARGET_LEVEL
