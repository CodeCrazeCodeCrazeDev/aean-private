"""Evidence Claim store — claim-graph-v1 (21 §4.3).

The shared claim contract: every piece of evidence a package, work
order or experiment relies on is a claim with a lifecycle —

    reported -> verified | contradicted | unresolved
    unresolved -> verified | contradicted
    verified|contradicted|unresolved -> expired | superseded |
                                              retracted | deleted

Corrections are NEW claims that name their antecedent via `supersedes`;
they never rewrite history. A claim reaching expired / superseded /
retracted / deleted / contradicted INVALIDATES every registered
dependent — "conclusions depending on a superseded, retracted or
deleted claim become stale and cannot authorize work" (21 §4.3).

Persistence is a JSON document re-validated on load; an invalid claim
fails closed to 'retracted' (invalidating), never silently trusted.
"""
from __future__ import annotations

import json
import os
import re
import time

from aean.memory import file_lock, file_snapshot, fsync_dir
from .audit_emit import emit
from .kernel import PROVENANCE

CONTRACT = "claim-graph-v1"
STATUSES = ("reported", "verified", "contradicted", "unresolved",
            "expired", "superseded", "retracted", "deleted")
TRANSITIONS = {
    "reported": ("verified", "contradicted", "unresolved",
                 "retracted", "deleted"),
    "unresolved": ("verified", "contradicted", "retracted", "deleted"),
    "verified": ("expired", "superseded", "retracted", "deleted"),
    "contradicted": ("superseded", "retracted", "deleted"),
    "expired": (),
    "superseded": (),
    "retracted": (),
    "deleted": (),
}
# States that invalidate dependents: stale, conflicting or gone —
# none of them can authorize work (21 §4.3).
INVALIDATING = ("expired", "superseded", "retracted", "deleted",
                "contradicted")
DEPENDENCY_OWNERS = ("package", "work_order", "experiment", "report")

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._:@-]*$")


def _nonempty(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


class ClaimStore:
    """Versioned, append-only claim ledger with a dependency index.

    path=None keeps claims in memory; path=<file> persists the whole
    graph as JSON. Claims are immutable once registered — corrections
    arrive as new claims naming `supersedes`.
    """

    def __init__(self, path: str | None = None, op=None):
        self.path = path
        self._snap = file_snapshot(path) if path else None
        self.op = op
        self._claims: dict[str, dict] = {}
        self._deps: dict[tuple[str, str], set[str]] = {}
        self.load_report: list[dict] = []

    # ---------- claims ----------

    def register_claim(self, claim: dict, *,
                       by: str = "operator") -> dict:
        """Store a claim at status 'reported'. claim_id is immutable;
        a correction is a new claim, never an edit."""
        if by != "operator":
            raise PermissionError("only the operator can register")
        cid = claim.get("claim_id")
        if not isinstance(cid, str) or not _ID_RE.fullmatch(cid):
            raise ValueError("claim_id must be a slug")
        if cid in self._claims:
            raise ValueError(
                f"claim {cid!r} already registered — corrections are "
                "new claims, not edits")
        if not _nonempty(claim.get("subject")) or \
                not _nonempty(claim.get("value")):
            raise ValueError("subject and value are required")
        if claim.get("provenance") not in PROVENANCE:
            raise ValueError(
                f"provenance must be one of {PROVENANCE}")
        rec = {"claim_id": cid, "subject": claim["subject"],
               "value": claim["value"],
               "units": claim.get("units"),
               "period": claim.get("period"),
               "source_id": claim.get("source_id"),
               "event_time": claim.get("event_time"),
               "retrieval_time": claim.get("retrieval_time"),
               "venture_id": claim.get("venture_id"),
               "provenance": claim["provenance"],
               "verification_status":
               claim.get("verification_status"),
               "valid_until": claim.get("valid_until"),
               "supersedes": claim.get("supersedes"),
               "depends_on": list(claim.get("depends_on") or []),
               "access_policy": claim.get("access_policy"),
               "status": "reported",
               "history": [{"ts": time.time(), "by": by,
                            "from": None, "to": "reported",
                            "note": "", "data": None}],
               "created_at": time.time()}
        self._claims[cid] = rec
        self._persist()
        emit(self.op, "claim_registered", "claim", cid, by,
             subject=rec["subject"], provenance=rec["provenance"])
        return rec

    def get(self, claim_id: str) -> dict | None:
        return self._claims.get(claim_id)

    def transition_claim(self, claim_id: str, to_status: str, *,
                         by: str = "operator", note: str = "",
                         data: dict | None = None) -> dict:
        """Move a claim along its lifecycle. 'superseded' is reached
        through correct() so the replacement is always named."""
        if by != "operator":
            raise PermissionError("only the operator can transition")
        if to_status not in STATUSES:
            raise ValueError(f"unknown status {to_status!r}")
        c = self._claims.get(claim_id)
        if c is None:
            raise KeyError(f"unknown claim {claim_id!r}")
        cur = c["status"]
        if to_status not in TRANSITIONS[cur]:
            raise ValueError(
                f"illegal claim transition {cur} -> {to_status} for "
                f"{claim_id}")
        if to_status == "superseded":
            raise ValueError(
                "use correct() — a superseded claim must name its "
                "replacement")
        c["status"] = to_status
        c["history"].append({"ts": time.time(), "by": by,
                             "from": cur, "to": to_status,
                             "note": note, "data": data})
        self._persist()
        emit(self.op, "claim_transition", "claim", claim_id, by,
             frm=cur, to=to_status, note=note)
        return c

    def correct(self, claim_id: str, correction: dict, *,
                by: str = "operator") -> dict:
        """Register a NEW claim that supersedes claim_id, then mark the
        old one superseded. The correction never rewrites history."""
        if by != "operator":
            raise PermissionError("only the operator can correct")
        old = self._claims.get(claim_id)
        if old is None:
            raise KeyError(f"unknown claim {claim_id!r}")
        new_claim = dict(correction)
        new_claim["supersedes"] = claim_id
        new_claim.pop("claim_id", None)
        n = len(old["history"]) + 1
        while f"{claim_id}-c{n}" in self._claims:
            n += 1
        new_claim["claim_id"] = f"{claim_id}-c{n}"
        rec = self.register_claim(new_claim, by=by)
        cur = old["status"]
        old["status"] = "superseded"
        old["history"].append({"ts": time.time(), "by": by,
                               "from": cur, "to": "superseded",
                               "note": f"corrected by {rec['claim_id']}",
                               "data": {"replacement": rec["claim_id"]}})
        self._persist()
        emit(self.op, "claim_corrected", "claim", claim_id, by,
             replacement=rec["claim_id"])
        return rec

    # ---------- dependency index ----------

    def add_dependency(self, owner_kind: str, owner_id: str,
                       claim_id: str) -> None:
        """Register that owner (package/work_order/...) relies on
        claim_id. Re-adding is idempotent."""
        if owner_kind not in DEPENDENCY_OWNERS:
            raise ValueError(
                f"owner_kind must be one of {DEPENDENCY_OWNERS}")
        if not _nonempty(owner_id):
            raise ValueError("owner_id required")
        if claim_id not in self._claims:
            raise KeyError(f"unknown claim {claim_id!r}")
        self._deps.setdefault((owner_kind, owner_id), set()).add(
            claim_id)
        self._persist()

    def dependents_of(self, claim_id: str) -> list[dict]:
        """Every registered owner relying on this claim — the invalidation
        blast radius when it turns stale."""
        out = []
        for (kind, oid), cids in self._deps.items():
            if claim_id in cids:
                out.append({"owner_kind": kind, "owner_id": oid})
        return out

    def stale_claims(self, owner_kind: str,
                     owner_id: str) -> list[dict]:
        """This owner's dependencies that can no longer authorize work:
        invalidating status, or a missing claim (cannot verify
        freshness — fail closed)."""
        out = []
        for cid in sorted(self._deps.get((owner_kind, owner_id), ())):
            c = self._claims.get(cid)
            status = c["status"] if c else "missing"
            if status in INVALIDATING or c is None:
                out.append({"claim_id": cid, "status": status})
        return out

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
            doc = {"contract": CONTRACT,
                   "claims": self._claims,
                   "dependencies": {f"{k[0]}|{k[1]}": sorted(v)
                                    for k, v in self._deps.items()}}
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
            raise ValueError("store has no path")
        self._persist()

    @classmethod
    def load(cls, path: str, op=None) -> "ClaimStore":
        store = cls(path, op=op)
        data = file_snapshot(path)
        if data is None:
            raise FileNotFoundError(path)
        doc = json.loads(data)
        store._snap = data
        if doc.get("contract") != CONTRACT:
            raise ValueError(
                f"store contract {doc.get('contract')!r} != "
                f"{CONTRACT!r}")
        for cid, rec in (doc.get("claims") or {}).items():
            status = rec.get("status", "reported")
            entry = dict(rec)
            entry["status"] = status if status in STATUSES \
                else "reported"
            bad = (entry["status"] != status or
                   rec.get("provenance") not in PROVENANCE or
                   not _nonempty(rec.get("subject")) or
                   not _nonempty(rec.get("value")))
            if bad:
                entry["status"] = "retracted"
                entry.setdefault("history", []).append({
                    "ts": time.time(), "by": "catalog-load",
                    "from": status, "to": "retracted",
                    "note": "claim re-validation failed on load",
                    "data": None})
                store.load_report.append(
                    {"claim": cid, "action": "forced_retracted"})
            store._claims[cid] = entry
        for key, cids in (doc.get("dependencies") or {}).items():
            kind, _, oid = key.partition("|")
            if kind in DEPENDENCY_OWNERS:
                store._deps[(kind, oid)] = set(cids)
        return store
