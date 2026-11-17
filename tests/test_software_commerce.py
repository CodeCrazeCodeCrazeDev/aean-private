"""Executable checks for software-commerce-v1 (upgrade 06)."""
import sqlite3

import pytest

from ops.authorization import AuthorizationLedger
from ops.kernel import Operator
from ops.software_commerce import SoftwareCommerce


def setup():
    op = Operator()
    vid = op.create_venture("sc")
    op.register_agent("analyst")
    op.register_agent("verifier")
    art = op.store_artifact(vid, "evidence", content="x")
    sc = SoftwareCommerce(op, vid)
    eid = sc.list_software("cust-7f3a", "helpdesk-saas",
                           outcome_metric="median_first_reply_hours",
                           baseline=12.0, higher_is_better=False,
                           artifact_id=art)
    auth = AuthorizationLedger(op)
    return op, vid, art, sc, eid, auth


def verified_report(op, vid, art, provenance="observed"):
    rid = op.submit_report(vid, "analyst", "median reply 6h", provenance,
                           evidence=[art])
    op.verify_report(rid, "verifier", "supported")
    return rid


def drive_to_managed(sc, eid, art, rid):
    sc.approve(eid, authorization_id=rid, artifact_id=art)
    for stage in ("provisioned", "integrated", "managed"):
        sc.advance(eid, stage, artifact_id=art)


def test_alias_and_order_and_scoped_approval():
    op, vid, art, sc, eid, auth = setup()
    with pytest.raises(ValueError):
        sc.list_software("jane@example.com", "x", outcome_metric="m",
                         baseline=1, artifact_id=art)
    with pytest.raises(PermissionError):
        sc.advance(eid, "provisioned", artifact_id=art)
    other = auth.issue(vid, "commerce:provision", {"engagement_id": eid + 1})
    with pytest.raises(PermissionError, match="scope_mismatch"):
        sc.approve(eid, authorization_id=other["id"], artifact_id=art)
    rec = auth.issue(vid, "commerce:provision", {"engagement_id": eid})
    with pytest.raises(PermissionError):
        sc.approve(eid, authorization_id=rec["id"], artifact_id=art,
                   by="sales-agent")
    sc.approve(eid, authorization_id=rec["id"], artifact_id=art)
    with pytest.raises(PermissionError):
        sc.advance(eid, "integrated", artifact_id=art)
    assert sc.stage(eid) == "approved"


def test_full_lifecycle_measured_outcome_and_revocation_halts():
    op, vid, art, sc, eid, auth = setup()
    rec = auth.issue(vid, "commerce:provision", {"engagement_id": eid})
    drive_to_managed(sc, eid, art, rec["id"])
    sim = op.submit_report(vid, "analyst", "sim says 2h", "simulated")
    with pytest.raises(PermissionError):
        sc.record_outcome(eid, report_id=sim, value=2.0)
    unverified = op.submit_report(vid, "analyst", "6h", "observed",
                                  evidence=[art])
    with pytest.raises(PermissionError):
        sc.record_outcome(eid, report_id=unverified, value=6.0)
    out = sc.record_outcome(eid, report_id=verified_report(op, vid, art),
                            value=6.0)
    assert out["improved"] and out["improvement"] == 6.0
    p = sc.projection(eid)
    assert p["stage"] == "outcome_measured" and p["chain"]["ok"]
    assert p["settlement_executed"] is False
    with pytest.raises(sqlite3.DatabaseError):
        op.db.execute("UPDATE sc_events SET stage='listed'")

    eid2 = sc.list_software("cust-9b", "crm", outcome_metric="m",
                            baseline=1, artifact_id=art)
    rec2 = auth.issue(vid, "commerce:provision", {"engagement_id": eid2})
    sc.approve(eid2, authorization_id=rec2["id"], artifact_id=art)
    auth.revoke(rec2["id"])
    with pytest.raises(PermissionError, match="halted"):
        sc.advance(eid2, "provisioned", artifact_id=art)


def test_chain_tamper_detected():
    op, vid, art, sc, eid, auth = setup()
    op.db.execute("DROP TRIGGER sc_events_no_update")
    op.db.execute("UPDATE sc_events SET detail_json='{\"baseline\": 99}'")
    assert sc.verify_chain(eid)["ok"] is False


def test_transition_rechecks_stage_under_lock():
    op, vid, art, sc, eid, auth = setup()
    with pytest.raises(PermissionError):
        sc._append(eid, "provisioned", art, {}, allowed_prev=("approved",))
    assert sc.stage(eid) == "listed" and sc.verify_chain(eid)["ok"]


def test_unserializable_detail_leaves_no_open_transaction():
    op, vid, art, sc, eid, auth = setup()
    with pytest.raises(TypeError):
        sc._append(eid, "approved", art, {"x": object()})
    assert not op.db.in_transaction and sc.verify_chain(eid)["ok"]
