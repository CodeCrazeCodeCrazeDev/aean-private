"""Work Order state machine — work-order-v1.

Spec: docs/PACKAGE_WORK_ORDER_V1.md. A customer-specific purchase and
authority boundary pinning one listed Outcome Package version (21
§4.2). Tracks commercial state only: consent is recorded before
authority, entering 'executing' requires a kernel receipt reference,
settlement requires a verified observed outcome plus operator
approval, and 'settled' records an authorization reference — nothing
here moves money or contacts anyone.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import time

from aean.memory import file_lock, file_snapshot, fsync_dir
from .audit_emit import emit
from .outcome_package import settlement_candidate

CONTRACT = "work-order-v1"
STATES = ("quoted", "awaiting_consent", "authorized", "executing",
          "review", "accepted", "settlement_candidate", "settled",
          "rejected", "disputed", "refunded", "cancelled", "expired")
TRANSITIONS = {
    "quoted": ("awaiting_consent", "cancelled", "expired"),
    "awaiting_consent": ("authorized", "cancelled", "expired"),
    "authorized": ("executing", "cancelled", "expired"),
    "executing": ("review", "disputed", "cancelled"),
    "review": ("accepted", "rejected", "disputed"),
    "accepted": ("settlement_candidate", "disputed"),
    "settlement_candidate": ("settled", "refunded", "disputed"),
    "disputed": ("review", "refunded"),
    "rejected": (),
    "refunded": (),
    "settled": (),
    "cancelled": (),
    "expired": (),
}

_REQUIRED_QUOTE = ("customer", "goal", "acceptance_criteria",
                   "approved_budget", "deadline", "idempotency_key")


def _nonempty(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _finite_nonneg(v) -> bool:
    return (isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(v) and v >= 0)


class WorkOrderRegistry:
    """Versioned work-order store.

    path=None keeps orders in memory; path=<file> persists them as a
    JSON document. packages is a PackageRegistry used to resolve and
    pin the listed package version at quote time. op is an optional
    Operator: when bound, the 'executing' transition verifies the
    kernel receipt exists (and matches the work order's venture when
    one is named); unbound, the receipt is recorded as declared-only.
    """

    def __init__(self, path: str | None = None, op=None,
                 packages=None, auth=None):
        self.path = path
        self._snap = file_snapshot(path) if path else None
        self.op = op
        self.packages = packages
        self.auth = auth
        self._orders: dict[str, dict] = {}
        self._idem: dict[str, str] = {}

    # ---------- addressing ----------

    def get(self, work_order_id: str) -> dict | None:
        return self._orders.get(work_order_id)

    def list(self, state: str | None = None) -> list[dict]:
        out = [o for o in self._orders.values()
               if state is None or o["state"] == state]
        return sorted(out, key=lambda o: o["created_at"])

    # ---------- quoting ----------

    def quote(self, package_id: str, *, customer: str, goal: str,
              acceptance_criteria: str, approved_budget: float,
              deadline: str, idempotency_key: str,
              version: int | None = None, tenant: str | None = None,
              venture_id: int | None = None,
              evidence_snapshot: str | None = None,
              permissions: list | None = None,
              capacity: str | None = None,
              by: str = "operator") -> dict:
        """Create a quoted work order against a LISTED package version.
        Idempotent on idempotency_key: a replayed key returns the
        existing order; the same key with a different request is an
        error, mirroring kernel execute_tool's key/request binding."""
        if by != "operator":
            raise PermissionError("only the operator can quote")
        if self.packages is None:
            raise ValueError("a PackageRegistry is required to quote")
        for name in _REQUIRED_QUOTE:
            val = locals()[name]
            if name == "approved_budget":
                if not _finite_nonneg(val):
                    raise ValueError("approved_budget must be "
                                     "finite and nonnegative")
            elif not _nonempty(val):
                raise ValueError(f"{name} is required")
        pkg = self.packages.purchasable(package_id, version)
        if pkg is None:
            st = self.packages.staleness(package_id, version) \
                if hasattr(self.packages, "staleness") else None
            if st and st.get("stale"):
                raise ValueError(
                    f"package {package_id!r} has invalidated "
                    f"evidence dependencies: {st['stale']} — stale "
                    "claims cannot authorize work (21 §4.3)")
            raise ValueError(
                f"package {package_id!r} has no listed version — "
                "only listed packages are purchasable")
        request_hash = hashlib.sha256(json.dumps(
            {"package_id": package_id,
             "package_version": pkg["version"], "customer": customer,
             "goal": goal, "acceptance_criteria": acceptance_criteria,
             "approved_budget": approved_budget, "deadline": deadline},
            sort_keys=True, allow_nan=False).encode()).hexdigest()
        prior = self._idem.get(idempotency_key)
        if prior is not None:
            wo = self._orders[prior]
            if wo["request_hash"] != request_hash:
                raise PermissionError(
                    "idempotency key reused with a different request")
            return {"work_order": wo, "replayed": True}
        wo_id = "wo-" + hashlib.sha256(
            idempotency_key.encode()).hexdigest()[:16]
        if wo_id in self._orders:
            raise ValueError(f"work order id collision {wo_id}")
        wo = {
            "work_order_id": wo_id,
            "package_id": package_id,
            "package_version": pkg["version"],
            "state": "quoted",
            "customer": customer, "tenant": tenant,
            "venture_id": venture_id, "goal": goal,
            "acceptance_criteria": acceptance_criteria,
            "approved_budget": approved_budget, "deadline": deadline,
            "idempotency_key": idempotency_key,
            "request_hash": request_hash,
            "evidence_snapshot": evidence_snapshot,
            "permissions": permissions or [],
            "capacity": capacity,
            "consent_ref": None, "kernel_receipt_id": None,
            "authorization_id": None,
            "receipt_verified": None, "acceptance": None,
            "outcome": None, "settlement_ref": None,
            "history": [{"ts": time.time(), "by": by, "from": None,
                         "to": "quoted", "note": "", "data": None}],
            "created_at": time.time(),
        }
        self._orders[wo_id] = wo
        self._idem[idempotency_key] = wo_id
        self._persist()
        emit(self.op, "work_order_quoted", "work_order", wo_id, by,
             package_id=package_id,
             package_version=wo["package_version"],
             customer=customer)
        return {"work_order": wo, "replayed": False}

    # ---------- lifecycle ----------

    def transition(self, work_order_id: str, to_state: str, *,
                   by: str = "operator", note: str = "",
                   consent_ref: str | None = None,
                   kernel_receipt_id: int | None = None,
                   authorization_id: int | None = None,
                   acceptance: dict | None = None,
                   outcome: dict | None = None,
                   settlement_ref: str | None = None) -> dict:
        """Move a work order along the 21 §4.2 lifecycle. Gates:
        consent before authority; a kernel receipt reference before
        executing; a recorded acceptance; a settlement_candidate() pass
        on a verified observed outcome; a settlement reference before
        settled. Every gate stores its evidence in history."""
        if by != "operator":
            raise PermissionError("only the operator can transition")
        if to_state not in STATES:
            raise ValueError(f"unknown state {to_state!r}")
        wo = self._orders.get(work_order_id)
        if wo is None:
            raise KeyError(f"unknown work order {work_order_id!r}")
        cur = wo["state"]
        if to_state not in TRANSITIONS[cur]:
            raise ValueError(
                f"illegal transition {cur} -> {to_state} for "
                f"{work_order_id}")
        data = None
        if to_state == "authorized":
            if not _nonempty(consent_ref or ""):
                raise ValueError(
                    "authorized requires consent_ref — consent is "
                    "recorded before authority")
            wo["consent_ref"] = consent_ref
        if to_state == "executing":
            has_tool = isinstance(kernel_receipt_id, int) \
                and not isinstance(kernel_receipt_id, bool)
            has_auth = isinstance(authorization_id, int) \
                and not isinstance(authorization_id, bool)
            if not (has_tool or has_auth):
                raise ValueError(
                    "executing requires kernel_receipt_id or "
                    "authorization_id — no transition into executing "
                    "is valid without a Kernel authorization receipt")
            verified = True
            if has_tool:
                verified = self._verify_receipt(wo, kernel_receipt_id)
                wo["kernel_receipt_id"] = kernel_receipt_id
            if has_auth:
                if self.auth is None:
                    raise ValueError(
                        "authorization_id given but no "
                        "AuthorizationLedger bound")
                res = self.auth._verify_for_enforcement(authorization_id,
                                       venture_id=wo.get("venture_id"))
                if not res["valid"]:
                    raise ValueError(
                        f"authorization {authorization_id} invalid: "
                        f"{res['reason']}")
                wo["authorization_id"] = authorization_id
            wo["receipt_verified"] = verified
            data = {"kernel_receipt_id": kernel_receipt_id,
                    "authorization_id": authorization_id,
                    "receipt_verified": verified}
        if to_state == "accepted":
            if not isinstance(acceptance, dict) or not acceptance:
                raise ValueError(
                    "accepted requires an acceptance record")
            wo["acceptance"] = acceptance
            data = {"acceptance": acceptance}
        if to_state == "settlement_candidate":
            if self.packages is None:
                raise ValueError("a PackageRegistry is required")
            if not isinstance(outcome, dict) or not outcome:
                raise ValueError(
                    "settlement_candidate requires an outcome record")
            pkg = self.packages.get(wo["package_id"],
                                    wo["package_version"])
            if pkg is None:
                raise ValueError("pinned package version not found")
            res = settlement_candidate(pkg, outcome,
                                       operator_approved=True)
            if not res["settlement_candidate"]:
                raise ValueError(
                    f"outcome not ready for settlement: "
                    f"{res['reason']} (missing={res['missing']})")
            wo["outcome"] = outcome
            data = {"outcome": outcome, "settlement_check": res}
        if to_state == "settled":
            if not _nonempty(settlement_ref or ""):
                raise ValueError(
                    "settled requires settlement_ref — an "
                    "authorization reference; the registry never "
                    "executes payment")
            wo["settlement_ref"] = settlement_ref
        wo["state"] = to_state
        wo["history"].append({"ts": time.time(), "by": by,
                              "from": cur, "to": to_state,
                              "note": note, "data": data})
        self._persist()
        emit(self.op, "work_order_transition", "work_order",
             work_order_id, by, frm=cur, to=to_state, note=note)
        return wo

    def _verify_receipt(self, wo: dict, receipt_id: int) -> bool:
        """Kernel-bound check: the receipt must exist in
        tool_receipts, and when the work order names a venture it must
        belong to that venture. Unbound registries record the receipt
        as declared-only (verified=False), never as verified."""
        if self.op is None:
            return False
        row = self.op.db.execute(
            "SELECT venture_id, status FROM tool_receipts WHERE id=?",
            (receipt_id,)).fetchone()
        if row is None:
            raise ValueError(
                f"kernel receipt {receipt_id} does not exist")
        if wo.get("venture_id") is not None and \
                row["venture_id"] != wo["venture_id"]:
            raise ValueError(
                f"kernel receipt {receipt_id} belongs to venture "
                f"{row['venture_id']}, not {wo['venture_id']}")
        return True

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
                   "orders": self._orders, "idempotency": self._idem}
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
    def load(cls, path: str, *, op=None, packages=None, auth=None
             ) -> "WorkOrderRegistry":
        reg = cls(path, op=op, packages=packages, auth=auth)
        data = file_snapshot(path)
        if data is None:
            raise FileNotFoundError(path)
        doc = json.loads(data)
        reg._snap = data
        if doc.get("contract") != CONTRACT:
            raise ValueError(
                f"catalog contract {doc.get('contract')!r} != "
                f"{CONTRACT!r}")
        for wo_id, wo in (doc.get("orders") or {}).items():
            state = wo.get("state", "quoted")
            wo["state"] = state if state in STATES else "quoted"
            reg._orders[wo_id] = wo
        for key, wo_id in (doc.get("idempotency") or {}).items():
            if wo_id in reg._orders:
                reg._idem[key] = wo_id
        return reg
