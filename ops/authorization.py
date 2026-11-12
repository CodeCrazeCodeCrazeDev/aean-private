"""Authorization receipts — authorization-v1.

The dedicated receipt type 21 §4.4 calls for: "settlement execution
remains a Kernel action and requires applicable authority." Until now
the only receipt in the kernel was tool_receipts (what a tool DID);
an authorization receipt records that the OPERATOR granted scoped
authority (what may be done, for which venture, until when).

Stored as a module-owned table inside the Operator's sqlite — same
pattern as ops/platform.py — so issuance/revocation land in the
kernel's hash-chained event log via _log_only. Grants nothing by
itself: execute_tool still enforces the permission table; this ledger
is the auditable "who authorized what, when, scope, expiry" record
that work orders and future settlement actions cite.
"""
from __future__ import annotations

import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS authorization_receipts(
  id INTEGER PRIMARY KEY,
  venture_id INTEGER NOT NULL,
  action_class TEXT NOT NULL,
  scope_json TEXT DEFAULT '{}',
  granted_by TEXT NOT NULL,
  granted_at REAL NOT NULL,
  expires_at REAL,
  status TEXT NOT NULL DEFAULT 'active',
  revoked_at REAL,
  note TEXT);
"""

_ACTIVE = ("active",)


class AuthorizationLedger:
    """Issue, verify and revoke operator authorization receipts."""

    def __init__(self, op):
        self.op = op
        op.db.executescript(SCHEMA)
        op.db.commit()

    def issue(self, venture_id: int, action_class: str,
              scope: dict | None = None, *, by: str = "operator",
              expires_at: float | None = None,
              note: str = "") -> dict:
        """Operator grants scoped authority. scope is recorded metadata
        (what the authorization covers) — enforcement stays with the
        permission table and approvals."""
        if by != "operator":
            raise PermissionError("only the operator can authorize")
        if not isinstance(action_class, str) or \
                not action_class.strip():
            raise ValueError("action_class required")
        v = self.op.db.execute(
            "SELECT status FROM ventures WHERE id=?",
            (venture_id,)).fetchone()
        if v is None or v["status"] != "active":
            raise ValueError(f"venture {venture_id} missing or inactive")
        if expires_at is not None and expires_at <= time.time():
            raise ValueError("expires_at must be in the future")
        import json as _json
        cur = self.op.db.execute(
            "INSERT INTO authorization_receipts(venture_id,"
            "action_class,scope_json,granted_by,granted_at,expires_at,"
            "note) VALUES(?,?,?,?,?,?,?)",
            (venture_id, action_class,
             _json.dumps(scope or {}, sort_keys=True), by,
             time.time(), expires_at, note))
        rid = cur.lastrowid
        self.op._log_only("authorization_issued", "authorization", rid,
                          by, venture_id=venture_id,
                          action_class=action_class,
                          expires_at=expires_at)
        self.op.db.commit()
        return self.get(rid)

    def get(self, receipt_id: int) -> dict | None:
        import json as _json
        r = self.op.db.execute(
            "SELECT * FROM authorization_receipts WHERE id=?",
            (receipt_id,)).fetchone()
        if r is None:
            return None
        d = dict(r)
        d["scope"] = _json.loads(d.pop("scope_json") or "{}")
        return d

    def revoke(self, receipt_id: int, *, by: str = "operator",
               note: str = "") -> dict:
        if by != "operator":
            raise PermissionError("only the operator can revoke")
        r = self.get(receipt_id)
        if r is None:
            raise KeyError(f"unknown authorization {receipt_id}")
        if r["status"] != "active":
            raise ValueError(f"authorization {receipt_id} already "
                             f"{r['status']}")
        self.op.db.execute(
            "UPDATE authorization_receipts SET status='revoked',"
            "revoked_at=? WHERE id=?", (time.time(), receipt_id))
        self.op._log_only("authorization_revoked", "authorization",
                          receipt_id, by, note=note)
        self.op.db.commit()
        return self.get(receipt_id)

    def verify(self, receipt_id: int, venture_id: int | None = None,
               action_class: str | None = None) -> dict:
        """Is this authorization currently valid? Checks existence,
        active status, expiry, and any venture/action binding the
        caller supplies. Returns a verdict dict — never raises on a
        bad receipt, so callers can record WHY it failed."""
        r = self.get(receipt_id)
        if r is None:
            return {"valid": False, "reason": "unknown_receipt",
                    "receipt_id": receipt_id}
        if r["status"] not in _ACTIVE:
            return {"valid": False, "reason": f"status_{r['status']}",
                    "receipt": r}
        if r["expires_at"] is not None and \
                r["expires_at"] <= time.time():
            return {"valid": False, "reason": "expired",
                    "receipt": r}
        if venture_id is not None and r["venture_id"] != venture_id:
            return {"valid": False, "reason": "venture_mismatch",
                    "receipt": r}
        if action_class is not None and \
                r["action_class"] != action_class:
            return {"valid": False, "reason": "action_mismatch",
                    "receipt": r}
        return {"valid": True, "receipt": r}

    def list(self, venture_id: int | None = None,
             status: str | None = None) -> list[dict]:
        q, args = "SELECT id FROM authorization_receipts WHERE 1=1", []
        rows = [self.get(r["id"]) for r in
                self.op.db.execute(q, args)]
        if venture_id is not None:
            rows = [r for r in rows if r["venture_id"] == venture_id]
        if status is not None:
            rows = [r for r in rows if r["status"] == status]
        return rows
