"""Manual outcome records — manual-outcome-v1 (21 §11 Stage 2).

Stage 2 is "one manually operated outcome": select a low-risk package,
obtain explicit customer consent, deliver manually at zero external
spend, and compare baseline vs result incl. owner time, complaints and
delayed outcomes — with rejection, correction, deletion and reopening
supported.

This module is the RECORD layer for that workflow. It never contacts
anyone, never spends, and never marks an outcome verified — the
operator supplies the real consent, the real delivery artifact and the
real measured result; the store validates shape, links records to the
work order, and emits the settlement_candidate()-compatible outcome
dict. An outcome recorded here is only as real as its evidence_ids.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time

from aean.memory import file_lock, file_snapshot, fsync_dir
from .audit_emit import emit

CONTRACT = "manual-outcome-v1"
KINDS = ("consent", "delivery", "outcome", "reopen")
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")


def _nonempty(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _nonneg(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) \
        and v >= 0


class ManualOutcomeStore:
    """Append-only JSON store of Stage-2 records, linked to work
    orders. path=None keeps records in memory."""

    def __init__(self, path: str | None = None,
                 work_orders=None, op=None):
        self.path = path
        self._snap = file_snapshot(path) if path else None
        self.work_orders = work_orders
        self.op = op
        self._records: dict[str, dict] = {}

    # ---------- helpers ----------

    def _wo(self, work_order_id: str) -> dict:
        if self.work_orders is None:
            raise ValueError("no WorkOrderRegistry bound")
        wo = self.work_orders.get(work_order_id)
        if wo is None:
            raise KeyError(f"unknown work order {work_order_id!r}")
        return wo

    def _add(self, kind: str, work_order_id: str, fields: dict,
             by: str) -> dict:
        if by != "operator":
            raise PermissionError("only the operator can record")
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}")
        if not _ID_RE.fullmatch(work_order_id or ""):
            raise ValueError("work_order_id must be a slug")
        rid = "mo-" + hashlib.sha256(
            f"{kind}|{work_order_id}|{time.time_ns()}|{by}"
            .encode()).hexdigest()[:16]
        rec = {"record_id": rid, "kind": kind,
               "work_order_id": work_order_id, "by": by,
               "created_at": time.time(), **fields}
        self._records[rid] = rec
        self._persist()
        emit(self.op, f"manual_outcome_{kind}", "manual_outcome",
             rid, by, work_order_id=work_order_id,
             **{k: v for k, v in fields.items()
                if k in ("customer", "scope", "method",
                         "delivered_by", "artifact_ref",
                         "owner_minutes", "cost", "reason",
                         "state_at_request", "settlement_ready")})
        return rec

    def list(self, work_order_id: str | None = None,
             kind: str | None = None) -> list[dict]:
        out = [r for r in self._records.values()
               if (work_order_id is None
                   or r["work_order_id"] == work_order_id)
               and (kind is None or r["kind"] == kind)]
        return sorted(out, key=lambda r: r["created_at"])

    # ---------- the four record kinds ----------

    def record_consent(self, work_order_id: str, *, customer: str,
                       scope: str, method: str,
                       evidence_ref: str | None = None,
                       granted_at: str | None = None,
                       by: str = "operator") -> dict:
        """Explicit customer consent. customer/scope/method required;
        aliases and evidence references only — never raw PII."""
        self._wo(work_order_id)
        for name, val in (("customer", customer), ("scope", scope),
                          ("method", method)):
            if not _nonempty(val):
                raise ValueError(f"{name} is required")
        return self._add("consent", work_order_id,
                         {"customer": customer, "scope": scope,
                          "method": method,
                          "evidence_ref": evidence_ref,
                          "granted_at": granted_at or
                          time.strftime("%Y-%m-%d")}, by)

    def record_delivery(self, work_order_id: str, *,
                        delivered_by: str, artifact_ref: str,
                        owner_minutes: float = 0.0, cost: float = 0.0,
                        notes: str = "", by: str = "operator"
                        ) -> dict:
        """The manual delivery itself — zero external spend by
        construction; owner_minutes and any cost are recorded
        honestly, not assumed zero."""
        wo = self._wo(work_order_id)
        if wo["state"] not in ("executing", "review"):
            raise ValueError(
                f"delivery requires work order in executing/review, "
                f"found {wo['state']}")
        if not _nonempty(delivered_by) or not _nonempty(artifact_ref):
            raise ValueError("delivered_by and artifact_ref required")
        if not _nonneg(owner_minutes) or not _nonneg(cost):
            raise ValueError("owner_minutes and cost must be "
                             "nonnegative")
        return self._add("delivery", work_order_id,
                         {"delivered_by": delivered_by,
                          "artifact_ref": artifact_ref,
                          "owner_minutes": owner_minutes,
                          "cost": cost, "notes": notes}, by)

    def record_outcome(self, work_order_id: str, *, metric: str,
                       baseline: str, realized: str,
                       observed_at: str, evidence_ids: list,
                       verification_status: str = "unverified",
                       owner_minutes: float | None = None,
                       complaints: int = 0,
                       delayed: dict | None = None,
                       by: str = "operator") -> dict:
        """The measured result. Produces the settlement_candidate()-
        compatible outcome dict — but verification_status is the
        operator's claim, not this store's verdict. Only
        'verified_observed' can ever reach settlement."""
        wo = self._wo(work_order_id)
        for name, val in (("metric", metric), ("baseline", baseline),
                          ("realized", realized),
                          ("observed_at", observed_at)):
            if not _nonempty(val):
                raise ValueError(f"{name} is required")
        if not isinstance(evidence_ids, list) or not evidence_ids \
                or not all(isinstance(e, str) and e.strip()
                           for e in evidence_ids):
            raise ValueError("evidence_ids must be a nonempty list "
                             "of references")
        if complaints < 0:
            raise ValueError("complaints must be nonnegative")
        if owner_minutes is not None and not _nonneg(owner_minutes):
            raise ValueError("owner_minutes must be nonnegative")
        outcome = {"package_id": wo["package_id"],
                   "metric": metric, "baseline": baseline,
                   "realized": realized, "observed_at": observed_at,
                   "evidence_ids": list(evidence_ids),
                   "verification_status": verification_status,
                   "owner_minutes": owner_minutes,
                   "complaints": complaints,
                   "delayed": delayed or {}}
        return self._add("outcome", work_order_id,
                         {"outcome": outcome,
                          "settlement_ready":
                          verification_status == "verified_observed"},
                         by)

    def latest_outcome(self, work_order_id: str) -> dict | None:
        outs = [r for r in self.list(work_order_id, "outcome")]
        return outs[-1]["outcome"] if outs else None

    def request_reopen(self, work_order_id: str, *, reason: str,
                       by: str = "operator") -> dict:
        """Reopening is a recorded request, not a silent state edit.
        Where the work-order machine allows (disputed -> review), the
        bound registry performs it; post-settlement reopens are
        recorded for operator handling — never auto-executed."""
        wo = self._wo(work_order_id)
        if not _nonempty(reason):
            raise ValueError("reason is required")
        rec = self._add("reopen", work_order_id,
                        {"reason": reason,
                         "state_at_request": wo["state"]}, by)
        transitioned = None
        if self.work_orders is not None and \
                wo["state"] in ("accepted", "settlement_candidate"):
            try:
                self.work_orders.transition(work_order_id, "disputed",
                                            note=f"reopen: {reason}")
                self.work_orders.transition(work_order_id, "review",
                                            note="reopened for review")
                transitioned = "disputed->review"
            except ValueError:
                transitioned = None
        rec["transitioned"] = transitioned
        self._persist()
        return rec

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
            doc = {"contract": CONTRACT, "records": self._records}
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
    def load(cls, path: str, work_orders=None, op=None
             ) -> "ManualOutcomeStore":
        store = cls(path, work_orders=work_orders, op=op)
        data = file_snapshot(path)
        if data is None:
            raise FileNotFoundError(path)
        doc = json.loads(data)
        store._snap = data
        if doc.get("contract") != CONTRACT:
            raise ValueError(
                f"store contract {doc.get('contract')!r} != "
                f"{CONTRACT!r}")
        store._records = doc.get("records") or {}
        return store
