"""Adversarial tenant checks for customer interview summary/deletion."""
from __future__ import annotations

import json
import time

import pytest

from ops.customer import SCHEMA as CUSTOMER_SCHEMA
from ops.customer import delete_session, session_summary
from ops.entrepreneur import EntrepreneurEngine
from ops.kernel import Operator, PermissionDenied
from ops.memory import SCHEMA as MEMORY_SCHEMA
from ops.tenant_access import TenantAccess


READ_ACTION = "data:contact:read"
DELETE_ACTION = "customer:session:delete"


def _world():
    op = Operator(":memory:")
    venture_a = op.create_venture("customer-a")
    venture_b = op.create_venture("customer-b")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "operator", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    access.add_member(
        "org-a", "alice", "viewer", expires_at=None,
        idempotency_key="alice")
    access.add_member(
        "org-a", "member-a", "member", expires_at=None,
        idempotency_key="member-a")
    access.add_member(
        "org-a", "admin-a", "admin", expires_at=None,
        idempotency_key="admin-a")
    for org in ("org-a", "org-b"):
        access.set_policy(
            org, READ_ACTION, 0, data_class="contact",
            idempotency_key=f"{org}-{READ_ACTION}")
        access.set_policy(
            org, DELETE_ACTION, 2, data_class="contact",
            idempotency_key=f"{org}-{DELETE_ACTION}")
        access.set_policy(
            org, "tenant:venture:bind", 3,
            data_class="tenant_ownership",
            idempotency_key=f"{org}-tenant:venture:bind")
    access.bind_venture(
        "org-a", venture_a, idempotency_key="bind-a", by="operator")
    access.bind_venture(
        "org-b", venture_b, idempotency_key="bind-b", by="bob")

    op.db.executescript(CUSTOMER_SCHEMA)
    op.db.executescript(MEMORY_SCHEMA)
    EntrepreneurEngine(op)
    now = time.time()
    for session, venture, marker in (
            ("session-a", venture_a, "private customer alpha"),
            ("session-b", venture_b, "private customer beta")):
        memory_id = op.db.execute(
            "INSERT INTO memories(venture_id,mclass,content,epistemic,"
            "confidence,source,provenance,importance,access_class,"
            "created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (venture, "episodic", marker, "reported", 0.5,
             f"interview:{session}", "customer_report", 0.7,
             "private", now)).lastrowid
        op.db.execute(
            "INSERT INTO interview_sessions(id,venture_id,status,pain_id,"
            "opportunity_id,eligible,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (session, venture, "confirmed", None, None, 1, now, now))
        op.db.execute(
            "INSERT INTO interview_answers(session_id,field,content,"
            "structured,memory_id) VALUES(?,?,?,?,?)",
            (session, "who", marker, json.dumps({"raw": marker}),
             memory_id))
    op.db.commit()
    return op, access, venture_a, venture_b


def test_session_summary_is_tenant_scoped_and_audited():
    op, _, _, _ = _world()

    assert session_summary(
        op, "session-a", principal_id="alice")["fields"]["who"]["raw"] == \
        "private customer alpha"
    assert session_summary(
        op, "session-b", principal_id="bob")["fields"]["who"]["raw"] == \
        "private customer beta"

    allowed = op.db.execute(
        "SELECT data FROM events WHERE kind='tenant_read_authorized'"
    ).fetchall()
    assert len(allowed) >= 2
    for row in allowed:
        payload = json.loads(row["data"])
        assert set(payload) == {"action_class", "org_id", "role"}
        assert "customer" not in row["data"]
    assert op.verify_event_chain()["ok"] is True


@pytest.mark.parametrize("principal", [None, "bob", "unknown"])
def test_foreign_missing_and_unknown_principals_cannot_read_session(principal):
    op, _, _, _ = _world()
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        session_summary(op, "session-a", principal_id=principal)


@pytest.mark.parametrize("principal", [None, "bob", "unknown", "member-a"])
def test_session_deletion_requires_same_organization_admin(principal):
    op, _, _, _ = _world()
    with pytest.raises(PermissionDenied, match="tenant access denied"):
        delete_session(op, "session-a", principal_id=principal)
    assert op.db.execute(
        "SELECT 1 FROM interview_answers WHERE session_id='session-a'"
    ).fetchone()


def test_authorized_session_deletion_removes_only_owned_registered_records():
    op, _, venture_a, _ = _world()

    delete_session(op, "session-a", principal_id="operator")

    assert op.db.execute(
        "SELECT status FROM interview_sessions WHERE id='session-a'"
    ).fetchone()[0] == "deleted"
    assert not op.db.execute(
        "SELECT 1 FROM interview_answers WHERE session_id='session-a'"
    ).fetchone()
    assert not op.db.execute(
        "SELECT 1 FROM memories WHERE content LIKE '%customer alpha%'"
    ).fetchone()
    assert op.db.execute(
        "SELECT content FROM interview_answers WHERE session_id='session-b'"
    ).fetchone()[0] == "private customer beta"

    events = op.db.execute(
        "SELECT entity_id,data FROM events WHERE kind='customer_session_deleted'"
    ).fetchall()
    assert len(events) == 1
    assert events[0]["entity_id"] != "session-a"
    assert len(events[0]["entity_id"]) == 64
    payload = json.loads(events[0]["data"])
    assert payload["venture_id"] == venture_a
    assert payload["org_id"] == "org-a"
    assert "customer alpha" not in events[0]["data"]
    assert op.verify_event_chain()["ok"] is True


def test_membership_revocation_blocks_session_read_and_delete_immediately():
    op, access, _, _ = _world()

    assert session_summary(op, "session-a", principal_id="admin-a")
    access.revoke_member(
        "org-a", "admin-a", idempotency_key="admin-a-revoke")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        session_summary(op, "session-a", principal_id="admin-a")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        delete_session(op, "session-a", principal_id="admin-a")
    assert op.verify_event_chain()["ok"] is True
