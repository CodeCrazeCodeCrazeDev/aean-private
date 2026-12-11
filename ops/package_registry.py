"""Outcome Package registry — package-registry-v1.

Spec: docs/PACKAGE_WORK_ORDER_V1.md. Persists and versions the package
declarations validated by ops/outcome_package.py, and walks them through
the 21 §4.1 listing lifecycle. It tracks commercial state only: it
moves no money, contacts no one, and grants no authority —
eligibility is review-readiness, never permission.
"""
from __future__ import annotations

import json
import os
import re
import time

from aean.memory import file_lock, file_snapshot, fsync_dir
from .audit_emit import emit
from .outcome_package import (package_eligibility,
                              validate_outcome_package)

_SUBJECT_SLUG = re.compile(r"[^a-z0-9]+")

CONTRACT = "package-registry-v1"
STATES = ("draft", "structurally_valid", "evidence_qualified",
          "operator_review", "listed", "paused", "suspended", "retired")
TRANSITIONS = {
    "draft": ("structurally_valid", "retired"),
    "structurally_valid": ("evidence_qualified",),
    "evidence_qualified": ("operator_review",),
    "operator_review": ("listed",),
    "listed": ("paused", "suspended", "retired"),
    "paused": ("listed", "retired"),
    "suspended": ("listed", "retired"),
    "retired": (),
}
SHELF_STATES = ("listed", "paused", "suspended")

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")


class PackageRegistry:
    """Versioned catalog of Outcome Package declarations.

    path=None keeps the catalog in memory; path=<file> persists it as
    a JSON document re-validated on every load — an invalid package is
    demoted to 'draft' (fail-closed), never silently left listed.
    """

    def __init__(self, path: str | None = None, claims=None,
                 op=None):
        self.path = path
        self._snap = file_snapshot(path) if path else None
        self.claims = claims
        self.op = op
        self._catalog: dict[str, dict[int, dict]] = {}
        self.load_report: list[dict] = []

    # ---------- addressing ----------

    @staticmethod
    def _check_addressable(package: dict):
        pid, ver = package.get("package_id"), package.get("version")
        if not isinstance(pid, str) or not _ID_RE.fullmatch(pid):
            raise ValueError("package_id must be a slug")
        if not isinstance(ver, int) or isinstance(ver, bool) or ver < 1:
            raise ValueError("version must be an int >= 1")
        return pid, ver

    def _entry(self, package_id: str, version: int | None) -> dict:
        vers = self._catalog.get(package_id)
        if not vers:
            raise KeyError(f"unknown package {package_id!r}")
        v = max(vers) if version is None else version
        if v not in vers:
            raise KeyError(f"package {package_id!r} has no v{v}")
        return vers[v]

    def get(self, package_id: str,
            version: int | None = None) -> dict | None:
        try:
            e = self._entry(package_id, version)
        except KeyError:
            return None
        return {**e["package"], "state": e["state"],
                "history": list(e["history"])}

    def list(self, state: str | None = None) -> list[dict]:
        out = []
        for pid in sorted(self._catalog):
            for v in sorted(self._catalog[pid]):
                e = self.get(pid, v)
                if state is None or e["state"] == state:
                    out.append(e)
        return out

    def purchasable(self, package_id: str,
                    version: int | None = None) -> dict | None:
        """The listed record a work order may pin — highest listed
        version unless one is named explicitly."""
        if version is not None:
            e = self.get(package_id, version)
            if e is None or e["state"] != "listed":
                return None
            # stale claims cannot authorize work — the versioned path
            # must honor 21 §4.3 exactly like the unversioned pick
            if self._fresh(package_id, version) is False:
                return None
            return e
        cands = [e for e in self.list("listed")
                 if e["package_id"] == package_id]
        pick = max(cands, key=lambda e: e["version"]) if cands else None
        if pick is not None and self._fresh(package_id,
                                            pick["version"]) is False:
            return None
        return pick

    @staticmethod
    def _owner_id(package_id: str, version: int) -> str:
        return f"{package_id}@v{version}"

    def _fresh(self, package_id: str, version: int) -> bool | None:
        """None when no claim store is bound (freshness unknowable —
        legacy behavior); otherwise True iff no dependency is
        invalidated (21 §4.3: stale claims cannot authorize work)."""
        if self.claims is None:
            return None
        return not self.claims.stale_claims(
            "package", self._owner_id(package_id, version))

    def staleness(self, package_id: str,
                  version: int | None = None) -> dict:
        """Invalidated evidence dependencies for one package version —
        the reason a listed package stopped being purchasable."""
        e = self._entry(package_id, version)
        oid = self._owner_id(package_id, e["package"]["version"])
        if self.claims is None:
            return {"owner_id": oid, "bound": False, "stale": []}
        stale = self.claims.stale_claims("package", oid)
        return {"owner_id": oid, "bound": True, "stale": stale,
                "fresh": not stale}

    # ---------- lifecycle ----------

    def register(self, package: dict, *, by: str = "operator") -> dict:
        """Store a declaration verbatim at state 'draft'. Structural
        validation happens at the structurally_valid transition."""
        if by != "operator":
            raise PermissionError("only the operator can register")
        pid, ver = self._check_addressable(package)
        vers = self._catalog.setdefault(pid, {})
        if ver in vers:
            raise ValueError(
                f"{pid} v{ver} already registered — versions are "
                "immutable; register a new version instead")
        if vers and ver <= max(vers):
            raise ValueError(
                f"{pid} v{ver} is not newer than v{max(vers)} — "
                "versions must increase")
        rec = {"package": dict(package), "state": "draft",
               "history": [{"ts": time.time(), "by": by, "from": None,
                            "to": "draft", "note": "", "data": None}]}
        vers[ver] = rec
        self._persist()
        emit(self.op, "package_registered", "package",
             f"{pid}@v{ver}", by, package_id=pid, version=ver)
        return self.get(pid, ver)

    def transition(self, package_id: str, to_state: str,
                   version: int | None = None, *, by: str = "operator",
                   evidence_by_subject: dict | None = None,
                   note: str = "") -> dict:
        """Move one version along the 21 §4.1 lifecycle. Gates:
        structurally_valid -> validate_outcome_package;
        evidence_qualified -> package_eligibility must return eligible.
        Only 'listed' is purchasable — see purchasable()."""
        if by != "operator":
            raise PermissionError("only the operator can transition")
        if to_state not in STATES:
            raise ValueError(f"unknown state {to_state!r}")
        e = self._entry(package_id, version)
        cur = e["state"]
        if to_state not in TRANSITIONS[cur]:
            raise ValueError(
                f"illegal transition {cur} -> {to_state} for "
                f"{package_id}")
        data = None
        if to_state == "structurally_valid":
            res = validate_outcome_package(e["package"])
            if not res["valid"]:
                raise ValueError(
                    f"package contract invalid: "
                    f"{', '.join(res['errors'])}")
        if to_state == "evidence_qualified":
            if evidence_by_subject is None:
                raise ValueError(
                    "evidence_by_subject required — eligibility is "
                    "checked against supplied evidence, never assumed")
            res = package_eligibility(e["package"], evidence_by_subject)
            if not res["eligible"]:
                raise ValueError(
                    "evidence incomplete: unresolved subjects "
                    f"{res['unresolved_subjects']}")
            data = {"checks": len(res["evidence_checks"]),
                    "unresolved_subjects": [],
                    "authority_granted": res["authority_granted"]}
            if self.claims is not None:
                data["claims"] = self._register_evidence_claims(
                    package_id, e["package"]["version"],
                    evidence_by_subject)
        e["state"] = to_state
        e["history"].append({"ts": time.time(), "by": by, "from": cur,
                             "to": to_state, "note": note, "data": data})
        self._persist()
        emit(self.op, "package_transition", "package",
             f"{package_id}@v{e['package']['version']}", by,
             frm=cur, to=to_state, note=note)
        return self.get(package_id, e["package"]["version"])

    def _register_evidence_claims(self, package_id: str, version: int,
                                  evidence_by_subject: dict) -> int:
        """Each supplied evidence document becomes a 'reported_by_source'
        claim and a package dependency — the invalidation graph 21 §4.3
        requires. claim_id is version-scoped so a corrected re-list
        under a new version never collides with the old claims."""
        oid = self._owner_id(package_id, version)
        n = 0
        for subject, docs in evidence_by_subject.items():
            slug = _SUBJECT_SLUG.sub("_", subject.lower()).strip("_")
            for doc_key, text in (docs or {}).items():
                cid = (f"{package_id}@v{version}:{slug}:"
                       f"{_SUBJECT_SLUG.sub('_', str(doc_key).lower())}")
                if self.claims.get(cid) is None:
                    self.claims.register_claim({
                        "claim_id": cid, "subject": subject,
                        "value": str(text)[:2000],
                        "source_id": str(doc_key),
                        "provenance": "reported_by_source"})
                self.claims.add_dependency("package", oid, cid)
                n += 1
        return n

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
                pid: {"versions": {str(v): rec for v, rec in vers.items()}}
                for pid, vers in self._catalog.items()}}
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
    def load(cls, path: str, claims=None, op=None
             ) -> "PackageRegistry":
        reg = cls(path, claims=claims, op=op)
        data = file_snapshot(path)
        if data is None:
            raise FileNotFoundError(path)
        doc = json.loads(data)
        reg._snap = data
        if doc.get("contract") != CONTRACT:
            raise ValueError(
                f"catalog contract {doc.get('contract')!r} != "
                f"{CONTRACT!r}")
        for pid, blob in (doc.get("catalog") or {}).items():
            for vs, rec in (blob.get("versions") or {}).items():
                try:
                    ver = int(vs)
                except (TypeError, ValueError):
                    reg.load_report.append(
                        {"package": pid, "version": vs,
                         "action": "skipped_bad_version_key"})
                    continue
                package = rec.get("package") or {}
                state = rec.get("state", "draft")
                entry = {"package": package,
                         "state": state if state in STATES else "draft",
                         "history": list(rec.get("history") or [])}
                res = validate_outcome_package(package)
                if not res["valid"]:
                    entry["state"] = "draft"
                    entry["history"].append({
                        "ts": time.time(), "by": "catalog-load",
                        "from": state, "to": "draft",
                        "note": "contract re-validation failed on "
                                f"load: {', '.join(res['errors'])}",
                        "data": None})
                    reg.load_report.append({
                        "package": pid, "version": ver,
                        "action": "demoted_to_draft",
                        "errors": res["errors"]})
                reg._catalog.setdefault(pid, {})[ver] = entry
        return reg
