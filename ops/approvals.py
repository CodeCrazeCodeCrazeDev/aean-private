"""Approval queue over the operator kernel (approvals-v1).

Every external action is a pending item first. The operator decides
in the cockpit (or CLI); only ``execute`` then calls the registered
provider, through ``Operator.execute_tool`` — permission check, budget
reservation, idempotency and a chain-linked receipt are not optional.

Authorization flow per item:
  request()          -> status pending (payload_hash bound)
  decide(approve)    -> status approved (decided_by must be 'operator')
  execute()          -> spawn task -> transient tool grant ->
                      execute_tool(idempotency_key=approval-<id>) ->
                      revoke grant -> status executed/failed + receipt

A tampered payload fails the hash check at execute time, an expired or
rejected item never reaches a provider, and ``_tx`` guarantees every
state change lands with its audit event. Read-only grant kinds
(mail_poll, forms_pull) skip providers: approving them issues a
time-boxed permission the poll adapters check.
"""
from __future__ import annotations

import hashlib
import json
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS pending_items(
  id INTEGER PRIMARY KEY,
  venture_id INTEGER NOT NULL,
  kind TEXT NOT NULL,
  payload_json TEXT NOT NULL,
  payload_hash TEXT NOT NULL,
  requested_by TEXT NOT NULL,
  created_at REAL NOT NULL,
  expires_at REAL,
  status TEXT NOT NULL DEFAULT 'pending',
  decided_by TEXT,
  decided_at REAL,
  decision_seconds REAL,
  note TEXT,
  task_id INTEGER,
  receipt_id INTEGER);
"""

EXECUTE_KINDS = {"email_send", "page_deploy", "page_rollback",
                 "quote_issue", "quote_accept"}
GRANT_KINDS = {"mail_poll", "forms_pull"}
KINDS = EXECUTE_KINDS | GRANT_KINDS


class _ConcurrentTransition(Exception):
    """Internal: a conditional status UPDATE found no row to move —
    a racing caller already transitioned the item. Raised inside the
    mutation transaction so no false audit event commits, then
    converted to the caller-facing outcome."""

# the tool name execute_tool checks permission for: tool:<kind>
GRANT_TTL_SECONDS = 300          # transient execution grant
DEFAULT_ITEM_TTL = 7 * 86400     # a pending item dies after a week


def payload_hash(payload: dict) -> str:
    return hashlib.sha256(json.dumps(
        payload, sort_keys=True, allow_nan=False).encode()).hexdigest()


class Approvals:
    def __init__(self, op):
        """op: an ops.kernel.Operator — same db, same event chain."""
        self.op = op
        op.db.executescript(SCHEMA)
        op.db.commit()

    # ---------- queue ----------
    def request(self, venture_id: int, kind: str, payload: dict,
                requested_by: str, ttl_seconds: float | None = None,
                note: str | None = None) -> int:
        self.op.require_tenant_access(
            venture_id, requested_by, "approval:request", 0)
        if kind not in KINDS:
            raise ValueError(f"unknown approval kind: {kind}")
        if not requested_by:
            raise ValueError("requested_by is required")
        ph = payload_hash(payload)
        # identical pending request for the same venture+kind is a
        # duplicate, not a second authorization
        dup = self.op.db.execute(
            "SELECT id FROM pending_items WHERE venture_id=? AND kind=?"
            " AND payload_hash=? AND status='pending'",
            (venture_id, kind, ph)).fetchone()
        if dup:
            return dup["id"]
        expires = (time.time() + (ttl_seconds or DEFAULT_ITEM_TTL))
        with self.op._tx("approval_requested", "pending_item", None,
                         requested_by, item_kind=kind, payload_hash=ph):
            cur = self.op.db.execute(
                "INSERT INTO pending_items(venture_id,kind,payload_json,"
                "payload_hash,requested_by,created_at,expires_at,note)"
                " VALUES(?,?,?,?,?,?,?,?)",
                (venture_id, kind, json.dumps(payload, sort_keys=True),
                 ph, requested_by, time.time(), expires, note))
        return cur.lastrowid

    def _get(self, item_id: int):
        r = self.op.db.execute(
            "SELECT * FROM pending_items WHERE id=?", (item_id,)
        ).fetchone()
        if r is None:
            raise ValueError(f"unknown approval item: {item_id}")
        return r

    def decide(self, item_id: int, approve: bool,
               decided_by: str = "operator",
               seconds: float | None = None,
               note: str | None = None) -> dict:
        if decided_by != "operator":
            raise PermissionError(
                "only the operator decides — a model can never approve")
        r = self._get(item_id)
        self.op.require_tenant_access(
            r["venture_id"], decided_by, "approval:decide", 2)
        if r["status"] != "pending":
            raise ValueError(f"item {item_id} is {r['status']}, "
                             "not pending")
        if r["expires_at"] is not None and r["expires_at"] <= time.time():
            self._expire(item_id)
            raise ValueError(f"item {item_id} expired")
        status = "approved" if approve else "rejected"
        kind = "approval_granted" if approve else "approval_rejected"
        with self.op._tx(kind, "pending_item", item_id, decided_by,
                         seconds=seconds, note=note):
            # Conditional transition: the pending check above raced a
            # concurrent decide/expire on another connection, so the
            # UPDATE itself must refuse a non-pending row — a lost
            # race must never flip an approved item or log a
            # contradictory second decision event.
            cur = self.op.db.execute(
                "UPDATE pending_items SET status=?,decided_by=?,"
                "decided_at=?,decision_seconds=?,note=COALESCE(?,note)"
                " WHERE id=? AND status='pending'",
                (status, decided_by, time.time(), seconds, note,
                 item_id))
            if cur.rowcount != 1:
                raise ValueError(
                    f"item {item_id} was decided or expired "
                    "concurrently")
        return {"id": item_id, "status": status}

    def _expire(self, item_id: int):
        with self.op._tx("approval_expired", "pending_item", item_id,
                         None):
            cur = self.op.db.execute(
                "UPDATE pending_items SET status='expired' WHERE id=?"
                " AND status='pending'",
                (item_id,))
            if cur.rowcount != 1:
                raise ValueError(
                    f"item {item_id} is no longer pending — nothing "
                    "to expire")

    def _read_scope(self, venture_id: int | None,
                    principal_id: str | None) -> list[int] | None:
        if venture_id is not None:
            self.op.require_tenant_read(
                venture_id, principal_id, "approval")
            return [venture_id]
        return self.op.tenant_readable_ventures(principal_id, "approval")

    @staticmethod
    def _scope_sql(venture_ids: list[int] | None) -> tuple[str, tuple]:
        if venture_ids is None:
            return "", ()
        if not venture_ids:
            return " AND 1=0", ()
        placeholders = ",".join("?" for _ in venture_ids)
        return f" AND venture_id IN ({placeholders})", tuple(venture_ids)

    def expire_old(self, venture_id: int | None = None, *,
                   principal_id: str | None = None) -> int:
        visible = self._read_scope(venture_id, principal_id)
        scope_sql, scope_args = self._scope_sql(visible)
        rows = self.op.db.execute(
            "SELECT id FROM pending_items WHERE status='pending'"
            " AND expires_at IS NOT NULL AND expires_at<=?" + scope_sql,
            (time.time(), *scope_args)).fetchall()
        expired = 0
        for r in rows:
            try:
                self._expire(r["id"])
                expired += 1
            except ValueError:
                # decided concurrently between the scan and the
                # conditional expire — leave the decided row alone.
                pass
        return expired

    def pending(self, venture_id: int | None = None, *,
                principal_id: str | None = None) -> list[dict]:
        self.expire_old(venture_id, principal_id=principal_id)
        visible = self._read_scope(venture_id, principal_id)
        q = "SELECT * FROM pending_items WHERE status='pending'"
        scope_sql, args = self._scope_sql(visible)
        q += scope_sql
        return [dict(r) for r in self.op.db.execute(
            q + " ORDER BY created_at", args)]

    def history(self, venture_id: int | None = None,
                limit: int = 100, *,
                principal_id: str | None = None) -> list[dict]:
        visible = self._read_scope(venture_id, principal_id)
        scope_sql, args = self._scope_sql(visible)
        q = "SELECT * FROM pending_items WHERE 1=1" + scope_sql
        return [dict(r) for r in self.op.db.execute(
            q + " ORDER BY id DESC LIMIT ?", (*args, limit))]

    # ---------- execution ----------
    def execute(self, item_id: int, registry: dict,
                agent_id: str = "cockpit") -> dict:
        """registry: {kind: fn(payload, ctx) -> receipt-dict}. For
        grant kinds, approving IS the effect — nothing to execute."""
        r = self._get(item_id)
        self.op.require_tenant_access(
            r["venture_id"], agent_id, "approval:execute", 2)
        if r["status"] == "executed":
            return {"id": item_id, "status": "executed",
                    "receipt_id": r["receipt_id"], "idempotent": True}
        if r["status"] != "approved":
            raise PermissionError(
                f"item {item_id} is {r['status']} — only approved "
                "items execute")
        payload = json.loads(r["payload_json"])
        if payload_hash(payload) != r["payload_hash"]:
            raise PermissionError(
                f"item {item_id} payload diverged from approved hash")
        kind = r["kind"]
        if kind in GRANT_KINDS:
            ttl = payload.get("ttl_seconds", 3600)
            self.op.grant(r["venture_id"], kind, 1, "operator",
                          expires_at=time.time() + ttl)
            try:
                with self.op._tx("approval_effected", "pending_item",
                                 item_id, agent_id, item_kind=kind):
                    cur = self.op.db.execute(
                        "UPDATE pending_items SET status='executed' "
                        "WHERE id=? AND status='approved'", (item_id,))
                    if cur.rowcount != 1:
                        raise _ConcurrentTransition()
            except _ConcurrentTransition:
                # Lost a race with a concurrent executor — the item is
                # already executed; mirror the idempotent early-return
                # contract rather than crashing after a harmless re-grant.
                r2 = self._get(item_id)
                return {"id": item_id, "status": "executed",
                        "receipt_id": r2["receipt_id"],
                        "idempotent": True}
            return {"id": item_id, "status": "executed",
                    "grant": kind, "ttl": ttl}
        fn = registry.get(kind)
        if fn is None:
            raise ValueError(f"no provider registered for {kind}")
        tid = self.op.spawn_task(r["venture_id"], f"approval:{kind}",
                                 payload={"approval_id": item_id},
                                 actor=agent_id)
        # the approved item IS the authorization; the transient grant
        # is the kernel mechanism that lets execute_tool run once
        self.op.grant(r["venture_id"], f"tool:{kind}", 1, "operator",
                      expires_at=time.time() + GRANT_TTL_SECONDS)
        try:
            result = self.op.execute_tool(
                tid, r["venture_id"], agent_id, kind, payload,
                lambda args: fn(args, {"op": self.op,
                                       "item_id": item_id}),
                est_cost=payload.get("est_cost", 0.0),
                idempotency_key=f"approval-{item_id}")
        finally:
            if self.op.check(r["venture_id"], f"tool:{kind}", 1):
                self.op.revoke(r["venture_id"], f"tool:{kind}")
        receipt = self.op.db.execute(
            "SELECT id FROM tool_receipts WHERE task_id=? "
            "ORDER BY id DESC LIMIT 1", (tid,)).fetchone()
        ok = result.get("status", "completed") not in (
            "failed", "error")
        try:
            with self.op._tx("approval_effected", "pending_item",
                             item_id, agent_id, item_kind=kind,
                             receipt_id=(receipt["id"]
                                         if receipt else None)):
                cur = self.op.db.execute(
                    "UPDATE pending_items SET status=?,task_id=?,"
                    "receipt_id=? WHERE id=? AND status='approved'",
                    ("executed" if ok else "failed", tid,
                     receipt["id"] if receipt else None, item_id))
                if cur.rowcount != 1:
                    raise _ConcurrentTransition()
        except _ConcurrentTransition:
            # The tool layer's approval-N idempotency key already
            # deduplicated the actual work; a concurrent executor won
            # the status transition — report the executed row
            # idempotently instead of crashing after a deduped run.
            r2 = self._get(item_id)
            return {"id": item_id, "status": r2["status"],
                    "task_id": r2["task_id"],
                    "receipt_id": r2["receipt_id"],
                    "idempotent": True}
        return {"id": item_id, "status": "executed" if ok else "failed",
                "task_id": tid,
                "receipt_id": receipt["id"] if receipt else None,
                "result": result}

    # ---------- release audit ----------
    def orphan_receipts(self, *,
                        principal_id: str | None = None) -> list[int]:
        """Every live-adapter receipt must join an executed approval —
        the release query that proves no unapproved external action."""
        kinds = tuple(EXECUTE_KINDS)
        visible = self.op.tenant_readable_ventures(
            principal_id, "approval")
        scope_sql, scope_args = self._scope_sql(visible)
        scope_sql = scope_sql.replace("venture_id", "tr.venture_id")
        # 'failed' counts as approved-path too: execute() stamps the
        # receipt_id on the item even when the provider result failed —
        # flagging those as orphans would cry-wolf the release gate on
        # every expected failure.
        rows = self.op.db.execute(
            "SELECT tr.id FROM tool_receipts tr WHERE tr.tool IN "
            f"({','.join('?' * len(kinds))}) AND NOT EXISTS ("
            "SELECT 1 FROM pending_items p WHERE p.receipt_id=tr.id "
            "AND p.status IN ('executed','failed'))" + scope_sql,
            (*kinds, *scope_args)).fetchall()
        return [r["id"] for r in rows]
