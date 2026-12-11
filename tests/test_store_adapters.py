"""store-adapters-v1 — one contract surface over sqlite/json/jsonl
business state without merging stores (CG-01)."""

import json
import sqlite3
from datetime import date

from aean.memory import VentureWorkspace
from ops.store_adapters import (EVIDENCE_FIELDS, OUTCOME_FIELDS,
                                adapt_catalog, adapt_jsonl,
                                adapt_kernel, union_view)

REAL_LEDGER = "data/ventures/reply-time.jsonl"


def _kernel_db(tmp_path):
    db = tmp_path / "kernel.sqlite"
    con = sqlite3.connect(db)
    con.executescript("""
    CREATE TABLE reports(id INTEGER PRIMARY KEY, venture_id INTEGER,
      agent_id TEXT, claim TEXT, provenance TEXT, confidence REAL,
      evidence TEXT, status TEXT, verifier_id TEXT, verified_at REAL,
      known_at REAL, created_at REAL, content_hash TEXT);
    CREATE TABLE verifications(id INTEGER PRIMARY KEY, report_id INTEGER,
      verifier_id TEXT, outcome TEXT, report_hash TEXT,
      notes TEXT, created_at REAL);
    """)
    con.execute("INSERT INTO reports VALUES(1,1,'a','claim-x','prov',"
                "0.8,'[7]','verified','v',9.0,8.0,7.0,'hash1')")
    con.execute("INSERT INTO reports VALUES(2,1,'a','draft-claim',"
                "'prov',0.5,'[]','draft',NULL,NULL,NULL,6.0,'hash2')")
    con.execute("INSERT INTO verifications VALUES"
                "(1,1,'v','verified','hash1','ok',9.5)")
    con.commit(); con.close()
    return db


def test_kernel_adapter_emits_contract_records_with_ownership(tmp_path):
    out = adapt_kernel(_kernel_db(tmp_path), venture_id=1)
    assert out["ownership"] == "sqlite:kernel"
    assert len(out["evidence"]) == 2 and len(out["outcomes"]) == 1
    r1 = out["evidence"][0]
    assert set(EVIDENCE_FIELDS) <= set(r1)
    assert r1["ownership"] == "sqlite:kernel"
    assert r1["verification_status"] == "verified"
    assert r1["dependent_conclusions"] == [7]
    draft = out["evidence"][1]
    assert draft["verification_status"] == "unverified"
    assert draft["uncertainty"] == 0.5  # 1 - confidence
    oc = out["outcomes"][0]
    assert set(OUTCOME_FIELDS) <= set(oc)
    assert oc["experiment_ref"] == "report:1"
    assert oc["metric"] == "verification_outcome"
    assert oc["verification_status"] == "verified"


def test_jsonl_adapter_reads_real_ledger_and_verifies_chain():
    out = adapt_jsonl(REAL_LEDGER)
    assert out["chain_verified"] is True
    assert out["semantic_verified"] is True
    assert out["verification_error"] is None
    assert out["ownership"].startswith("jsonl:")
    assert out["evidence"] and out["outcomes"]
    for r in out["evidence"] + out["outcomes"]:
        assert r["ownership"] == out["ownership"]
    res = out["outcomes"][0]
    assert res["experiment_ref"].startswith("proposal:")
    assert res["metric"]  # reply-time preregistered metric carried


def test_jsonl_adapter_marks_broken_chain_without_crashing(tmp_path):
    ledger = tmp_path / "tampered.jsonl"
    ws = VentureWorkspace(str(ledger), "tampered", business_type="synthetic")
    today = date.today().isoformat()
    ws.add_evidence("real observation", "fixture-source",
                    today, today, basis="observed")
    rows = [json.loads(line) for line in ledger.read_text().splitlines()]
    rows[-1]["claim"] = "tampered"
    ledger.write_text("\n".join(json.dumps(row) for row in rows) + "\n")

    out = adapt_jsonl(ledger)

    assert out["chain_verified"] is False
    assert out["semantic_verified"] is False
    assert out["evidence"]
    assert all(r["verification_status"] == "chain_unverified"
               for r in out["evidence"])


def test_jsonl_adapter_marks_semantic_failure_without_calling_it_verified(tmp_path):
    ledger = tmp_path / "semantic-invalid.jsonl"
    ws = VentureWorkspace(str(ledger), "semantic-invalid",
                          business_type="synthetic")
    today = date.today().isoformat()
    ws.add_evidence("real observation", "fixture-source",
                    today, today, basis="observed")
    ws._append("result", proposal_id="missing", metric="reply_rate",
               metric_value=0.5, observed_at=today, known_at=today,
               source_id="fixture-source", basis="observed")

    out = adapt_jsonl(ledger)

    assert out["chain_verified"] is True
    assert out["semantic_verified"] is False
    assert "missing proposal" in out["verification_error"]
    assert out["outcomes"]
    assert all(r["verification_status"] == "semantics_unverified"
               for r in out["evidence"] + out["outcomes"])


def test_jsonl_adapter_reports_malformed_rows_as_unreadable(tmp_path):
    ledger = tmp_path / "malformed.jsonl"
    ledger.write_text('{"claim": NaN}\n', encoding="utf-8")

    out = adapt_jsonl(ledger)

    assert out["chain_verified"] is False
    assert out["semantic_verified"] is False
    assert "non-finite" in out["unreadable"]
    assert out["evidence"] == [] and out["outcomes"] == []


def test_catalog_adapter_marks_registry_assertions(tmp_path):
    doc = {"contract": "package-registry-v1",
           "packages": {"pkg-1": {"state": "listed",
                                  "created_at": 5.0},
                        "pkg-2": {"state": "draft"}}}
    p = tmp_path / "pkgs.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    out = adapt_catalog(p)
    assert out["ownership"] == "json:pkgs.json"
    assert len(out["evidence"]) == 2 and out["outcomes"] == []
    states = {r["claim"].split("state=")[-1] for r in out["evidence"]}
    assert states == {"listed", "draft"}
    assert all(r["verification_status"] == "registry_assertion"
               for r in out["evidence"])


def test_union_view_preserves_ownership_and_rejects_merge(tmp_path):
    k = adapt_kernel(_kernel_db(tmp_path))
    j = adapt_jsonl(REAL_LEDGER)
    c = adapt_catalog(tmp_path / "missing.json")  # absent -> empty
    view = union_view(k, j, c)
    assert view["mutates"] is False and view["merges_stores"] is False
    assert view["summary"]["stores"] == 3
    owners = {r["ownership"] for r in view["evidence"]}
    assert "sqlite:kernel" in owners and any(
        o.startswith("jsonl:") for o in owners)
    # duplicate ownership claim must fail loudly
    import pytest
    with pytest.raises(ValueError):
        union_view(k, dict(k))
