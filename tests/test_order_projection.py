"""order-projection-v1 — canonical projection over work-order and
outcome-order stores (MKT-06). Read-only; unmapped states fail closed."""

import json
import sqlite3

import pytest

from ops.order_projection import (CANONICAL_STATES, PROTOCOL,
                                  canonical_state, project,
                                  project_outcome_orders,
                                  project_work_orders, summarize)
from ops.work_orders import WorkOrderRegistry


def _wo_catalog(tmp_path, orders):
    doc = {"contract": "work-order-v1", "orders": orders,
           "idempotency": {}}
    p = tmp_path / "wo.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    return str(p)


def _wo(wo_id, state, **kw):
    d = {"state": state, "created_at": 1000.0, "customer": "c1",
         "approved_budget": 10.0, "goal": "g", "package_id": "pkg",
         "version": 1}
    d.update(kw)
    return wo_id, d


def _outcome_db(tmp_path, rows):
    db = tmp_path / "kernel.db"
    con = sqlite3.connect(db)
    con.executescript("""
    CREATE TABLE outcome_orders(
      order_id TEXT PRIMARY KEY, venture_id INTEGER NOT NULL,
      package_id TEXT NOT NULL, package_version INTEGER NOT NULL,
      customer_id TEXT NOT NULL, contract_json TEXT NOT NULL,
      contract_hash TEXT NOT NULL, evidence_snapshot_hash TEXT NOT NULL,
      evidence_ids_json TEXT NOT NULL, consent_ref TEXT NOT NULL,
      consent_status TEXT NOT NULL, budget_cap REAL NOT NULL,
      currency TEXT NOT NULL, idempotency_key TEXT NOT NULL,
      task_id INTEGER, status TEXT NOT NULL,
      created_at REAL NOT NULL, updated_at REAL NOT NULL);
    CREATE TABLE outcome_order_transitions(
      id INTEGER PRIMARY KEY, order_id TEXT NOT NULL,
      from_status TEXT, to_status TEXT NOT NULL, reason TEXT NOT NULL,
      actor TEXT NOT NULL, evidence_ids_json TEXT NOT NULL,
      data_json TEXT NOT NULL, created_at REAL NOT NULL);
    """)
    con.executemany(
        "INSERT INTO outcome_orders VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [(r["order_id"], r.get("venture_id", 1), "pkg", 1, "cust",
          "{}", "h", "h", "[]", "ref", "active", 25.0, "USD",
          r["order_id"] + "-idem", None, r["status"],
          r.get("created_at", 500.0), r.get("updated_at", 600.0))
         for r in rows])
    con.executemany(
        "INSERT INTO outcome_order_transitions"
        "(order_id,from_status,to_status,reason,actor,"
        " evidence_ids_json,data_json,created_at)"
        " VALUES(?,?,?,?,?,?,?,?)",
        [(r["order_id"], None, r["status"], "created", "operator",
          "[]", "{}", 500.0) for r in rows])
    con.commit()
    con.close()
    return str(db)


def test_work_order_states_map_to_canonical(tmp_path):
    path = _wo_catalog(tmp_path, {
        "wo-1": _wo("wo-1", "quoted")[1],
        "wo-2": _wo("wo-2", "awaiting_consent")[1],
        "wo-3": _wo("wo-3", "review", venture_id=7)[1],
        "wo-4": _wo("wo-4", "settled")[1],
    })
    rows = project_work_orders(path)
    by_id = {r["order_id"]: r for r in rows}
    assert by_id["wo-1"]["canonical_state"] == "quoted"
    assert by_id["wo-2"]["canonical_state"] == "awaiting_consent"
    assert by_id["wo-3"]["canonical_state"] == "in_review"
    assert by_id["wo-3"]["venture_id"] == 7
    assert by_id["wo-4"]["canonical_state"] == "settled"
    assert all(r["mapped"] for r in rows)
    assert all(r["source"] == "work_order" for r in rows)


def test_outcome_order_states_map_and_readonly(tmp_path):
    db = _outcome_db(tmp_path, [
        {"order_id": "oo-1", "status": "paused_evidence_change",
         "venture_id": 3},
        {"order_id": "oo-2", "status": "review"},
        {"order_id": "oo-3", "status": "settlement_candidate"},
    ])
    before = open(db, "rb").read()
    rows = project_outcome_orders(db)
    by_id = {r["order_id"]: r for r in rows}
    assert by_id["oo-1"]["canonical_state"] == "paused"
    assert by_id["oo-2"]["canonical_state"] == "in_review"
    assert by_id["oo-3"]["canonical_state"] == "settlement_candidate"
    assert by_id["oo-1"]["detail"]["last_transition"]["to_status"] == \
        "paused_evidence_change"
    assert by_id["oo-1"]["amount"] == 25.0
    assert by_id["oo-1"]["currency"] == "USD"
    # read-only: the DB bytes are untouched (no schema DDL, no writes)
    assert open(db, "rb").read() == before


def test_unmapped_state_fails_closed(tmp_path):
    assert canonical_state("work_order", "teleported") == \
        ("unmapped", False)
    assert canonical_state("outcome_order", "limbo") == \
        ("unmapped", False)
    path = _wo_catalog(tmp_path, {
        "wo-x": _wo("wo-x", "brand_new_state")[1]})
    rows = project_work_orders(path)
    # registry.load coerces unknown states to 'quoted' at load time;
    # feed the registry an in-memory unknown state instead
    reg = WorkOrderRegistry()
    reg._orders["wo-y"] = {"state": "brand_new_state",
                           "created_at": 1.0}
    rows = project_work_orders(reg)
    assert rows[0]["canonical_state"] == "unmapped"
    assert rows[0]["mapped"] is False
    doc = project(work_orders=reg)
    assert doc["summary"]["unmapped"] == [
        {"order_id": "wo-y", "source": "work_order",
         "venture_id": None, "raw_state": "brand_new_state"}]


def test_project_combines_both_stores_and_flags(tmp_path):
    wo_path = _wo_catalog(tmp_path / "a", {}) if False else None
    wo_dir = tmp_path / "w"; wo_dir.mkdir()
    wo_path = _wo_catalog(wo_dir, {"wo-1": _wo("wo-1", "quoted")[1]})
    db = _outcome_db(tmp_path, [{"order_id": "oo-1",
                                 "status": "executing"}])
    doc = project(work_orders=wo_path, outcome_db=db)
    assert doc["protocol_id"] == PROTOCOL
    assert doc["mutates"] is False and doc["authorizes"] is False
    assert doc["payment_executed"] is False
    sources = {r["source"] for r in doc["orders"]}
    assert sources == {"work_order", "outcome_order"}
    states = {r["canonical_state"] for r in doc["orders"]}
    assert states == {"quoted", "executing"}
    # canonical vocabulary is closed
    assert set(CANONICAL_STATES) >= states


def test_missing_stores_and_empty_db(tmp_path):
    assert project_outcome_orders(tmp_path / "nope.db") == []
    empty = tmp_path / "empty.db"
    sqlite3.connect(empty).close()
    assert project_outcome_orders(empty) == []
    doc = project()
    assert doc["orders"] == [] and doc["summary"]["total_orders"] == 0


def test_summarize_per_venture_histogram(tmp_path):
    wo_dir = tmp_path / "w"; wo_dir.mkdir()
    wo_path = _wo_catalog(wo_dir, {
        "a": _wo("a", "quoted", venture_id=1)[1],
        "b": _wo("b", "settled", venture_id=1)[1],
        "c": _wo("c", "quoted", venture_id=2)[1],
    })
    doc = project(work_orders=wo_path)
    pv = doc["summary"]["per_venture"]
    assert pv["1"] == {"quoted": 1, "settled": 1}
    assert pv["2"] == {"quoted": 1}
