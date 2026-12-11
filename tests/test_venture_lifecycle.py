"""venture-lifecycle-v1 — read-only projection of venture ledgers onto
the five-stage AEI lifecycle."""

import json
import sqlite3
from datetime import date
from pathlib import Path

import pytest

from aean.memory import VentureWorkspace
from ops import venture_lifecycle as vl

TODAY = date.today().isoformat()


def _ledger(tmp_path, vid="v1", btype="test-venture"):
    return VentureWorkspace(str(tmp_path / f"{vid}.jsonl"),
                            venture_id=vid, business_type=btype)


def _full_venture(tmp_path, btype="test-venture"):
    ws = _ledger(tmp_path, btype=btype)
    ev = ws.add_evidence("pain claim", "src-1", "2026-11-01",
                         "2026-11-01", "reported_by_source")
    prop = ws.draft_experiment(
        "hyp", "metric", 0.5, 0.0, "stop",
        ["alt"], [ev["id"]], what_would_change="x would change it",
        failure_modes=["f"], permissions_needed=["manual_operator_execution"])
    ws.review_experiment(prop["id"], "operator", approve=True)
    ws.record_result(prop["id"], 0.4, "src-1", TODAY, TODAY)
    art = ws.draft_artifact(prop["id"], "outreach", "draft text", "req-1")
    ws.review_artifact(art["id"], "operator", approve=True)
    return ws, prop, art


def test_empty_ledger_is_pre_lifecycle(tmp_path):
    ws = _ledger(tmp_path)
    view_events = vl.ledger_read.parse_events(str(tmp_path / "v1.jsonl"))
    view = vl.ledger_read.LedgerView(
        path=str(tmp_path / "v1.jsonl"), events=view_events,
        chain=vl.ledger_read.verify_chain(view_events))
    doc = vl.project(view)
    assert doc["position"] == "create"  # genesis event only
    assert "discover stage" in doc["next_step"] or "skipped" in doc["next_step"]
    assert doc["stages"]["discover"]["coverage"] == "no_records"
    assert doc["stages"]["create"]["coverage"] == "records_present"
    assert doc["stages"]["validate"]["coverage"] == "no_records"
    assert doc["stages"]["operate"]["coverage"] == "no_kernel_view"
    assert doc["exit_gates_verified"] is False
    assert doc["mutates"] is False and doc["authorizes"] is False


def test_full_venture_covers_all_ledger_stages(tmp_path):
    ws, prop, art = _full_venture(tmp_path)
    doc = vl.project_venture(str(tmp_path), "v1")
    cov = {s: doc["stages"][s]["coverage"] for s in vl.STAGES}
    assert cov["discover"] == "records_present"
    assert cov["create"] == "records_present"
    assert cov["validate"] == "records_present"
    assert cov["operate"] == "no_kernel_view"
    assert cov["manage"] == "no_records"
    assert doc["position"] == "validate"
    sig = doc["stages"]["validate"]["signals"]
    assert sig["proposals"] == 1 and sig["approved_proposals"] == 1
    assert sig["closed_proposals"] == 1
    assert doc["stages"]["discover"]["signals"]["sourced_evidence"] == 1
    assert doc["contract_bound"] is True
    assert doc["stages"]["validate"]["exit_gate"]
    assert "validate exit gate" in doc["next_step"]
    assert "operator-verified" in doc["next_step"]


def test_reopen_and_correction_move_manage(tmp_path):
    ws, prop, art = _full_venture(tmp_path)
    out = ws.record_outcomes(prop["id"], {"complaints": 2}, "src-1",
                             TODAY, TODAY)
    ws.reopen_on_outcome(prop["id"], out["id"], "harm_outcome:complaints")
    doc = vl.project_venture(str(tmp_path), "v1")
    assert doc["stages"]["manage"]["coverage"] == "records_present"
    assert doc["stages"]["manage"]["signals"]["reopen_records"] == 1
    assert doc["position"] == "manage"


def test_kernel_counts_drive_operate_coverage(tmp_path):
    ws, prop, art = _full_venture(tmp_path)
    db = tmp_path / "k.sqlite"
    import ops.kernel as kernel_mod
    op = kernel_mod.Operator(str(db))
    vid = op.create_venture("v1")
    # bare venture, no tasks/receipts -> no_operate_records
    doc = vl.project_venture(str(tmp_path), "v1", kernel_db=str(db))
    assert doc["stages"]["operate"]["coverage"] == "no_operate_records"
    # add a task -> kernel_records_present
    op.spawn_task(vid, "probe", {"x": 1})
    doc = vl.project_venture(str(tmp_path), "v1", kernel_db=str(db))
    op.db.close()
    assert doc["stages"]["operate"]["coverage"] == "kernel_records_present"
    counts = doc["stages"]["operate"]["signals"]["kernel"]
    assert counts["kernel_venture_id"] == vid and counts["tasks"] == 1


def test_outcome_order_tables_count_toward_operate(tmp_path):
    ws, prop, art = _full_venture(tmp_path)
    db = tmp_path / "k.sqlite"
    import ops.kernel as kernel_mod
    op = kernel_mod.Operator(str(db))
    vid = op.create_venture("v1")
    # minimal outcome_orders table — count path only needs venture_id
    op.db.execute("CREATE TABLE outcome_orders("
                  "order_id TEXT PRIMARY KEY, venture_id INTEGER)")
    op.db.execute("INSERT INTO outcome_orders VALUES('oo-1', ?)", (vid,))
    op.db.execute("CREATE TABLE outcome_disputes("
                  "dispute_id TEXT PRIMARY KEY, venture_id INTEGER)")
    op.db.commit()
    doc = vl.project_venture(str(tmp_path), "v1", kernel_db=str(db))
    op.db.close()
    kernel = doc["stages"]["operate"]["signals"]["kernel"]
    assert kernel["outcome_orders"]["outcome_orders"] == 1
    assert kernel["outcome_orders"]["outcome_disputes"] == 0
    assert kernel["outcome_orders"].get("outcome_packages", 0) == 0
    assert doc["stages"]["operate"]["coverage"] == "kernel_records_present"


def test_overdue_predictions_flagged_in_validate(tmp_path):
    ws, prop, art = _full_venture(tmp_path)
    # drafted but never reviewed/resulted proposal
    ev2 = ws.add_evidence("second claim", "src-1", "2026-11-01",
                          "2026-11-01", "observed")
    prop2 = ws.draft_experiment(
        "hyp2", "metric2", 0.3, 0.0, "stop2", ["alt2"], [ev2["id"]],
        what_would_change="y", failure_modes=["f2"],
        permissions_needed=["manual_operator_execution"])
    (tmp_path / "v1-metrics.json").write_text(json.dumps([
        {"id": "overdue_m", "proposal_id": prop2["id"],
         "numerator": {"field": "x", "value": "y"},
         "denominator": {"field": "a", "value": "b"},
         "min_n": 5, "stop_after": "2000-01-01"},
        {"id": "closed_m", "proposal_id": prop["id"],
         "numerator": {"field": "x", "value": "y"},
         "denominator": {"field": "a", "value": "b"},
         "min_n": 5, "stop_after": "2000-01-01"},
    ]), encoding="utf-8")
    doc = vl.project_venture(str(tmp_path), "v1")
    sig = doc["stages"]["validate"]["signals"]
    assert sig["registry_specs"] == 2
    assert sig["overdue_metrics"] == ["overdue_m"]  # closed one is paired


def test_idless_proposal_survives_validate_signals(tmp_path):
    """validate signals build by_id from proposal events — an id-less
    event (from the tolerant ledger parse) must not KeyError the
    whole projection."""
    ws, prop, art = _full_venture(tmp_path)
    evs = [json.loads(l) for l in
           (tmp_path / "v1.jsonl").read_text(
               encoding="utf-8").splitlines()]
    evs.append({"kind": "proposal", "text": "no id"})
    (tmp_path / "v1.jsonl").write_text(
        "".join(json.dumps(e, sort_keys=True) + "\n" for e in evs),
        encoding="utf-8")
    doc = vl.project_venture(str(tmp_path), "v1")
    sig = doc["stages"]["validate"]["signals"]
    assert sig["proposals"] >= 2


def test_kernel_oversight_records_evidence_manage(tmp_path):
    ws, prop, art = _full_venture(tmp_path)
    db = tmp_path / "k.sqlite"
    import ops.kernel as kernel_mod
    op = kernel_mod.Operator(str(db))
    vid = op.create_venture("v1")
    op.db.execute("CREATE TABLE outcome_disputes("
                  "dispute_id TEXT PRIMARY KEY, venture_id INTEGER)")
    op.db.execute("INSERT INTO outcome_disputes VALUES('d-1', ?)", (vid,))
    op.db.commit()
    doc = vl.project_venture(str(tmp_path), "v1", kernel_db=str(db))
    op.db.close()
    manage = doc["stages"]["manage"]
    assert manage["coverage"] == "records_present"
    assert manage["signals"]["kernel_management"]["outcome_disputes"] == 1
    assert doc["position"] == "manage"


def test_missing_kernel_venture_and_broken_chain(tmp_path):
    ws, prop, art = _full_venture(tmp_path)
    db = tmp_path / "k.sqlite"
    import ops.kernel as kernel_mod
    op = kernel_mod.Operator(str(db))
    op.create_venture("other")
    op.db.close()
    doc = vl.project_venture(str(tmp_path), "v1", kernel_db=str(db))
    assert doc["stages"]["operate"]["coverage"] == "venture_not_in_kernel"

    # tamper: reader must not crash, chain_ok False
    path = tmp_path / "v1.jsonl"
    lines = path.read_text().splitlines()
    bad = json.loads(lines[-1])
    bad["claim"] = "tampered"
    lines[-1] = json.dumps(bad)
    path.write_text("\n".join(lines) + "\n")
    doc = vl.project_venture(str(tmp_path), "v1")
    assert doc["chain_ok"] is False
    assert doc["position"]  # still projects


def test_semantically_invalid_ledger_cannot_advance_position(tmp_path):
    ws, prop, art = _full_venture(tmp_path)
    ev2 = ws.add_evidence("second claim", "src-1", "2026-11-01",
                          "2026-11-01", "observed")
    prop2 = ws.draft_experiment(
        "hyp2", "metric2", 0.3, 0.0, "stop2", ["alt2"], [ev2["id"]],
        what_would_change="y", failure_modes=["f2"],
        permissions_needed=["manual_operator_execution"])
    ws._append("result", proposal_id=prop2["id"], metric="metric2",
               metric_value=0.5, observed_at=TODAY, known_at=TODAY,
               source_id="src-1", basis="observed")

    doc = vl.project_venture(str(tmp_path), "v1")

    assert doc["chain_ok"] is True
    assert doc["semantic_ok"] is False
    assert doc["ok"] is False and doc["trusted"] is False
    assert doc["position"] == "pre_lifecycle"
    assert doc["stages"]["validate"]["coverage"] == "records_unverified"
    assert doc["stages"]["validate"]["signals"]["proposals"] == 2
    assert "repair venture ledger" in doc["next_step"]

    summary = vl.summarize(str(tmp_path))
    row = summary["ventures"][0]
    assert row["chain_ok"] is True
    assert row["semantic_ok"] is False
    assert row["ok"] is False


def test_marketplace_counts_and_operate_coverage(tmp_path):
    ws, prop, art = _full_venture(tmp_path)
    mkt = tmp_path / "mkt"
    mkt.mkdir()
    (mkt / "work_orders.json").write_text(json.dumps({
        "contract": "work-order-v1",
        "orders": {"wo-1": {"state": "quoted", "venture_id": "v1"},
                   "wo-2": {"state": "quoted", "venture_id": "other"}},
        "idempotency": {}}), encoding="utf-8")
    (mkt / "packages.json").write_text(json.dumps({
        "contract": "package-registry-v1",
        "catalog": {"pkg-1": {"versions": {}}}}), encoding="utf-8")
    counts = vl.marketplace_counts(str(mkt), "v1")
    assert counts["total_records"] == 3
    assert counts["venture_linked"] == 1
    assert counts["files"]["work_orders.json"]["matched_by"] == "contract"

    doc = vl.project_venture(str(tmp_path), "v1",
                             marketplace_dir=str(mkt))
    op = doc["stages"]["operate"]
    assert op["coverage"] == "marketplace_records_present"
    assert op["signals"]["marketplace"]["venture_linked"] == 1
    assert doc["position"] == "operate"

    # no venture-linked records -> coverage stays honest
    doc2 = vl.project_venture(str(tmp_path), "v2-missing",
                              marketplace_dir=str(mkt))
    # v2-missing has no ledger -> empty view, operate still mkt-linked? no:
    # venture_id 'v2-missing' matches nothing
    assert doc2["stages"]["operate"]["coverage"] in (
        "no_kernel_view", "venture_not_in_kernel")


def test_marketplace_unknown_contract_fails_closed(tmp_path):
    mkt = tmp_path / "mkt"
    mkt.mkdir()
    (mkt / "mystery.json").write_text(json.dumps({
        "contract": "unknown-v9", "stuff": {"a": 1}}), encoding="utf-8")
    counts = vl.marketplace_counts(str(mkt), "v1")
    assert counts["files"]["mystery.json"]["records"] is None
    assert counts["files"]["mystery.json"]["matched_by"] is None


def test_summarize_lists_all_ventures(tmp_path):
    _full_venture(tmp_path)
    _ledger(tmp_path, "v2")
    out = vl.summarize(str(tmp_path))
    ids = {r["venture_id"] for r in out["ventures"]}
    assert ids == {"v1", "v2"}
    assert out["mutates"] is False and out["authorizes"] is False
    assert out["exit_gates_verified"] is False


@pytest.mark.parametrize(
    "btype", ["service", "b2b_software", "marketplace"])
def test_full_lifecycle_traversal_covers_all_stages(tmp_path, btype):
    """One venture exercising every stage: evidence (discover) ->
    artifact + proposal (create) -> review + result (validate) ->
    kernel task + marketplace order (operate) -> outcome + reopen +
    correction (manage). Parametrized over business_type — the
    projection never branches on venture type."""
    ws, prop, art = _full_venture(tmp_path, btype)
    out = ws.record_outcomes(prop["id"], {"complaints": 0}, "src-1",
                             TODAY, TODAY)
    ws.reopen_on_outcome(prop["id"], out["id"], "new_evidence")
    ws.correct_evidence(ws.events[1]["id"], "typo", corrected_by="op")
    # operate: kernel task + marketplace order
    db = tmp_path / "k.sqlite"
    import ops.kernel as kernel_mod
    op = kernel_mod.Operator(str(db))
    kid = op.create_venture("v1")
    op.spawn_task(kid, "deliver", {"x": 1})
    op.db.close()
    mkt = tmp_path / "mkt"
    mkt.mkdir()
    (mkt / "work_orders.json").write_text(json.dumps({
        "contract": "work-order-v1",
        "orders": {"wo-1": {"state": "executing", "venture_id": "v1"}},
        "idempotency": {}}), encoding="utf-8")
    doc = vl.project_venture(str(tmp_path), "v1", kernel_db=str(db),
                             marketplace_dir=str(mkt))
    cov = {s: doc["stages"][s]["coverage"] for s in vl.STAGES}
    assert cov == {
        "discover": "records_present", "create": "records_present",
        "validate": "records_present", "operate": "kernel_records_present",
        "manage": "records_present"}
    assert doc["position"] == "manage"
    assert doc["business_type"] == btype
    assert doc["skipped_stages"] == []
    assert "manage exit gate" in doc["next_step"]


def test_contract_drift_is_reported_not_fatal(tmp_path):
    ws = _ledger(tmp_path)
    doc = vl.project_venture(str(tmp_path), "v1",
                             contract_path=str(tmp_path / "nope.json"))
    assert doc["contract_bound"] is False
    assert doc["contract_errors"]


_REPO = Path(__file__).resolve().parents[1]
_CONTRACT_JSON = _REPO / vl.DEFAULT_CONTRACT


def test_reordered_contract_stages_flagged(tmp_path):
    """Same stage set, wrong order — must be flagged, not silently
    used for exit gates."""
    contract = json.loads(_CONTRACT_JSON.read_text(encoding="utf-8"))
    contract["venture_lifecycle"] = list(
        reversed(contract["venture_lifecycle"]))
    bad = tmp_path / "reordered.json"
    bad.write_text(json.dumps(contract), encoding="utf-8")
    _ledger(tmp_path)
    doc = vl.project_venture(str(tmp_path), "v1", contract_path=str(bad))
    assert any("order" in e for e in doc["contract_errors"])


def test_code_stages_match_contract_order():
    """STAGES is the execution order — it must equal the contract's
    declared stage order, not just the same set."""
    contract = json.loads(_CONTRACT_JSON.read_text(encoding="utf-8"))
    declared = tuple(s["id"] for s in contract["venture_lifecycle"])
    assert vl.STAGES == declared
