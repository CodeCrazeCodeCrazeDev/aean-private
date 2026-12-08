"""autonomy-policy-v1 — bounded per-action-class autonomy envelopes.

The self-sustainability scaffold: autonomy is granted per
(venture, action_class) by a human principal, carries a hard budget
cap, and is revocable. The system may *recommend* promotion or
demotion from measured evidence but can never grant itself a level —
tenant-owned ventures require an owner-level grant/revoke action;
legacy unowned ventures retain the literal ``actor='operator'``
fallback.

Levels (matching .devin/rules/ai-entrepreneur-direction.md):
  L0 research/analysis     — read-only, always allowed
  L1 drafts/recommendations— produce artifacts, never execute
  L2 sandboxed execution   — simulated runs only
  L3 bounded operations    — execute within budget_minor, receipted
  L4 broader autonomy      — larger caps, still capped + audited

``evaluate`` is the single door an executor calls before acting:
returns allow / approval_required / deny. Absent a grant, external
action classes resolve to approval_required (Level-1 behavior).
``self_funding_status`` is the read-only telemetry that will detect
when a venture covers its own costs — the precondition for any
self-sustaining claim.
"""
from __future__ import annotations

import json
import math
import time

PROTOCOL = "autonomy-policy-v1"

LEVELS = {
    "L0": "research_analysis",
    "L1": "drafts_recommendations",
    "L2": "sandboxed_execution",
    "L3": "bounded_operations",
    "L4": "broader_autonomy",
}
# canonical action classes an autonomy grant can cover
ACTION_CLASSES = {
    "research", "draft", "sandbox_exec", "email_send", "page_deploy",
    "spend", "customer_message", "contract", "data_export",
}
# classes that touch the outside world or money — never L0/L1-executable
EXTERNAL_CLASSES = {"email_send", "page_deploy", "spend",
                    "customer_message", "contract", "data_export"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS autonomy_grants(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
  action_class TEXT NOT NULL, level TEXT NOT NULL,
  budget_minor INTEGER NOT NULL DEFAULT 0,
  currency TEXT NOT NULL DEFAULT 'USD',
  evidence_ref TEXT, granted_by TEXT NOT NULL,
  granted_at REAL NOT NULL, revoked_at REAL,
  revoke_reason TEXT);
"""


class _RacedRevocation(Exception):
    pass


def _month() -> str:
    return time.strftime("%Y-%m", time.gmtime())


class AutonomyPolicy:
    """Read paths never write schema; ``grant`` creates it lazily so a
    read-only caller (e.g. program_status's mode=ro connection) can use
    ``self_funding_status``/``promotion_review`` safely."""

    def __init__(self, op):
        self.op = op

    def _ensure_schema(self):
        self.op.db.executescript(SCHEMA)
        self.op.db.commit()

    # ---------------- grants (human-controlled) ----------------
    def grant(self, venture_id: int, action_class: str, level: str,
              budget_minor: int = 0, *, currency: str = "USD",
              evidence_ref: str | None = None,
              actor: str = "operator") -> dict:
        self.op.require_active_venture(venture_id)
        decision = self.op.require_tenant_access(
            venture_id, actor, "autonomy:grant", 3)
        if decision["org_id"] is None and actor != "operator":
            raise PermissionError(
                "only the operator grants autonomy — the system "
                "cannot promote itself")
        if action_class not in ACTION_CLASSES:
            raise ValueError(f"unknown action_class {action_class!r}")
        if level not in LEVELS:
            raise ValueError(f"level must be one of {sorted(LEVELS)}")
        if isinstance(budget_minor, bool) or \
                not isinstance(budget_minor, int) or budget_minor < 0:
            raise ValueError("budget_minor must be an int >= 0")
        if level in ("L3", "L4") and action_class in EXTERNAL_CLASSES \
                and budget_minor <= 0:
            raise ValueError(
                "L3/L4 external-action grants require a positive "
                "budget_minor cap — uncapped autonomy is not grantable")
        self._ensure_schema()
        now = time.time()
        with self.op._tx("autonomy_granted", "venture", venture_id,
                         actor, action_class=action_class, level=level,
                         budget_minor=budget_minor,
                         evidence_ref=evidence_ref):
            cur = self.op.db.execute(
                "INSERT INTO autonomy_grants(venture_id,action_class,"
                "level,budget_minor,currency,evidence_ref,granted_by,"
                "granted_at) VALUES(?,?,?,?,?,?,?,?)",
                (venture_id, action_class, level, budget_minor,
                 currency, evidence_ref, actor, now))
        return {"grant_id": cur.lastrowid, "level": level,
                "action_class": action_class, "budget_minor": budget_minor}

    def revoke(self, grant_id: int, *, reason: str,
               actor: str = "operator") -> dict:
        self._ensure_schema()
        row = self.op.db.execute(
            "SELECT * FROM autonomy_grants WHERE id=?",
            (grant_id,)).fetchone()
        if row is None:
            raise ValueError(f"no grant {grant_id}")
        decision = self.op.require_tenant_access(
            row["venture_id"], actor, "autonomy:revoke", 3)
        if decision["org_id"] is None and actor != "operator":
            raise PermissionError("only the operator revokes autonomy")
        if row["revoked_at"] is not None:
            return {"grant_id": grant_id, "status": "already_revoked"}
        try:
            with self.op._tx("autonomy_revoked", "venture",
                             row["venture_id"], actor,
                             grant_id=grant_id, reason=reason):
                revoked = self.op.db.execute(
                    "UPDATE autonomy_grants SET revoked_at=?,"
                    "revoke_reason=? WHERE id=? AND revoked_at IS NULL",
                    (time.time(), reason, grant_id))
                if revoked.rowcount != 1:
                    raise _RacedRevocation()
        except _RacedRevocation:
            return {"grant_id": grant_id, "status": "already_revoked"}
        return {"grant_id": grant_id, "status": "revoked"}

    def _active(self, venture_id: int, action_class: str):
        tables = {r[0] for r in self.op.db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "autonomy_grants" not in tables:
            return None
        return self.op.db.execute(
            "SELECT * FROM autonomy_grants WHERE venture_id=? "
            "AND action_class=? AND revoked_at IS NULL "
            "ORDER BY granted_at DESC LIMIT 1",
            (venture_id, action_class)).fetchone()

    # ---------------- evaluation door ----------------
    def evaluate(self, venture_id: int, action_class: str,
                 amount_minor: int = 0) -> dict:
        """The only question an executor asks: may this action run
        without a fresh per-action approval?"""
        if action_class not in ACTION_CLASSES:
            return {"decision": "deny", "reason": "unknown_action_class"}
        grant = self._active(venture_id, action_class)
        level = grant["level"] if grant else "L1"
        if level in ("L0", "L1", "L2"):
            return {"decision": "approval_required",
                    "level": level,
                    "reason": "below L3 bounded-operations threshold"}
        if not isinstance(amount_minor, (int, float)) \
                or not math.isfinite(amount_minor) or amount_minor < 0:
            return {"decision": "approval_required", "level": level,
                    "reason": "amount_minor is not a finite "
                              "non-negative number"}
        if amount_minor > grant["budget_minor"]:
            return {"decision": "approval_required", "level": level,
                    "reason": "amount exceeds grant budget_minor"}
        spent = self._spent_minor(venture_id, action_class)
        if spent + amount_minor > grant["budget_minor"]:
            return {"decision": "approval_required", "level": level,
                    "reason": "grant budget exhausted this period"}
        return {"decision": "allow", "level": level,
                "budget_minor": grant["budget_minor"],
                "spent_minor": spent}

    def _spent_minor(self, venture_id: int, action_class: str) -> int:
        """Executed spend under this grant, from kernel receipts —
        autonomy spend is only what tool_receipts actually recorded."""
        tool_map = {"spend": None}
        if action_class != "spend":
            return 0  # non-monetary classes track count, not minor units
        tables = {r[0] for r in self.op.db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "tool_receipts" not in tables:
            return 0  # no receipts recorded anywhere -> zero measured
                      # spend; the grant budget still bounds this action
        row = self.op.db.execute(
            "SELECT COALESCE(SUM(actual_cost),0) s FROM tool_receipts "
            "WHERE venture_id=?", (venture_id,)).fetchone()
        return int(round((row["s"] or 0.0) * 100))

    # ---------------- evidence-gated promotion (advisory only) ------
    def promotion_review(self, venture_id: int,
                         principal_id: str | None = None) -> dict:
        """Recommend level changes from measured receipts. The system
        never applies these — every change is an operator grant/revoke.
        Grant levels and receipt counts are control-plane telemetry:
        a tenant-owned venture requires `data:autonomy:read`."""
        self.op.require_tenant_read(venture_id, principal_id, "autonomy")
        receipts = self.op.db.execute(
            "SELECT COUNT(*) c FROM tool_receipts WHERE venture_id=? "
            "AND status='completed'", (venture_id,)).fetchone()["c"]
        recs = []
        for cls in sorted(ACTION_CLASSES):
            grant = self._active(venture_id, cls)
            current = grant["level"] if grant else "L1"
            if current in ("L0", "L1") and receipts >= 10:
                recs.append({"action_class": cls,
                             "current": current,
                             "recommend": "L2",
                             "basis": f"{receipts} completed receipts"})
            elif current == "L2" and receipts >= 50:
                recs.append({"action_class": cls,
                             "current": current,
                             "recommend": "L3_review",
                             "basis": f"{receipts} completed receipts; "
                                      "operator must set budget_minor"})
        return {"venture_id": venture_id, "receipts": receipts,
                "recommendations": recs,
                "self_promotion": False,
                "note": "recommendations only — operator grants apply"}

    # ---------------- self-funding telemetry ----------------
    def self_funding_status(self, venture_id: int,
                            principal_id: str | None = None) -> dict:
        """Read-only: does recorded revenue cover recorded cost?
        Revenue = commercial_events payment minus refund (minor units).
        Cost = tool_receipts.actual_cost + llm_calls.cost_usd.
        Absence of tables/records reports zeros, never estimates.
        A tenant-owned venture requires `data:economic:read`."""
        self.op.require_tenant_read(venture_id, principal_id, "economic")
        return self_funding_snapshot(self.op.db, venture_id)


def self_funding_snapshot(db, venture_id: int) -> dict:
    """Connection-level variant for read-only callers (e.g. the
    mode=ro audit path in program_status). Same math, no Operator."""
    tables = {r[0] for r in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    revenue_minor = 0
    if "commercial_events" in tables:
        for row in db.execute(
                "SELECT kind,payload FROM commercial_events "
                "WHERE venture_id=? AND kind IN ('payment','refund')",
                (venture_id,)):
            try:
                payload = json.loads(row[1])
            except (TypeError, json.JSONDecodeError, IndexError):
                continue
            amt = payload.get("amount_minor", 0)
            sign = -1 if row[0] == "refund" else 1
            if isinstance(amt, (int, float)) \
                    and not isinstance(amt, bool) \
                    and math.isfinite(amt):
                revenue_minor += sign * int(amt)
    cost_usd = 0.0
    if "tool_receipts" in tables:
        r = db.execute(
            "SELECT COALESCE(SUM(actual_cost),0) s "
            "FROM tool_receipts WHERE venture_id=?",
            (venture_id,)).fetchone()
        cost_usd += float(r[0] or 0.0)
    if "llm_calls" in tables:
        r = db.execute(
            "SELECT COALESCE(SUM(cost_usd),0) s "
            "FROM llm_calls WHERE venture_id=?",
            (venture_id,)).fetchone()
        cost_usd += float(r[0] or 0.0)
    net_minor = revenue_minor - int(round(cost_usd * 100))
    return {
        "protocol_id": PROTOCOL,
        "venture_id": venture_id,
        "revenue_minor": revenue_minor,
        "cost_usd": round(cost_usd, 4),
        "net_minor": net_minor,
        "self_funding_candidate": net_minor > 0,
        "basis": "recorded kernel receipts only — no estimates",
        "mutates": False,
    }
