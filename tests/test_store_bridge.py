"""store-bridge-v1 — read-only cross-store dependency boundary (G07).

Fixtures are synthetic except where noted; no external action, no
spending, no store mutation (the bridge opens SQLite mode=ro).
"""

import hashlib
import json
import sqlite3

from ops import store_bridge
from scripts.store_bridge import validate_contract

CONTRACT_PATH = "audit/store_bridge_v1.json"
REAL_VENTURES_DIR = "data/ventures"


def _sha(d):
    return hashlib.sha256(json.dumps(
        d, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _event(prev, **fields):
    e = {"previous_hash": prev, **fields}
    e["id"] = _sha(e)[:16]
    e["hash"] = _sha(e)
    return e


def _ledger_events(slug="demo-venture", *, bad_evidence_ref=False,
                   bad_proposal_ref=False):
    events, prev = [], None

    def add(**fields):
        nonlocal prev
        e = _event(prev, **fields)
        prev = e["hash"]
        events.append(e)
        return e

    add(kind="venture", venture_id=slug, business_type="service",
        basis="operator_input", created_at="2026-01-01T00:00:00+00:00")
    ev = add(kind="evidence", claim="c", basis="observed",
             source_id="s", observed_at="2026-01-02T00:00:00+00:00",
             known_at="2026-01-02T00:00:00+00:00",
             created_at="2026-01-02T00:00:00+00:00")
    refs = ["deadbeefdeadbeef"] if bad_evidence_ref else [ev["id"]]
    pr = add(kind="proposal", hypothesis="h", metric="m",
             predicted_value=1, cost_cap=0, stop_rule="s",
             what_would_change="w", failure_modes=[],
             permissions_needed=[], alternatives=[], evidence_ids=refs,
             basis="inferred", created_at="2026-01-03T00:00:00+00:00")
    target = "deadbeefdeadbeef" if bad_proposal_ref else pr["id"]
    add(kind="result", proposal_id=target, metric="m", metric_value=1,
        basis="observed", source_id="s",
        observed_at="2026-01-10T00:00:00+00:00",
        known_at="2026-01-10T00:00:00+00:00",
        created_at="2026-01-10T00:00:00+00:00")
    return events


def _write_ledger(path, events):
    path.write_text("".join(json.dumps(e) + "\n" for e in events),
                    encoding="utf-8")


def _kernel_db(tmp_path, *, dangling_task=False, dangling_verification=False):
    db = tmp_path / "kernel.sqlite"
    con = sqlite3.connect(db)
    con.executescript("""
    CREATE TABLE ventures(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
      status TEXT DEFAULT 'active', created_at REAL NOT NULL);
    CREATE TABLE tasks(id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
      kind TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued',
      payload TEXT DEFAULT '{}', depends_on TEXT DEFAULT '[]',
      budget_cap REAL DEFAULT NULL, cost_incurred REAL DEFAULT 0,
      assignee TEXT, parent_id INTEGER, created_at REAL NOT NULL,
      updated_at REAL NOT NULL);
    CREATE TABLE reports(id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
      task_id INTEGER, agent_id TEXT NOT NULL, claim TEXT NOT NULL,
      provenance TEXT NOT NULL, confidence REAL DEFAULT 0.5,
      evidence TEXT DEFAULT '[]', opportunity_id INTEGER,
      content_hash TEXT NOT NULL, known_at REAL,
      status TEXT NOT NULL DEFAULT 'draft', verifier_id TEXT,
      verified_at REAL, created_at REAL NOT NULL);
    CREATE TABLE verifications(id INTEGER PRIMARY KEY, report_id INTEGER
      NOT NULL, verifier_id TEXT NOT NULL, outcome TEXT NOT NULL,
      report_hash TEXT NOT NULL, notes TEXT, created_at REAL NOT NULL);
    CREATE TABLE permissions(id INTEGER PRIMARY KEY, venture_id INTEGER
      NOT NULL, action_class TEXT NOT NULL, level INTEGER NOT NULL,
      granted_by TEXT NOT NULL, granted_at REAL NOT NULL);
    CREATE TABLE tool_receipts(id INTEGER PRIMARY KEY, venture_id INTEGER
      NOT NULL, task_id INTEGER NOT NULL, idempotency_key TEXT,
      receipt TEXT, created_at REAL NOT NULL);
    """)
    con.execute("INSERT INTO ventures VALUES(7,'demo-venture','active',1.0)")
    con.execute("INSERT INTO tasks VALUES(1,?, 'research','done','{}',"
                "'[]',NULL,0,NULL,NULL,1.0,2.0)",
                (99 if dangling_task else 7,))
    con.execute("INSERT INTO reports VALUES(1,7,1,'agent','claim','prov',"
                "0.9,'[]',NULL,'hash1',8.0,'verified','verifier',9.0,7.0)")
    con.execute("INSERT INTO verifications VALUES(1,?, 'verifier',"
                "'verified','hash1',NULL,9.5)",
                (99 if dangling_verification else 1,))
    con.execute("INSERT INTO permissions VALUES(1,7,'research',1,'op',1.0)")
    con.execute("INSERT INTO tool_receipts VALUES(1,7,1,'key','{}',2.0)")
    con.commit()
    con.close()
    return db


def _catalog(tmp_path, refs=("demo-venture", "7")):
    path = tmp_path / "catalog.json"
    orders = {f"o{i}": {"venture_id": ref, "state": "open"}
              for i, ref in enumerate(refs)}
    path.write_text(json.dumps(
        {"contract": "work-order-v1", "orders": orders}),
        encoding="utf-8")
    return path


def _current():
    return json.loads(open(CONTRACT_PATH, encoding="utf-8").read())


def test_current_contract_is_valid_and_honest():
    result = validate_contract(_current())
    assert result["valid"], result["errors"]
    assert result["summary"]["edge_count"] == 4
    assert result["summary"]["structural_flags_false"] == 8
    assert result["summary"]["honesty_flags_false"] == 6


def test_happy_path_all_stores_valid(tmp_path):
    db = _kernel_db(tmp_path)
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    _write_ledger(vdir / "demo-venture.jsonl", _ledger_events("demo-venture"))
    cat = _catalog(tmp_path)
    out = store_bridge.bridge_report(kernel_db=db, ventures_dir=vdir,
                                     catalogs=[cat])
    assert out["valid"] is True, out["errors"]
    assert out["errors"] == []
    assert out["identity"]["kernel_ventures"] == 1
    assert out["identity"]["ledgers"] == 1
    assert out["catalogs"]["matched"] == 2
    assert out["catalogs"]["unmatched"] == []
    assert out["kernel"]["venture_fk_tables"]
    for table in out["kernel"]["venture_fk_tables"]:
        assert table["dangling"] == 0
    assert all(c["dangling"] == 0 for c in out["kernel"]["fk_checks"])
    ledger = out["ledgers"][0]
    assert ledger["chain"]["ok"] is True
    assert ledger["dangling_proposal_evidence"] == []
    assert ledger["dangling_result_proposal"] == []
    # structural honesty flags stay false on a clean run too
    for flag in ("mutates", "merges_stores", "write_routing",
                 "atomic_cross_store_commits", "migration_authorized",
                 "canonical_store_established", "ar_005_closed",
                 "g07_closed"):
        assert out[flag] is False


def test_kernel_dangling_venture_id_fails(tmp_path):
    db = _kernel_db(tmp_path, dangling_task=True)
    out = store_bridge.bridge_report(kernel_db=db)
    assert out["valid"] is False
    assert any("tasks.venture_id dangling" in e for e in out["errors"])


def test_kernel_dangling_verification_fails(tmp_path):
    db = _kernel_db(tmp_path, dangling_verification=True)
    out = store_bridge.bridge_report(kernel_db=db)
    assert out["valid"] is False
    assert any("verifications.report_id dangling" in e
               for e in out["errors"])


def test_jsonl_dangling_references_fail(tmp_path):
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    _write_ledger(vdir / "demo-venture.jsonl",
                  _ledger_events("demo-venture", bad_evidence_ref=True,
                                 bad_proposal_ref=True))
    out = store_bridge.bridge_report(ventures_dir=vdir)
    assert out["valid"] is False
    assert any("proposal evidence reference" in e for e in out["errors"])
    assert any("result proposal reference" in e for e in out["errors"])


def test_jsonl_tampered_chain_fails_closed(tmp_path):
    events = _ledger_events("demo-venture")
    events[1]["claim"] = "tampered"  # hash no longer recomputes
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    _write_ledger(vdir / "demo-venture.jsonl", events)
    out = store_bridge.bridge_report(ventures_dir=vdir)
    assert out["valid"] is False
    assert any("chain broken" in e for e in out["errors"])
    assert out["ledgers"][0]["references_checked"] is False


def test_catalog_unmatched_fails_with_identity_external_without(tmp_path):
    db = _kernel_db(tmp_path)
    cat = _catalog(tmp_path, refs=("demo-venture", "999"))
    out = store_bridge.bridge_report(kernel_db=db, catalogs=[cat])
    assert out["valid"] is False
    assert any("venture binding unmatched" in e for e in out["errors"])

    out2 = store_bridge.bridge_report(catalogs=[cat])
    assert out2["valid"] is True, out2["errors"]
    assert out2["catalogs"]["external_unchecked"] == 2
    assert out2["catalogs"]["matched"] == 0


def test_missing_stores_fail_closed(tmp_path):
    out = store_bridge.bridge_report()
    assert out["valid"] is False
    assert any("at least one store" in e for e in out["errors"])
    out2 = store_bridge.bridge_report(kernel_db=tmp_path / "nope.sqlite")
    assert out2["valid"] is False
    assert any("kernel db missing" in e for e in out2["errors"])
    out3 = store_bridge.bridge_report(ventures_dir=tmp_path / "nope")
    assert out3["valid"] is False
    assert any("ventures dir missing" in e for e in out3["errors"])


def test_genesis_venture_id_mismatch_fails(tmp_path):
    events = _ledger_events("other-slug")
    vdir = tmp_path / "ventures"
    vdir.mkdir()
    _write_ledger(vdir / "demo-venture.jsonl", events)
    out = store_bridge.bridge_report(ventures_dir=vdir)
    assert out["valid"] is False
    assert any("genesis venture_id mismatch" in e for e in out["errors"])


def test_contract_drift_fails(tmp_path):
    data = _current()
    data["structural_flags"]["mutates"] = True
    assert not validate_contract(data)["valid"]
    data = _current()
    data["edge_types"] = data["edge_types"][:-1]
    assert not validate_contract(data)["valid"]
    data = _current()
    data["systems_of_record_binding"]["module"] = "ops/nope.py"
    assert not validate_contract(data)["valid"]
    data = _current()
    data["honesty_flags"]["g07_closed"] = True
    assert not validate_contract(data)["valid"]


def test_real_venture_ledgers_bridge_clean():
    out = store_bridge.bridge_report(ventures_dir=REAL_VENTURES_DIR)
    assert out["valid"] is True, out["errors"]
    assert out["identity"]["ledgers"] >= 3
    for ledger in out["ledgers"]:
        assert ledger["chain"]["ok"] is True
        assert ledger["dangling_proposal_evidence"] == []
        assert ledger["dangling_result_proposal"] == []
