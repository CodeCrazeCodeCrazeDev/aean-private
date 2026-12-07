"""Kernel-resident subscription, license and entitlement lifecycle.

The service records rights and provider receipts but never calls a provider,
charges a customer, creates a credential, or grants itself authority. Effective
access is a read-time decision over current order consent, scoped operator
authorization, dates, license state, and subscription state.
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import time
import uuid
from typing import Any, Mapping

from .kernel import PermissionDenied


PROTOCOL = "entitlement-lifecycle-v1"
PRODUCT_TYPES = ("saas", "api", "downloadable_application", "ai_agent")
BILLING_PERIODS = ("none", "monthly", "annual")
STATES = (
    "pending_authorization", "authorized", "provisioning", "active",
    "renewal_due", "suspension_pending", "suspended",
    "revocation_pending", "revoked", "expired", "failed", "cancelled",
)
TRANSITIONS = {
    "pending_authorization": ("authorized", "cancelled", "expired"),
    "authorized": ("provisioning", "cancelled", "expired"),
    "provisioning": ("active", "failed", "cancelled", "expired"),
    "active": ("renewal_due", "suspension_pending", "revocation_pending",
               "expired"),
    "renewal_due": ("authorized", "revocation_pending", "expired"),
    "suspension_pending": ("suspended", "failed", "revocation_pending"),
    "suspended": ("authorized", "revocation_pending", "expired"),
    "failed": ("authorized", "revocation_pending", "cancelled", "expired"),
    "revocation_pending": ("revoked", "failed"),
    "revoked": (), "expired": (), "cancelled": (),
}
ACTIVE_ORDER_STATES = (
    "authorized", "executing", "review", "accepted",
    "settlement_candidate", "settled",
)
_SECRET_KEYS = ("secret", "password", "token", "credential", "api_key",
                "license_key", "private_key")

SCHEMA = """
CREATE TABLE IF NOT EXISTS marketplace_entitlements(
  entitlement_id TEXT PRIMARY KEY,
  venture_id INTEGER NOT NULL,
  order_id TEXT NOT NULL UNIQUE,
  package_id TEXT NOT NULL,
  package_version INTEGER NOT NULL,
  customer_id TEXT NOT NULL,
  organization_id TEXT,
  product_type TEXT NOT NULL,
  provider_id TEXT NOT NULL,
  status TEXT NOT NULL,
  terms_json TEXT NOT NULL,
  terms_hash TEXT NOT NULL,
  starts_at REAL NOT NULL,
  ends_at REAL NOT NULL,
  renewal_at REAL,
  seats INTEGER NOT NULL,
  authorization_id INTEGER,
  authorization_action TEXT,
  idempotency_key TEXT NOT NULL,
  request_hash TEXT NOT NULL,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  UNIQUE(venture_id,idempotency_key));
CREATE TABLE IF NOT EXISTS marketplace_licenses(
  license_id TEXT PRIMARY KEY,
  entitlement_id TEXT NOT NULL UNIQUE,
  license_type TEXT NOT NULL,
  terms_hash TEXT NOT NULL,
  reference_hash TEXT,
  status TEXT NOT NULL,
  issued_at REAL,
  expires_at REAL NOT NULL,
  updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS marketplace_subscriptions(
  subscription_id TEXT PRIMARY KEY,
  entitlement_id TEXT NOT NULL UNIQUE,
  billing_period TEXT NOT NULL,
  auto_renew INTEGER NOT NULL,
  status TEXT NOT NULL,
  current_period_start REAL NOT NULL,
  current_period_end REAL NOT NULL,
  renewal_at REAL NOT NULL,
  updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS marketplace_provisioning_receipts(
  receipt_id TEXT PRIMARY KEY,
  entitlement_id TEXT NOT NULL,
  venture_id INTEGER NOT NULL,
  provider_id TEXT NOT NULL,
  provider_reference_hash TEXT NOT NULL,
  artifact_hash TEXT NOT NULL,
  outcome TEXT NOT NULL,
  verification_status TEXT NOT NULL,
  observed_at REAL NOT NULL,
  idempotency_key TEXT NOT NULL,
  request_hash TEXT NOT NULL,
  created_at REAL NOT NULL,
  UNIQUE(entitlement_id,idempotency_key));
CREATE TABLE IF NOT EXISTS marketplace_entitlement_events(
  id INTEGER PRIMARY KEY,
  entitlement_id TEXT NOT NULL,
  venture_id INTEGER NOT NULL,
  from_status TEXT,
  to_status TEXT NOT NULL,
  reason TEXT NOT NULL,
  actor TEXT NOT NULL,
  idempotency_key TEXT NOT NULL,
  request_hash TEXT NOT NULL,
  data_json TEXT NOT NULL,
  created_at REAL NOT NULL,
  UNIQUE(entitlement_id,idempotency_key));
"""


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


def _hash(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _finite(value: Any) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def _sha256(value: Any) -> bool:
    return (isinstance(value, str) and len(value) == 64 and
            all(char in "0123456789abcdefABCDEF" for char in value))


def _reject_secrets(value: Any, path: str = "terms") -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            normalized = str(key).lower().replace("-", "_")
            if any(secret in normalized for secret in _SECRET_KEYS):
                raise ValueError(f"secret-bearing field is forbidden: {path}.{key}")
            _reject_secrets(child, f"{path}.{key}")
    elif isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            _reject_secrets(child, f"{path}[{index}]")


class EntitlementService:
    """Record Brain-independent entitlement state in the Kernel database."""

    def __init__(self, operator, authorization_ledger, *, clock=time.time):
        self.op = operator
        self.auth = authorization_ledger
        self.clock = clock
        self.op.db.executescript(SCHEMA)
        self.op.db.commit()

    def _order(self, order_id: str, venture_id: int):
        row = self.op.db.execute(
            "SELECT * FROM outcome_orders WHERE order_id=? AND venture_id=?",
            (order_id, venture_id)).fetchone()
        if row is None:
            raise PermissionDenied("order is missing or belongs to another venture")
        return row

    def _row(self, entitlement_id: str, venture_id: int):
        row = self.op.db.execute(
            "SELECT * FROM marketplace_entitlements WHERE entitlement_id=? "
            "AND venture_id=?", (entitlement_id, venture_id)).fetchone()
        if row is None:
            raise PermissionDenied(
                "entitlement is missing or belongs to another venture")
        return row

    def _parsed(self, row) -> dict:
        result = dict(row)
        result["terms"] = json.loads(result.pop("terms_json"))
        license_row = self.op.db.execute(
            "SELECT * FROM marketplace_licenses WHERE entitlement_id=?",
            (row["entitlement_id"],)).fetchone()
        subscription = self.op.db.execute(
            "SELECT * FROM marketplace_subscriptions WHERE entitlement_id=?",
            (row["entitlement_id"],)).fetchone()
        result["license"] = dict(license_row) if license_row else None
        result["subscription"] = dict(subscription) if subscription else None
        result["external_provisioning_executed_by_aean"] = False
        result["payment_executed_by_aean"] = False
        return result

    def _get_unchecked(self, entitlement_id: str, venture_id: int) -> dict:
        return self._parsed(self._row(entitlement_id, venture_id))

    def get(self, entitlement_id: str, venture_id: int, *,
            principal_id: str | None = None) -> dict:
        self.op.require_tenant_read(
            venture_id, principal_id, "entitlement")
        return self._get_unchecked(entitlement_id, venture_id)

    def list(self, venture_id: int, *,
             principal_id: str | None = None) -> list[dict]:
        self.op.require_tenant_read(
            venture_id, principal_id, "entitlement")
        rows = self.op.db.execute(
            "SELECT * FROM marketplace_entitlements WHERE venture_id=? "
            "ORDER BY created_at,entitlement_id", (venture_id,)).fetchall()
        return [self._parsed(row) for row in rows]

    def _validate_terms(self, terms: Mapping[str, Any]) -> dict:
        if not isinstance(terms, Mapping):
            raise ValueError("entitlement terms must be an object")
        _reject_secrets(terms)
        required = ("product_type", "provider_id", "license_type",
                    "license_terms_hash", "billing_period", "starts_at",
                    "ends_at", "seats", "scope")
        missing = [key for key in required if terms.get(key) in (None, "")]
        if missing:
            raise ValueError("entitlement terms missing: " + ", ".join(missing))
        clean = dict(terms)
        if clean["product_type"] not in PRODUCT_TYPES:
            raise ValueError("unsupported product_type")
        if clean["billing_period"] not in BILLING_PERIODS:
            raise ValueError("unsupported billing_period")
        if not _nonempty(clean["provider_id"]) or not _nonempty(clean["license_type"]):
            raise ValueError("provider_id and license_type are required")
        if not _sha256(clean["license_terms_hash"]):
            raise ValueError("license_terms_hash must be a SHA-256 hex digest")
        if not _finite(clean["starts_at"]) or not _finite(clean["ends_at"]) or \
                clean["starts_at"] >= clean["ends_at"]:
            raise ValueError("starts_at and ends_at must be ordered timestamps")
        if not isinstance(clean["seats"], int) or isinstance(clean["seats"], bool) \
                or clean["seats"] <= 0:
            raise ValueError("seats must be a positive integer")
        if not isinstance(clean["scope"], Mapping) or not clean["scope"]:
            raise ValueError("scope must be a non-empty object")
        if clean.get("auto_renew") is not False:
            raise PermissionDenied("automatic renewal is disabled")
        renewal = clean.get("renewal_at")
        if clean["billing_period"] == "none":
            if renewal is not None:
                raise ValueError("one-time entitlement cannot have renewal_at")
        elif not _finite(renewal) or not clean["starts_at"] < renewal <= clean["ends_at"]:
            raise ValueError("subscription renewal_at must be inside its period")
        organization = clean.get("organization_id")
        if organization is not None and not _nonempty(organization):
            raise ValueError("organization_id must be non-empty when supplied")
        return clean

    def create(self, order_id: str, venture_id: int,
               terms: Mapping[str, Any], *, idempotency_key: str,
               actor: str = "operator") -> dict:
        self.op.require(venture_id, "entitlement:create", 1, actor)
        if not _nonempty(idempotency_key):
            raise ValueError("idempotency_key is required")
        order = self._order(order_id, venture_id)
        if order["status"] != "authorized" or order["consent_status"] != "active":
            raise PermissionDenied("authorized order with active consent is required")
        now = self.clock()
        if order["consent_expires_at"] is not None and \
                order["consent_expires_at"] <= now:
            raise PermissionDenied("customer consent is expired")
        clean = self._validate_terms(terms)
        request = {"order_id": order_id, "venture_id": venture_id,
                   "terms": clean}
        request_hash = _hash(request)
        existing = self.op.db.execute(
            "SELECT * FROM marketplace_entitlements WHERE venture_id=? "
            "AND idempotency_key=?", (venture_id, idempotency_key)).fetchone()
        if existing:
            if existing["request_hash"] != request_hash:
                raise ValueError("entitlement idempotency key reused")
            return {"entitlement": self._parsed(existing), "replayed": True}
        entitlement_id = "ent-" + uuid.uuid4().hex[:16]
        license_id = "lic-" + uuid.uuid4().hex[:16]
        try:
            with self.op._tx("entitlement_created", "entitlement", None, actor,
                             entitlement_id=entitlement_id, order_id=order_id):
                self.op.db.execute(
                    "INSERT INTO marketplace_entitlements VALUES(?,?,?,?,?,?,?,?,?,"
                    "?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (entitlement_id, venture_id, order_id, order["package_id"],
                     order["package_version"], order["customer_id"],
                     clean.get("organization_id"), clean["product_type"],
                     clean["provider_id"], "pending_authorization",
                     _canonical(clean), _hash(clean), clean["starts_at"],
                     clean["ends_at"], clean.get("renewal_at"), clean["seats"],
                     None, None, idempotency_key, request_hash, now, now))
                self.op.db.execute(
                    "INSERT INTO marketplace_licenses VALUES(?,?,?,?,?,?,?,?,?)",
                    (license_id, entitlement_id, clean["license_type"],
                     clean["license_terms_hash"], None, "declared", None,
                     clean["ends_at"], now))
                if clean["billing_period"] != "none":
                    self.op.db.execute(
                        "INSERT INTO marketplace_subscriptions VALUES(?,?,?,?,?,?,?,?,?)",
                        ("sub-" + uuid.uuid4().hex[:16], entitlement_id,
                         clean["billing_period"], 0, "pending",
                         clean["starts_at"], clean["ends_at"],
                         clean["renewal_at"], now))
                self._insert_event(
                    entitlement_id, venture_id, None, "pending_authorization",
                    "entitlement_declared", actor, idempotency_key,
                    request_hash, {"order_id": order_id, "terms_hash": _hash(clean)})
        except sqlite3.IntegrityError:
            existing = self.op.db.execute(
                "SELECT * FROM marketplace_entitlements WHERE venture_id=? "
                "AND idempotency_key=?", (venture_id, idempotency_key)).fetchone()
            if existing and existing["request_hash"] == request_hash:
                return {"entitlement": self._parsed(existing), "replayed": True}
            raise
        return {"entitlement": self._get_unchecked(entitlement_id, venture_id),
                "replayed": False}

    def _insert_event(self, entitlement_id: str, venture_id: int,
                      previous: str | None, target: str, reason: str,
                      actor: str, idempotency_key: str, request_hash: str,
                      data: Mapping[str, Any]) -> None:
        self.op.db.execute(
            "INSERT INTO marketplace_entitlement_events(entitlement_id,venture_id,"
            "from_status,to_status,reason,actor,idempotency_key,request_hash,"
            "data_json,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (entitlement_id, venture_id, previous, target, reason, actor,
             idempotency_key, request_hash, _canonical(data), self.clock()))

    def _prior_event(self, entitlement_id: str, idempotency_key: str,
                     request_hash: str, target: str) -> dict | None:
        row = self.op.db.execute(
            "SELECT * FROM marketplace_entitlement_events WHERE "
            "entitlement_id=? AND idempotency_key=?",
            (entitlement_id, idempotency_key)).fetchone()
        if row is None:
            return None
        if row["request_hash"] != request_hash or row["to_status"] != target:
            raise ValueError("entitlement idempotency key reused")
        return dict(row)

    def _transition(self, row, target: str, reason: str, actor: str,
                    idempotency_key: str, request: Mapping[str, Any]) -> dict:
        request_hash = _hash(request)
        prior = self._prior_event(
            row["entitlement_id"], idempotency_key, request_hash, target)
        if prior:
            return {"replayed": True, "event": prior}
        if target not in TRANSITIONS[row["status"]]:
            raise ValueError(f"illegal entitlement transition "
                             f"{row['status']} -> {target}")
        now = self.clock()
        # Conditional transition: TRANSITIONS was validated against the
        # status read above — a concurrent transition landing in
        # between must be refused by the UPDATE itself, not compound.
        cur = self.op.db.execute(
            "UPDATE marketplace_entitlements SET status=?,updated_at=? "
            "WHERE entitlement_id=? AND venture_id=? AND status=?",
            (target, now, row["entitlement_id"], row["venture_id"],
             row["status"]))
        if cur.rowcount != 1:
            raise ValueError(
                f"entitlement {row['entitlement_id']} transitioned "
                "concurrently")
        license_status = {
            "active": "active", "suspended": "suspended",
            "revoked": "revoked", "expired": "expired",
            "cancelled": "cancelled", "renewal_due": "renewal_due",
        }.get(target)
        if license_status:
            self.op.db.execute(
                "UPDATE marketplace_licenses SET status=?,updated_at=? "
                "WHERE entitlement_id=?",
                (license_status, now, row["entitlement_id"]))
        subscription_status = {
            "active": "active", "suspended": "suspended",
            "revoked": "revoked", "expired": "expired",
            "cancelled": "cancelled", "renewal_due": "renewal_due",
        }.get(target)
        if subscription_status:
            self.op.db.execute(
                "UPDATE marketplace_subscriptions SET status=?,updated_at=? "
                "WHERE entitlement_id=?",
                (subscription_status, now, row["entitlement_id"]))
        self._insert_event(
            row["entitlement_id"], row["venture_id"], row["status"], target,
            reason, actor, idempotency_key, request_hash, request)
        return {"replayed": False}

    def _verify_authorization(self, row, receipt_id: int, action: str,
                              extra_scope: Mapping[str, Any] | None = None) -> dict:
        result = self.auth._verify_for_enforcement(
            receipt_id, venture_id=row["venture_id"], action_class=action)
        if not result["valid"]:
            raise PermissionDenied(
                f"authorization is invalid: {result['reason']}")
        scope = result["receipt"]["scope"]
        required = {"entitlement_id": row["entitlement_id"],
                    "order_id": row["order_id"],
                    "customer_id": row["customer_id"]}
        required.update(extra_scope or {})
        if any(str(scope.get(key)) != str(value)
               for key, value in required.items()):
            raise PermissionDenied("authorization scope does not match entitlement")
        return result["receipt"]

    def authorize(self, entitlement_id: str, venture_id: int, *,
                  authorization_id: int, idempotency_key: str,
                  renewal_terms: Mapping[str, Any] | None = None,
                  actor: str = "operator") -> dict:
        self.op.require(venture_id, "entitlement:authorize", 1, actor)
        row = self._row(entitlement_id, venture_id)
        action = ("renewing_software_permissions" if row["status"] == "renewal_due"
                  else "granting_software_permissions")
        if row["status"] not in ("pending_authorization", "renewal_due",
                                 "suspended", "failed"):
            raise ValueError("entitlement is not awaiting authorization")
        order = self._order(row["order_id"], venture_id)
        if order["consent_status"] != "active" or \
                order["status"] not in ACTIVE_ORDER_STATES:
            raise PermissionDenied("order authority or consent is no longer active")
        period = None
        extra_scope = None
        if row["status"] == "renewal_due":
            if not isinstance(renewal_terms, Mapping):
                raise ValueError("renewal authorization requires renewal_terms")
            period = {key: renewal_terms.get(key)
                      for key in ("starts_at", "ends_at", "renewal_at")}
            if (not all(_finite(period[key]) for key in period) or
                    period["starts_at"] != row["ends_at"] or
                    not period["starts_at"] < period["renewal_at"] <=
                    period["ends_at"]):
                raise ValueError("renewal period must extend the current period")
            extra_scope = {"period_hash": _hash(period)}
        elif renewal_terms is not None:
            raise ValueError("renewal_terms are only valid when renewal is due")
        receipt = self._verify_authorization(
            row, authorization_id, action, extra_scope)
        request = {"authorization_id": authorization_id, "action": action,
                   "renewal_period": period}
        request_hash = _hash(request)
        prior = self._prior_event(
            entitlement_id, idempotency_key, request_hash, "authorized")
        if prior:
            return {"entitlement": self._get_unchecked(entitlement_id, venture_id),
                    "replayed": True}
        with self.op._tx("entitlement_authorized", "entitlement", None, actor,
                         entitlement_id=entitlement_id,
                         authorization_id=authorization_id):
            outcome = self._transition(
                row, "authorized", "scoped_authorization_verified", actor,
                idempotency_key, request)
            self.op.db.execute(
                "UPDATE marketplace_entitlements SET authorization_id=?,"
                "authorization_action=? WHERE entitlement_id=?",
                (authorization_id, action, entitlement_id))
            if period is not None:
                terms = json.loads(row["terms_json"])
                terms.update(period)
                self.op.db.execute(
                    "UPDATE marketplace_entitlements SET terms_json=?,terms_hash=?,"
                    "starts_at=?,ends_at=?,renewal_at=? WHERE entitlement_id=?",
                    (_canonical(terms), _hash(terms), period["starts_at"],
                     period["ends_at"], period["renewal_at"], entitlement_id))
                self.op.db.execute(
                    "UPDATE marketplace_licenses SET expires_at=?,updated_at=? "
                    "WHERE entitlement_id=?",
                    (period["ends_at"], self.clock(), entitlement_id))
                self.op.db.execute(
                    "UPDATE marketplace_subscriptions SET current_period_start=?,"
                    "current_period_end=?,renewal_at=?,status='pending',updated_at=? "
                    "WHERE entitlement_id=?",
                    (period["starts_at"], period["ends_at"],
                     period["renewal_at"], self.clock(), entitlement_id))
        return {"entitlement": self._get_unchecked(entitlement_id, venture_id),
                "replayed": outcome["replayed"],
                "authorization_expires_at": receipt["expires_at"]}

    def begin_provisioning(self, entitlement_id: str, venture_id: int, *,
                           idempotency_key: str,
                           actor: str = "operator") -> dict:
        self.op.require(venture_id, "entitlement:provision", 1, actor)
        row = self._row(entitlement_id, venture_id)
        order = self._order(row["order_id"], venture_id)
        if order["status"] != "executing" or order["consent_status"] != "active":
            raise PermissionDenied("executing order with active consent is required")
        if row["authorization_id"] is None:
            raise PermissionDenied("scoped entitlement authorization is missing")
        self._verify_authorization(
            row, row["authorization_id"], row["authorization_action"])
        request = {"order_status": order["status"],
                   "authorization_id": row["authorization_id"]}
        with self.op._tx("entitlement_provisioning_started", "entitlement", None,
                         actor, entitlement_id=entitlement_id):
            result = self._transition(
                row, "provisioning", "provider_action_awaiting_receipt", actor,
                idempotency_key, request)
        return {"entitlement": self._get_unchecked(entitlement_id, venture_id),
                "replayed": result["replayed"],
                "provider_request_executed_by_aean": False}

    def record_provider_receipt(
            self, entitlement_id: str, venture_id: int, *, outcome: str,
            provider_reference_hash: str, artifact_hash: str,
            observed_at: float, verification_status: str,
            idempotency_key: str, license_reference_hash: str | None = None,
            actor: str = "operator") -> dict:
        self.op.require(venture_id, "entitlement:record", 1, actor)
        row = self._row(entitlement_id, venture_id)
        if verification_status != "verified_provider_receipt":
            raise PermissionDenied("verified provider receipt is required")
        if not _sha256(provider_reference_hash) or not _nonempty(artifact_hash) or \
                not _finite(observed_at):
            raise ValueError("provider receipt fields are invalid")
        if outcome == "granted" and not _sha256(license_reference_hash):
            raise ValueError("active entitlement requires hashed license reference")
        request = {"outcome": outcome,
                   "provider_reference_hash": provider_reference_hash,
                   "artifact_hash": artifact_hash, "observed_at": observed_at,
                   "verification_status": verification_status,
                   "license_reference_hash": license_reference_hash}
        request_hash = _hash(request)
        existing = self.op.db.execute(
            "SELECT * FROM marketplace_provisioning_receipts WHERE "
            "entitlement_id=? AND idempotency_key=?",
            (entitlement_id, idempotency_key)).fetchone()
        if existing:
            if existing["request_hash"] != request_hash:
                raise ValueError("provider receipt idempotency key reused")
            return {"entitlement": self._get_unchecked(entitlement_id, venture_id),
                    "receipt_id": existing["receipt_id"], "replayed": True}
        mapping = {
            "provisioning": {"granted": "active", "failed": "failed"},
            "suspension_pending": {"suspended": "suspended", "failed": "failed"},
            "revocation_pending": {"revoked": "revoked", "failed": "failed"},
        }
        target = mapping.get(row["status"], {}).get(outcome)
        if target is None:
            raise ValueError("provider outcome does not match entitlement state")
        receipt_id = "prc-" + uuid.uuid4().hex[:16]
        with self.op._tx("entitlement_provider_receipt_recorded", "entitlement",
                         None, actor, entitlement_id=entitlement_id,
                         receipt_id=receipt_id, outcome=outcome):
            self.op.db.execute(
                "INSERT INTO marketplace_provisioning_receipts VALUES(?,?,?,?,?,"
                "?,?,?,?,?,?,?)",
                (receipt_id, entitlement_id, venture_id, row["provider_id"],
                 provider_reference_hash, artifact_hash, outcome,
                 verification_status, observed_at, idempotency_key,
                 request_hash, self.clock()))
            transition = self._transition(
                row, target, "verified_provider_receipt", actor,
                idempotency_key + ":state", request)
            if target == "active":
                self.op.db.execute(
                    "UPDATE marketplace_licenses SET reference_hash=?,status='active',"
                    "issued_at=coalesce(issued_at,?),updated_at=? "
                    "WHERE entitlement_id=?",
                    (license_reference_hash, observed_at, self.clock(), entitlement_id))
        return {"entitlement": self._get_unchecked(entitlement_id, venture_id),
                "receipt_id": receipt_id, "replayed": transition["replayed"],
                "provider_action_executed_by_aean": False}

    def request_suspend(self, entitlement_id: str, venture_id: int, *,
                        authorization_id: int, reason: str,
                        idempotency_key: str,
                        actor: str = "operator") -> dict:
        self.op.require(venture_id, "entitlement:suspend", 1, actor)
        row = self._row(entitlement_id, venture_id)
        self._verify_authorization(
            row, authorization_id, "suspending_software_permissions")
        request = {"authorization_id": authorization_id, "reason": reason}
        with self.op._tx("entitlement_suspension_requested", "entitlement", None,
                         actor, entitlement_id=entitlement_id):
            result = self._transition(
                row, "suspension_pending", "suspension_authorized", actor,
                idempotency_key, request)
        return {"entitlement": self._get_unchecked(entitlement_id, venture_id),
                "replayed": result["replayed"],
                "provider_action_executed_by_aean": False}

    def request_revoke(self, entitlement_id: str, venture_id: int, *,
                       authorization_id: int, reason: str,
                       idempotency_key: str,
                       actor: str = "operator") -> dict:
        self.op.require(venture_id, "entitlement:revoke", 1, actor)
        row = self._row(entitlement_id, venture_id)
        self._verify_authorization(
            row, authorization_id, "revoking_software_permissions")
        request = {"authorization_id": authorization_id, "reason": reason}
        with self.op._tx("entitlement_revocation_requested", "entitlement", None,
                         actor, entitlement_id=entitlement_id):
            result = self._transition(
                row, "revocation_pending", "revocation_authorized", actor,
                idempotency_key, request)
        return {"entitlement": self._get_unchecked(entitlement_id, venture_id),
                "replayed": result["replayed"],
                "provider_action_executed_by_aean": False}

    def mark_renewal_due(self, entitlement_id: str, venture_id: int, *,
                         idempotency_key: str,
                         actor: str = "operator") -> dict:
        self.op.require(venture_id, "entitlement:renew", 1, actor)
        row = self._row(entitlement_id, venture_id)
        if row["renewal_at"] is None or self.clock() < row["renewal_at"]:
            raise ValueError("renewal is not due")
        request = {"renewal_at": row["renewal_at"]}
        with self.op._tx("entitlement_renewal_due", "entitlement", None, actor,
                         entitlement_id=entitlement_id):
            result = self._transition(
                row, "renewal_due", "renewal_window_reached", actor,
                idempotency_key, request)
        return {"entitlement": self._get_unchecked(entitlement_id, venture_id),
                "replayed": result["replayed"],
                "automatic_renewal_executed": False}

    def expire(self, entitlement_id: str, venture_id: int, *,
               idempotency_key: str, actor: str = "operator") -> dict:
        self.op.require(venture_id, "entitlement:expire", 1, actor)
        row = self._row(entitlement_id, venture_id)
        if self.clock() < row["ends_at"]:
            raise ValueError("entitlement has not reached ends_at")
        request = {"ends_at": row["ends_at"]}
        with self.op._tx("entitlement_expired", "entitlement", None, actor,
                         entitlement_id=entitlement_id):
            result = self._transition(
                row, "expired", "contract_period_ended", actor,
                idempotency_key, request)
        return {"entitlement": self._get_unchecked(entitlement_id, venture_id),
                "replayed": result["replayed"]}

    def effective_access(self, entitlement_id: str, venture_id: int,
                         *, at: float | None = None,
                         principal_id: str | None = None) -> dict:
        self.op.require_tenant_read(
            venture_id, principal_id, "entitlement")
        row = self._row(entitlement_id, venture_id)
        when = self.clock() if at is None else at
        reasons = []
        if row["status"] != "active":
            reasons.append(f"entitlement_status_{row['status']}")
        if when < row["starts_at"] or when >= row["ends_at"]:
            reasons.append("outside_contract_period")
        order = self._order(row["order_id"], venture_id)
        if order["consent_status"] != "active":
            reasons.append(f"consent_status_{order['consent_status']}")
        if order["consent_expires_at"] is not None and \
                order["consent_expires_at"] <= when:
            reasons.append("consent_expired")
        if order["status"] not in ACTIVE_ORDER_STATES:
            reasons.append(f"order_status_{order['status']}")
        if row["authorization_id"] is None:
            reasons.append("authorization_missing")
        else:
            check = self.auth._verify_for_enforcement(
                row["authorization_id"], venture_id=venture_id,
                action_class=row["authorization_action"])
            if not check["valid"]:
                reasons.append(f"authorization_{check['reason']}")
        license_row = self.op.db.execute(
            "SELECT status FROM marketplace_licenses WHERE entitlement_id=?",
            (entitlement_id,)).fetchone()
        if not license_row or license_row["status"] != "active":
            reasons.append("license_not_active")
        subscription = self.op.db.execute(
            "SELECT status FROM marketplace_subscriptions WHERE entitlement_id=?",
            (entitlement_id,)).fetchone()
        if subscription and subscription["status"] != "active":
            reasons.append("subscription_not_active")
        return {"entitlement_id": entitlement_id, "venture_id": venture_id,
                "effective": not reasons, "reasons": sorted(set(reasons)),
                "evaluated_at": when,
                "brain_required": False,
                "external_provider_state_inferred": False}

    def replay(self, entitlement_id: str, venture_id: int, *,
               principal_id: str | None = None) -> dict:
        self.op.require_tenant_read(
            venture_id, principal_id, "entitlement")
        entitlement = self._get_unchecked(entitlement_id, venture_id)
        events = [dict(row) for row in self.op.db.execute(
            "SELECT * FROM marketplace_entitlement_events WHERE "
            "entitlement_id=? AND venture_id=? ORDER BY id",
            (entitlement_id, venture_id))]
        for event in events:
            event["data"] = json.loads(event.pop("data_json"))
        receipts = [dict(row) for row in self.op.db.execute(
            "SELECT * FROM marketplace_provisioning_receipts WHERE "
            "entitlement_id=? AND venture_id=? ORDER BY created_at,receipt_id",
            (entitlement_id, venture_id))]
        return {"protocol_id": PROTOCOL, "entitlement": entitlement,
                "events": events, "provider_receipts": receipts,
                "effective_access": self.effective_access(
                    entitlement_id, venture_id, principal_id=principal_id),
                "kernel_event_chain_valid": self.op.verify_event_chain()["ok"],
                "external_provisioning_executed_by_aean": False,
                "payment_executed_by_aean": False,
                "production_qualified": False}
