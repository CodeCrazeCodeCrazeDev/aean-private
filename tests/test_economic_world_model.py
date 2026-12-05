"""Executable checks for economic-world-model-v1 (upgrade 01)."""
import sqlite3
import time

import pytest

from ops.economic_world_model import EconomicWorldModel
from ops.kernel import Operator


def setup():
    op = Operator()
    vid = op.create_venture("ewm")
    art = op.store_artifact(vid, "invoice-17", content="raw", observed_at=1.0)
    m = EconomicWorldModel(op, vid)
    m.add_entity("acme", "customer")
    m.add_entity("crm", "software")
    m.add_entity("us", "business")
    return op, vid, art, m


def test_grounding_provenance_and_missing_distinct_from_zero():
    op, vid, art, m = setup()
    with pytest.raises(ValueError):
        m.assert_fact("acme", "mrr", 100, provenance="observed", known_at=1.0)
    with pytest.raises(ValueError):
        m.assert_fact("acme", "mrr", 100, provenance="guessed",
                      known_at=1.0, artifact_id=art)
    with pytest.raises(ValueError):
        m.assert_fact("acme", "mrr", None, provenance="observed",
                      known_at=1.0, artifact_id=art)
    other = op.create_venture("other")
    foreign = op.store_artifact(other, "x", content="y")
    with pytest.raises(PermissionError):
        m.assert_fact("acme", "mrr", 1, provenance="observed",
                      known_at=1.0, artifact_id=foreign)
    m.assert_fact("acme", "churn", None, provenance="missing", known_at=1.0)
    m.assert_fact("acme", "mrr", 0, provenance="observed", known_at=1.0,
                  artifact_id=art)
    s = m.state(2.0)["entities"]["acme"]["fields"]
    assert s["churn"]["status"] == "missing" and s["churn"]["value"] is None
    assert s["mrr"]["status"] == "known" and s["mrr"]["value"] == 0


def test_simulated_never_becomes_state_and_no_lookahead():
    op, vid, art, m = setup()
    m.assert_fact("acme", "mrr", 100, provenance="observed", known_at=10.0,
                  artifact_id=art)
    m.assert_fact("acme", "mrr", 900, provenance="simulated", known_at=20.0,
                  artifact_id=art)
    f = m.state(30.0)["entities"]["acme"]["fields"]["mrr"]
    assert f["value"] == 100 and f["withheld_provenance"] == ["simulated"]
    assert "mrr" not in m.state(5.0)["entities"]["acme"]["fields"]
    with pytest.raises(ValueError):
        m.assert_fact("acme", "mrr", 1, provenance="observed",
                      known_at=time.time() + 3600, artifact_id=art)


def test_append_only_conflicts_and_dependency_exposure():
    op, vid, art, m = setup()
    art2 = op.store_artifact(vid, "bank-statement", content="r2")
    m.assert_fact("acme", "mrr", 100, provenance="observed", known_at=5.0,
                  artifact_id=art)
    m.assert_fact("acme", "mrr", 120, provenance="reported_by_source",
                  known_at=5.0, artifact_id=art2)
    assert m.state(6.0)["conflicts"][0]["field"] == "mrr"
    with pytest.raises(sqlite3.DatabaseError):
        op.db.execute("UPDATE ewm_assertions SET value_json='1'")
    with pytest.raises(sqlite3.DatabaseError):
        op.db.execute("DELETE FROM ewm_assertions")
    m.link("us", "depends_on", "crm", provenance="observed", known_at=1.0,
           artifact_id=art)
    m.link("acme", "pays", "us", provenance="observed", known_at=1.0,
           artifact_id=art)
    assert m.exposure("crm", 2.0)["dependents"] == ["acme", "us"]
    m.link("us", "depends_on", "crm", provenance="observed", known_at=3.0,
           artifact_id=art, active=False)
    assert m.exposure("crm", 4.0)["dependents"] == []
    assert m.exposure("crm", 2.0)["dependents"] == ["acme", "us"]
    m.link("acme", "depends_on", "crm", provenance="simulated", known_at=3.0,
           artifact_id=art)
    assert m.exposure("crm", 4.0)["dependents"] == []
    assert op.verify_event_chain()["ok"]
