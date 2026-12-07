"""Skill registry — skill-contract-v1.

Versioned catalog of reusable entrepreneurial skills (AEAN-SKILLS).
A skill is a DECLARATION: domain, task, I/O contract, procedure
reference, tool permissions, evidence requirements, verification
method, regression tests, provenance. The registry tracks the
lifecycle from the goal directive:

  discovered -> extracted -> normalized -> verified -> registered
             -> tested -> ranked -> consolidated -> promoted
             -> revoked | deprecated (terminal)

Only ``promoted`` versions are usable. ``revoked`` is reachable from
any non-terminal state and immediately removes the version from the
usable set — a skill that influenced output was never evidence it
helped, so revocation is cheap and first-class. Versions are
immutable; a revised skill registers at a higher version and may
deprecate its predecessor.

The registry grants NOTHING. ``usable()`` reports what a call would
need; actual tool execution stays behind the kernel. Audit events
emit through ops.audit_emit when bound to an Operator.
"""

from __future__ import annotations

import json
import os
import re
import time
from typing import Any

from aean.memory import file_lock, file_snapshot, fsync_dir
from .audit_emit import emit

CONTRACT = "skill-contract-v1"
STATES = ("discovered", "extracted", "normalized", "verified",
          "registered", "tested", "ranked", "consolidated",
          "promoted", "revoked", "deprecated")
TERMINAL = ("revoked", "deprecated")
USABLE = ("promoted",)

# Ordered lifecycle per the goal. rank/consolidate are optional
# states; everything else on the path is a mandatory gate — every
# mandatory predecessor must be reached before a later state.
_OPTIONAL = ("ranked", "consolidated")
_MANDATORY = ("discovered", "extracted", "normalized", "verified",
              "registered", "tested", "promoted")
_PATH_RANK = {s: i for i, s in enumerate(
    ("discovered", "extracted", "normalized", "verified",
     "registered", "tested", "ranked", "consolidated", "promoted"))}


def _predecessors(state: str) -> list:
    rank = _PATH_RANK.get(state, -1)
    return [s for s in _MANDATORY if _PATH_RANK[s] < rank]

REQUIRED_FIELDS = (
    "skill_id", "version", "domain", "task", "preconditions",
    "inputs", "outputs", "procedure", "tool_permissions",
    "evidence_requirements", "known_limitations",
    "verification_method", "regression_tests", "provenance",
)
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")


def validate_skill(spec: Any) -> dict:
    """Contract check. Returns {"valid": bool, "errors": [...]} —
    never raises on bad input."""
    if not isinstance(spec, dict):
        return {"valid": False, "errors": ["spec_not_a_mapping"]}
    errors = []
    if spec.get("contract") != CONTRACT:
        errors.append("contract_mismatch")
    sid = spec.get("skill_id")
    if not isinstance(sid, str) or not _ID_RE.fullmatch(sid):
        errors.append("invalid_skill_id")
    ver = spec.get("version")
    if not isinstance(ver, int) or isinstance(ver, bool) or ver < 1:
        errors.append("invalid_version")
    for field in REQUIRED_FIELDS:
        v = spec.get(field)
        if v is None or (isinstance(v, (str, list, dict)) and not v):
            errors.append(f"missing_or_empty:{field}")
    proc = spec.get("procedure")
    if isinstance(proc, dict):
        impl = proc.get("impl")
        if not isinstance(impl, str) or ":" not in impl:
            errors.append("procedure.impl must be 'module:function'")
        steps = proc.get("steps")
        if not isinstance(steps, list) or not steps:
            errors.append("procedure.steps must be a non-empty list")
    elif proc is not None:
        errors.append("procedure_not_a_mapping")
    perms = spec.get("tool_permissions")
    if isinstance(perms, list) and not all(
            isinstance(t, str) and t for t in perms):
        errors.append("tool_permissions must be tool names")
    tests = spec.get("regression_tests")
    if isinstance(tests, list) and not all(
            isinstance(t, str) and t for t in tests):
        errors.append("regression_tests must be test ids")
    prov = spec.get("provenance")
    if isinstance(prov, dict) and not (
            isinstance(prov.get("source"), str)
            and prov.get("source")):
        errors.append("provenance.source required")
    return {"valid": not errors, "errors": errors}


class SkillRegistry:
    """path=None keeps the catalog in memory; path=<file> persists a
    JSON document re-validated on every load — an invalid entry is
    quarantined to 'revoked' on load, never silently usable."""

    def __init__(self, path: str | None = None, op=None):
        self.path = path
        self._snap = file_snapshot(path) if path else None
        self.op = op
        self._catalog: dict[str, dict[int, dict]] = {}
        self.load_report: list[dict] = []

    # ---------- addressing ----------
    @staticmethod
    def _check_addressable(spec):
        sid, ver = spec.get("skill_id"), spec.get("version")
        if not isinstance(sid, str) or not _ID_RE.fullmatch(sid):
            raise ValueError("skill_id must be a slug")
        if not isinstance(ver, int) or isinstance(ver, bool) \
                or ver < 1:
            raise ValueError("version must be an int >= 1")
        return sid, ver

    def _entry(self, skill_id: str, version: int | None) -> dict:
        vers = self._catalog.get(skill_id)
        if not vers:
            raise KeyError(f"unknown skill {skill_id!r}")
        v = max(vers) if version is None else version
        if v not in vers:
            raise KeyError(f"skill {skill_id!r} has no v{v}")
        return vers[v]

    def get(self, skill_id: str,
            version: int | None = None) -> dict | None:
        try:
            e = self._entry(skill_id, version)
        except KeyError:
            return None
        return {**e["spec"], "state": e["state"],
                "history": list(e["history"])}

    def list(self, state: str | None = None) -> list[dict]:
        out = []
        for sid in sorted(self._catalog):
            for v in sorted(self._catalog[sid]):
                e = self.get(sid, v)
                if state is None or e["state"] == state:
                    out.append(e)
        return out

    def active(self, skill_id: str) -> dict | None:
        """Newest usable (promoted, not revoked/deprecated) version —
        or None if every version is unusable."""
        vers = self._catalog.get(skill_id) or {}
        for v in sorted(vers, reverse=True):
            if vers[v]["state"] in USABLE:
                return self.get(skill_id, v)
        return None

    # ---------- lifecycle ----------
    def register(self, spec: dict, *, by: str = "operator") -> dict:
        """Store a declaration at state 'discovered' (provenance
        recorded; full validation runs at the 'verified' gate)."""
        if by != "operator":
            raise PermissionError("only the operator can register")
        sid, ver = self._check_addressable(spec)
        vers = self._catalog.setdefault(sid, {})
        if ver in vers:
            raise ValueError(
                f"{sid} v{ver} already registered — versions are "
                "immutable; register a new version instead")
        if vers and ver <= max(vers):
            raise ValueError(
                f"{sid} v{ver} is not newer than v{max(vers)} — "
                "versions must increase")
        vers[ver] = {"spec": dict(spec), "state": "discovered",
                     "history": [{"ts": time.time(), "by": by,
                                  "from": None, "to": "discovered",
                                  "note": ""}]}
        self._persist()
        emit(self.op, "skill_registered", "skill",
             f"{sid}@v{ver}", by, skill_id=sid, version=ver)
        return self.get(sid, ver)

    def transition(self, skill_id: str, to_state: str,
                   version: int | None = None, *,
                   by: str = "operator", note: str = "") -> dict:
        """Move one version along the lifecycle. Forward moves must
        follow the declared order (rank/consolidate skippable);
        'verified' runs the full contract check; 'revoked' and
        'deprecated' are terminal and reachable from anywhere."""
        if by != "operator":
            raise PermissionError("only the operator can transition")
        if to_state not in STATES:
            raise ValueError(f"unknown state {to_state!r}")
        e = self._entry(skill_id, version)
        cur = e["state"]
        if cur in TERMINAL:
            raise ValueError(f"{skill_id} is {cur} (terminal)")
        if to_state in ("revoked", "deprecated"):
            pass  # always allowed pre-terminal
        else:
            if to_state not in _PATH_RANK:
                raise ValueError(f"cannot transition to {to_state}")
            if _PATH_RANK[to_state] <= _PATH_RANK.get(cur, -1):
                raise ValueError(
                    f"illegal transition {cur} -> {to_state} for "
                    f"{skill_id}: lifecycle only moves forward")
            reached = {h["to"] for h in e["history"]} | {cur}
            missing = [g for g in _predecessors(to_state)
                       if g not in reached]
            if missing:
                raise ValueError(
                    f"{to_state} requires {missing[0]} first "
                    f"(reached: {sorted(reached)})")
            if to_state == "verified":
                res = validate_skill(e["spec"])
                if not res["valid"]:
                    raise ValueError(
                        f"contract invalid: "
                        f"{', '.join(res['errors'])}")
        e["state"] = to_state
        e["history"].append({"ts": time.time(), "by": by,
                             "from": cur, "to": to_state,
                             "note": note})
        self._persist()
        emit(self.op, "skill_transition", "skill",
             f"{skill_id}@v{e['spec']['version']}", by,
             frm=cur, to=to_state, note=note)
        return self.get(skill_id, e["spec"]["version"])

    def revoke(self, skill_id: str, version: int | None = None, *,
           by: str = "operator", note: str = "") -> dict:
        return self.transition(skill_id, "revoked", version,
                               by=by, note=note or "revoked")

    # ---------- usability gate (declaration layer only) ----------
    def usable(self, skill_id: str,
               version: int | None = None) -> dict:
        """What a call through this skill would need. A skill is
        usable only when promoted; tool_permissions stay declared —
        the kernel re-checks at execution."""
        e = self.get(skill_id, version)
        if e is None:
            return {"skill": skill_id, "usable": False,
                    "reasons": ["unknown_skill"]}
        reasons = []
        if e["state"] not in USABLE:
            reasons.append(f"not_promoted:{e['state']}")
        if not e.get("verification_method"):
            reasons.append("no_verification_method")
        if not e.get("regression_tests"):
            reasons.append("no_regression_tests")
        return {"skill": f"{skill_id}@v{e['version']}",
                "state": e["state"],
                "usable": not reasons, "reasons": reasons,
                "tool_permissions": list(
                    e.get("tool_permissions") or []),
                "authorizes": False}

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
            doc = {"contract": CONTRACT, "catalog": {
                sid: {"versions": {str(v): rec for v, rec in vers.items()}}
                for sid, vers in self._catalog.items()}}
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(doc, f, sort_keys=True, indent=1)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
            fsync_dir(os.path.dirname(self.path))
            self._snap = file_snapshot(self.path)

    def save(self):
        if not self.path:
            raise ValueError("registry has no catalog path")
        self._persist()

    @classmethod
    def load(cls, path: str, op=None) -> "SkillRegistry":
        reg = cls(path, op=op)
        data = file_snapshot(path)
        if data is None:
            raise FileNotFoundError(path)
        doc = json.loads(data)
        reg._snap = data
        if doc.get("contract") != CONTRACT:
            raise ValueError(
                f"catalog contract {doc.get('contract')!r} != "
                f"{CONTRACT!r}")
        for sid, blob in (doc.get("catalog") or {}).items():
            for vs, rec in (blob.get("versions") or {}).items():
                try:
                    ver = int(vs)
                except ValueError:
                    reg.load_report.append(
                        {"skill_id": sid, "version": vs,
                         "disposition": "skipped_bad_version_key"})
                    continue
                spec = rec.get("spec") or {}
                state = rec.get("state")
                if state not in STATES or \
                        spec.get("skill_id") != sid or \
                        spec.get("version") != ver or \
                        not validate_skill(spec)["valid"]:
                    # fail closed: keep the row visible but unusable
                    state = "revoked"
                    reg.load_report.append(
                        {"skill_id": sid, "version": ver,
                         "disposition": "quarantined_invalid_on_load"})
                reg._catalog.setdefault(sid, {})[ver] = {
                    "spec": spec, "state": state,
                    "history": list(rec.get("history") or [])}
        return reg
