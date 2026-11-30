"""Canonical ownership boundaries are explicit, read-only and fail closed."""
from __future__ import annotations

import copy
import json
import shutil
import sqlite3

from aean.memory import VentureWorkspace
from ops.canonical_ownership import (
    OWNERSHIP,
    REQUIRED_FAMILIES,
    audit_canonical_ownership,
    validate_registry,
)


def test_registry_covers_founder_loop_families_without_overclaiming():
    result = validate_registry()
    assert result["valid"], result["errors"]
    assert tuple(OWNERSHIP) == REQUIRED_FAMILIES

    audit = audit_canonical_ownership()
    assert not audit["valid"]
    assert any("at least one authoritative store" in error
               for error in audit["errors"])
    assert audit["summary"]["families"] == 9
    assert audit["ownership_map"]["business_state"]["status"] == "missing"
    assert audit["ownership_map"]["forecasts"]["status"] == "derived_only"
    assert audit["canonical_ownership_complete"] is False
    assert audit["summary"]["canonical_ownership_complete"] is False
    assert audit["mutates"] is False
    assert audit["authorizes"] is False
    assert audit["merges_stores"] is False
    assert audit["atomic_cross_store_writes"] is False


def test_registry_rejects_duplicate_authoritative_owner_within_a_family():
    registry = copy.deepcopy(OWNERSHIP)
    registry["evidence"]["authoritative_scopes"][1]["owner"] = (
        registry["evidence"]["authoritative_scopes"][0]["owner"])

    result = validate_registry(registry)

    assert not result["valid"]
    assert any("duplicate authoritative owner" in error
               for error in result["errors"])


def test_research_board_cannot_accumulate_hypothesis_truth_fields(tmp_path):
    db = tmp_path / "kernel.sqlite"
    con = sqlite3.connect(db)
    con.execute(
        "CREATE TABLE hypotheses(id INTEGER PRIMARY KEY, contract_id TEXT,"
        " statement TEXT, created_at REAL, status TEXT)")
    con.execute(
        "CREATE TABLE hypotheses2(id INTEGER PRIMARY KEY, phenomenon_id TEXT,"
        " contract_id TEXT, claim TEXT, mechanism TEXT, hclass TEXT,"
        " prior REAL, posterior REAL, status TEXT, parent_id INTEGER,"
        " created_at REAL)")
    con.execute(
        "INSERT INTO hypotheses(id,contract_id,statement,created_at,status)"
        " VALUES(1,'c','board statement',0.0,'supported')")
    con.commit()
    con.close()

    audit = audit_canonical_ownership(kernel_db=db)

    assert not audit["valid"]
    assert any("canonical truth fields" in error for error in audit["errors"])
    assert audit["kernel"]["hypotheses"]["forbidden_truth_columns"] == ["status"]


def test_board_rows_without_canonical_engine_owner_fail_closed(tmp_path):
    db = tmp_path / "kernel.sqlite"
    con = sqlite3.connect(db)
    con.execute(
        "CREATE TABLE hypotheses(id INTEGER PRIMARY KEY, contract_id TEXT,"
        " statement TEXT, created_at REAL)")
    con.execute(
        "INSERT INTO hypotheses(id,contract_id,statement,created_at)"
        " VALUES(1,'c','orphan board statement',0.0)")
    con.commit()
    con.close()

    audit = audit_canonical_ownership(kernel_db=db)

    assert not audit["valid"]
    assert any("canonical hypotheses2 owner is absent" in error
               for error in audit["errors"])


def _order_db(path, order_id="ord-shared", *, outcome_record=False):
    con = sqlite3.connect(path)
    con.execute(
        "CREATE TABLE outcome_orders(order_id TEXT PRIMARY KEY,"
        " venture_id INTEGER NOT NULL, status TEXT NOT NULL)")
    con.execute(
        "INSERT INTO outcome_orders(order_id,venture_id,status)"
        " VALUES(?,?,?)", (order_id, 1, "quoted"))
    if outcome_record:
        con.execute(
            "CREATE TABLE outcome_records(outcome_id TEXT PRIMARY KEY,"
            " order_id TEXT NOT NULL, venture_id INTEGER NOT NULL)")
        con.execute(
            "INSERT INTO outcome_records(outcome_id,order_id,venture_id)"
            " VALUES('out-1',?,2)", (order_id,))
    con.commit()
    con.close()


def test_order_id_namespaces_must_be_disjoint(tmp_path):
    db = tmp_path / "kernel.sqlite"
    _order_db(db)
    catalog = tmp_path / "work-orders.json"
    catalog.write_text(json.dumps({
        "contract": "work-order-v1",
        "orders": {
            "ord-shared": {"work_order_id": "ord-shared", "state": "quoted"},
        },
        "idempotency": {},
    }), encoding="utf-8")

    before = db.read_bytes(), catalog.read_bytes()
    audit = audit_canonical_ownership(
        kernel_db=db, work_order_catalogs=[catalog])

    assert not audit["valid"]
    assert any("outside the wo- namespace" in error for error in audit["errors"])
    assert any("shares order ids" in error for error in audit["errors"])
    assert (db.read_bytes(), catalog.read_bytes()) == before


def test_disjoint_order_namespaces_pass_boundary_check(tmp_path):
    db = tmp_path / "kernel.sqlite"
    _order_db(db, order_id="ord-1")
    catalog = tmp_path / "work-orders.json"
    catalog.write_text(json.dumps({
        "contract": "work-order-v1",
        "orders": {"wo-1": {"work_order_id": "wo-1", "state": "quoted"}},
        "idempotency": {},
    }), encoding="utf-8")

    audit = audit_canonical_ownership(
        kernel_db=db, work_order_catalogs=[catalog])

    assert audit["valid"], audit["errors"]
    assert audit["kernel"]["orders"]["outcome_order_count"] == 1
    assert audit["work_order_catalogs"][0]["work_order_count"] == 1


def test_work_order_row_id_must_match_catalog_key(tmp_path):
    catalog = tmp_path / "work-orders.json"
    catalog.write_text(json.dumps({
        "contract": "work-order-v1",
        "orders": {"wo-1": {"work_order_id": "wo-other", "state": "quoted"}},
        "idempotency": {},
    }), encoding="utf-8")

    audit = audit_canonical_ownership(work_order_catalogs=[catalog])

    assert not audit["valid"]
    assert audit["work_order_catalogs"][0]["key_id_mismatches"] == ["wo-1"]
    assert any("row ids do not match" in error for error in audit["errors"])


def test_outcome_records_must_reference_same_venture_order(tmp_path):
    db = tmp_path / "kernel.sqlite"
    _order_db(db, order_id="ord-1", outcome_record=True)

    audit = audit_canonical_ownership(kernel_db=db)

    assert not audit["valid"]
    assert any("missing or cross-venture orders" in error
               for error in audit["errors"])
    assert audit["kernel"]["orders"][
        "outcome_records_missing_same_venture_order"] == ["out-1"]


def test_nonnumeric_outcome_venture_ids_fail_closed_instead_of_crashing(tmp_path):
    db = tmp_path / "kernel.sqlite"
    con = sqlite3.connect(db)
    con.execute(
        "CREATE TABLE outcome_orders(order_id TEXT PRIMARY KEY,"
        " venture_id INTEGER NOT NULL, status TEXT NOT NULL)")
    con.execute(
        "CREATE TABLE outcome_records(outcome_id TEXT PRIMARY KEY,"
        " order_id TEXT NOT NULL, venture_id INTEGER NOT NULL)")
    con.execute(
        "INSERT INTO outcome_orders VALUES('ord-1',1,'quoted')")
    con.execute(
        "INSERT INTO outcome_records VALUES('out-bad','ord-1','not-an-int')")
    con.commit()
    con.close()

    audit = audit_canonical_ownership(kernel_db=db)

    assert not audit["valid"]
    assert audit["kernel"]["orders"][
        "outcome_records_missing_same_venture_order"] == ["out-bad"]


def test_partial_kernel_schema_fails_closed_instead_of_crashing(tmp_path):
    db = tmp_path / "kernel.sqlite"
    con = sqlite3.connect(db)
    # The table name collides with the outcome-order owner but lacks the
    # columns the ownership audit needs. This is schema drift/corruption,
    # not an empty authoritative store.
    con.execute("CREATE TABLE outcome_orders(order_id TEXT PRIMARY KEY)")
    con.commit()
    con.close()

    audit = audit_canonical_ownership(kernel_db=db)

    assert not audit["valid"]
    assert audit["kernel"]["status"] == "schema_error"
    assert any("kernel schema unreadable" in error for error in audit["errors"])


def test_nonobject_work_order_catalog_fails_closed_instead_of_crashing(tmp_path):
    catalog = tmp_path / "work-orders.json"
    catalog.write_text(json.dumps([]), encoding="utf-8")

    audit = audit_canonical_ownership(work_order_catalogs=[catalog])

    assert not audit["valid"]
    assert audit["work_order_catalogs"][0]["status"] == "invalid_root"
    assert any("root must be an object" in error for error in audit["errors"])


def test_noncanonical_json_values_fail_closed_instead_of_crashing(tmp_path):
    ledger = tmp_path / "badventure.jsonl"
    ledger.write_text(
        '{"kind":"venture","venture_id":"badventure","created_at":NaN}\n',
        encoding="utf-8")

    audit = audit_canonical_ownership(venture_ledgers=[ledger])

    assert not audit["valid"]
    assert audit["venture_ledgers"][0]["chain_verified"] is False
    assert any("chain invalid" in error for error in audit["errors"])


def test_signed_semantically_invalid_ledger_fails_ownership_audit(tmp_path):
    ledger = tmp_path / "semantic-bad.jsonl"
    ws = VentureWorkspace(str(ledger), "semantic-bad",
                          business_type="synthetic")
    import datetime
    today = datetime.date.today().isoformat()
    ws._append("result", proposal_id="missing", metric="reply_rate",
               metric_value=0.5, observed_at=today, known_at=today,
               source_id="fixture-source", basis="observed")

    audit = audit_canonical_ownership(venture_ledgers=[ledger])

    row = audit["venture_ledgers"][0]
    assert not audit["valid"]
    assert row["chain_verified"] is True
    assert row["semantic_verified"] is False
    assert any("semantic validation invalid" in error
               for error in audit["errors"])


def test_same_physical_store_is_rejected_even_before_record_scan(tmp_path):
    catalog = tmp_path / "work-orders.json"
    catalog.write_text(json.dumps({
        "contract": "work-order-v1",
        "orders": {},
        "idempotency": {},
    }), encoding="utf-8")

    audit = audit_canonical_ownership(
        work_order_catalogs=iter([catalog, catalog]))

    assert not audit["valid"]
    assert any("same physical store" in error for error in audit["errors"])
    # Iterator inputs are normalized once: both rows are still inspected.
    assert len(audit["work_order_catalogs"]) == 2


def test_copied_venture_ledger_is_duplicate_authority_not_independent_evidence(tmp_path):
    first_dir = tmp_path / "first"
    second_dir = tmp_path / "second"
    first_dir.mkdir()
    second_dir.mkdir()
    ledger = first_dir / "copyventure.jsonl"
    ws = VentureWorkspace(str(ledger), "copyventure", business_type="synthetic")
    ws.add_evidence("synthetic observation", "fixture-source",
                    "2026-11-29", "2026-11-29", basis="observed")
    copied = second_dir / "copyventure.jsonl"
    shutil.copyfile(ledger, copied)

    before = ledger.read_bytes(), copied.read_bytes()
    audit = audit_canonical_ownership(venture_ledgers=[ledger, copied])

    assert not audit["valid"]
    assert any("appears in both" in error for error in audit["errors"])
    assert all(row["chain_verified"] for row in audit["venture_ledgers"])
    assert (ledger.read_bytes(), copied.read_bytes()) == before
