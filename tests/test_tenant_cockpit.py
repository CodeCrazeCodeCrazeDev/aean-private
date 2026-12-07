"""Adversarial tenant checks for the cockpit session principal.

`CockpitSettings.principal_id` (default `"operator"`, `--principal` on
`serve_cockpit`) mints the session `u` claim the kernel paths use. On
an owned venture the literal `'operator'` dead path is gone: a console
configured with a real member renders and decides; one configured with
a foreign or absent member fails closed with a 403, never a 500 or a
leaked row.
"""
from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from cockpit import CockpitSettings, create_app
from ops.approvals import Approvals
from ops.kernel import Operator
from ops.tenant_access import TenantAccess

ACTIONS = (
    ("tenant:venture:bind", 3),
    ("data:approval:read", 0),
    ("approval:request", 0),
    ("approval:decide", 2),
)


def _world(tmp_path):
    kdb = str(tmp_path / "kernel.sqlite")
    op = Operator(kdb)
    appr = Approvals(op)
    vid = op.create_venture("ck-a")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "alice", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    access.add_member(
        "org-a", "member-a", "member", expires_at=None,
        idempotency_key="add-member-a")
    access.add_member(
        "org-a", "operator", "admin", expires_at=None,
        idempotency_key="add-operator")
    access.add_member(
        "org-b", "member-b", "member", expires_at=None,
        idempotency_key="add-member-b")
    for org in ("org-a", "org-b"):
        for action, level in ACTIONS:
            access.set_policy(
                org, action, level, data_class="operational",
                idempotency_key=f"{org}-{action}")
    access.bind_venture("org-a", vid, idempotency_key="bind-a",
                        by="alice")
    item = appr.request(
        vid, "email_send", {"to_alias": "contact-001", "subject": "s",
                            "body": "b"}, requested_by="member-a")
    op.db.close()
    return kdb, item


def _client(tmp_path, kdb, principal="operator"):
    app = create_app(CockpitSettings(
        ventures_dir=str(tmp_path / "ventures"),
        private_dir=str(tmp_path / "private"),
        kernel_db=kdb, principal_id=principal))
    c = TestClient(app, raise_server_exceptions=False)
    c.post("/login", data={"passphrase": "correct horse",
                           "passphrase2": "correct horse"})
    return c


def test_operator_principal_renders_and_decides(tmp_path):
    """The console's 'operator' session is the designed decide
    identity — registered as a member, it renders and decides."""
    kdb, item = _world(tmp_path)
    c = _client(tmp_path, kdb, "operator")
    r = c.get("/approvals")
    assert r.status_code == 200 and "email_send" in r.text
    tok = re.search(r'name="csrf" value="([^"]+)"', r.text).group(1)
    r = c.post(f"/approvals/{item}/decide",
               data={"approve": "approve", "csrf": tok, "seconds": 4},
               follow_redirects=False)
    assert r.status_code == 303
    op = Operator(kdb)
    row = [h for h in Approvals(op).history(principal_id="operator")
           if h["id"] == item][0]
    assert row["status"] == "approved"
    op.db.close()


def test_member_renders_but_cannot_decide(tmp_path):
    """A non-'operator' member session may read but can never decide —
    'a model can never approve' is enforced below the tenant layer."""
    kdb, item = _world(tmp_path)
    c = _client(tmp_path, kdb, "member-a")
    r = c.get("/approvals")
    assert r.status_code == 200 and "email_send" in r.text
    tok = re.search(r'name="csrf" value="([^"]+)"', r.text).group(1)
    r = c.post(f"/approvals/{item}/decide",
               data={"approve": "approve", "csrf": tok, "seconds": 4},
               follow_redirects=False)
    assert r.status_code == 403
    op = Operator(kdb)
    assert op.db.execute(
        "SELECT status FROM pending_items WHERE id=?",
        (item,)).fetchone()["status"] == "pending"
    op.db.close()


@pytest.mark.parametrize("principal", ["member-b", "ghost"])
def test_foreign_principal_reads_nothing_decides_nothing(
        tmp_path, principal):
    """Aggregate reads filter to nothing readable — a 200 with zero
    foreign rows, never a leak; the decide mutation still denies."""
    kdb, item = _world(tmp_path)
    c = _client(tmp_path, kdb, principal)
    r = c.get("/approvals")
    assert r.status_code == 200
    assert "email_send" not in r.text
    r = c.post(f"/approvals/{item}/decide",
               data={"approve": "approve", "csrf": "x", "seconds": 1},
               follow_redirects=False)
    assert r.status_code == 403
    op = Operator(kdb)
    row = op.db.execute(
        "SELECT status FROM pending_items WHERE id=?", (item,)
    ).fetchone()
    assert row["status"] == "pending"
    op.db.close()


def test_decide_denied_with_valid_csrf_foreign(tmp_path):
    """A foreign principal with a valid CSRF token still cannot decide —
    the tenant gate, not the token, is the authority."""
    from cockpit.app import _serializer
    kdb, item = _world(tmp_path)
    settings = CockpitSettings(
        ventures_dir=str(tmp_path / "ventures"),
        private_dir=str(tmp_path / "private"), kernel_db=kdb,
        principal_id="member-b")
    app = create_app(settings)
    foreign = TestClient(app, raise_server_exceptions=False)
    cookie = _serializer(settings).dumps(
        {"u": "member-b", "csrf": "tok-1"})
    foreign.cookies.set("aean_session", cookie)
    r = foreign.post(f"/approvals/{item}/decide",
                     data={"approve": "approve", "csrf": "tok-1",
                           "seconds": 1}, follow_redirects=False)
    assert r.status_code == 403
    op = Operator(kdb)
    assert op.db.execute(
        "SELECT status FROM pending_items WHERE id=?",
        (item,)).fetchone()["status"] == "pending"
    assert op.verify_event_chain()["ok"] is True
    op.db.close()


def test_unowned_venture_keeps_operator_default(tmp_path):
    """No tenant layer bound to the venture → the default 'operator'
    session keeps the legacy optional-mode path."""
    kdb = str(tmp_path / "kernel.sqlite")
    op = Operator(kdb)
    appr = Approvals(op)
    vid = op.create_venture("ck-x")
    appr.request(vid, "email_send", {"to_alias": "c", "subject": "s",
                                     "body": "b"}, requested_by="system")
    op.db.close()
    c = _client(tmp_path, kdb)  # default "operator"
    r = c.get("/approvals")
    assert r.status_code == 200 and "email_send" in r.text
