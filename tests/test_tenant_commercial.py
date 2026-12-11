"""Adversarial tenant checks for the CommercialCycle evidence plane."""
from __future__ import annotations

import json
import time

import pytest

from ops.commercial import CommercialCycle, SCOPES
from ops.customer import SCHEMA as CUSTOMER_SCHEMA
from ops.entrepreneur import EntrepreneurEngine
from ops.kernel import Operator, PermissionDenied
from ops.tenant_access import TenantAccess

ACTIONS = (
    ("tenant:venture:bind", 3),
    ("permission:grant", 3),
    ("commercial:case", 1),
    ("commercial:offer", 1),
    ("commercial:record", 1),
    ("commercial:review", 1),
    ("commercial:close", 1),
    ("data:commercial:read", 0),
    ("task:spawn", 1),
    ("research:write", 1),
    ("data:research:read", 0),
    ("entrepreneur:pain", 1),
    ("data:venture:read", 0),
)


def _world():
    """One venture bound to org-a — `_isolate` requires a dedicated
    single-venture database, so org-b has no venture and its members are
    foreign to every commercial surface."""
    op = Operator(":memory:")
    vid = op.create_venture("t-a")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    access.add_member(
        "org-a", "member-a", "member", expires_at=None,
        idempotency_key="add-member-a")
    access.add_member(
        "org-a", "viewer-a", "viewer", expires_at=None,
        idempotency_key="add-viewer-a")
    access.add_member(
        "org-a", "verifier-a", "member", expires_at=None,
        idempotency_key="add-verifier-a")
    for org in ("org-a", "org-b"):
        for action, level in ACTIONS:
            access.set_policy(
                org, action, level, data_class="operational",
                idempotency_key=f"{org}-{action}")
    access.bind_venture("org-a", vid, idempotency_key="bind-a",
                        by="alice")
    op.register_agent("verifier-a", "verifier")
    from ops.memory import MemorySystem
    MemorySystem(op, venture_id=vid)
    # interview substrate: confirmed consenting session + complete pain
    op.db.executescript(CUSTOMER_SCHEMA)
    op.db.execute(
        "INSERT INTO interview_sessions(id,venture_id,status,eligible,"
        "created_at,updated_at) VALUES(?,?,?,?,?,?)",
        ("s1", vid, "confirmed", 1, time.time(), time.time()))
    EntrepreneurEngine(op, principal_id="member-a").record_pain(
        "t-a", "who", 5.0, 100.0, "voicemail", "lost bookings", 50.0,
        session_id="s1")
    op.db.execute(
        "INSERT INTO interview_answers(session_id,field,content,"
        "structured) VALUES('s1','wtp','x',?)",
        (json.dumps({"value": 100, "raw": "KES 100 per month"}),))
    op.db.commit()
    return op, access, vid


def _cycle(op, vid, principal="member-a"):
    return CommercialCycle(op, vid, principal_id=principal)


def _case_args():
    return dict(session_id="s1", currency="KES",
                consent_source="consent fixture", agreed_at=time.time(),
                scopes=list(SCOPES | {"followup"}), basis="synthetic",
                labor_rate_per_hour="600.00",
                operating_constraints=dict(
                    available_minutes=60, delivery_capacity=10,
                    qualified_leads=True, contact_allowed=True,
                    source="fixture constraints",
                    observed_at=time.time()))


def _open_case(op, vid):
    c = _cycle(op, vid)
    return c, c.create_case(**_case_args())


def _approved_offer(op, cycle, cid):
    oid = cycle.draft_offer(
        cid, scope="manual callback service",
        acceptance_criteria="dated callback log", price="1200.00",
        effort_minutes=30)["offer_id"]
    action = f"manual_offer:{oid}"
    access = TenantAccess(op)
    access.set_policy("org-a", action, 1, data_class="operational",
                      idempotency_key=f"org-a-{action}")
    op.grant(cycle.vid, action, 1, "alice")
    cycle.approve_offer(cid, oid, review=dict(
        reviewer="fixture reviewer", source="timed fixture", seconds=5))
    return oid


def test_member_full_commercial_flow():
    op, _, vid = _world()
    c, cid = _open_case(op, vid)
    oid = _approved_offer(op, c, cid)
    ev = c.record(cid, oid, kind="acceptance",
                  data={"accepted": True}, source_kind="customer_report",
                  source_ref="call-1", source_excerpt="excerpt",
                  observed_at=time.time(), known_at=time.time(),
                  author="member-a")
    c.review(cid, ev["event_id"], reviewer="verifier-a",
             outcome="supported", notes="reviewed")
    report = c.report(cid)
    assert report["customer_acceptance_reviewed"] is True
    assert c.capability_report()["entrepreneurial_ability"] == \
        "not_established"
    closed = c.close(cid, outcome="abandoned",
                   lesson="stop rule hit")
    assert closed is not None


def test_viewer_reads_writes_denied():
    op, _, vid = _world()
    c, cid = _open_case(op, vid)
    viewer = _cycle(op, vid, "viewer-a")
    assert isinstance(viewer.report(cid), dict)
    assert isinstance(viewer.capability_report(), dict)
    with pytest.raises(PermissionDenied):
        viewer.create_case(**_case_args())
    with pytest.raises(PermissionDenied):
        viewer.draft_offer(
            cid, scope="s", acceptance_criteria="a", price="1.00",
            effort_minutes=10)


def test_foreign_and_missing_denied_every_surface():
    op, _, vid = _world()
    c, cid = _open_case(op, vid)
    for principal in ("bob", None, "ghost"):
        foreign = _cycle(op, vid, principal)
        with pytest.raises(PermissionDenied):
            foreign.create_case(**_case_args())
        with pytest.raises(PermissionDenied):
            foreign.draft_offer(
                cid, scope="s", acceptance_criteria="a",
                price="1.00", effort_minutes=10)
        with pytest.raises(PermissionDenied):
            foreign.record(
                cid, 1, kind="acceptance", data={"accepted": True},
                source_kind="customer_report", source_ref="r",
                source_excerpt="x", observed_at=1.0, known_at=1.0,
                author=principal or "ghost")
        with pytest.raises(PermissionDenied):
            foreign.review(cid, 1, reviewer=principal or "ghost",
                           outcome="supported", notes="n")
        with pytest.raises(PermissionDenied):
            foreign.report(cid)
        with pytest.raises(PermissionDenied):
            foreign.capability_report()
        with pytest.raises(PermissionDenied):
            foreign.close(cid, outcome="abandoned", lesson="l")
    assert op.db.execute(
        "SELECT COUNT(*) FROM commercial_cases WHERE state='open'"
        ).fetchone()[0] == 1


def test_actor_laundering_denied():
    op, _, vid = _world()
    c, cid = _open_case(op, vid)
    oid = _approved_offer(op, c, cid)
    with pytest.raises(PermissionDenied):
        c.record(cid, oid, kind="acceptance", data={"accepted": True},
                 source_kind="customer_report", source_ref="r",
                 source_excerpt="x", observed_at=time.time(),
                 known_at=time.time(), author="bob")
    with pytest.raises(PermissionDenied):
        c.review(cid, 1, reviewer="bob", outcome="supported",
                 notes="n")


def test_revoked_member_denied():
    op, access, vid = _world()
    access.revoke_member("org-a", "member-a",
                         idempotency_key="revoke-member-a")
    c = _cycle(op, vid)
    with pytest.raises(PermissionDenied):
        c.create_case(**_case_args())


def test_unowned_venture_optional_and_strict():
    op = Operator(":memory:")
    access = TenantAccess(op)
    vid = op.create_venture("t-free")
    c = _cycle(op, vid)
    # unowned venture keeps the local path; create_case still needs its
    # interview substrate, so exercise the gate with a cheap call
    with pytest.raises(Exception):
        c.create_case(**_case_args())  # no interview — downstream, not authz
    assert c.capability_report()["reviewed_field_paid_deliveries"] == 0
    access.set_enforcement_mode("strict")
    with pytest.raises(PermissionDenied):
        c.capability_report()
    with pytest.raises(PermissionDenied):
        c.create_case(**_case_args())


def test_event_chain_valid():
    op, _, vid = _world()
    c, cid = _open_case(op, vid)
    foreign = _cycle(op, vid, "bob")
    with pytest.raises(PermissionDenied):
        foreign.close(cid, outcome="abandoned", lesson="l")
    assert op.verify_event_chain()["ok"] is True
