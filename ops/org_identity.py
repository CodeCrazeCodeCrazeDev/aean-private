"""org-identity-v1 — organization directory and role records.

Spec: docs/35_ORG_IDENTITY_V1.md. The smallest honest piece of the
Stage-3/4 "organization identity, roles and policy" service: an
operator-maintained directory of organizations, their member aliases
with roles, and the ventures each org spans.

This is a DIRECTORY, not an enforcement layer: `role_of` reports what
was recorded; permission decisions remain kernel-side. It contacts
no one, provisions nothing, and grants no authority — `authorizes:
false` is structural in every output.
"""
from __future__ import annotations

import json
import os
import re
import time
from typing import Any

from aean.memory import file_lock, file_snapshot, fsync_dir
from .audit_emit import emit

CONTRACT = "org-identity-v1"
ROLES = ("owner", "admin", "member", "viewer")
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")


def _nonempty(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


class OrgDirectory:
    """JSON-persisted org/member/venture-role directory.

    path=None keeps records in memory; path=<file> persists the whole
    directory as JSON, re-validated on load (malformed orgs are
    dropped into `load_report`, never silently trusted).
    """

    def __init__(self, path: str | None = None, op=None):
        self.path = path
        self._snap = file_snapshot(path) if path else None
        self.op = op
        self._orgs: dict[str, dict] = {}
        self.load_report: list[dict] = []

    # ---------- queries (read-only, informational) ----------

    def get(self, org_id: str) -> dict | None:
        e = self._orgs.get(org_id)
        return None if e is None else {
            **e, "members": dict(e["members"]),
            "ventures": list(e["ventures"])}

    def list(self) -> list[dict]:
        return [self.get(o) for o in sorted(self._orgs)]

    def role_of(self, org_id: str, alias: str) -> str | None:
        """Recorded role for an alias, or None. Informational only —
        callers must still enforce via kernel permissions."""
        e = self._orgs.get(org_id)
        if e is None:
            return None
        return e["members"].get(alias)

    def orgs_for_venture(self, venture_id) -> list[str]:
        vid = str(venture_id)
        return sorted(o for o, e in self._orgs.items()
                      if vid in [str(v) for v in e["ventures"]])

    def members(self, org_id: str) -> dict[str, str]:
        e = self._orgs.get(org_id)
        return {} if e is None else dict(e["members"])

    # ---------- mutations (operator only) ----------

    def _check_org_id(self, org_id) -> str:
        if not isinstance(org_id, str) or not _ID_RE.fullmatch(org_id):
            raise ValueError("org_id must be a slug")
        return org_id

    def create_org(self, org_id: str, name: str, owner_alias: str, *,
                   by: str = "operator") -> dict:
        if by != "operator":
            raise PermissionError("only the operator can create orgs")
        self._check_org_id(org_id)
        if not _nonempty(name):
            raise ValueError("name is required")
        if not _nonempty(owner_alias):
            raise ValueError("owner_alias is required")
        if org_id in self._orgs:
            raise ValueError(f"org {org_id!r} already exists")
        self._orgs[org_id] = {
            "org_id": org_id, "name": name.strip(),
            "created_by": by, "created_at": time.time(),
            "members": {owner_alias.strip(): "owner"},
            "ventures": []}
        self._persist()
        emit(self.op, "org_created", "org", org_id, by, name=name)
        return self.get(org_id)

    def add_member(self, org_id: str, alias: str, role: str, *,
                   by: str = "operator") -> dict:
        if by != "operator":
            raise PermissionError("only the operator can add members")
        e = self._require(org_id)
        if not _nonempty(alias):
            raise ValueError("alias is required")
        if role not in ROLES:
            raise ValueError(f"role must be one of {ROLES}")
        e["members"][alias.strip()] = role
        self._persist()
        emit(self.op, "org_member_added", "org", org_id, by,
             alias=alias, role=role)
        return self.get(org_id)

    def remove_member(self, org_id: str, alias: str, *,
                      by: str = "operator") -> dict:
        if by != "operator":
            raise PermissionError("only the operator can remove members")
        e = self._require(org_id)
        if e["members"].get(alias) == "owner" and \
                sum(1 for r in e["members"].values()
                    if r == "owner") <= 1:
            raise ValueError("cannot remove the last owner")
        e["members"].pop(alias, None)
        self._persist()
        emit(self.op, "org_member_removed", "org", org_id, by,
             alias=alias)
        return self.get(org_id)

    def attach_venture(self, org_id: str, venture_id, *,
                       by: str = "operator") -> dict:
        if by != "operator":
            raise PermissionError("only the operator can attach")
        e = self._require(org_id)
        vid = str(venture_id)
        if not vid.strip():
            raise ValueError("venture_id is required")
        if vid not in [str(v) for v in e["ventures"]]:
            e["ventures"].append(venture_id)
        self._persist()
        emit(self.op, "org_venture_attached", "org", org_id, by,
             venture_id=venture_id)
        return self.get(org_id)

    def detach_venture(self, org_id: str, venture_id, *,
                       by: str = "operator") -> dict:
        if by != "operator":
            raise PermissionError("only the operator can detach")
        e = self._require(org_id)
        e["ventures"] = [v for v in e["ventures"]
                         if str(v) != str(venture_id)]
        self._persist()
        emit(self.op, "org_venture_detached", "org", org_id, by,
             venture_id=venture_id)
        return self.get(org_id)

    # ---------- internals ----------

    def _require(self, org_id: str) -> dict:
        e = self._orgs.get(org_id)
        if e is None:
            raise KeyError(f"unknown org {org_id!r}")
        return e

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
            doc = {"contract": CONTRACT,
                   "orgs": {o: {"name": e["name"],
                                "created_by": e["created_by"],
                                "created_at": e["created_at"],
                                "members": e["members"],
                                "ventures": e["ventures"]}
                            for o, e in self._orgs.items()}}
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(doc, f, sort_keys=True)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
            fsync_dir(os.path.dirname(self.path))
            self._snap = file_snapshot(self.path)

    @classmethod
    def load(cls, path: str, op=None) -> "OrgDirectory":
        d = cls(path, op=op)
        data = file_snapshot(path)
        if data is None:
            raise FileNotFoundError(path)
        doc = json.loads(data)
        d._snap = data
        if doc.get("contract") != CONTRACT:
            raise ValueError(
                f"org store contract {doc.get('contract')!r} != "
                f"{CONTRACT!r}")
        for oid, rec in (doc.get("orgs") or {}).items():
            try:
                if not _ID_RE.fullmatch(oid):
                    raise ValueError("bad org_id")
                members = rec.get("members") or {}
                if not all(isinstance(k, str) and _nonempty(k)
                           and v in ROLES
                           for k, v in members.items()):
                    raise ValueError("bad members")
                ventures = rec.get("ventures") or []
                if not isinstance(ventures, list):
                    raise ValueError("bad ventures")
                d._orgs[oid] = {
                    "org_id": oid, "name": rec.get("name", ""),
                    "created_by": rec.get("created_by", "load"),
                    "created_at": rec.get("created_at", 0.0),
                    "members": dict(members),
                    "ventures": list(ventures)}
            except Exception as exc:  # noqa: BLE001 — fail closed
                d.load_report.append({"org": oid,
                                      "action": "dropped",
                                      "error": str(exc)[:120]})
        return d
