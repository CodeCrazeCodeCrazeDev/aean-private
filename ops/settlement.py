"""Settlement instructions — settlement-v1.

The typed recommendation 21 §4.4 asks for: when a work order reaches
'settlement_candidate' (verified observed outcome + operator approval
already enforced by the state machine), the operator can record WHAT
would be paid, to which alias, over which rail class — as an
immutable instruction the kernel-side settlement action later cites.

payment_executed is False by construction: there is no parameter, no
code path, no flag that moves money. Rail is a classification
(manual_offline / external_psp / bank_transfer), not an integration.
One recommendation per work order — changed terms go through the
dispute flow, not a silent re-quote.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import time

from aean.memory import file_lock, file_snapshot, fsync_dir
from .audit_emit import emit

CONTRACT = "settlement-v1"
RAILS = ("manual_offline", "external_psp", "bank_transfer")
SETTLEABLE_STATES = ("settlement_candidate", "settled")


def _nonempty(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


class SettlementLedger:
    """Append-only store of settlement instructions. path=None keeps
    records in memory; work_orders binds the state machine for
    precondition checks; op emits hash-chained audit events."""

    def __init__(self, path: str | None = None, work_orders=None,
                 op=None):
        self.path = path
        self._snap = file_snapshot(path) if path else None
        self.work_orders = work_orders
        self.op = op
        self._records: dict[str, dict] = {}

    def get(self, settlement_id: str) -> dict | None:
        return self._records.get(settlement_id)

    def list(self, work_order_id: str | None = None
             ) -> list[dict]:
        out = [r for r in self._records.values()
               if work_order_id is None
               or r["work_order_id"] == work_order_id]
        return sorted(out, key=lambda r: r["created_at"])

    def recommend(self, work_order_id: str, *, amount: float,
                  currency: str, payee_alias: str,
                  rail: str = "manual_offline",
                  basis: str | None = None,
                  by: str = "operator") -> dict:
        """Record the settlement instruction. Preconditions enforced:
        work order exists, sits in settlement_candidate/settled, and
        (when the order carries an outcome) it is verified_observed.
        One recommendation per work order."""
        if by != "operator":
            raise PermissionError("only the operator can recommend")
        if self.work_orders is None:
            raise ValueError("no WorkOrderRegistry bound")
        wo = self.work_orders.get(work_order_id)
        if wo is None:
            raise KeyError(f"unknown work order {work_order_id!r}")
        if wo["state"] not in SETTLEABLE_STATES:
            raise ValueError(
                f"settlement requires settlement_candidate/settled, "
                f"found {wo['state']}")
        outcome = wo.get("outcome")
        if outcome is not None and \
                outcome.get("verification_status") != \
                "verified_observed":
            raise ValueError(
                "outcome is not verified_observed — settlement "
                "requires observed evidence")
        for r in self.list(work_order_id):
            raise ValueError(
                f"work order {work_order_id} already has "
                f"settlement {r['settlement_id']} — changed terms go "
                "through dispute, not re-recommendation")
        if not isinstance(amount, (int, float)) \
                or isinstance(amount, bool) \
                or not math.isfinite(amount) or amount < 0:
            raise ValueError("amount must be finite and nonnegative")
        if not _nonempty(currency):
            raise ValueError("currency required")
        if not _nonempty(payee_alias):
            raise ValueError("payee_alias required — aliases only, "
                             "never raw payment details")
        if rail not in RAILS:
            raise ValueError(f"rail must be one of {RAILS}")
        sid = "st-" + hashlib.sha256(
            f"{work_order_id}|{time.time_ns()}|{by}"
            .encode()).hexdigest()[:16]
        rec = {
            "settlement_id": sid, "work_order_id": work_order_id,
            "package_id": wo["package_id"],
            "package_version": wo["package_version"],
            "amount": amount, "currency": currency,
            "payee_alias": payee_alias, "rail": rail,
            "basis": basis or "settlement_candidate",
            "wo_state_at_issue": wo["state"],
            "payment_executed": False,
            "created_by": by, "created_at": time.time(),
            "history": [{"ts": time.time(), "by": by,
                         "from": None, "to": "recommended",
                         "note": "", "data": None}],
        }
        self._records[sid] = rec
        self._persist()
        emit(self.op, "settlement_recommended", "settlement", sid,
             by, work_order_id=work_order_id, amount=amount,
             currency=currency, rail=rail)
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
            raise ValueError("ledger has no path")
        self._persist()

    @classmethod
    def load(cls, path: str, work_orders=None, op=None
             ) -> "SettlementLedger":
        led = cls(path, work_orders=work_orders, op=op)
        data = file_snapshot(path)
        if data is None:
            raise FileNotFoundError(path)
        doc = json.loads(data)
        led._snap = data
        if doc.get("contract") != CONTRACT:
            raise ValueError(
                f"ledger contract {doc.get('contract')!r} != "
                f"{CONTRACT!r}")
        for sid, r in (doc.get("records") or {}).items():
            if _nonempty(r.get("work_order_id")) and \
                    r.get("payment_executed") is False:
                led._records[sid] = r
        return led
