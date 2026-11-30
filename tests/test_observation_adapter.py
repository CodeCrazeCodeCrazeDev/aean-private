"""observation-adapter-v1 — PerceptionFabric -> observation-v1
projection (CG-02). Read-only; absent contract fields stay unknown."""

import sqlite3

from ops.observation_adapter import (ADAPTER, CONTRACT, SOURCE_GAPS,
                                     adapt_row, project_observations)


def _db(tmp_path, rows):
    db = tmp_path / "k.db"
    con = sqlite3.connect(db)
    con.executescript("""
    CREATE TABLE observations(
      id INTEGER PRIMARY KEY, source TEXT, kind TEXT, value REAL,
      ts_event REAL, ts_arrival REAL, latency_ms REAL, quality REAL,
      noise REAL DEFAULT 0.05, missingness REAL DEFAULT 0,
      provenance TEXT, flagged TEXT, created_at REAL,
      event_id TEXT, origin_id TEXT, units TEXT);
    CREATE TABLE sources(name TEXT PRIMARY KEY, reliability REAL);
    """)
    con.executemany(
        "INSERT INTO observations VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [(i + 1, s, k, v, te, ta, lm, q, 0.05, miss, prov, fl, ca,
          eid, oid, u)
         for i, (s, k, v, te, ta, lm, q, miss, prov, fl, ca, eid,
                 oid, u) in enumerate(rows)])
    con.execute("INSERT INTO sources VALUES('web',0.8)")
    con.commit(); con.close()
    return str(db)


def _row(**kw):
    d = dict(source="web", kind="reply_rate", value=0.55,
             ts_event=100.0, ts_arrival=101.0, latency_ms=1000.0,
             quality=0.9, missingness=0, provenance="operator",
             flagged="", created_at=101.5, event_id=None,
             origin_id=None, units="ratio")
    d.update(kw)
    return (d["source"], d["kind"], d["value"], d["ts_event"],
            d["ts_arrival"], d["latency_ms"], d["quality"],
            d["missingness"], d["provenance"], d["flagged"],
            d["created_at"], d["event_id"], d["origin_id"], d["units"])


def test_adapt_row_maps_present_fields(tmp_path):
    db = _db(tmp_path, [_row()])
    doc = project_observations(db)
    assert doc["adapter"] == ADAPTER and doc["contract"] == CONTRACT
    assert doc["mutates"] is False and doc["authorizes"] is False
    assert doc["status"] == "ok" and doc["record_count"] == 1
    rec = doc["records"][0]
    assert rec["observation_id"] == "pf-obs:1"
    assert rec["metric_kind"] == "reply_rate"
    assert rec["value_state"] == "observed" and rec["value"] == 0.55
    assert rec["units"]["state"] == "provided"
    assert rec["units"]["value"] == "ratio"
    assert rec["event_time"] == 100.0 and rec["arrival_time"] == 101.0
    assert rec["source"]["name"] == "web"
    assert rec["source"]["reliability"] == 0.8
    assert rec["quality"]["value"] == 0.9
    # absent upstream fields stay explicitly unknown
    for field in ("subject", "currency", "period", "corrections",
                  "ownership"):
        assert rec[field]["state"] == "unknown", field
    assert set(doc["source_gaps"]) == set(SOURCE_GAPS)


def test_unknown_value_and_subject_resolver(tmp_path):
    db = _db(tmp_path, [_row(value=None, missingness=1,
                             flagged="copied_evidence",
                             origin_id="orig-9")])
    doc = project_observations(
        db, subject_resolver=lambda kind, src: "venture-1")
    rec = doc["records"][0]
    assert rec["value_state"] == "unknown" and rec["value"] is None
    assert rec["subject"] == {"state": "provided",
                              "value": "venture-1"}
    assert rec["lineage"]["copied_evidence"] is True
    assert "copied_evidence" in rec["flags"]
    assert doc["counts"]["unknown_value"] == 1
    assert doc["counts"]["provided_subject"] == 1


def test_readonly_and_missing_stores(tmp_path):
    db = _db(tmp_path, [_row()])
    before = open(db, "rb").read()
    project_observations(db)
    assert open(db, "rb").read() == before
    assert project_observations(tmp_path / "nope.db")["status"] == \
        "db_missing"
    empty = tmp_path / "e.db"
    sqlite3.connect(empty).close()
    assert project_observations(empty)["status"] == "table_missing"


def test_adapt_row_direct_with_reliability():
    rec = adapt_row({"id": 5, "source": "s", "kind": "k", "value": 2,
                     "ts_event": 1.0, "ts_arrival": 2.0,
                     "created_at": 2.0, "quality": 0.5, "noise": 0.1,
                     "missingness": 0, "flagged": "", "units": None,
                     "provenance": "p", "latency_ms": 1.0,
                     "event_id": "e", "origin_id": None},
                    source_reliability=0.7)
    assert rec["source"]["reliability"] == 0.7
    assert rec["units"]["state"] == "unknown"
    assert rec["lineage"]["event_id"] == "e"


def test_perception_migrates_and_projects_optional_context(tmp_path):
    from types import SimpleNamespace

    from ops.perception import PerceptionFabric

    db = _db(tmp_path, [_row()])
    with sqlite3.connect(db) as con:
        con.execute("ALTER TABLE sources ADD COLUMN obs_n INTEGER DEFAULT 0")
        con.row_factory = sqlite3.Row
        perception = PerceptionFabric(SimpleNamespace(db=con))
        perception.observe(
            "web", "reply_rate", None, event_id="event-2", origin_id="source-1",
            units="ratio", subject="venture-1", currency="USD", period="2026-11",
            corrects_id="pf-obs:1", owner_id="operator-1",
        )
    projection = project_observations(db)
    old, new = projection["records"]
    assert all(old[field]["state"] == "unknown" for field in SOURCE_GAPS)
    expected = dict(subject="venture-1", currency="USD", period="2026-11",
                    corrections="pf-obs:1", ownership="operator-1")
    for field, value in expected.items():
        assert new[field] == {"state": "provided", "value": value}
    assert new["quality"]["missingness"] == 1
    assert new["lineage"]["event_id"] == "event-2"
    assert projection["authorizes"] is False
