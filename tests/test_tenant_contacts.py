"""Synthetic adversarial tests for tenant-contacts-v1."""
from __future__ import annotations

import json

import pytest

from ops import Operator
from ops.contacts import ContactBook
from ops.contacts import sha256_email
from ops.kernel import PermissionDenied
from ops.tenant_access import TenantAccess
from ops.tenant_contacts import TenantContactBridge


POLICIES = (
    ("data:contact:read", 0),
    ("contact:add", 1),
    ("contact:suppress", 1),
    ("contact:resolve", 2),
    ("contact:bind", 3),
)


def _world(tmp_path):
    op = Operator(":memory:")
    venture_a = op.create_venture("contact-a")
    venture_b = op.create_venture("contact-b")
    access = TenantAccess(op)
    access.create_organization(
        "org-a", "Organization A", "operator", idempotency_key="org-a")
    access.create_organization(
        "org-b", "Organization B", "bob", idempotency_key="org-b")
    access.add_member(
        "org-a", "alice", "member", expires_at=None,
        idempotency_key="alice")
    for org in ("org-a", "org-b"):
        for action, level in POLICIES:
            access.set_policy(
                org, action, level, data_class="contact",
                idempotency_key=f"{org}-{action}")
        access.set_policy(
            org, "tenant:venture:bind", 3,
            data_class="tenant_ownership",
            idempotency_key=f"{org}-tenant:venture:bind")
    access.bind_venture(
        "org-a", venture_a, idempotency_key="bind-a", by="operator")
    access.bind_venture(
        "org-b", venture_b, idempotency_key="bind-b", by="bob")

    book = ContactBook(str(tmp_path / "contacts.sqlite"))
    contact_a = book.add(
        "legacy-a", "alice-customer@example.com", "inbound_optin")
    contact_b = book.add(
        "legacy-b", "bob-customer@example.com", "inbound_optin")
    bridge = TenantContactBridge(op, book)
    bridge.bind("legacy-a", venture_a, by="operator")
    bridge.bind("legacy-b", venture_b, by="bob")
    return {
        "op": op, "access": access, "book": book, "bridge": bridge,
        "venture_a": venture_a, "venture_b": venture_b,
        "contact_a": contact_a, "contact_b": contact_b,
    }


def test_binding_is_explicit_immutable_and_contains_no_pii(tmp_path):
    world = _world(tmp_path)
    bridge = world["bridge"]
    replay = bridge.bind(
        "legacy-a", world["venture_a"], by="operator")
    assert replay["replayed"] is True
    with pytest.raises(PermissionDenied, match="immutable"):
        bridge.bind("legacy-a", world["venture_b"], by="bob")
    with pytest.raises(PermissionDenied, match="immutable"):
        bridge.bind("new-label", world["venture_a"], by="operator")
    result = bridge.verify(principal_id="operator")
    assert result["valid"] is True
    kernel_text = json.dumps([
        dict(row) for row in world["op"].db.execute(
            "SELECT * FROM tenant_contact_venture_bindings")
    ])
    assert "@" not in kernel_text and "alice-customer" not in kernel_text
    assert result["pii_copied_to_kernel"] is False


def test_scoped_reads_hide_foreign_contacts_and_gate_unmasking(tmp_path):
    world = _world(tmp_path)
    bridge = world["bridge"]
    alice = bridge.scoped(world["venture_a"], "alice")
    bob = bridge.scoped(world["venture_b"], "bob")

    rows_a = alice.list("legacy-a")
    assert [row["alias"] for row in rows_a] == [
        world["contact_a"]["alias"]]
    assert "alice-customer@example.com" not in rows_a[0]["email"]
    resolved = alice._resolve(world["contact_a"]["alias"])
    assert resolved["email"] != "alice-customer@example.com"
    with pytest.raises(PermissionDenied, match="role_below_required_level"):
        alice.list("legacy-a", unmask=True)
    assert bob.eligibility(world["contact_b"]["alias"])["ok"] is True
    assert alice.eligibility(world["contact_b"]["alias"]) == {
        "ok": False, "reason": "unknown contact"}
    with pytest.raises(PermissionDenied, match="principal_not_member"):
        bridge.scoped(world["venture_b"], "alice").list()
    with pytest.raises(PermissionDenied, match="role_below_required_level"):
        alice.resolve_email(world["contact_a"]["alias"])
    operator = bridge.scoped(world["venture_a"], "operator")
    assert operator.list("legacy-a", unmask=True)[0]["email"] == \
        "alice-customer@example.com"
    assert operator.resolve_email(world["contact_a"]["alias"]) == \
        "alice-customer@example.com"


def test_contact_writes_and_global_suppression_are_tenant_checked(tmp_path):
    world = _world(tmp_path)
    alice = world["bridge"].scoped(world["venture_a"], "alice")
    added = alice.add(
        "legacy-a", "new-a@example.com", "inbound_optin")
    assert alice.eligibility(added["alias"])["ok"] is True
    with pytest.raises(PermissionDenied, match="label"):
        alice.add("legacy-b", "wrong@example.com", "inbound_optin")
    with pytest.raises(PermissionDenied, match="foreign contact"):
        alice.suppress("bob-customer@example.com", "do_not_contact")
    with pytest.raises(PermissionDenied, match="foreign contact"):
        alice.suppress(
            sha256_email("bob-customer@example.com"), "do_not_contact")
    alice.suppress("new-a@example.com", "opt_out")
    assert alice.eligibility(added["alias"])["reason"] == "suppressed"


def test_revocation_and_binding_release_take_effect_immediately(tmp_path):
    world = _world(tmp_path)
    bridge = world["bridge"]
    alice = bridge.scoped(world["venture_a"], "alice")
    assert alice.list()
    world["access"].revoke_member(
        "org-a", "alice", idempotency_key="revoke-alice")
    with pytest.raises(PermissionDenied, match="membership_revoked"):
        alice.list()

    bridge.release(world["venture_a"], by="operator")
    with pytest.raises(PermissionDenied, match="active contact"):
        bridge.scoped(world["venture_a"], "operator")
    result = bridge.verify(principal_id="operator")
    assert result["valid"] is False
    assert result["unbound_contact_ventures"] == ["legacy-a"]
    assert result["unbound_unattributable"] == 0


def test_tenant_mode_rejects_unbound_labels_but_legacy_mode_is_preserved(
        tmp_path):
    legacy_op = Operator(":memory:")
    legacy_book = ContactBook(str(tmp_path / "legacy.sqlite"))
    legacy_book.add("legacy", "legacy@example.com", "inbound_optin")
    legacy = TenantContactBridge(
        legacy_op, legacy_book).scoped_or_legacy(-1, "operator")
    assert legacy is legacy_book

    op = Operator(":memory:")
    venture = op.create_venture("owned")
    access = TenantAccess(op)
    access.create_organization(
        "org", "Organization", "operator", idempotency_key="org")
    for action, level in POLICIES:
        access.set_policy(
            "org", action, level, data_class="contact",
            idempotency_key=action)
    access.set_policy(
        "org", "tenant:venture:bind", 3,
        data_class="tenant_ownership",
        idempotency_key="tenant:venture:bind")
    access.bind_venture(
        "org", venture, idempotency_key="bind", by="operator")
    book = ContactBook(str(tmp_path / "unbound.sqlite"))
    book.add("unbound", "unbound@example.com", "inbound_optin")
    bridge = TenantContactBridge(op, book)
    with pytest.raises(PermissionDenied, match="active contact"):
        bridge.scoped_or_legacy(
            venture, "operator", expected_label="unbound")
    result = bridge.verify(principal_id="operator")
    assert result["valid"] is False
    # the never-bound label is unattributable to any readable
    # venture: count-only, names withheld under the scoped audit
    assert result["unbound_contact_ventures"] == []
    assert result["unbound_unattributable"] == 1
