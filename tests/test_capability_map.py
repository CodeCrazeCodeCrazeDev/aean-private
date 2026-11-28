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
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ops import Operator  # noqa: E402
from ops.capability_map import (EVIDENCE_MAP, LEVELS, TARGET_LEVEL,
                                file_intake, measure_capability,
                                scan)  # noqa: E402


def _row(**kw):
    return {"hash": "0", "previous_hash": "0", "created_at": "t", **kw}


def _write_ledger(d: Path, name: str, rows: list) -> None:
    d.mkdir(parents=True, exist_ok=True)
    with open(d / f"{name}.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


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
    _write_ledger(vd, "acme", [
        _row(kind="venture", basis="operator_input"),
        _row(kind="evidence", basis="reported_by_source", claim="x"),
        _row(kind="proposal", basis="draft", alternatives="['a','b']",
             evidence_ids="['e1']"),
        _row(kind="review", basis="operator_input", approved="True"),
        _row(kind="result", basis="reported_by_source",
             metric="responsiveness_mention_rate"),
        _row(kind="artifact", basis="draft", artifact_type="crm_note"),
    ])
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
    _write_ledger(vd, "acme", [
        _row(kind="artifact", basis="draft", artifact_type="crm_note"),
    ])
    doc = scan(vd, None)
    cu = _cap(doc, "customer_understanding")
    assert cu["level"] == 1 and cu["level_name"] == "draft_activity"
    assert cu["evidence_n"] == 0 and cu["produced_n"] == 1


def test_review_without_real_rows_does_not_lift(tmp_path):
    vd = tmp_path / "ventures"
    _write_ledger(vd, "acme", [
        _row(kind="artifact", basis="draft", artifact_type="crm_note"),
        _row(kind="review", basis="operator_input", approved="True"),
    ])
    doc = scan(vd, None)
    assert _cap(doc, "customer_understanding")["level"] == 1


def test_simulated_and_proxy_basis_never_count(tmp_path):
    vd = tmp_path / "ventures"
    _write_ledger(vd, "acme", [
        _row(kind="venture", basis="simulated"),
        _row(kind="result", basis="proxy", metric="responsiveness"),
        _row(kind="result", basis="counterfactual", metric="r"),
    ])
    doc = scan(vd, None)
    assert _cap(doc, "opportunity_discovery")["level"] == 0
    assert _cap(doc, "customer_understanding")["level"] == 0


def test_excluded_ventures_never_contribute(tmp_path):
    vd = tmp_path / "ventures"
    _write_ledger(vd, "demo-synth-x", [
        _row(kind="venture", basis="operator_input"),
        _row(kind="evidence", basis="observed", claim="fake"),
    ])
    doc = scan(vd, None)
    assert _cap(doc, "opportunity_discovery")["level"] == 0
    assert _cap(doc, "market_and_competitor_research")["level"] == 0


def test_scan_mutates_nothing(tmp_path):
    kd = _kernel_db(tmp_path / "k.sqlite")
    before = Path(kd).read_bytes()
    vd = tmp_path / "ventures"
    _write_ledger(vd, "acme", [_row(kind="venture", basis="observed")])
    scan(vd, kd)
    assert Path(kd).read_bytes() == before


def test_intake_files_gaps_and_draft_candidates(tmp_path):
    vd = tmp_path / "ventures"
    _write_ledger(vd, "acme", [_row(kind="venture", basis="observed")])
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
    _write_ledger(vd, "acme", [_row(kind="venture", basis="observed")])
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
    _write_ledger(vd, "acme", [_row(kind="venture", basis="observed")])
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


def test_every_catalog_capability_has_a_declared_map():
    from ops.entrepreneur_capabilities import capability_catalog
    names = {c["capability"] for c in capability_catalog()}
    assert names == set(EVIDENCE_MAP), \
        f"catalog/map drift: {names ^ set(EVIDENCE_MAP)}"
    assert len(LEVELS) - 1 == TARGET_LEVEL
