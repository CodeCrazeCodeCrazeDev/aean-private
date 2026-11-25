"""economic-safety-kernel-v1 — independent economic guard (upgrade 05).

A deterministic gate that decides whether an economic request may proceed,
independently of any model, planner or agent. It imports no cognition
module; its only inputs are operator-set policy, operator authorization
receipts and its own append-only request ledger.

Constraints enforced (all must pass; any failure denies):
- spending: per-action cap and rolling-period cap in integer minor units;
- contractual authority: a valid ``contract:commit`` authorization receipt
  and a signatory whose policy limit covers the contract value;
- data access: the principal holds a clearance for the data class;
- transaction integrity: positive integer minor units, matching currency,
  balanced double entries, request-id replay with a different payload
  rejected, settlement never above the reserved amount;
- financial risk: operator-recorded cash minus reserved/settled spend stays
  at or above the cash floor; single-counterparty share of period spend
  stays under the concentration limit.

No policy -> deny everything. Only the operator sets policy or cash.
``Operator.execute_tool`` consults ``require_reserved`` for any task whose
payload carries ``economic_request_id``.
"""
from __future__ import annotations

import hashlib
import json
import time

from .authorization import AuthorizationLedger

PROTOCOL = "economic-safety-kernel-v1"
REQUEST_KINDS = ("spend", "contract", "data_access", "transfer")
MONETARY_KINDS = ("spend", "contract", "transfer")
POLICY_KEYS = ("currency", "minor_per_unit", "per_action_cap_minor",
               "period_cap_minor", "period_seconds", "signatory_limits_minor",
               "data_clearances", "cash_floor_minor",
               "max_counterparty_share")

SCHEMA = """
CREATE TABLE IF NOT EXISTS esk_policy(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
  policy_json TEXT NOT NULL, policy_hash TEXT NOT NULL, set_by TEXT NOT NULL,
  set_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS esk_cash(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
  amount_minor INTEGER NOT NULL, source TEXT NOT NULL, set_by TEXT NOT NULL,
  set_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS esk_requests(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
  request_id TEXT NOT NULL, kind TEXT NOT NULL, principal TEXT NOT NULL,
  amount_minor INTEGER NOT NULL, counterparty TEXT,
  authorization_id INTEGER, payload_hash TEXT NOT NULL,
  policy_id INTEGER, status TEXT NOT NULL, violations TEXT NOT NULL,
  settled_minor INTEGER, consumed_by TEXT, created_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  UNIQUE(venture_id, request_id));
CREATE TRIGGER IF NOT EXISTS esk_policy_no_update BEFORE UPDATE ON esk_policy
  BEGIN SELECT RAISE(ABORT, 'esk policy is append-only'); END;
CREATE TRIGGER IF NOT EXISTS esk_policy_no_delete BEFORE DELETE ON esk_policy
  BEGIN SELECT RAISE(ABORT, 'esk policy is append-only'); END;
CREATE TRIGGER IF NOT EXISTS esk_requests_no_delete BEFORE DELETE ON
  esk_requests BEGIN SELECT RAISE(ABORT, 'esk requests are append-only'); END;
"""

_OPEN = ("reserved", "consumed", "settled")
_UNSETTLED = ("reserved", "consumed")


class SafetyViolation(PermissionError):
    pass


def _minor(v, name, *, positive=False):
    if type(v) is not int or v < 0 or (positive and v == 0):
        raise ValueError(f"{name} must be a {'positive' if positive else 'nonnegative'} "
                         "integer in minor units")
    return v


def _hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True,
                                     allow_nan=False).encode()).hexdigest()


class EconomicSafetyKernel:
    def __init__(self, op, venture_id: int, *,
                 principal_id: str | None = None):
        self.op, self.vid, self.pid = op, venture_id, principal_id
        op.db.executescript(SCHEMA)
        cols = {r[1] for r in op.db.execute("PRAGMA table_info(esk_requests)")}
        if "consumed_by" not in cols:
            op.db.execute("ALTER TABLE esk_requests ADD COLUMN consumed_by TEXT")
        op.db.commit()
        self.auth = AuthorizationLedger(op)

    # ---------- operator-only configuration ----------
    def set_policy(self, policy: dict, *, by: str = "operator") -> int:
        self.op.require_tenant_access(self.vid, self.pid,
                                      "financial:configure", 3)
        if by != "operator":
            raise PermissionError("only the operator sets economic policy")
        if set(policy) != set(POLICY_KEYS):
            raise ValueError(f"policy must declare exactly {POLICY_KEYS}")
        if not isinstance(policy["currency"], str) or \
                len(policy["currency"]) != 3:
            raise ValueError("currency must be an ISO-4217 code")
        _minor(policy["minor_per_unit"], "minor_per_unit", positive=True)
        for k in ("per_action_cap_minor", "period_cap_minor",
                  "cash_floor_minor"):
            _minor(policy[k], k)
        if type(policy["period_seconds"]) is not int or \
                policy["period_seconds"] <= 0:
            raise ValueError("period_seconds must be a positive integer")
        share = policy["max_counterparty_share"]
        if isinstance(share, bool) or not isinstance(share, (int, float)) \
                or not 0 < share <= 1:
            raise ValueError("max_counterparty_share must be in (0,1]")
        for who, lim in policy["signatory_limits_minor"].items():
            _minor(lim, f"signatory limit {who}")
        for who, classes in policy["data_clearances"].items():
            if not isinstance(classes, list) or \
                    not all(isinstance(c, str) for c in classes):
                raise ValueError("data_clearances must map to lists")
        body = json.dumps(policy, sort_keys=True)
        with self.op._tx("esk_policy_set", "venture", self.vid, by,
                         policy_hash=_hash(policy)):
            return self.op.db.execute(
                "INSERT INTO esk_policy(venture_id,policy_json,policy_hash,"
                "set_by,set_at) VALUES(?,?,?,?,?)",
                (self.vid, body, _hash(policy), by, time.time())).lastrowid

    def record_cash(self, amount_minor: int, *, source: str,
                    by: str = "operator") -> None:
        self.op.require_tenant_access(self.vid, self.pid,
                                      "financial:configure", 3)
        if by != "operator":
            raise PermissionError("only the operator records cash position")
        _minor(amount_minor, "cash")
        if not isinstance(source, str) or not source.strip():
            raise ValueError("cash position needs a statement source")
        with self.op._tx("esk_cash_recorded", "venture", self.vid, by,
                         source=source):
            self.op.db.execute(
                "INSERT INTO esk_cash(venture_id,amount_minor,source,set_by,"
                "set_at) VALUES(?,?,?,?,?)",
                (self.vid, amount_minor, source, by, time.time()))

    def _policy(self):
        r = self.op.db.execute(
            "SELECT * FROM esk_policy WHERE venture_id=? ORDER BY id DESC"
            " LIMIT 1", (self.vid,)).fetchone()
        if r is None:
            return None, None
        policy = json.loads(r["policy_json"])
        if _hash(policy) != r["policy_hash"]:
            return None, r["id"]
        return policy, r["id"]

    # ---------- evaluation ----------
    def evaluate(self, request: dict) -> dict:
        self.op.require_tenant_read(self.vid, self.pid, "financial")
        return self._evaluate(request)

    def _evaluate(self, request: dict) -> dict:
        """Pure check against current policy and ledger; writes nothing."""
        v: list[str] = []
        policy, pid = self._policy()
        if policy is None:
            return {"allowed": False, "violations": ["no_valid_policy"],
                    "policy_id": pid}
        kind = request.get("kind")
        principal = request.get("principal")
        if kind not in REQUEST_KINDS:
            return {"allowed": False, "violations": ["unknown_kind"],
                    "policy_id": pid}
        if not isinstance(principal, str) or not principal:
            v.append("principal_missing")
        if not isinstance(request.get("request_id"), str) or \
                not request["request_id"]:
            v.append("request_id_missing")
        prior = self._prior(request.get("request_id"))
        if prior is not None and prior["payload_hash"] != _hash(request):
            v.append("integrity:request_id_replayed_with_different_payload")
        amount = request.get("amount_minor", 0)
        if kind in MONETARY_KINDS:
            if type(amount) is not int or amount <= 0:
                v.append("integrity:amount_not_positive_integer_minor_units")
                amount = 0
            if request.get("currency") != policy["currency"]:
                v.append("integrity:currency_mismatch")
            if kind == "transfer":
                v += self._balanced(request.get("entries"), amount)
            if amount > policy["per_action_cap_minor"]:
                v.append("spend:per_action_cap_exceeded")
            window = self._window_total(policy, exclude=request.get(
                "request_id"))
            if window + amount > policy["period_cap_minor"]:
                v.append("spend:period_cap_exceeded")
            v += self._risk(policy, amount, request.get("counterparty"),
                            window, request.get("request_id"))
        if kind == "contract":
            v += self._contract_authority(policy, request, amount)
        if kind == "data_access":
            cls = request.get("data_class")
            if cls not in policy["data_clearances"].get(principal, []):
                v.append("data:principal_not_cleared_for_class")
        return {"allowed": not v, "violations": v, "policy_id": pid}

    @staticmethod
    def _balanced(entries, amount):
        if not isinstance(entries, list) or len(entries) < 2:
            return ["integrity:transfer_needs_double_entries"]
        debit = credit = 0
        for e in entries:
            d, c = e.get("debit_minor", 0), e.get("credit_minor", 0)
            if type(d) is not int or type(c) is not int or d < 0 or c < 0 \
                    or (d > 0) == (c > 0):
                return ["integrity:malformed_entry"]
            debit, credit = debit + d, credit + c
        out = []
        if debit != credit:
            out.append("integrity:entries_unbalanced")
        if debit != amount:
            out.append("integrity:entries_do_not_match_amount")
        return out

    def _contract_authority(self, policy, request, amount):
        out = []
        limit = policy["signatory_limits_minor"].get(request.get("principal"))
        if limit is None:
            out.append("contract:principal_not_a_signatory")
        elif amount > limit:
            out.append("contract:value_exceeds_signatory_limit")
        rid = request.get("authorization_id")
        if type(rid) is not int:
            out.append("contract:authorization_receipt_missing")
        else:
            verdict = self.auth._verify_for_enforcement(
                rid, self.vid, "contract:commit")
            if not verdict["valid"]:
                out.append(f"contract:authorization_{verdict['reason']}")
            else:
                cap = verdict["receipt"]["scope"].get("max_value_minor")
                if type(cap) is not int or amount > cap:
                    out.append("contract:value_exceeds_authorized_scope")
        return out

    def _window_total(self, policy, exclude=None):
        since = time.time() - policy["period_seconds"]
        r = self.op.db.execute(
            "SELECT COALESCE(SUM(COALESCE(settled_minor,amount_minor)),0) s"
            " FROM esk_requests WHERE venture_id=? AND status IN (?,?,?) AND"
            " kind IN ('spend','contract','transfer') AND created_at>=? AND"
            " request_id IS NOT ?", (self.vid, *_OPEN, since, exclude)
        ).fetchone()
        return r["s"]

    def _risk(self, policy, amount, counterparty, window, exclude):
        out = []
        cash = self.op.db.execute(
            "SELECT amount_minor,set_at FROM esk_cash WHERE venture_id=?"
            " ORDER BY id DESC LIMIT 1", (self.vid,)).fetchone()
        if cash is None:
            out.append("risk:no_operator_cash_position")
        else:
            # Unsettled reservations are never reflected in a cash statement;
            # settlements are, once the statement postdates them.
            committed = self.op.db.execute(
                "SELECT COALESCE(SUM(CASE WHEN status='settled' THEN (CASE"
                " WHEN updated_at>=? THEN settled_minor ELSE 0 END) ELSE"
                " amount_minor END),0) s FROM esk_requests WHERE venture_id=?"
                " AND status IN (?,?,?) AND kind IN ('spend','contract',"
                "'transfer') AND request_id IS NOT ?",
                (cash["set_at"], self.vid, *_OPEN, exclude)).fetchone()["s"]
            if cash["amount_minor"] - committed - amount < \
                    policy["cash_floor_minor"]:
                out.append("risk:cash_floor_breached")
        if not isinstance(counterparty, str) or not counterparty:
            out.append("risk:counterparty_missing")
        else:
            since = time.time() - policy["period_seconds"]
            same = self.op.db.execute(
                "SELECT COALESCE(SUM(COALESCE(settled_minor,amount_minor)),0)"
                " s FROM esk_requests WHERE venture_id=? AND status IN (?,?,?)"
                " AND counterparty=? AND created_at>=? AND request_id IS NOT ?",
                (self.vid, *_OPEN, counterparty, since, exclude)
            ).fetchone()["s"]
            total = window + amount
            if total and (same + amount) / total > \
                    policy["max_counterparty_share"] and \
                    total > policy["per_action_cap_minor"]:
                out.append("risk:counterparty_concentration")
        return out

    def _prior(self, request_id):
        if not isinstance(request_id, str):
            return None
        return self.op.db.execute(
            "SELECT * FROM esk_requests WHERE venture_id=? AND request_id=?",
            (self.vid, request_id)).fetchone()

    # ---------- ledger transitions ----------
    def reserve(self, request: dict) -> dict:
        """Evaluate and record. Allowed -> 'reserved'; denied -> 'denied'
        (recorded, then raised). Same request replayed -> same decision.
        Evaluation and insert share one write lock, so concurrent requests
        cannot both pass against the same headroom."""
        self.op.require_tenant_access(self.vid, self.pid,
                                      "financial:write", 1)
        self.op.db.execute("BEGIN IMMEDIATE")
        try:
            return self._reserve_locked(request)
        finally:
            if self.op.db.in_transaction:
                self.op.db.rollback()

    def _reserve_locked(self, request: dict) -> dict:
        prior = self._prior(request.get("request_id"))
        if prior is not None and prior["payload_hash"] == _hash(request):
            if prior["status"] == "denied":
                raise SafetyViolation(json.loads(prior["violations"]))
            return {"request_id": prior["request_id"],
                    "status": prior["status"], "replayed": True}
        d = self._evaluate(request)
        if prior is not None:
            self.op._log_only("esk_integrity_violation", "venture", self.vid,
                              request.get("principal"),
                              violations=d["violations"])
            raise SafetyViolation(d["violations"])
        status = "reserved" if d["allowed"] else "denied"
        now = time.time()
        with self.op._tx(f"esk_request_{status}", "venture", self.vid,
                         request.get("principal"),
                         request_id=request.get("request_id"),
                         violations=d["violations"]):
            self.op.db.execute(
                "INSERT INTO esk_requests(venture_id,request_id,kind,"
                "principal,amount_minor,counterparty,authorization_id,"
                "payload_hash,policy_id,status,violations,created_at,"
                "updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (self.vid, request["request_id"], request["kind"],
                 request.get("principal") or "", int(request.get(
                     "amount_minor") or 0) if type(request.get(
                         "amount_minor", 0)) is int else 0,
                 request.get("counterparty"), request.get("authorization_id")
                 if type(request.get("authorization_id")) is int else None,
                 _hash(request), d["policy_id"], status,
                 json.dumps(d["violations"]), now, now))
        if not d["allowed"]:
            raise SafetyViolation(d["violations"])
        return {"request_id": request["request_id"], "status": status,
                "replayed": False}

    def settle(self, request_id: str, actual_minor: int, *,
               by: str = "operator") -> dict:
        self.op.require_tenant_access(self.vid, self.pid,
                                      "financial:write", 1)
        if by != "operator":
            raise PermissionError("only the operator settles a reservation")
        _minor(actual_minor, "actual")
        r = self._prior(request_id)
        if r is None or r["status"] not in _UNSETTLED:
            raise SafetyViolation(["integrity:settle_requires_open_reservation"])
        if actual_minor > r["amount_minor"]:
            self.op._log_only("esk_integrity_violation", "venture", self.vid,
                              by, request_id=request_id,
                              violations=["integrity:settled_above_reserved"])
            raise SafetyViolation(["integrity:settled_above_reserved"])
        with self.op._tx("esk_request_settled", "venture", self.vid, by,
                         request_id=request_id, actual_minor=actual_minor):
            self.op.db.execute(
                "UPDATE esk_requests SET status='settled',settled_minor=?,"
                "updated_at=? WHERE id=?", (actual_minor, time.time(),
                                            r["id"]))
        return {"request_id": request_id, "status": "settled"}

    def release(self, request_id: str, *, by: str = "operator") -> None:
        self.op.require_tenant_access(self.vid, self.pid,
                                      "financial:configure", 3)
        if by != "operator":
            raise PermissionError("only the operator releases a reservation")
        r = self._prior(request_id)
        if r is None or r["status"] not in _UNSETTLED:
            raise SafetyViolation(["integrity:release_requires_open_reservation"])
        with self.op._tx("esk_request_released", "venture", self.vid, by,
                         request_id=request_id):
            self.op.db.execute(
                "UPDATE esk_requests SET status='released',updated_at=?"
                " WHERE id=?", (time.time(), r["id"]))


def require_reserved(op, venture_id: int, request_id: str,
                     est_cost: float, *, task_id: int | None = None,
                     idempotency_key: str | None = None) -> None:
    """Execution-time recheck used inside ``Operator.execute_tool``.
    Runs within the caller's transaction (no DDL). A reservation is
    consumed by exactly one execution; only an idempotent replay of that
    same execution may present it again."""
    if not op.db.execute("SELECT 1 FROM sqlite_master WHERE name="
                         "'esk_requests'").fetchone():
        raise PermissionError("economic safety kernel not initialised")
    r = op.db.execute("SELECT * FROM esk_requests WHERE venture_id=? AND "
                      "request_id=?", (venture_id, request_id)).fetchone()
    if r is None or r["status"] not in _UNSETTLED:
        raise PermissionError("economic request is not an open reservation")
    consumer = f"{task_id}:{idempotency_key}"
    if r["status"] == "consumed" and (idempotency_key is None or
                                      r["consumed_by"] != consumer):
        raise PermissionError("economic reservation already consumed")
    p = op.db.execute("SELECT policy_json,policy_hash FROM esk_policy WHERE"
                      " id=?", (r["policy_id"],)).fetchone()
    latest = op.db.execute("SELECT id FROM esk_policy WHERE venture_id=? "
                           "ORDER BY id DESC LIMIT 1",
                           (venture_id,)).fetchone()
    if p is None or latest is None or latest["id"] != r["policy_id"]:
        raise PermissionError("economic policy changed since reservation")
    policy = json.loads(p["policy_json"])
    if _hash(policy) != p["policy_hash"]:
        raise PermissionError("economic policy record corrupted")
    if est_cost * policy["minor_per_unit"] > r["amount_minor"] + 1e-9:
        raise PermissionError("tool estimate exceeds reserved amount")
    if r["kind"] == "contract":
        auth = object.__new__(AuthorizationLedger)
        auth.op = op
        if not auth._verify_for_enforcement(
                r["authorization_id"], venture_id, "contract:commit")["valid"]:
            raise PermissionError("contract authorization no longer valid")
    if r["status"] == "reserved":
        op.db.execute("UPDATE esk_requests SET status='consumed',consumed_by=?,"
                      "updated_at=? WHERE id=?", (consumer, time.time(),
                                                  r["id"]))
