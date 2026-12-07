"""Priced quotes — quote-v1.

The commercial offer layer between a listed package and a work order:
an issued quote is an IMMUTABLE snapshot of price, currency, terms and
validity at issuance time — later package versions never mutate it.
Accepting a quote creates the work order (via WorkOrderRegistry);
expiry, decline and supersede are terminal. The quote moves no money
and contacts no one — it is the auditable offer a customer accepts.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import time

from aean.memory import file_lock, file_snapshot, fsync_dir
from .audit_emit import emit

CONTRACT = "quote-v1"
STATES = ("issued", "accepted", "declined", "expired", "superseded")
TRANSITIONS = {
    "issued": ("accepted", "declined", "expired", "superseded"),
    "accepted": (), "declined": (), "expired": (), "superseded": (),
}


def _nonempty(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _finite_nonneg(v) -> bool:
    return (isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(v) and v >= 0)


class QuoteRegistry:
    """Versioned issued-quote store. path=None keeps quotes in memory.
    packages resolves listed packages; work_orders creates the order
    on acceptance."""

    def __init__(self, path: str | None = None, packages=None,
                 work_orders=None, op=None):
        self.path = path
        self._snap = file_snapshot(path) if path else None
        self.packages = packages
        self.work_orders = work_orders
        self.op = op
        self._quotes: dict[str, dict] = {}
        self._idem: dict[str, str] = {}

    def get(self, quote_id: str) -> dict | None:
        return self._quotes.get(quote_id)

    def list(self, status: str | None = None) -> list[dict]:
        out = [q for q in self._quotes.values()
               if status is None or q["status"] == status]
        return sorted(out, key=lambda q: q["created_at"])

    # ---------- issuance ----------

    def issue(self, package_id: str, *, customer: str, goal: str,
              acceptance_criteria: str, deadline: str,
              idempotency_key: str, version: int | None = None,
              valid_days: float = 7.0,
              tenant: str | None = None, venture_id: int | None = None,
              by: str = "operator") -> dict:
        """Issue a priced quote against a LISTED package version.
        Idempotent on idempotency_key (same request -> same quote;
        same key + different request -> error, kernel-style)."""
        if by != "operator":
            raise PermissionError("only the operator can issue")
        if self.packages is None:
            raise ValueError("a PackageRegistry is required")
        for name, val in (("customer", customer), ("goal", goal),
                          ("acceptance_criteria",
                           acceptance_criteria),
                          ("deadline", deadline),
                          ("idempotency_key", idempotency_key)):
            if not _nonempty(val):
                raise ValueError(f"{name} is required")
        if not _finite_nonneg(valid_days) or valid_days <= 0:
            raise ValueError("valid_days must be positive")
        pkg = self.packages.purchasable(package_id, version)
        if pkg is None:
            raise ValueError(
                f"package {package_id!r} has no purchasable listed "
                "version")
        amount = pkg.get("price")
        if not _finite_nonneg(amount):
            raise ValueError("package price is not a finite "
                             "nonnegative number")
        now = time.time()
        request_hash = hashlib.sha256(json.dumps(
            {"package_id": package_id,
             "package_version": pkg["version"], "customer": customer,
             "goal": goal,
             "acceptance_criteria": acceptance_criteria,
             "deadline": deadline, "valid_days": valid_days},
            sort_keys=True, allow_nan=False).encode()).hexdigest()
        prior = self._idem.get(idempotency_key)
        if prior is not None:
            q = self._quotes[prior]
            if q["request_hash"] != request_hash:
                raise PermissionError(
                    "idempotency key reused with a different request")
            return {"quote": q, "replayed": True}
        qid = "q-" + hashlib.sha256(
            idempotency_key.encode()).hexdigest()[:16]
        if qid in self._quotes:
            raise ValueError(f"quote id collision {qid}")
        quote = {
            "quote_id": qid, "package_id": package_id,
            "package_version": pkg["version"],
            "customer": customer, "tenant": tenant,
            "venture_id": venture_id, "goal": goal,
            "acceptance_criteria": acceptance_criteria,
            "deadline": deadline, "amount": amount,
            "currency": pkg.get("currency", "KES"),
            "authorized_budget": pkg.get("authorized_budget", 0),
            "valid_until": now + valid_days * 86400,
            "status": "issued", "work_order_id": None,
            "idempotency_key": idempotency_key,
            "request_hash": request_hash,
            "history": [{"ts": now, "by": by, "from": None,
                         "to": "issued", "note": "", "data": None}],
            "created_at": now,
        }
        self._quotes[qid] = quote
        self._idem[idempotency_key] = qid
        self._persist()
        emit(self.op, "quote_issued", "quote", qid, by,
             package_id=package_id, package_version=pkg["version"],
             customer=customer, amount=amount, currency=quote["currency"])
        return {"quote": quote, "replayed": False}

    # ---------- lifecycle ----------

    def _transition(self, quote_id: str, to: str, *, by: str,
                    note: str = "", data: dict | None = None) -> dict:
        q = self._quotes.get(quote_id)
        if q is None:
            raise KeyError(f"unknown quote {quote_id!r}")
        cur = q["status"]
        if cur == "issued" and to == "accepted" and \
                q["valid_until"] <= time.time():
            q["status"] = "expired"
            q["history"].append({"ts": time.time(), "by": "system",
                                 "from": cur, "to": "expired",
                                 "note": "valid_until passed",
                                 "data": None})
            self._persist()
            raise ValueError(f"quote {quote_id} expired "
                             f"{time.strftime('%Y-%m-%d', time.gmtime(q['valid_until']))}")
        if to not in TRANSITIONS[cur]:
            raise ValueError(
                f"illegal transition {cur} -> {to} for {quote_id}")
        q["status"] = to
        q["history"].append({"ts": time.time(), "by": by,
                             "from": cur, "to": to, "note": note,
                             "data": data})
        self._persist()
        emit(self.op, "quote_transition", "quote", quote_id, by,
             frm=cur, to=to, note=note)
        return q

    def accept(self, quote_id: str, *, by: str = "operator") -> dict:
        """Customer acceptance -> creates the work order pinned to the
        quote's package version. Requires a bound WorkOrderRegistry."""
        if by != "operator":
            raise PermissionError("only the operator can accept")
        if self.work_orders is None:
            raise ValueError("no WorkOrderRegistry bound")
        q = self._quotes.get(quote_id)
        if q is None:
            raise KeyError(f"unknown quote {quote_id!r}")
        if q["status"] != "issued" or \
                q["valid_until"] <= time.time():
            # terminal or expired: _transition raises the correct
            # error (marking expired for the issued+expired case)
            # BEFORE any work order exists — no orphan order
            self._transition(quote_id, "accepted", by=by,
                             note="accepted")
        # Create the pinned work order BEFORE the terminal transition:
        # quote() re-validates purchasability (stale claims raise) and
        # is idempotent on wo-from-<quote_id>, so a failure leaves the
        # quote "issued" and retryable. The previous order (transition
        # first) stranded the quote 'accepted' with no order when
        # staleness rejected creation — unrecoverable, since
        # TRANSITIONS['accepted'] is empty.
        res = self.work_orders.quote(
            q["package_id"], customer=q["customer"], goal=q["goal"],
            acceptance_criteria=q["acceptance_criteria"],
            approved_budget=q["amount"], deadline=q["deadline"],
            idempotency_key=f"wo-from-{quote_id}",
            version=q["package_version"], tenant=q["tenant"],
            venture_id=q["venture_id"], by=by)
        self._transition(quote_id, "accepted", by=by,
                         note="accepted")
        q["work_order_id"] = res["work_order"]["work_order_id"]
        q["history"][-1]["data"] = {"work_order_id": q["work_order_id"]}
        self._persist()
        return q

    def decline(self, quote_id: str, *, reason: str = "",
                by: str = "operator") -> dict:
        if by != "operator":
            raise PermissionError("only the operator can decline")
        return self._transition(quote_id, "declined", by=by,
                                note=reason)

    def expire(self, quote_id: str, *, by: str = "operator"
               ) -> dict:
        if by != "operator":
            raise PermissionError("only the operator can expire")
        return self._transition(quote_id, "expired", by=by,
                                note="manual expiry")

    def supersede(self, quote_id: str, *, by: str = "operator",
                  note: str = "") -> dict:
        """An issued quote replaced by a newer offer — the old one can
        never be accepted."""
        if by != "operator":
            raise PermissionError("only the operator can supersede")
        return self._transition(quote_id, "superseded", by=by,
                                note=note)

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
            doc = {"contract": CONTRACT, "quotes": self._quotes,
                   "idempotency": self._idem}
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
    def load(cls, path: str, packages=None, work_orders=None,
             op=None) -> "QuoteRegistry":
        reg = cls(path, packages=packages, work_orders=work_orders,
                  op=op)
        data = file_snapshot(path)
        if data is None:
            raise FileNotFoundError(path)
        doc = json.loads(data)
        reg._snap = data
        if doc.get("contract") != CONTRACT:
            raise ValueError(
                f"catalog contract {doc.get('contract')!r} != "
                f"{CONTRACT!r}")
        required = ("quote_id", "package_id", "customer", "amount",
                    "status", "request_hash")
        for qid, q in (doc.get("quotes") or {}).items():
            if all(k in q for k in required) and \
                    q["status"] in STATES:
                reg._quotes[qid] = q
            else:
                # fail closed: an un-validatable quote can never be
                # accepted — mark expired, keep the record
                q2 = dict(q)
                q2["status"] = "expired"
                q2.setdefault("history", []).append({
                    "ts": time.time(), "by": "catalog-load",
                    "from": q.get("status"), "to": "expired",
                    "note": "quote re-validation failed on load",
                    "data": None})
                reg._quotes[qid] = q2
                reg.load_report_append(qid)
        for key, qid in (doc.get("idempotency") or {}).items():
            if qid in reg._quotes:
                reg._idem[key] = qid
        return reg

    def load_report_append(self, qid):
        if not hasattr(self, "load_report"):
            self.load_report = []
        self.load_report.append({"quote": qid,
                                 "action": "forced_expired"})
