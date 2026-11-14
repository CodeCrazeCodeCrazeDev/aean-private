"""Structural consistency checks remain read-only and fail closed."""
from __future__ import annotations

import json
import sqlite3

from aean.memory import VentureWorkspace
from ops.kernel import Operator
from ops.store_consistency import SYSTEMS_OF_RECORD, audit_stores


def _stores(tmp_path):
    db = tmp_path / "kernel.sqlite"
    op = Operator(str(db))
    op.create_venture("consistency-fixture")
    op.db.close()

    ledger = tmp_path / "venture.jsonl"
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
