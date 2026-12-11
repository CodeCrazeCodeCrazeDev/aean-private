"""Structural consistency checks remain read-only and fail closed."""
from __future__ import annotations

import json
import sqlite3

import pytest

from aean.memory import VentureWorkspace
from ops.kernel import Operator
from ops.store_consistency import (
    SYSTEMS_OF_RECORD, audit_stores, reconcile_venture_kernel)


def _stores(tmp_path):
    db = tmp_path / "kernel.sqlite"
    op = Operator(str(db))
    op.create_venture("consistency-fixture")
    op.db.close()

    ledger = tmp_path / "consistency-fixture.jsonl"
    workspace = VentureWorkspace(
        str(ledger), "consistency-fixture", business_type="synthetic")
    workspace.add_evidence(
        "synthetic observation", "fixture-source",
        "2026-11-14", "2026-11-14", basis="observed")

    catalog = tmp_path / "packages.json"
    catalog.write_text(json.dumps({
        "contract": "package-registry-v1",
        "packages": {"fixture": {"state": "draft"}},
    }), encoding="utf-8")
    return db, ledger, catalog


def test_valid_three_store_audit_is_read_only(tmp_path):
    db, ledger, catalog = _stores(tmp_path)
    before = {path: path.read_bytes() for path in (db, ledger, catalog)}

    result = audit_stores(
        kernel_db=db, venture_ledgers=[ledger], catalogs=[catalog])

    assert result["valid"], result["errors"]
    assert result["union_summary"]["stores"] == 3
    assert all(row["unchanged"] for row in result["stores"])
    assert all(path.read_bytes() == content for path, content in before.items())
    assert result["mutates"] is False
    assert result["cross_store_atomicity"] is False
    assert result["semantic_cross_store_reconciliation"] is False


def test_tampered_jsonl_chain_fails_closed(tmp_path):
    db, ledger, catalog = _stores(tmp_path)
    events = [json.loads(line) for line in ledger.read_text().splitlines()]
    events[-1]["claim"] = "tampered"
    ledger.write_text("\n".join(json.dumps(row) for row in events) + "\n")

    result = audit_stores(
        kernel_db=db, venture_ledgers=[ledger], catalogs=[catalog])

    assert not result["valid"]
    assert any("jsonl event chain invalid" in error for error in result["errors"])


def test_signed_semantically_invalid_jsonl_fails_audit(tmp_path):
    db, ledger, catalog = _stores(tmp_path)
    ws = VentureWorkspace(str(ledger), "consistency-fixture",
                          business_type="synthetic")
    import datetime
    today = datetime.date.today().isoformat()
    ws._append("result", proposal_id="missing", metric="reply_rate",
               metric_value=0.5, observed_at=today, known_at=today,
               source_id="fixture-source", basis="observed")

    result = audit_stores(
        kernel_db=db, venture_ledgers=[ledger], catalogs=[catalog])
    store = next(row for row in result["stores"] if row["kind"] == "jsonl")

    assert not result["valid"]
    assert store["event_chain"]["ok"] is False
    assert "missing proposal" in store["event_chain"]["reason"]
    assert any("jsonl semantic validation invalid" in error
               for error in result["errors"])


def test_tampered_kernel_chain_fails_closed(tmp_path):
    db, ledger, catalog = _stores(tmp_path)
    con = sqlite3.connect(db)
    con.execute("UPDATE events SET data='tampered' WHERE id=("
                "SELECT MIN(id) FROM events)")
    con.commit()
    con.close()

    result = audit_stores(
        kernel_db=db, venture_ledgers=[ledger], catalogs=[catalog])

    assert not result["valid"]
    assert any("sqlite event chain invalid" in error for error in result["errors"])


def test_malformed_or_contractless_catalog_fails_closed(tmp_path):
    malformed = tmp_path / "bad.json"
    malformed.write_text("{", encoding="utf-8")
    missing_contract = tmp_path / "unknown.json"
    missing_contract.write_text(json.dumps({"items": {}}), encoding="utf-8")

    first = audit_stores(catalogs=[malformed])
    second = audit_stores(catalogs=[missing_contract])

    assert not first["valid"] and any(
        "store unreadable" in error for error in first["errors"])
    assert not second["valid"] and any(
        "catalog contract missing" in error for error in second["errors"])


def test_duplicate_physical_store_is_rejected(tmp_path):
    _, _, catalog = _stores(tmp_path)
    result = audit_stores(catalogs=[catalog, catalog])
    assert not result["valid"]
    assert any("same physical store" in error for error in result["errors"])


def test_system_of_record_registry_exposes_derived_views_as_non_authoritative():
    assert SYSTEMS_OF_RECORD[
        "authority_execution_and_outcome_orders"]["backend"] == "sqlite"
    assert SYSTEMS_OF_RECORD[
        "venture_experiment_history"]["backend"] == "jsonl"
    assert SYSTEMS_OF_RECORD[
        "legacy_marketplace_registries"]["backend"] == "json"
    assert SYSTEMS_OF_RECORD[
        "cross_store_lifecycle_and_evidence_views"]["authoritative"] is False


def _recon_ledger(tmp_path, name="recon-v", filename=None):
    ws = VentureWorkspace(str(tmp_path / (filename or f"{name}.jsonl")),
                          name, business_type="synthetic")
    ev = ws.add_evidence("synthetic observation", "fixture-source",
                         "2026-11-14", "2026-11-14", basis="observed")
    prop = ws.draft_experiment(
        "replies come", "reply_rate", 0.2, 0.0, "stop",
        ["alt"], [ev["id"]], what_would_change="x",
        failure_modes=["y"], permissions_needed=["email_send"])
    return ws, ev, prop


def test_reconcile_venture_kernel_consistent(tmp_path):
    db = tmp_path / "kernel.sqlite"
    op = Operator(str(db))
    op.create_venture("recon-v")
    op.db.close()
    ws, ev, prop = _recon_ledger(tmp_path)
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)
    import datetime
    today = datetime.date.today().isoformat()
    ws.record_result(prop["id"], 0.5, source_id="fixture-source",
                     observed_at=today, known_at=today)

    result = audit_stores(kernel_db=db,
                          venture_ledgers=[tmp_path / "recon-v.jsonl"])
    rec = result["venture_kernel_reconciliation"][0]
    assert result["valid"], result["errors"]
    assert rec["status"] == "consistent" and rec["checked"] == 1
    assert rec["kernel_reports"] == 0
    assert rec["chain_verified"] is True
    assert rec["semantic_verified"] is True


def test_reconcile_flags_unapproved_result(tmp_path):
    db = tmp_path / "kernel.sqlite"
    op = Operator(str(db))
    op.create_venture("recon-v")
    op.db.close()
    ws, ev, prop = _recon_ledger(tmp_path)
    # bypass record_result's guard: a result with no approved review
    import datetime
    today = datetime.date.today().isoformat()
    ws._append("result", proposal_id=prop["id"], metric="reply_rate",
               metric_value=0.5, observed_at=today,
               known_at=today, source_id="fixture-source",
               basis="reported_by_source")

    result = audit_stores(kernel_db=db,
                          venture_ledgers=[tmp_path / "recon-v.jsonl"])
    rec = result["venture_kernel_reconciliation"][0]
    assert not result["valid"]
    assert rec["status"] == "mismatch"
    assert rec["chain_verified"] is True
    assert rec["semantic_verified"] is False
    assert rec["checked"] == 0
    assert any("no approved review" in e for e in rec["errors"])


def test_reconcile_flags_committed_report_without_verifier(tmp_path):
    db = tmp_path / "kernel.sqlite"
    op = Operator(str(db))
    vid = op.create_venture("recon-v")
    op.db.execute(
        "INSERT INTO reports(venture_id,task_id,agent_id,claim,"
        "provenance,confidence,evidence,opportunity_id,content_hash,"
        "known_at,status,verifier_id,verified_at,created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (vid, None, "agent", "claim", "reported_by_source", 0.5,
         "[]", None, "hash", 0.0, "committed", None, None, 0.0))
    op.db.commit()
    op.db.close()
    _recon_ledger(tmp_path)  # ledger with no results -> checked=0

    result = audit_stores(kernel_db=db,
                          venture_ledgers=[tmp_path / "recon-v.jsonl"])
    rec = result["venture_kernel_reconciliation"][0]
    assert not result["valid"]
    assert rec["kernel_reports"] == 1
    assert any("committed without verifier linkage" in e
               for e in rec["errors"])


@pytest.mark.parametrize("payload", ["[", "[]", "{\"claim\": NaN}"])
def test_malformed_jsonl_reconciliation_fails_closed(tmp_path, payload):
    db = tmp_path / "kernel.sqlite"
    op = Operator(str(db))
    op.create_venture("bad-jsonl")
    op.db.close()
    ledger = tmp_path / "bad-jsonl.jsonl"
    ledger.write_text(payload + "\n", encoding="utf-8")

    result = audit_stores(kernel_db=db, venture_ledgers=[ledger])
    rec = result["venture_kernel_reconciliation"][0]

    assert not result["valid"]
    assert rec["status"] == "unreadable"
    assert rec["chain_verified"] is False
    assert rec["semantic_verified"] is False
    assert any("jsonl unreadable" in e for e in rec["errors"])


def test_empty_jsonl_reconciliation_reports_semantic_unverified(tmp_path):
    db = tmp_path / "kernel.sqlite"
    op = Operator(str(db))
    op.create_venture("empty-jsonl")
    op.db.close()
    ledger = tmp_path / "empty-jsonl.jsonl"
    ledger.write_text("", encoding="utf-8")

    rec = reconcile_venture_kernel(ledger, db)

    assert rec["status"] == "mismatch"
    assert rec["chain_verified"] is True
    assert rec["semantic_verified"] is False
    assert rec["checked"] == 0
    assert any("genesis" in e for e in rec["errors"])


def test_genesis_identity_is_authoritative_when_filename_differs(tmp_path):
    db = tmp_path / "kernel.sqlite"
    op = Operator(str(db))
    op.create_venture("recon-v")
    op.db.close()
    ws, _, prop = _recon_ledger(tmp_path, filename="restored-name.jsonl")
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)
    import datetime
    today = datetime.date.today().isoformat()
    ws.record_result(prop["id"], 0.5, source_id="fixture-source",
                     observed_at=today, known_at=today, basis="observed")

    rec = reconcile_venture_kernel(
        tmp_path / "restored-name.jsonl", db)

    assert rec["status"] == "consistent", rec["errors"]
    assert rec["venture"] == "recon-v"
    assert rec["filename_venture"] == "restored-name"
    assert any("filename" in w for w in rec["warnings"])


def test_truthy_nonboolean_review_is_not_an_approval(tmp_path):
    db = tmp_path / "kernel.sqlite"
    op = Operator(str(db))
    op.create_venture("recon-v")
    op.db.close()
    ws, _, prop = _recon_ledger(tmp_path)
    import datetime
    today = datetime.date.today().isoformat()
    ws._append("review", proposal_id=prop["id"], reviewer="operator",
               approved="yes", approved_budget=0.0,
               basis="operator_input")
    ws._append("result", proposal_id=prop["id"], metric="reply_rate",
               metric_value=0.5, observed_at=today, known_at=today,
               source_id="fixture-source", basis="observed")

    result = audit_stores(kernel_db=db,
                          venture_ledgers=[tmp_path / "recon-v.jsonl"])
    rec = result["venture_kernel_reconciliation"][0]

    assert not result["valid"]
    assert rec["semantic_verified"] is False
    assert any("invalid approved" in e for e in rec["errors"])


def test_result_before_approval_fails_canonical_semantics(tmp_path):
    db = tmp_path / "kernel.sqlite"
    op = Operator(str(db))
    op.create_venture("sim-v")
    op.db.close()
    ws = VentureWorkspace(str(tmp_path / "sim-v.jsonl"), "sim-v",
                          business_type="synthetic")
    ev = ws.add_evidence("simulated observation", "fixture-source",
                         "2026-11-14", "2026-11-14", basis="simulated")
    prop = ws.draft_experiment(
        "replies come", "reply_rate", 0.2, 0.0, "stop", ["alt"],
        [ev["id"]], what_would_change="x", failure_modes=["y"],
        permissions_needed=["email_send"],
        allow_simulated_evidence=True)
    import datetime
    today = datetime.date.today().isoformat()
    ws._append("result", proposal_id=prop["id"], metric="reply_rate",
               metric_value=0.5, observed_at=today, known_at=today,
               source_id="fixture-source", basis="observed")
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)

    rec = reconcile_venture_kernel(tmp_path / "sim-v.jsonl", db)

    assert rec["status"] == "mismatch"
    assert rec["chain_verified"] is True
    assert rec["semantic_verified"] is False
    assert rec["checked"] == 0
    assert any("no approved review" in e for e in rec["errors"])


def test_simulated_only_premise_fails_cross_store_rule(tmp_path):
    db = tmp_path / "kernel.sqlite"
    op = Operator(str(db))
    op.create_venture("sim-v")
    op.db.close()
    ws = VentureWorkspace(str(tmp_path / "sim-v.jsonl"), "sim-v",
                          business_type="synthetic")
    ev = ws.add_evidence("simulated observation", "fixture-source",
                         "2026-11-14", "2026-11-14", basis="simulated")
    prop = ws.draft_experiment(
        "replies come", "reply_rate", 0.2, 0.0, "stop", ["alt"],
        [ev["id"]], what_would_change="x", failure_modes=["y"],
        permissions_needed=["email_send"],
        allow_simulated_evidence=True)
    ws.review_experiment(prop["id"], "operator", approve=True,
                         approved_budget=0.0)
    import datetime
    today = datetime.date.today().isoformat()
    ws.record_result(prop["id"], 0.5, source_id="fixture-source",
                     observed_at=today, known_at=today, basis="observed")

    rec = reconcile_venture_kernel(tmp_path / "sim-v.jsonl", db)

    assert rec["status"] == "mismatch"
    assert rec["chain_verified"] is True
    assert rec["semantic_verified"] is True
    assert any("simulated, inferred, or proxy" in e
               for e in rec["errors"])


def test_verified_kernel_report_requires_verifier_linkage(tmp_path):
    db = tmp_path / "kernel.sqlite"
    op = Operator(str(db))
    vid = op.create_venture("recon-v")
    op.db.execute(
        "INSERT INTO reports(venture_id,task_id,agent_id,claim,"
        "provenance,confidence,evidence,opportunity_id,content_hash,"
        "known_at,status,verifier_id,verified_at,created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (vid, None, "agent", "claim", "reported_by_source", 0.5,
         "[]", None, "hash", 0.0, "verified", None, None, 0.0))
    op.db.commit()
    op.db.close()
    _recon_ledger(tmp_path)

    rec = reconcile_venture_kernel(tmp_path / "recon-v.jsonl", db)

    assert rec["status"] == "mismatch"
    assert any("verified without verifier linkage" in e
               for e in rec["errors"])


def test_unreadable_sqlite_reconciliation_fails_closed(tmp_path):
    ledger = tmp_path / "bad-db.jsonl"
    VentureWorkspace(str(ledger), "bad-db", "synthetic")
    bad_db = tmp_path / "kernel.sqlite"
    bad_db.write_text("not sqlite", encoding="utf-8")

    result = audit_stores(kernel_db=bad_db, venture_ledgers=[ledger])
    rec = result["venture_kernel_reconciliation"][0]

    assert not result["valid"]
    assert rec["status"] == "mismatch"
    assert any("kernel store unreadable" in e for e in rec["errors"])
