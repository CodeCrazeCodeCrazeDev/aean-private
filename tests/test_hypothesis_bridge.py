"""hypothesis-bridge-v1 — canonical read-only join over hypotheses2
(HypothesisEngine) and hypotheses (ResearchEngine board) via
research_component_links (CG-03)."""

import json
import sqlite3

from ops.hypothesis_bridge import project_hypothesis_bridge


def _db(tmp_path):
    db = tmp_path / "k.db"
    con = sqlite3.connect(db)
    con.executescript("""
    CREATE TABLE hypotheses2(
      id INTEGER PRIMARY KEY, phenomenon_id INTEGER, contract_id INTEGER,
      claim TEXT NOT NULL, mechanism TEXT, hclass TEXT,
      prior REAL, posterior REAL, status TEXT, parent_id INTEGER,
      created_at REAL);
    CREATE TABLE hypotheses(
      id INTEGER PRIMARY KEY, contract_id INTEGER NOT NULL,
      statement TEXT NOT NULL, created_at REAL NOT NULL);
    CREATE TABLE research_component_links(
      id INTEGER PRIMARY KEY, job_id INTEGER NOT NULL,
      kind TEXT NOT NULL, ref_id INTEGER NOT NULL,
      detail TEXT NOT NULL);
    CREATE TABLE attacks(
      id INTEGER PRIMARY KEY, hypothesis_id INTEGER NOT NULL,
      attack_type TEXT, status TEXT, created_at REAL);
    CREATE TABLE research_decisions(
      id INTEGER PRIMARY KEY, contract_id INTEGER NOT NULL,
      hypothesis_id INTEGER, created_at REAL);
    """)
    con.executemany(
        "INSERT INTO hypotheses2 VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        [(1, 10, 5, "claim A", "mech", "mechanistic", 0.5, 0.8,
          "supported", None, 100.0),
         (2, 10, 5, "claim B", None, "novel", 0.5, 0.5,
          "brand_new_status", None, 101.0)])
    con.executemany(
        "INSERT INTO hypotheses VALUES(?,?,?,?)",
        [(7, 5, "board stmt A", 100.0),
         (8, 5, "board stmt B", 101.0),
         (9, 5, "board stmt lone", 102.0)])
    con.execute(
        "INSERT INTO research_component_links"
        "(job_id,kind,ref_id,detail) VALUES(3,'hypothesis',1,?)",
        (json.dumps({"research_hypothesis": 7}),))
    con.execute(
        "INSERT INTO research_component_links"
        "(job_id,kind,ref_id,detail) VALUES(3,'hypothesis',2,?)",
        (json.dumps({"research_hypothesis": 8}),))
    con.execute(
        "INSERT INTO attacks(hypothesis_id,attack_type,status,"
        "created_at) VALUES(7,'scope','unresolved',110.0)")
    con.execute(
        "INSERT INTO research_decisions(contract_id,hypothesis_id,"
        "created_at) VALUES(5,9,120.0)")
    con.commit(); con.close()
    return str(db)


def test_bridge_pairs_and_preserves_both_statuses(tmp_path):
    doc = project_hypothesis_bridge(_db(tmp_path))
    assert doc["mutates"] is False
    assert doc["synchronizes_truth"] is False
    assert doc["status"] == "ok"
    assert doc["summary"]["paired"] == 2
    pairs = {c["canonical_id"]: c for c in
             doc["canonical_hypotheses"]}
    a = pairs["hyp:1+research:7"]
    assert a["claim"] == "claim A"
    assert a["board_statement"] == "board stmt A"
    assert a["engine"]["status"] == "supported"
    assert a["engine"]["lifecycle"] == "supported"
    assert a["board"]["lifecycle"] == "contested_derivation"
    assert a["board"]["attack_count"] == 1
    # engine-side unmapped status fails closed, not guessed
    b = pairs["hyp:2+research:8"]
    assert b["engine"]["status"] == "brand_new_status"
    assert b["engine"]["lifecycle"] == "unmapped"
    assert b["engine"]["lifecycle_mapped"] is False


def test_unpaired_and_dangling_links_fail_closed(tmp_path):
    db = _db(tmp_path)
    con = sqlite3.connect(db)
    # dangling link: engine id with no board counterpart
    con.execute(
        "INSERT INTO research_component_links"
        "(job_id,kind,ref_id,detail) VALUES(3,'hypothesis',2,?)",
        (json.dumps({"research_hypothesis": 999}),))
    con.commit(); con.close()
    doc = project_hypothesis_bridge(db)
    # hyp:2/research:8 pair replaced by dangling 2->999
    ids = {c["canonical_id"] for c in doc["canonical_hypotheses"]}
    assert "hyp:1+research:7" in ids
    assert "hyp:2+research:8" not in ids
    eng_un = {u["id"] for u in doc["unpaired"]["engine"]}
    board_un = {u["id"] for u in doc["unpaired"]["board"]}
    assert 2 in eng_un and 8 in board_un and 9 in board_un


def test_missing_and_empty_stores(tmp_path):
    assert project_hypothesis_bridge(tmp_path / "nope.db")[
        "status"] == "db_missing"
    empty = tmp_path / "e.db"
    sqlite3.connect(empty).close()
    doc = project_hypothesis_bridge(empty)
    assert doc["status"] == "tables_missing"
    assert doc["canonical_hypotheses"] == []
