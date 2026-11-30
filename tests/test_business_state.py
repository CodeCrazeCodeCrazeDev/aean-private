"""Canonical business-state snapshots + atomic kernel import pairs.

Covers the two ownership repairs: ops.business_state is the single
write path for versioned business-state snapshots, and the jsonl bridge
lands each artifact+report pair in one kernel transaction.
"""
import json

import pytest

from aean.memory import VentureWorkspace
from ops.kernel import Operator
from ops.jsonl_bridge import import_venture_workspace, reconcile
from ops import business_state


def _workspace(tmp_path):
    path = tmp_path / "venture-a.jsonl"
    ws = VentureWorkspace(str(path), venture_id="venture-a",
                          business_type="saas")
    ws.add_evidence(source_id="call-1", claim="three buyers asked",
                    observed_at="2026-11-01", known_at="2026-11-01",
                    basis="reported_by_source")
    return str(path)


def test_batch_tx_is_all_or_nothing():
    k = Operator()
    vid = k.create_venture("v")
    with pytest.raises(Exception):
        with k.batch_tx():
            k.store_artifact(vid, source_id="s1", locator="loc-1",
                             agent_id="importer")
            raise RuntimeError("mid-batch crash")
    # nothing landed — not the artifact, not its audit events
    assert k.db.execute(
        "SELECT COUNT(*) c FROM artifacts").fetchone()["c"] == 0


def test_batch_tx_commits_once():
    k = Operator()
    vid = k.create_venture("v")
    with k.batch_tx():
        k.store_artifact(vid, source_id="s1", locator="loc-1",
                         agent_id="importer")
        k.store_artifact(vid, source_id="s2", locator="loc-2",
                         agent_id="importer")
    assert k.db.execute(
        "SELECT COUNT(*) c FROM artifacts").fetchone()["c"] == 2
    assert k.verify_event_chain()["ok"]


def test_import_pairs_and_reconcile(tmp_path):
    ledger = _workspace(tmp_path)
    k = Operator()
    report = import_venture_workspace(k, ledger)
    assert report["hash_chain"] == "verified"
    rec = reconcile(k, ledger)
    assert rec["ok"], rec
    # every event produced BOTH an artifact and a report — pair atomicity
    arts = k.db.execute("SELECT COUNT(*) c FROM artifacts").fetchone()["c"]
    reps = k.db.execute("SELECT COUNT(*) c FROM reports").fetchone()["c"]
    assert arts == rec["events"] == reps


def test_materialize_versions_and_loads(tmp_path):
    _workspace(tmp_path)
    k = Operator()
    k.create_venture("venture-a")
    r1 = business_state.materialize(k, str(tmp_path), "venture-a",
                                    agent_id="me")
    r2 = business_state.materialize(k, str(tmp_path), "venture-a",
                                    agent_id="me")
    assert (r1["version"], r2["version"]) == (1, 2)
    assert r2["locator"].endswith(":v2")
    latest = business_state.load_latest(k, "venture-a")
    assert latest["version"] == 2
    assert latest["snapshot"]["business_type"] == "saas"
    assert latest["input_fingerprints"]["projection_sha256"]


def test_materialize_refuses_unregistered_venture(tmp_path):
    _workspace(tmp_path)
    k = Operator()
    with pytest.raises(ValueError, match="not registered"):
        business_state.materialize(k, str(tmp_path), "venture-a")


def test_observation_rows_carry_context_fields(tmp_path):
    """PerceptionFabric rows persist subject/currency/period/correction/
    ownership — the canonical-ownership registry gap that left
    observation rows without typed context."""
    from ops.perception import PerceptionFabric
    k = Operator(str(tmp_path / "k.db"))
    pf = PerceptionFabric(k)
    oid = pf.observe("src", "revenue", 1200.0,
                     subject="venture-a", currency="USD",
                     period="2026-11", owner_id="op-1")
    row = k.db.execute(
        "SELECT subject,currency,period,corrects_id,owner_id "
        "FROM observations WHERE id=?", (oid,)).fetchone()
    assert dict(row) == {"subject": "venture-a", "currency": "USD",
                         "period": "2026-11", "corrects_id": None,
                         "owner_id": "op-1"}
