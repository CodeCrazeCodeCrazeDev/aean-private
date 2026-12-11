"""Kernel-resident organization ownership and tenant-access prototype.

This is not authentication, SSO, session security, or production row-level
security. It binds a Kernel venture to one organization and makes protected
Kernel actions depend on active membership and an explicit action policy.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import time
from typing import Any, Mapping

from .kernel import PermissionDenied


PROTOCOL = "tenant-access-v1"
ROLES = {"owner": 3, "admin": 2, "member": 1, "viewer": 0}
ORG_READ_ACTION = "data:organization:read"
VENTURE_BIND_ACTION = "tenant:venture:bind"
VENTURE_RELEASE_ACTION = "tenant:venture:release"
MODES = ("legacy_optional", "strict")
_ID = re.compile(r"[a-z0-9][a-z0-9._-]{1,63}\Z")
_ACTION = re.compile(r"[a-z][a-z0-9_.*:-]{1,127}\Z")


SCHEMA = """
CREATE TABLE IF NOT EXISTS tenant_settings(
  singleton INTEGER PRIMARY KEY CHECK(singleton=1),
  enforcement_mode TEXT NOT NULL,
  updated_by TEXT NOT NULL,
  updated_at REAL NOT NULL);
INSERT OR IGNORE INTO tenant_settings VALUES(1,'legacy_optional','system',0);
CREATE TABLE IF NOT EXISTS tenant_organizations(
  org_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  status TEXT NOT NULL,
  idempotency_key TEXT NOT NULL UNIQUE,
  request_hash TEXT NOT NULL,
  created_by TEXT NOT NULL,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS tenant_principals(
  principal_id TEXT PRIMARY KEY,
  status TEXT NOT NULL,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS tenant_memberships(
  org_id TEXT NOT NULL,
  principal_id TEXT NOT NULL,
  role TEXT NOT NULL,
  status TEXT NOT NULL,
  expires_at REAL,
  version INTEGER NOT NULL,
  updated_by TEXT NOT NULL,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  PRIMARY KEY(org_id,principal_id));
CREATE TABLE IF NOT EXISTS tenant_venture_ownership(
  venture_id INTEGER PRIMARY KEY,
  org_id TEXT NOT NULL,
  status TEXT NOT NULL,
  bound_by TEXT NOT NULL,
  bound_at REAL NOT NULL,
  released_at REAL);
CREATE TABLE IF NOT EXISTS tenant_action_policies(
  org_id TEXT NOT NULL,
  action_class TEXT NOT NULL,
  required_level INTEGER NOT NULL,
  data_class TEXT NOT NULL,
  version INTEGER NOT NULL,
  updated_by TEXT NOT NULL,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  PRIMARY KEY(org_id,action_class));
CREATE TABLE IF NOT EXISTS tenant_mutation_requests(
  org_id TEXT NOT NULL,
  idempotency_key TEXT NOT NULL,
  request_hash TEXT NOT NULL,
  result_json TEXT NOT NULL,
  created_at REAL NOT NULL,
  PRIMARY KEY(org_id,idempotency_key));
"""


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


def _hash(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _identifier(value: Any, name: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError(f"{name} must be a lowercase opaque slug")
    return value


def _action(value: Any) -> str:
    if not isinstance(value, str) or not _ACTION.fullmatch(value):
        raise ValueError("action_class is invalid")
    return value


def _nonempty(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} is required")
    return value.strip()


def _expiry(value: Any, now: float) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or \
            not math.isfinite(value) or value <= now:
        raise ValueError("membership expiry must be a future timestamp")
    return float(value)


class TenantAccess:
    """Maintain canonical local tenant records used by Kernel admission."""

    def __init__(self, operator, *, clock=time.time):
        self.op = operator
        self.clock = clock
        self.op.db.executescript(SCHEMA)
        self.op.db.commit()

    @staticmethod
    def _operator(by: str) -> None:
        if by != "operator":
            raise PermissionDenied("only the operator may administer tenants")

    def _org(self, org_id: str):
        row = self.op.db.execute(
            "SELECT * FROM tenant_organizations WHERE org_id=?",
            (org_id,)).fetchone()
        if row is None:
            raise PermissionDenied("organization is missing")
        return row

    def _org_access_decision(self, org_id: str, principal_id: str | None,
                             action_class: str, needed: int) -> dict:
        org = self._org(org_id)
        base = {"org_id": org_id, "principal_id": principal_id,
                "action_class": action_class, "needed": needed,
                "allowed": False, "role": None, "required_level": needed}
        if org["status"] != "active":
            return {**base, "reason": "organization_inactive"}
        try:
            principal = _identifier(principal_id, "principal_id")
        except ValueError:
            return {**base, "reason": "principal_required"}
        membership = self.op.db.execute(
            "SELECT * FROM tenant_memberships WHERE org_id=? AND "
            "principal_id=?", (org_id, principal)).fetchone()
        if membership is None:
            return {**base, "reason": "principal_not_member"}
        now = self.clock()
        if membership["status"] != "active":
            return {**base, "reason": "membership_revoked"}
        if membership["expires_at"] is not None and \
                membership["expires_at"] <= now:
            return {**base, "reason": "membership_expired"}
        policy = self.op.db.execute(
            "SELECT * FROM tenant_action_policies WHERE org_id=? AND "
            "action_class=?", (org_id, action_class)).fetchone()
        if policy is None:
            return {**base, "reason": "policy_missing"}
        required = max(needed, policy["required_level"])
        level = ROLES.get(membership["role"], -1)
        base.update({"required_level": required, "role": membership["role"],
                     "membership": dict(membership)})
        if level < required:
            return {**base, "reason": "role_below_required_level"}
        return {**base, "allowed": True, "reason": "allowed"}

    def _authorize_read(self, org_id: str, principal_id: str | None,
                        action_class: str, needed: int) -> dict:
        return self._authorize_org(
            org_id, principal_id, action_class, needed, audit_read=True)

    def _authorize_write(self, org_id: str, principal_id: str | None,
                         action_class: str, needed: int) -> dict:
        return self._authorize_org(org_id, principal_id, action_class, needed)

    def _authorize_org(self, org_id: str, principal_id: str | None,
                       action_class: str, needed: int,
                       *, audit_read: bool = False) -> dict:
        decision = self._org_access_decision(
            org_id, principal_id, action_class, needed)
        if not decision["allowed"]:
            self.op._log_only(
                "tenant_access_denied", "organization", org_id,
                principal_id, action_class=action_class,
                reason=decision["reason"], org_id=org_id, needed=needed)
            raise PermissionDenied(
                f"tenant access denied: {decision['reason']}")
        if audit_read:
            self.op._log_only(
                "tenant_read_authorized", "organization", org_id,
                principal_id, action_class=action_class,
                org_id=org_id, role=decision["role"])
        return decision

    def _request(self, org_id: str, key: str,
                 payload: Mapping[str, Any]) -> tuple[str, dict | None]:
        key = _nonempty(key, "idempotency key")
        request_hash = _hash(payload)
        row = self.op.db.execute(
            "SELECT * FROM tenant_mutation_requests WHERE org_id=? AND "
            "idempotency_key=?", (org_id, key)).fetchone()
        if row:
            if row["request_hash"] != request_hash:
                raise ValueError("tenant idempotency key reused")
            return request_hash, json.loads(row["result_json"])
        return request_hash, None

    def _record_request(self, org_id: str, key: str, request_hash: str,
                        result: Mapping[str, Any], now: float) -> None:
        self.op.db.execute(
            "INSERT INTO tenant_mutation_requests VALUES(?,?,?,?,?)",
            (org_id, key, request_hash, _canonical(result), now))

    def create_organization(self, org_id: str, name: str,
                            owner_principal: str, *, idempotency_key: str,
                            by: str = "operator") -> dict:
        self._operator(by)
        org_id = _identifier(org_id, "org_id")
        owner = _identifier(owner_principal, "owner_principal")
        name = _nonempty(name, "organization name")
        payload = {"operation": "create_organization", "org_id": org_id,
                   "name": name, "owner_principal": owner}
        request_hash, replay = self._request(org_id, idempotency_key, payload)
        if replay is not None:
            return {**replay, "replayed": True}
        if self.op.db.execute(
                "SELECT 1 FROM tenant_organizations WHERE org_id=?",
                (org_id,)).fetchone():
            raise ValueError("organization already exists")
        now = self.clock()
        result = {"org_id": org_id, "name": name, "status": "active",
                  "owner_principal": owner, "authorizes": False}
        self.op.db.execute("BEGIN IMMEDIATE")
        with self.op._tx("tenant_organization_created", "organization", None,
                         by, org_id=org_id, owner_principal=owner):
            self.op.db.execute(
                "INSERT INTO tenant_organizations VALUES(?,?,?,?,?,?,?,?)",
                (org_id, name, "active", idempotency_key, request_hash,
                 by, now, now))
            self.op.db.execute(
                "INSERT OR IGNORE INTO tenant_principals VALUES(?,?,?,?)",
                (owner, "active", now, now))
            self.op.db.execute(
                "INSERT INTO tenant_memberships VALUES(?,?,?,?,?,?,?,?,?)",
                (org_id, owner, "owner", "active", None, 1, by, now, now))
            self._record_request(
                org_id, idempotency_key, request_hash, result, now)
        return {**result, "replayed": False}

    def add_member(self, org_id: str, principal_id: str, role: str, *,
                   expires_at: float | None, idempotency_key: str,
                   by: str = "operator") -> dict:
        self._operator(by)
        org_id = _identifier(org_id, "org_id")
        principal = _identifier(principal_id, "principal_id")
        self._org(org_id)
        if role not in ROLES:
            raise ValueError("unsupported tenant role")
        now = self.clock()
        expires = _expiry(expires_at, now)
        payload = {"operation": "add_member", "principal_id": principal,
                   "role": role, "expires_at": expires}
        request_hash, replay = self._request(org_id, idempotency_key, payload)
        if replay is not None:
            return {**replay, "replayed": True}
        current = self.op.db.execute(
            "SELECT * FROM tenant_memberships WHERE org_id=? AND principal_id=?",
            (org_id, principal)).fetchone()
        if current and current["status"] == "active":
            raise ValueError("principal already has an active membership")
        self.op.db.execute("BEGIN IMMEDIATE")
        with self.op._tx("tenant_member_added", "organization", None, by,
                         org_id=org_id, principal_id=principal, role=role):
            fresh = self.op.db.execute(
                "SELECT status,version FROM tenant_memberships WHERE "
                "org_id=? AND principal_id=?",
                (org_id, principal)).fetchone()
            if fresh and fresh["status"] == "active":
                raise ValueError(
                    "principal already has an active membership")
            version = (fresh["version"] + 1) if fresh else 1
            result = {"org_id": org_id, "principal_id": principal,
                      "role": role, "status": "active",
                      "expires_at": expires, "version": version,
                      "authorizes": False}
            self.op.db.execute(
                "INSERT OR IGNORE INTO tenant_principals VALUES(?,?,?,?)",
                (principal, "active", now, now))
            self.op.db.execute(
                "INSERT INTO tenant_memberships VALUES(?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(org_id,principal_id) DO UPDATE SET role=excluded.role,"
                "status='active',expires_at=excluded.expires_at,"
                "version=excluded.version,updated_by=excluded.updated_by,"
                "updated_at=excluded.updated_at "
                "WHERE tenant_memberships.status!='active'",
                (org_id, principal, role, "active", expires, version,
                 by, now, now))
            if self.op.db.execute("SELECT changes()").fetchone()[0] != 1:
                raise PermissionDenied("membership changed concurrently")
            self._record_request(
                org_id, idempotency_key, request_hash, result, now)
        return {**result, "replayed": False}

    def change_role(self, org_id: str, principal_id: str, role: str, *,
                    idempotency_key: str, by: str = "operator") -> dict:
        self._operator(by)
        org_id = _identifier(org_id, "org_id")
        principal = _identifier(principal_id, "principal_id")
        if role not in ROLES:
            raise ValueError("unsupported tenant role")
        current = self.op.db.execute(
            "SELECT * FROM tenant_memberships WHERE org_id=? AND principal_id=?",
            (org_id, principal)).fetchone()
        if current is None or current["status"] != "active":
            raise PermissionDenied("active membership is required")
        if current["role"] == "owner" and role != "owner":
            owners = self.op.db.execute(
                "SELECT COUNT(*) FROM tenant_memberships WHERE org_id=? AND "
                "role='owner' AND status='active'", (org_id,)).fetchone()[0]
            if owners <= 1:
                raise ValueError("cannot demote the last active owner")
        payload = {"operation": "change_role", "principal_id": principal,
                   "from_role": current["role"], "to_role": role,
                   "from_version": current["version"]}
        request_hash, replay = self._request(org_id, idempotency_key, payload)
        if replay is not None:
            return {**replay, "replayed": True}
        now = self.clock()
        self.op.db.execute("BEGIN IMMEDIATE")
        with self.op._tx("tenant_member_role_changed", "organization", None,
                         by, org_id=org_id, principal_id=principal, role=role):
            fresh = self.op.db.execute(
                "SELECT status,role,version FROM tenant_memberships WHERE "
                "org_id=? AND principal_id=?",
                (org_id, principal)).fetchone()
            if fresh is None or fresh["status"] != "active":
                raise PermissionDenied("membership changed concurrently")
            if fresh["role"] == "owner" and role != "owner":
                owners = self.op.db.execute(
                    "SELECT COUNT(*) FROM tenant_memberships WHERE org_id=? "
                    "AND role='owner' AND status='active'",
                    (org_id,)).fetchone()[0]
                if owners <= 1:
                    raise ValueError("cannot demote the last active owner")
            version = fresh["version"] + 1
            result = {"org_id": org_id, "principal_id": principal,
                      "role": role, "status": "active", "version": version,
                      "authorizes": False}
            self.op.db.execute(
                "UPDATE tenant_memberships SET role=?,version=?,updated_by=?,"
                "updated_at=? WHERE org_id=? AND principal_id=? AND "
                "status='active' AND version=?",
                (role, version, by, now, org_id, principal,
                 fresh["version"]))
            if self.op.db.execute("SELECT changes()").fetchone()[0] != 1:
                raise PermissionDenied("membership changed concurrently")
            self._record_request(
                org_id, idempotency_key, request_hash, result, now)
        return {**result, "replayed": False}

    def revoke_member(self, org_id: str, principal_id: str, *,
                      idempotency_key: str, by: str = "operator") -> dict:
        self._operator(by)
        org_id = _identifier(org_id, "org_id")
        principal = _identifier(principal_id, "principal_id")
        current = self.op.db.execute(
            "SELECT * FROM tenant_memberships WHERE org_id=? AND principal_id=?",
            (org_id, principal)).fetchone()
        if current is None:
            raise PermissionDenied("membership is missing")
        payload = {"operation": "revoke_member", "principal_id": principal,
                   "version": current["version"]}
        request_hash, replay = self._request(org_id, idempotency_key, payload)
        if replay is not None:
            return {**replay, "replayed": True}
        if current["status"] != "active":
            raise ValueError("membership is already revoked")
        if current["role"] == "owner":
            owners = self.op.db.execute(
                "SELECT COUNT(*) FROM tenant_memberships WHERE org_id=? AND "
                "role='owner' AND status='active'", (org_id,)).fetchone()[0]
            if owners <= 1:
                raise ValueError("cannot revoke the last active owner")
        now = self.clock()
        self.op.db.execute("BEGIN IMMEDIATE")
        with self.op._tx("tenant_member_revoked", "organization", None, by,
                         org_id=org_id, principal_id=principal):
            fresh = self.op.db.execute(
                "SELECT status,role,version FROM tenant_memberships WHERE "
                "org_id=? AND principal_id=?",
                (org_id, principal)).fetchone()
            if fresh is None or fresh["status"] != "active":
                raise PermissionDenied("membership changed concurrently")
            if fresh["role"] == "owner":
                owners = self.op.db.execute(
                    "SELECT COUNT(*) FROM tenant_memberships WHERE org_id=? "
                    "AND role='owner' AND status='active'",
                    (org_id,)).fetchone()[0]
                if owners <= 1:
                    raise ValueError("cannot revoke the last active owner")
            version = fresh["version"] + 1
            result = {"org_id": org_id, "principal_id": principal,
                      "role": fresh["role"], "status": "revoked",
                      "version": version, "authorizes": False}
            self.op.db.execute(
                "UPDATE tenant_memberships SET status='revoked',version=?,"
                "updated_by=?,updated_at=? WHERE org_id=? AND principal_id=? "
                "AND status='active' AND version=?",
                (version, by, now, org_id, principal, fresh["version"]))
            if self.op.db.execute("SELECT changes()").fetchone()[0] != 1:
                raise PermissionDenied("membership changed concurrently")
            self._record_request(
                org_id, idempotency_key, request_hash, result, now)
        return {**result, "replayed": False}

    def set_policy(self, org_id: str, action_class: str, required_level: int,
                   *, data_class: str, idempotency_key: str,
                   by: str = "operator") -> dict:
        self._operator(by)
        org_id = _identifier(org_id, "org_id")
        action_class = _action(action_class)
        self._org(org_id)
        if isinstance(required_level, bool) or not isinstance(required_level, int) \
                or not 0 <= required_level <= 3:
            raise ValueError("required_level must be an integer 0..3")
        data_class = _nonempty(data_class, "data class")
        current = self.op.db.execute(
            "SELECT * FROM tenant_action_policies WHERE org_id=? AND "
            "action_class=?", (org_id, action_class)).fetchone()
        version = (current["version"] + 1) if current else 1
        payload = {"operation": "set_policy", "action_class": action_class,
                   "required_level": required_level, "data_class": data_class,
                   "prior_version": current["version"] if current else None}
        request_hash, replay = self._request(org_id, idempotency_key, payload)
        if replay is not None:
            return {**replay, "replayed": True}
        now = self.clock()
        result = {"org_id": org_id, "action_class": action_class,
                  "required_level": required_level, "data_class": data_class,
                  "version": version, "authorizes": False}
        self.op.db.execute("BEGIN IMMEDIATE")
        with self.op._tx("tenant_policy_set", "organization", None, by,
                         org_id=org_id, action_class=action_class,
                         required_level=required_level):
            self.op.db.execute(
                "INSERT INTO tenant_action_policies VALUES(?,?,?,?,?,?,?,?) "
                "ON CONFLICT(org_id,action_class) DO UPDATE SET "
                "required_level=excluded.required_level,"
                "data_class=excluded.data_class,version=excluded.version,"
                "updated_by=excluded.updated_by,updated_at=excluded.updated_at",
                (org_id, action_class, required_level, data_class, version,
                 by, now, now))
            self._record_request(
                org_id, idempotency_key, request_hash, result, now)
        return {**result, "replayed": False}

    def bind_venture(self, org_id: str, venture_id: int, *,
                     idempotency_key: str, by: str = "operator") -> dict:
        org_id = _identifier(org_id, "org_id")
        self._authorize_write(
            org_id, by, VENTURE_BIND_ACTION, ROLES["owner"])
        venture = self.op.db.execute(
            "SELECT status FROM ventures WHERE id=?", (venture_id,)).fetchone()
        if venture is None or venture["status"] != "active":
            raise PermissionDenied("active Kernel venture is required")
        payload = {"operation": "bind_venture", "venture_id": venture_id}
        request_hash, replay = self._request(org_id, idempotency_key, payload)
        if replay is not None:
            return {**replay, "replayed": True}
        existing = self.op.db.execute(
            "SELECT * FROM tenant_venture_ownership WHERE venture_id=?",
            (venture_id,)).fetchone()
        if existing:
            raise PermissionDenied(
                "venture ownership is already bound and cannot be replaced")
        now = self.clock()
        result = {"org_id": org_id, "venture_id": venture_id,
                  "status": "active", "enforcement_enabled": True,
                  "authorizes": False}
        self.op.db.execute("BEGIN IMMEDIATE")
        with self.op._tx("tenant_venture_bound", "venture", venture_id, by,
                         org_id=org_id):
            if self.op.db.execute(
                    "SELECT 1 FROM tenant_venture_ownership WHERE "
                    "venture_id=?", (venture_id,)).fetchone():
                raise PermissionDenied(
                    "venture ownership is already bound and cannot be "
                    "replaced")
            self.op.db.execute(
                "INSERT INTO tenant_venture_ownership VALUES(?,?,?,?,?,NULL)",
                (venture_id, org_id, "active", by, now))
            self._record_request(
                org_id, idempotency_key, request_hash, result, now)
        return {**result, "replayed": False}

    def release_venture(self, org_id: str, venture_id: int, *,
                        idempotency_key: str, by: str = "operator") -> dict:
        org_id = _identifier(org_id, "org_id")
        self._authorize_write(
            org_id, by, VENTURE_RELEASE_ACTION, ROLES["owner"])
        row = self.op.db.execute(
            "SELECT * FROM tenant_venture_ownership WHERE venture_id=? AND "
            "org_id=?", (venture_id, org_id)).fetchone()
        if row is None:
            raise PermissionDenied("owned venture is missing")
        payload = {"operation": "release_venture", "venture_id": venture_id,
                   "prior_status": row["status"]}
        request_hash, replay = self._request(org_id, idempotency_key, payload)
        if replay is not None:
            return {**replay, "replayed": True}
        if row["status"] != "active":
            raise ValueError("venture ownership is already released")
        now = self.clock()
        result = {"org_id": org_id, "venture_id": venture_id,
                  "status": "released", "enforcement_enabled": True,
                  "authorizes": False}
        self.op.db.execute("BEGIN IMMEDIATE")
        with self.op._tx("tenant_venture_released", "venture", venture_id, by,
                         org_id=org_id):
            self.op.db.execute(
                "UPDATE tenant_venture_ownership SET status='released',"
                "released_at=? WHERE venture_id=? AND status='active'",
                (now, venture_id))
            if self.op.db.execute("SELECT changes()").fetchone()[0] != 1:
                raise PermissionDenied(
                    "venture ownership changed concurrently")
            self._record_request(
                org_id, idempotency_key, request_hash, result, now)
        return {**result, "replayed": False}

    def set_organization_status(self, org_id: str, status: str, *,
                                idempotency_key: str,
                                by: str = "operator") -> dict:
        self._operator(by)
        org_id = _identifier(org_id, "org_id")
        row = self._org(org_id)
        if status not in ("active", "suspended"):
            raise ValueError("organization status must be active or suspended")
        payload = {"operation": "set_organization_status",
                   "prior_status": row["status"], "status": status}
        request_hash, replay = self._request(org_id, idempotency_key, payload)
        if replay is not None:
            return {**replay, "replayed": True}
        if row["status"] == status:
            raise ValueError("organization already has requested status")
        now = self.clock()
        result = {"org_id": org_id, "status": status,
                  "authorizes": False}
        self.op.db.execute("BEGIN IMMEDIATE")
        with self.op._tx("tenant_organization_status_changed", "organization",
                         None, by, org_id=org_id, status=status):
            self.op.db.execute(
                "UPDATE tenant_organizations SET status=?,updated_at=? WHERE "
                "org_id=? AND status=?", (status, now, org_id, row["status"]))
            if self.op.db.execute("SELECT changes()").fetchone()[0] != 1:
                raise PermissionDenied(
                    "organization status changed concurrently")
            self._record_request(
                org_id, idempotency_key, request_hash, result, now)
        return {**result, "replayed": False}

    def set_enforcement_mode(self, mode: str, *, by: str = "operator") -> dict:
        self._operator(by)
        if mode not in MODES:
            raise ValueError("unsupported tenant enforcement mode")
        now = self.clock()
        with self.op._tx("tenant_enforcement_mode_set", "tenant_settings", 1,
                         by, mode=mode):
            self.op.db.execute(
                "UPDATE tenant_settings SET enforcement_mode=?,updated_by=?,"
                "updated_at=? WHERE singleton=1", (mode, by, now))
        return {"enforcement_mode": mode,
                "unowned_ventures_allowed": mode != "strict"}

    def decision(self, venture_id: int, principal_id: str,
                 action_class: str, needed: int = 0) -> dict:
        return self.op.tenant_access_decision(
            venture_id, principal_id, action_class, needed)

    def require(self, venture_id: int, principal_id: str,
                action_class: str, needed: int = 0) -> dict:
        self.op.require_tenant_access(
            venture_id, principal_id, action_class, needed)
        return self.decision(venture_id, principal_id, action_class, needed)

    def organization_view(self, org_id: str, principal_id: str | None) -> dict:
        org_id = _identifier(org_id, "org_id")
        decision = self._authorize_read(
            org_id, principal_id, ORG_READ_ACTION, 0)
        membership = decision["membership"]
        org = self._org(org_id)
        ventures = [dict(row) for row in self.op.db.execute(
            "SELECT * FROM tenant_venture_ownership WHERE org_id=? ORDER BY "
            "venture_id", (org_id,)).fetchall()]
        policies = [dict(row) for row in self.op.db.execute(
            "SELECT * FROM tenant_action_policies WHERE org_id=? ORDER BY "
            "action_class", (org_id,)).fetchall()]
        members = []
        if ROLES[membership["role"]] >= ROLES["admin"]:
            members = [dict(row) for row in self.op.db.execute(
                "SELECT * FROM tenant_memberships WHERE org_id=? ORDER BY "
                "principal_id", (org_id,)).fetchall()]
        return {"organization": dict(org), "caller": dict(membership),
                "members": members, "ventures": ventures,
                "policies": policies, "managed_authentication": False,
                "production_isolation_qualified": False}

    def verify(self) -> dict:
        errors = []
        no_owner = self.op.db.execute(
            "SELECT o.org_id FROM tenant_organizations o LEFT JOIN "
            "tenant_memberships m ON m.org_id=o.org_id AND m.role='owner' "
            "AND m.status='active' GROUP BY o.org_id HAVING COUNT(m.principal_id)=0"
        ).fetchall()
        if no_owner:
            errors.append("organization without active owner")
        invalid_roles = self.op.db.execute(
            "SELECT COUNT(*) FROM tenant_memberships WHERE role NOT IN "
            "('owner','admin','member','viewer')").fetchone()[0]
        if invalid_roles:
            errors.append("invalid membership role")
        chain = self.op.verify_event_chain()
        if not chain["ok"]:
            errors.append("Kernel event chain invalid")
        mode = self.op.db.execute(
            "SELECT enforcement_mode FROM tenant_settings WHERE singleton=1"
        ).fetchone()[0]
        return {"protocol": PROTOCOL, "valid": not errors, "errors": errors,
                "organization_count": self.op.db.execute(
                    "SELECT COUNT(*) FROM tenant_organizations").fetchone()[0],
                "active_membership_count": self.op.db.execute(
                    "SELECT COUNT(*) FROM tenant_memberships WHERE status='active'"
                ).fetchone()[0],
                "owned_venture_count": self.op.db.execute(
                    "SELECT COUNT(*) FROM tenant_venture_ownership").fetchone()[0],
                "enforcement_mode": mode, "kernel_chain_ok": chain["ok"],
                "managed_authentication": False,
                "production_isolation_qualified": False}
