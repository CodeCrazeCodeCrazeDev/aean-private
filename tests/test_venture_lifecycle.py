"""venture-lifecycle-v1 — read-only projection of venture ledgers onto
the five-stage AEI lifecycle."""

import json
import sqlite3
from datetime import date

import pytest

from aean.memory import VentureWorkspace
from ops import venture_lifecycle as vl

TODAY = date.today().isoformat()


def _ledger(tmp_path, vid="v1"):
    return VentureWorkspace(str(tmp_path / f"{vid}.jsonl"),
                            venture_id=vid, business_type="test-venture")


def _full_venture(tmp_path):
    ws = _ledger(tmp_path)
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
    counts = doc["stages"]["operate"]["signals"]
    assert counts["kernel_venture_id"] == vid and counts["tasks"] == 1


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


def test_summarize_lists_all_ventures(tmp_path):
    _full_venture(tmp_path)
    _ledger(tmp_path, "v2")
    out = vl.summarize(str(tmp_path))
    ids = {r["venture_id"] for r in out["ventures"]}
    assert ids == {"v1", "v2"}
    assert out["mutates"] is False and out["authorizes"] is False
    assert out["exit_gates_verified"] is False


def test_contract_drift_is_reported_not_fatal(tmp_path):
    ws = _ledger(tmp_path)
    doc = vl.project_venture(str(tmp_path), "v1",
                             contract_path=str(tmp_path / "nope.json"))
    assert doc["contract_bound"] is False
    assert doc["contract_errors"]
