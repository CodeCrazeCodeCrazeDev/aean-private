"""role-policy-v1 — declared role->permission-level policy per org.

Spec: docs/40_ROLE_POLICY_V1.md. The policy counterpart of
org-identity-v1's directory: the operator records, per org, which
role maps to which kernel permission level (0-3). `effective()`
reports what the *declared policy* allows for a member — informational
only. The kernel still enforces; nothing here grants or revokes real
authority (`authorizes:false` structural).
"""
from __future__ import annotations

import json
import os
import time
from typing import Any

from aean.memory import file_lock, file_snapshot, fsync_dir
from .audit_emit import emit
from .org_identity import ROLES, OrgDirectory

CONTRACT = "role-policy-v1"
MAX_LEVEL = 3
# Sane defaults the operator can override per org.
DEFAULT_ROLE_LEVELS = {"owner": 3, "admin": 2, "member": 1,
                       "viewer": 0}


class RolePolicyStore:
    """JSON-persisted declared policies.

    path=None keeps policies in memory; path=<file> persists them as
    JSON, re-validated on load — malformed policies fail closed into
    `load_report`.
    """

    def __init__(self, path: str | None = None, op=None):
        self.path = path
        self._snap = file_snapshot(path) if path else None
        self.op = op
        self._policies: dict[str, dict] = {}
        self.load_report: list[dict] = []

    # ---------- queries (informational) ----------

    def get_policy(self, org_id: str) -> dict | None:
        e = self._policies.get(org_id)
        return None if e is None else {
            "org_id": org_id,
            "role_levels": dict(e["role_levels"]),
            "created_by": e["created_by"],
            "created_at": e["created_at"],
            "updated_at": e["updated_at"]}

    def list(self) -> list[dict]:
        return [self.get_policy(o) for o in sorted(self._policies)]

    def effective(self, orgs: OrgDirectory, org_id: str,
                  alias: str, required_level: int = 0) -> dict:
        """What the DECLARED policy allows — informational only.

        Returns the member's role, its declared level and whether it
        meets `required_level`. Missing org/policy/member yields
        allowed_by_policy=False with an honest reason, never a
        default-allow.
        """
        result = {"org_id": org_id, "alias": alias,
                  "required_level": required_level,
                  "role": None, "declared_level": None,
                  "allowed_by_policy": False,
                  "reason": None,
                  "informational": True,
                  "kernel_enforces": True,
                  "authorizes": False}
        e = self._policies.get(org_id)
        if e is None:
            result["reason"] = "no_policy_declared"
            return result
        role = orgs.role_of(org_id, alias)
        if role is None:
            result["reason"] = "not_a_member"
            return result
        level = e["role_levels"].get(role)
        if level is None:
            result["reason"] = "role_unmapped"
            result["role"] = role
            return result
        result["role"] = role
        result["declared_level"] = level
        result["allowed_by_policy"] = level >= required_level
        if not result["allowed_by_policy"]:
            result["reason"] = "below_policy_level"
        return result

    # ---------- mutations (operator only) ----------

    def set_policy(self, org_id: str,
                   role_levels: dict | None = None, *,
                   by: str = "operator") -> dict:
        """Declare (or replace) an org's role->level mapping.

        role_levels defaults to DEFAULT_ROLE_LEVELS; every key must be
        a known role and every value an int level 0..MAX_LEVEL."""
        if by != "operator":
            raise PermissionError("only the operator can set policy")
        if not isinstance(org_id, str) or not org_id.strip():
            raise ValueError("org_id is required")
        levels = dict(DEFAULT_ROLE_LEVELS if role_levels is None
                      else role_levels)
        if not levels:
            raise ValueError("role_levels cannot be empty")
        for role, lvl in levels.items():
            if role not in ROLES:
                raise ValueError(f"unknown role {role!r}")
            if not isinstance(lvl, int) or isinstance(lvl, bool) \
                    or not 0 <= lvl <= MAX_LEVEL:
                raise ValueError(
                    f"level for {role!r} must be an int 0.."
                    f"{MAX_LEVEL}")
        existing = self._policies.get(org_id)
        self._policies[org_id] = {
            "role_levels": levels,
            "created_by": by,
            "created_at": (existing or {}).get("created_at",
                                               time.time()),
            "updated_at": time.time()}
        self._persist()
        emit(self.op, "role_policy_set", "org", org_id, by,
             role_levels=levels)
        return self.get_policy(org_id)

    def remove_policy(self, org_id: str, *,
                      by: str = "operator") -> bool:
        if by != "operator":
            raise PermissionError("only the operator can remove")
        existed = org_id in self._policies
        self._policies.pop(org_id, None)
        if existed:
            self._persist()
            emit(self.op, "role_policy_removed", "org", org_id, by)
        return existed

    # ---------- persistence ----------

    def _check_fresh(self):
        if file_snapshot(self.path) != self._snap:
            raise RuntimeError(
                f"{type(self).__name__} changed on disk since"
                " load — reload before writing")

    def _persist(self):
        if not self.path:
            return
        with file_lock(self.path):
            self._check_fresh()
            doc = {"contract": CONTRACT, "policies": {
                o: {"role_levels": e["role_levels"],
                    "created_by": e["created_by"],
                    "created_at": e["created_at"],
                    "updated_at": e["updated_at"]}
                for o, e in self._policies.items()}}
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(doc, f, sort_keys=True)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
            fsync_dir(os.path.dirname(self.path))
            self._snap = file_snapshot(self.path)

    @classmethod
    def load(cls, path: str, op=None) -> "RolePolicyStore":
        s = cls(path, op=op)
        data = file_snapshot(path)
        if data is None:
            raise FileNotFoundError(path)
        doc = json.loads(data)
        s._snap = data
        if doc.get("contract") != CONTRACT:
            raise ValueError(
                f"role-policy store contract {doc.get('contract')!r} "
                f"!= {CONTRACT!r}")
        for oid, rec in (doc.get("policies") or {}).items():
            try:
                levels = rec.get("role_levels") or {}
                if not levels:
                    raise ValueError("empty role_levels")
                for role, lvl in levels.items():
                    if role not in ROLES:
                        raise ValueError(f"unknown role {role!r}")
                    if not isinstance(lvl, int) \
                            or isinstance(lvl, bool) \
                            or not 0 <= lvl <= MAX_LEVEL:
                        raise ValueError(f"bad level for {role!r}")
                s._policies[oid] = {
                    "role_levels": dict(levels),
                    "created_by": rec.get("created_by", "load"),
                    "created_at": rec.get("created_at", 0.0),
                    "updated_at": rec.get("updated_at", 0.0)}
            except Exception as exc:  # noqa: BLE001 — fail closed
                s.load_report.append({"org": oid,
                                      "action": "dropped",
                                      "error": str(exc)[:120]})
        return s
