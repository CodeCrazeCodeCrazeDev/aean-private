"""Disputes and refund recommendations — dispute-v1.

The post-acceptance commercial safety layer: a dispute is a recorded
objection with evidence; a resolution is a RECORDED recommendation
(full/partial refund, claim rejected, no action) — never an executed
payment. Where the bound WorkOrderRegistry's state machine allows, a
dispute moves the order to 'disputed' and a refund resolution to
'refunded'; post-terminal orders are record-only, exactly like
manual_outcome.request_reopen. payment_executed is False by
construction — there is no code path that moves money.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import time

from aean.memory import file_lock, file_snapshot, fsync_dir
from .audit_emit import emit

CONTRACT = "dispute-v1"
RESOLUTIONS = ("refund_full", "refund_partial", "reject_claim",
               "no_action")
STATUSES = ("open", "resolved")
# work-order states where a dispute can still drive the machine
_DRIVABLE = ("executing", "review", "accepted",
             "settlement_candidate")
_REFUND_RESOLUTIONS = ("refund_full", "refund_partial")


def _nonempty(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


class DisputeRegistry:
    """Append-only dispute store linked to work orders.
    path=None keeps disputes in memory."""

    def __init__(self, path: str | None = None,
                 work_orders=None, op=None):
        self.path = path
        self._snap = file_snapshot(path) if path else None
        self.work_orders = work_orders
        self.op = op
        self._disputes: dict[str, dict] = {}

    def get(self, dispute_id: str) -> dict | None:
        return self._disputes.get(dispute_id)

    def list(self, status: str | None = None,
             work_order_id: str | None = None) -> list[dict]:
        out = [d for d in self._disputes.values()
               if (status is None or d["status"] == status)
               and (work_order_id is None
                    or d["work_order_id"] == work_order_id)]
        return sorted(out, key=lambda d: d["opened_at"])

    def open(self, work_order_id: str, *, reason: str,
             evidence_refs: list | None = None,
             by: str = "operator") -> dict:
        """Open a dispute. One open dispute per work order. Where the
        order's state allows, it transitions to 'disputed'; otherwise
        the dispute is recorded with wo_transitioned=False."""
        if by != "operator":
            raise PermissionError("only the operator can open")
        if self.work_orders is None:
            raise ValueError("no WorkOrderRegistry bound")
        if not _nonempty(reason):
            raise ValueError("reason is required")
        wo = self.work_orders.get(work_order_id)
        if wo is None:
            raise KeyError(f"unknown work order {work_order_id!r}")
        for d in self.list("open", work_order_id):
            raise ValueError(
                f"work order {work_order_id} already has open "
                f"dispute {d['dispute_id']}")
        # capture before transition — get() returns the live order
        # dict, so wo["state"] mutates under our feet
        state_at_open = wo["state"]
        transitioned = False
        if state_at_open in _DRIVABLE:
            self.work_orders.transition(work_order_id, "disputed",
                                        note=f"dispute: {reason[:120]}")
            transitioned = True
        did = "dp-" + hashlib.sha256(
            f"{work_order_id}|{time.time_ns()}|{by}"
            .encode()).hexdigest()[:16]
        rec = {
            "dispute_id": did, "work_order_id": work_order_id,
            "status": "open", "reason": reason,
            "evidence_refs": list(evidence_refs or []),
            "opened_by": by, "opened_at": time.time(),
            "wo_state_at_open": state_at_open,
            "wo_transitioned": transitioned,
            "resolution": None, "resolved_at": None,
            "history": [{"ts": time.time(), "by": by, "from": None,
                         "to": "open", "note": reason, "data": None}],
        }
        self._disputes[did] = rec
        self._persist()
        emit(self.op, "dispute_opened", "dispute", did, by,
             work_order_id=work_order_id, reason=reason,
             wo_transitioned=transitioned)
        return rec

    def resolve(self, dispute_id: str, *, resolution: str,
                amount: float | None = None, rationale: str = "",
                evidence_refs: list | None = None,
                by: str = "operator") -> dict:
        """Record the resolution — a recommendation, never an executed
        refund. refund_partial requires an explicit positive amount;
        refund_full leaves amount=None meaning 'the full settlement'."""
        if by != "operator":
            raise PermissionError("only the operator can resolve")
        if self.work_orders is None:
            raise ValueError("no WorkOrderRegistry bound")
        d = self._disputes.get(dispute_id)
        if d is None:
            raise KeyError(f"unknown dispute {dispute_id!r}")
        if d["status"] != "open":
            raise ValueError(f"dispute {dispute_id} already resolved")
        if resolution not in RESOLUTIONS:
            raise ValueError(f"resolution must be one of {RESOLUTIONS}")
        if resolution == "refund_partial":
            if not isinstance(amount, (int, float)) \
                    or isinstance(amount, bool) \
                    or not math.isfinite(amount) or amount <= 0:
                raise ValueError(
                    "refund_partial requires a positive finite "
                    "amount")
        elif amount is not None:
            raise ValueError(
                "amount is only valid for refund_partial")
        wo = self.work_orders.get(d["work_order_id"])
        wo_transitioned = None
        if wo is not None and wo["state"] == "disputed":
            if resolution in _REFUND_RESOLUTIONS:
                self.work_orders.transition(
                    d["work_order_id"], "refunded",
                    note=f"dispute {dispute_id}: {resolution}")
                wo_transitioned = "disputed->refunded"
            else:
                self.work_orders.transition(
                    d["work_order_id"], "review",
                    note=f"dispute {dispute_id} rejected/closed")
                wo_transitioned = "disputed->review"
        refund = {"type": ("full" if resolution == "refund_full"
                           else "partial" if resolution ==
                           "refund_partial" else "none"),
                  "amount": amount,
                  "payment_executed": False}
        d["status"] = "resolved"
        d["resolved_at"] = time.time()
        d["resolution"] = {"resolution": resolution,
                           "rationale": rationale,
                           "evidence_refs": list(evidence_refs or []),
                           "refund": refund,
                           "wo_transitioned": wo_transitioned}
        d["history"].append({"ts": time.time(), "by": by,
                             "from": "open", "to": "resolved",
                             "note": resolution, "data": None})
        self._persist()
        emit(self.op, "dispute_resolved", "dispute", dispute_id, by,
             work_order_id=d["work_order_id"],
             resolution=resolution,
             wo_transitioned=wo_transitioned)
        return d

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
            doc = {"contract": CONTRACT, "disputes": self._disputes}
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
    def load(cls, path: str, work_orders=None, op=None
             ) -> "DisputeRegistry":
        reg = cls(path, work_orders=work_orders, op=op)
        data = file_snapshot(path)
        if data is None:
            raise FileNotFoundError(path)
        doc = json.loads(data)
        reg._snap = data
        if doc.get("contract") != CONTRACT:
            raise ValueError(
                f"catalog contract {doc.get('contract')!r} != "
                f"{CONTRACT!r}")
        for did, d in (doc.get("disputes") or {}).items():
            if d.get("status") in STATUSES and \
                    _nonempty(d.get("work_order_id")):
                reg._disputes[did] = d
        return reg
