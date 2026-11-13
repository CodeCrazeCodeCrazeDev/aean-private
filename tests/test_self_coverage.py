"""self-coverage-v1 — enterprise self-model coverage derived from
authoritative registries; absent values stay unknown (CG-05)."""

import json
import sqlite3

from ops.self_coverage import COVERAGE_DIMS, PROTOCOL, coverage_report

KERNEL_SCHEMA = """
CREATE TABLE ventures(id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE tasks(id INTEGER PRIMARY KEY, venture_id INTEGER,
                   kind TEXT, status TEXT, assignee TEXT);
CREATE TABLE agents(id TEXT PRIMARY KEY, role TEXT, registered_at REAL);
CREATE TABLE permissions(id INTEGER PRIMARY KEY, venture_id INTEGER,
                         action_class TEXT, level INTEGER,
                         granted_by TEXT, granted_at REAL);
CREATE TABLE entity_record(id INTEGER PRIMARY KEY, legal_name TEXT,
                           entity_type TEXT, jurisdiction TEXT,
                           signatory TEXT, created_at REAL);
CREATE TABLE commitments(id INTEGER PRIMARY KEY, kind TEXT,
                         counterparty TEXT, description TEXT,
                         reviewed_by TEXT, approved INTEGER,
                         created_at REAL);
"""


def _kernel_db(tmp_path, populate=True):
    db = tmp_path / "kernel.sqlite"
    con = sqlite3.connect(db)
    con.executescript(KERNEL_SCHEMA)
    if populate:
        con.execute("INSERT INTO ventures VALUES(1,'v1')")
        con.execute("INSERT INTO agents VALUES('a1','researcher',1.0)")
        con.execute("INSERT INTO agents VALUES('a2','builder',1.0)")
        con.execute("INSERT INTO tasks VALUES(1,1,'scan','queued',NULL)")
        con.execute("INSERT INTO tasks VALUES(2,1,'build','running','a2')")
        con.execute("INSERT INTO permissions VALUES"
                    "(1,1,'internal_analysis',0,'op',1.0)")
        con.execute("INSERT INTO permissions VALUES"
                    "(2,1,'publish',2,'op',1.0)")
        con.execute("INSERT INTO entity_record VALUES"
                    "(1,'AEAN Labs','llc','US','op',1.0)")
        con.execute("INSERT INTO commitments VALUES"
                    "(1,'contract','acme','build widget','rev',1,1.0)")
        con.execute("INSERT INTO commitments VALUES"
                    "(2,'nda','beta','mutual NDA',NULL,0,1.0)")
    con.commit(); con.close()
    return db


def _catalog(tmp_path, name, contract, states):
    doc = {"contract": contract,
           "items": {f"{contract}-{i}": {"state": s}
                     for i, s in enumerate(states)}}
    p = tmp_path / name
    p.write_text(json.dumps(doc), encoding="utf-8")
    return p


def test_dimensions_derive_from_registries(tmp_path):
    db = _kernel_db(tmp_path)
    conn = _catalog(tmp_path, "conn.json", "connector-contract-v1",
                    ["listed", "draft"])
    pkg = _catalog(tmp_path, "pkg.json", "package-registry-v1",
                   ["retired"])
    rep = coverage_report(db, venture_id=1,
                          connectors_path=conn, packages_path=pkg)
    assert rep["protocol"] == PROTOCOL and rep["mutates"] is False
    dims = rep["dimensions"]
    assert set(dims) == set(COVERAGE_DIMS)
    la = dims["legal_authority"]
    assert la["coverage"] == "measured"
    assert la["permission_count"] == 2
    assert la["action_class_levels"]["v1:publish"] == 2
    assert la["approved_commitments"] == 1
    sc = dims["staff_capacity"]
    assert sc["registered_agents"] == 2
    assert sc["unstaffed_open"] == 1  # queued task has no assignee
    cm = dims["commitments"]
    assert cm["approved"] == 1 and cm["pending"] == 1
    pd = dims["production_dependencies"]
    assert pd["live_count"] == 1 and pd["total_count"] == 3


def test_absent_values_stay_unknown(tmp_path):
    # empty kernel db (tables exist, no rows) + no catalogs
    db = _kernel_db(tmp_path, populate=False)
    rep = coverage_report(db)
    dims = rep["dimensions"]
    # registries present but empty -> unknown, never fabricated
    assert dims["legal_authority"]["coverage"] == "unknown"
    assert dims["staff_capacity"]["coverage"] == "unknown"
    assert dims["commitments"]["coverage"] == "measured"  # table exists,
    # zero rows is a measured fact: 'registry present, zero commitments'
    assert dims["commitments"]["commitments"] == []
    assert dims["production_dependencies"]["coverage"] == "unknown"
    assert "reason" in dims["production_dependencies"]


def test_missing_db_and_tables_fail_closed(tmp_path):
    rep = coverage_report(tmp_path / "nope.sqlite")
    assert all(d["coverage"] == "unknown" for d in
               rep["dimensions"].values())
    # db with only ventures table -> authority/staff unknown
    db = tmp_path / "bare.sqlite"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE ventures(id INTEGER PRIMARY KEY)")
    con.commit(); con.close()
    rep2 = coverage_report(db)
    assert rep2["dimensions"]["legal_authority"]["coverage"] == "unknown"
    assert rep2["dimensions"]["staff_capacity"]["coverage"] == "unknown"
    assert rep2["dimensions"]["commitments"]["coverage"] == "unknown"
