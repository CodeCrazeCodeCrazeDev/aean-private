"""Kernel-owned bridge for the private contacts database.

The contacts database intentionally remains separate because it contains PII.
This module does not copy email addresses into the Kernel.  It binds one
legacy contact-book venture label to one canonical numeric Kernel venture and
wraps ``ContactBook`` so every read/write is re-authorized against that owner.

No label is inferred from a venture name.  Once the tenant layer exists, an
absent, released or mismatched binding fails closed.
"""
from __future__ import annotations

import re
import time

from .contacts import mask_email
from .kernel import PermissionDenied


PROTOCOL = "tenant-contacts-v1"
LABEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS tenant_contact_venture_bindings(
  contact_venture TEXT PRIMARY KEY,
  venture_id INTEGER NOT NULL UNIQUE,
  status TEXT NOT NULL DEFAULT 'active',
  bound_by TEXT NOT NULL,
  bound_at REAL NOT NULL,
  released_at REAL);
"""


def _label(value: str) -> str:
    if not isinstance(value, str) or not LABEL_RE.fullmatch(value):
        raise ValueError("contact venture label must be a stable opaque label")
    return value


class TenantContactBridge:
    """Manage immutable contact-label bindings at the Kernel boundary."""

    def __init__(self, operator, contact_book):
        self.op = operator
        self.book = contact_book
        self.op.db.executescript(SCHEMA)
        self.op.db.commit()

    def tenant_layer_initialized(self) -> bool:
        return bool(self.op.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND "
            "name='tenant_venture_ownership'").fetchone())

    def bind(self, contact_venture: str, venture_id: int, *,
             by: str = "operator") -> dict:
        """Bind a private-store label to an already owned Kernel venture.

        Binding is idempotent only for the exact active pair.  A label or
        numeric venture can never be silently reassigned.
        """
        label = _label(contact_venture)
        decision = self.op.require_tenant_access(
            venture_id, by, "contact:bind", 3)
        if not decision["enforced"] or decision["org_id"] is None:
            raise PermissionDenied(
                "contact binding requires a canonical owned tenant venture")
        venture = self.op.db.execute(
            "SELECT status FROM ventures WHERE id=?", (venture_id,)
        ).fetchone()
        if venture is None or venture["status"] != "active":
            raise PermissionDenied("active Kernel venture is required")
        by_label = self.op.db.execute(
            "SELECT * FROM tenant_contact_venture_bindings WHERE "
            "contact_venture=?", (label,)).fetchone()
        by_venture = self.op.db.execute(
            "SELECT * FROM tenant_contact_venture_bindings WHERE venture_id=?",
            (venture_id,)).fetchone()
        if by_label or by_venture:
            row = by_label or by_venture
            if row["contact_venture"] == label and \
                    row["venture_id"] == venture_id and \
                    row["status"] == "active":
                return {**dict(row), "replayed": True}
            raise PermissionDenied(
                "contact venture binding is immutable and already assigned")
        now = time.time()
        with self.op._tx(
                "tenant_contact_venture_bound", "venture", venture_id, by,
                contact_venture=label, org_id=decision["org_id"]):
            self.op.db.execute(
                "INSERT INTO tenant_contact_venture_bindings("
                "contact_venture,venture_id,status,bound_by,bound_at) "
                "VALUES(?,?,'active',?,?)", (label, venture_id, by, now))
        return {"contact_venture": label, "venture_id": venture_id,
                "status": "active", "bound_by": by, "bound_at": now,
                "released_at": None, "replayed": False}

    def release(self, venture_id: int, *, by: str = "operator") -> dict:
        row = self.op.db.execute(
            "SELECT * FROM tenant_contact_venture_bindings WHERE venture_id=?",
            (venture_id,)).fetchone()
        if row is None:
            raise PermissionDenied("contact venture binding is missing")
        self.op.require_tenant_access(
            venture_id, by, "contact:bind", 3)
        if row["status"] != "active":
            raise ValueError("contact venture binding is already released")
        now = time.time()
        with self.op._tx(
                "tenant_contact_venture_released", "venture", venture_id, by,
                contact_venture=row["contact_venture"]):
            self.op.db.execute(
                "UPDATE tenant_contact_venture_bindings SET status='released',"
                "released_at=? WHERE venture_id=? AND status='active'",
                (now, venture_id))
            if self.op.db.execute(
                    "SELECT changes()").fetchone()[0] != 1:
                raise ValueError(
                    "contact venture binding is already released")
        return {**dict(row), "status": "released", "released_at": now}

    def _binding(self, venture_id: int):
        return self.op.db.execute(
            "SELECT * FROM tenant_contact_venture_bindings WHERE venture_id=?",
            (venture_id,)).fetchone()

    def scoped(self, venture_id: int, principal_id: str,
               *, expected_label: str | None = None):
        """Return a tenant-aware ContactBook-compatible wrapper."""
        row = self._binding(venture_id)
        if row is None or row["status"] != "active":
            raise PermissionDenied(
                "active contact venture binding is required")
        if expected_label is not None and \
                row["contact_venture"] != _label(expected_label):
            raise PermissionDenied(
                "contact venture label does not match Kernel binding")
        return TenantContactBook(
            self.book, self.op, venture_id, row["contact_venture"],
            principal_id)

    def scoped_or_legacy(self, venture_id: int, principal_id: str,
                         *, expected_label: str | None = None):
        """Use legacy behavior only when no tenant layer exists at all."""
        if not self.tenant_layer_initialized():
            return self.book
        return self.scoped(
            venture_id, principal_id, expected_label=expected_label)

    def verify(self, principal_id: str | None = None) -> dict:
        """Integrity audit over bindings and labels. Once the tenant
        layer exists the report is scoped to the ventures the calling
        principal can read (`data:contact:read`): a member of one
        organization sees only its own bindings' consistency errors and
        unbound-label names; contact labels that carry no Kernel binding
        at all are reported count-only because they cannot be attributed
        to a readable venture. ``principal_id=None`` keeps the legacy
        global audit only while the tenant layer is absent."""
        scoped = None
        if self.tenant_layer_initialized():
            if not isinstance(principal_id, str) or not principal_id:
                raise PermissionDenied(
                    "principal required for scoped verification")
            known = self.op.db.execute(
                "SELECT 1 FROM tenant_memberships WHERE principal_id=? "
                "AND status='active' AND (expires_at IS NULL OR "
                "expires_at>?) LIMIT 1",
                (principal_id, time.time())).fetchone()
            if known is None:
                raise PermissionDenied("unknown or revoked principal")
            scoped = set(self.op.tenant_readable_ventures(
                principal_id, "contact"))
        bindings = [dict(row) for row in self.op.db.execute(
            "SELECT * FROM tenant_contact_venture_bindings ORDER BY "
            "contact_venture")]
        all_bound = {row["contact_venture"] for row in bindings}
        if scoped is not None:
            bindings = [row for row in bindings
                        if row["venture_id"] in scoped]
        labels = [row[0] for row in self.book.db.execute(
            "SELECT DISTINCT venture FROM contacts ORDER BY venture")]
        active = {row["contact_venture"] for row in bindings
                  if row["status"] == "active"}
        errors = []
        for row in bindings:
            owned = self.op.db.execute(
                "SELECT status FROM tenant_venture_ownership WHERE "
                "venture_id=?", (row["venture_id"],)).fetchone()
            if row["status"] == "active" and (
                    owned is None or owned["status"] != "active"):
                errors.append(
                    f"active contact binding lacks active ownership: "
                    f"{row['contact_venture']}")
        unattributable = 0
        if scoped is None:
            unbound = sorted(set(labels) - active)
            if self.tenant_layer_initialized() and unbound:
                errors.append(
                    "contact labels without active Kernel binding")
        else:
            visible_bound = {row["contact_venture"] for row in bindings}
            unbound = sorted((set(labels) - active) & visible_bound)
            unattributable = len(set(labels) - all_bound)
            if unbound or unattributable:
                errors.append(
                    "contact labels without active Kernel binding")
        return {
            "protocol_id": PROTOCOL,
            "valid": not errors,
            "errors": errors,
            "scoped": scoped is not None,
            "binding_count": len(bindings),
            "contact_label_count": len(labels),
            "unbound_contact_ventures": unbound,
            "unbound_unattributable": unattributable,
            "pii_copied_to_kernel": False,
            "production_isolation_qualified": False,
        }


class TenantContactBook:
    """A one-venture, one-principal view with ContactBook compatibility."""

    def __init__(self, book, operator, venture_id: int,
                 contact_venture: str, principal_id: str):
        self.book = book
        self.op = operator
        self.venture_id = venture_id
        self.contact_venture = contact_venture
        self.principal_id = principal_id
        self.path = book.path

    @property
    def db(self):
        return self.book.db

    def close(self):
        self.book.close()

    def _scoped_row(self, alias_or_email: str):
        row = self.book._resolve(alias_or_email)
        if row is None or row["venture"] != self.contact_venture:
            return None
        return row

    def _resolve(self, alias_or_email: str):
        self.op.require_tenant_read(
            self.venture_id, self.principal_id, "contact")
        row = self._scoped_row(alias_or_email)
        if row is None:
            return None
        safe = dict(row)
        safe["email"] = mask_email(safe["email"])
        return safe

    def list(self, venture: str | None = None,
             unmask: bool = False) -> list[dict]:
        self.op.require_tenant_read(
            self.venture_id, self.principal_id, "contact")
        if unmask:
            self.op.require_tenant_access(
                self.venture_id, self.principal_id,
                "contact:resolve", 2)
        if venture is not None and venture != self.contact_venture:
            raise PermissionDenied(
                "contact venture label does not match scoped venture")
        return self.book.list(self.contact_venture, unmask=unmask)

    def eligibility(self, alias_or_email: str) -> dict:
        self.op.require_tenant_read(
            self.venture_id, self.principal_id, "contact")
        row = self._scoped_row(alias_or_email)
        if row is None:
            return {"ok": False, "reason": "unknown contact"}
        if self.book.is_suppressed(row["email"]):
            return {"ok": False, "reason": "suppressed",
                    "alias": row["alias"]}
        return {"ok": True, "alias": row["alias"],
                "basis": row["basis"], "email_sha": row["email_sha"]}

    def resolve_email(self, alias: str) -> str | None:
        self.op.require_tenant_access(
            self.venture_id, self.principal_id, "contact:resolve", 2)
        self.op.require_tenant_read(
            self.venture_id, self.principal_id, "contact")
        row = self._scoped_row(alias)
        return None if row is None else row["email"]

    def is_suppressed(self, email: str) -> bool:
        self.op.require_tenant_read(
            self.venture_id, self.principal_id, "contact")
        row = self._scoped_row(email)
        return bool(row and self.book.is_suppressed(row["email"]))

    def add(self, venture: str, email: str, basis: str, **kwargs) -> dict:
        self.op.require_tenant_access(
            self.venture_id, self.principal_id, "contact:add", 1)
        if venture != self.contact_venture:
            raise PermissionDenied(
                "contact venture label does not match scoped venture")
        return self.book.add(self.contact_venture, email, basis, **kwargs)

    def suppress(self, email_or_sha: str, reason: str,
                 detail: str | None = None) -> dict:
        self.op.require_tenant_access(
            self.venture_id, self.principal_id, "contact:suppress", 1)
        key = email_or_sha.strip().lower()
        if re.fullmatch(r"[0-9a-f]{64}", key):
            row = self.book.db.execute(
                "SELECT * FROM contacts WHERE email_sha=?", (key,)
            ).fetchone()
        else:
            row = self.book._resolve(email_or_sha)
        if row is not None and row["venture"] != self.contact_venture:
            raise PermissionDenied("cannot suppress a foreign contact")
        return self.book.suppress(email_or_sha, reason, detail=detail)

    def import_csv(self, path: str, venture: str,
                   operator_assertion: bool = False) -> dict:
        self.op.require_tenant_access(
            self.venture_id, self.principal_id, "contact:add", 1)
        if venture != self.contact_venture:
            raise PermissionDenied(
                "contact venture label does not match scoped venture")
        return self.book.import_csv(
            path, self.contact_venture,
            operator_assertion=operator_assertion)
