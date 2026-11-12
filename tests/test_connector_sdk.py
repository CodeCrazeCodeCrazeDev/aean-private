"""connector-sdk-v1: spec assembly, validation, sandbox evidence and
readiness over connector-contract-v1. Grants nothing."""
import pytest

from ops.connector_sdk import (make_spec, readiness, register_valid,
                               sandbox_probe, validate)
from ops.connectors import ConnectorRegistry


def _spec(**kw):
    base = dict(connector_id="acme.readapi", version=1,
                owner="expert-1", capabilities=["data.read"],
                side_effect_class="read", autonomy_ceiling=1,
                data_scope=["public"], cost_model={"type": "free"},
                tools=["fetch_status"], credentials=[])
    base.update(kw)
    return make_spec(**base)


def test_make_spec_defaults_and_validate():
    spec = _spec()
    # read class: approval defaults to 'none', dry_run False allowed
    assert spec["approval"] == "none" and spec["dry_run"] is False
    assert spec["receipts_required"] is True
    assert validate(spec)["valid"] is True
    # non-read class gets stricter defaults
    wr = _spec(connector_id="acme.sink", side_effect_class="draft",
               autonomy_ceiling=1, tools=["draft_outreach"])
    assert wr["approval"] == "scoped_grant" and wr["dry_run"] is True
    assert validate(wr)["valid"] is True


def test_register_valid_drives_contract_valid():
    reg = ConnectorRegistry()
    res = register_valid(reg, _spec())
    assert res["contract_valid"] is True and res["errors"] == []
    assert res["entry"]["state"] == "contract_valid"
    # invalid spec stays registered, errors reported
    bad = _spec(connector_id="acme.bad", version=1,
                capabilities=["BAD CAP"])
    res2 = register_valid(reg, bad)
    assert res2["contract_valid"] is False
    assert "invalid_capabilities" in res2["errors"]
    assert res2["entry"]["state"] == "registered"


def test_sandbox_probe_local_only_and_hashed():
    rep = sandbox_probe(
        "acme.readapi", 1,
        {"fetch_status": lambda: {"ok": 1},
         "boom": lambda: (_ for _ in ()).throw(RuntimeError("x"))},
        declared_tools=["fetch_status", "boom", "missing_one"])
    assert rep["contract"] == "connector-sdk-v1"
    assert rep["all_ok"] is False
    assert rep["results"]["fetch_status"]["ok"] is True
    assert rep["results"]["boom"]["ok"] is False
    assert "RuntimeError" in rep["results"]["boom"]["error"]
    assert rep["missing_tools"] == ["missing_one"]
    assert rep["undeclared_tools"] == []
    assert rep["executes_real_connector"] is False
    assert len(rep["report_sha256"]) == 64
    # deterministic body hash excludes the hash field itself
    rep2 = sandbox_probe("acme.readapi", 1,
                         {"fetch_status": lambda: {"ok": 1}})
    assert rep2["all_ok"] is True


def test_readiness_reports_blockers():
    reg = ConnectorRegistry()
    register_valid(reg, _spec())
    r = readiness(reg, "acme.readapi")
    assert r["state"] == "contract_valid"
    assert r["remaining"] == ["sandbox_passed", "credentialed",
                              "listed"]
    assert r["invocable"] is False
    # unknown connector
    r2 = readiness(reg, "ghost")
    assert r2["status"] == "unknown"
    assert r2["blockers"] == ["unknown_connector"]
