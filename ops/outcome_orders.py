"""Persistent, auditable Outcome Package order lifecycle.

The service stores package versions, customer orders, evidence dependencies,
delivery receipts, reviews, observed outcomes and settlement candidates in the
Operator kernel database. Every mutation is paired with the kernel event log.
"""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import time
import uuid
from typing import Any, Mapping

from .kernel import PermissionDenied
from .outcome_package import validate_outcome_package


SCHEMA = """
CREATE TABLE IF NOT EXISTS outcome_packages(
  package_id TEXT NOT NULL, version INTEGER NOT NULL,
  venture_id INTEGER NOT NULL, creator_id TEXT NOT NULL,
  contract_json TEXT NOT NULL, contract_hash TEXT NOT NULL,
  status TEXT NOT NULL, created_at REAL NOT NULL,
  PRIMARY KEY(package_id, version));
CREATE TABLE IF NOT EXISTS outcome_claims(
  claim_id TEXT PRIMARY KEY, venture_id INTEGER NOT NULL,
  subject TEXT NOT NULL, value_json TEXT NOT NULL,
  units TEXT, currency TEXT, period TEXT,
  source_id TEXT NOT NULL, source_owner TEXT NOT NULL,
  event_time REAL NOT NULL, retrieval_time REAL NOT NULL,
  report_id INTEGER,
  provenance TEXT NOT NULL, verification_status TEXT NOT NULL,
  uncertainty REAL, valid_until REAL, supersedes_json TEXT NOT NULL,
  status TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS outcome_orders(
  order_id TEXT PRIMARY KEY, venture_id INTEGER NOT NULL,
  package_id TEXT NOT NULL, package_version INTEGER NOT NULL,
  customer_id TEXT NOT NULL, contract_json TEXT NOT NULL,
  contract_hash TEXT NOT NULL, evidence_snapshot_hash TEXT NOT NULL,
  evidence_ids_json TEXT NOT NULL, consent_ref TEXT NOT NULL,
  consent_status TEXT NOT NULL, budget_cap REAL NOT NULL,
  currency TEXT NOT NULL, idempotency_key TEXT NOT NULL,
  task_id INTEGER, status TEXT NOT NULL,
  created_at REAL NOT NULL, updated_at REAL NOT NULL,
  UNIQUE(venture_id, idempotency_key));
CREATE TABLE IF NOT EXISTS outcome_order_dependencies(
  order_id TEXT NOT NULL, decision_kind TEXT NOT NULL,
  claim_id TEXT NOT NULL, claim_snapshot_hash TEXT NOT NULL,
  created_at REAL NOT NULL,
  PRIMARY KEY(order_id, decision_kind, claim_id));
CREATE TABLE IF NOT EXISTS outcome_order_transitions(
  id INTEGER PRIMARY KEY, order_id TEXT NOT NULL,
  from_status TEXT, to_status TEXT NOT NULL, reason TEXT NOT NULL,
  actor TEXT NOT NULL, evidence_ids_json TEXT NOT NULL,
  data_json TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS outcome_delivery_receipts(
  receipt_id TEXT PRIMARY KEY, order_id TEXT NOT NULL,
  venture_id INTEGER NOT NULL, task_id INTEGER NOT NULL,
  idempotency_key TEXT NOT NULL, request_hash TEXT NOT NULL,
  status TEXT NOT NULL, artifact_hash TEXT NOT NULL,
  payload_json TEXT NOT NULL, created_at REAL NOT NULL,
  UNIQUE(order_id, idempotency_key));
CREATE TABLE IF NOT EXISTS outcome_order_reviews(
  review_id TEXT PRIMARY KEY, order_id TEXT NOT NULL,
  venture_id INTEGER NOT NULL, reviewer TEXT NOT NULL,
  decision TEXT NOT NULL, receipt_id TEXT,
  evidence_ids_json TEXT NOT NULL, notes TEXT NOT NULL,
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS outcome_records(
  outcome_id TEXT PRIMARY KEY, order_id TEXT NOT NULL,
  venture_id INTEGER NOT NULL, metric TEXT NOT NULL,
  baseline_json TEXT NOT NULL, realized_json TEXT NOT NULL,
  observed_at REAL NOT NULL, verification_status TEXT NOT NULL,
  evidence_ids_json TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS outcome_settlements(
  settlement_id TEXT PRIMARY KEY, order_id TEXT NOT NULL UNIQUE,
  venture_id INTEGER NOT NULL, expert_id TEXT NOT NULL,
  currency TEXT NOT NULL, amount REAL NOT NULL,
  status TEXT NOT NULL, outcome_id TEXT NOT NULL,
  created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS outcome_disputes(
  dispute_id TEXT PRIMARY KEY, order_id TEXT NOT NULL,
  venture_id INTEGER NOT NULL, opened_by TEXT NOT NULL,
  reason TEXT NOT NULL, status TEXT NOT NULL,
  resolution TEXT, idempotency_key TEXT NOT NULL,
  created_at REAL NOT NULL, updated_at REAL NOT NULL,
  UNIQUE(order_id, idempotency_key));
CREATE TABLE IF NOT EXISTS outcome_refunds(
  refund_id TEXT PRIMARY KEY, order_id TEXT NOT NULL,
  venture_id INTEGER NOT NULL, currency TEXT NOT NULL,
  amount REAL NOT NULL, reason TEXT NOT NULL,
  authorization_ref TEXT NOT NULL, idempotency_key TEXT NOT NULL,
  status TEXT NOT NULL, created_at REAL NOT NULL,
  UNIQUE(order_id, idempotency_key));
CREATE TABLE IF NOT EXISTS outcome_settlement_receipts(
  finalization_id TEXT PRIMARY KEY, settlement_id TEXT NOT NULL UNIQUE,
  order_id TEXT NOT NULL, venture_id INTEGER NOT NULL,
  authorization_ref TEXT NOT NULL, external_receipt_ref TEXT,
  idempotency_key TEXT NOT NULL, status TEXT NOT NULL,
  created_at REAL NOT NULL,
  UNIQUE(order_id, idempotency_key));
CREATE TABLE IF NOT EXISTS outcome_deletions(
  deletion_id TEXT PRIMARY KEY, venture_id INTEGER NOT NULL,
  entity_kind TEXT NOT NULL, entity_id TEXT NOT NULL,
  deletion_ref TEXT NOT NULL, content_hash TEXT NOT NULL,
  actor TEXT NOT NULL, created_at REAL NOT NULL,
  UNIQUE(venture_id, entity_kind, entity_id));
"""

ACTIVE_ORDER_STATES = {
    "quoted", "authorized", "executing", "review", "paused_evidence_change"
}

# an outcome can only be observed once delivery exists; pre-delivery and
# terminal-without-delivery states have nothing to measure
OUTCOME_RECORDABLE_STATES = {
    "review", "accepted", "settlement_candidate", "settled", "disputed"
}


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def _hash(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode()).hexdigest()


class OutcomeOrderService:
    def __init__(self, operator):
        self.op = operator
        self.op.db.execute("PRAGMA busy_timeout=5000")
        self.op.db.executescript(SCHEMA)
        claim_columns = {row["name"] for row in self.op.db.execute(
            "PRAGMA table_info(outcome_claims)")}
        if "report_id" not in claim_columns:
            self.op.db.execute("ALTER TABLE outcome_claims ADD COLUMN report_id INTEGER")
        order_columns = {row["name"] for row in self.op.db.execute(
            "PRAGMA table_info(outcome_orders)")}
        if "consent_expires_at" not in order_columns:
            self.op.db.execute(
                "ALTER TABLE outcome_orders ADD COLUMN consent_expires_at REAL")
        self.op.db.commit()

    def _venture(self, venture_id: int) -> None:
        row = self.op.db.execute(
            "SELECT status FROM ventures WHERE id=?", (venture_id,)).fetchone()
        if not row or row["status"] != "active":
            raise PermissionDenied("venture is missing or inactive")

    def _order(self, order_id: str, venture_id: int):
        row = self.op.db.execute(
            "SELECT * FROM outcome_orders WHERE order_id=? AND venture_id=?",
            (order_id, venture_id)).fetchone()
        if not row:
            raise PermissionDenied("unknown order or order belongs to another venture")
        return row

    def _transition(self, order_id: str, old: str | None, new: str,
                    reason: str, actor: str, evidence_ids=(), data=None) -> None:
        self.op.db.execute(
            "INSERT INTO outcome_order_transitions(order_id,from_status,to_status,"
            "reason,actor,evidence_ids_json,data_json,created_at) VALUES(?,?,?,?,?,?,?,?)",
            (order_id, old, new, reason, actor,
             _canonical(sorted(set(evidence_ids))), _canonical(data or {}), time.time()))

    def publish_package(self, venture_id: int, package: Mapping[str, Any],
                        *, actor: str = "operator") -> dict:
        self._venture(venture_id)
        self.op.require(venture_id, "marketplace:publish", 1, actor)
        validation = validate_outcome_package(package)
        if not validation["valid"]:
            raise ValueError("invalid outcome package: " + ", ".join(validation["errors"]))
        if str(package["venture_id"]) != str(venture_id):
            raise PermissionDenied("package belongs to another venture")
        payload = dict(package)
        package_id, version = payload["package_id"], int(payload["version"])
        digest = _hash(payload)
        existing = self.op.db.execute(
            "SELECT contract_hash FROM outcome_packages WHERE package_id=? AND version=?",
            (package_id, version)).fetchone()
        if existing:
            if existing["contract_hash"] != digest:
                raise ValueError("package version is immutable")
            return {"package_id": package_id, "version": version,
                    "contract_hash": digest, "replayed": True}
        with self.op._tx("outcome_package_published", "outcome_package", None,
                         actor, package_id=package_id, version=version,
                         contract_hash=digest):
            self.op.db.execute(
                "INSERT INTO outcome_packages VALUES(?,?,?,?,?,?,?,?)",
                (package_id, version, venture_id, payload["expert_id"],
                 _canonical(payload), digest, "listed", time.time()))
        return {"package_id": package_id, "version": version,
                "contract_hash": digest, "replayed": False}

    def record_claim(self, venture_id: int, claim: Mapping[str, Any],
                     *, actor: str = "operator") -> dict:
        self._venture(venture_id)
        self.op.require_tenant_access(
            venture_id, actor, "research:write", 1)
        required = ("claim_id", "subject", "value", "source_id", "source_owner",
                    "event_time", "retrieval_time", "provenance",
                    "verification_status", "report_id")
        missing = [key for key in required if claim.get(key) is None]
        if missing:
            raise ValueError("claim missing: " + ", ".join(missing))
        claim_id = str(claim["claim_id"])
        supersedes = sorted(set(map(str, claim.get("supersedes", []))))
        report = self.op.db.execute(
            "SELECT * FROM reports WHERE id=? AND venture_id=?",
            (claim["report_id"], venture_id)).fetchone()
        if not report or report["status"] != "committed":
            raise PermissionDenied("claim requires a committed kernel report")
        from .evidence_guard import report_snapshot
        try:
            report_snapshot(
                self.op, claim["report_id"], venture_id,
                principal_id=actor)
        except PermissionError as exc:
            raise PermissionDenied("claim report is no longer independently valid") from exc
        if report["provenance"] != claim["provenance"]:
            raise ValueError("claim provenance differs from committed report")
        artifact_ids = json.loads(report["evidence"] or "[]")
        source_rows = self.op.get_artifacts(
            artifact_ids, venture_id=venture_id,
            principal_id=actor)
        if not any(row["venture_id"] == venture_id and
                   row["source_id"] == claim["source_id"] for row in source_rows):
            raise PermissionDenied("claim source is absent from the verified report")
        uncertainty = claim.get("uncertainty")
        if uncertainty is not None and (not isinstance(uncertainty, (int, float))
                                        or isinstance(uncertainty, bool)
                                        or not math.isfinite(uncertainty)
                                        or not 0 <= uncertainty <= 1):
            raise ValueError("uncertainty must be between zero and one")
        existing = self.op.db.execute(
            "SELECT * FROM outcome_claims WHERE claim_id=?", (claim_id,)).fetchone()
        payload_hash = _hash(dict(claim, supersedes=supersedes))
        if existing:
            stored_hash = _hash({
                "claim_id": existing["claim_id"], "subject": existing["subject"],
                "value": json.loads(existing["value_json"]),
                "source_id": existing["source_id"],
                "source_owner": existing["source_owner"],
                "event_time": existing["event_time"],
                "retrieval_time": existing["retrieval_time"],
                "report_id": existing["report_id"],
                "provenance": existing["provenance"],
                "verification_status": existing["verification_status"],
                "units": existing["units"], "currency": existing["currency"],
                "period": existing["period"], "uncertainty": existing["uncertainty"],
                "valid_until": existing["valid_until"],
                "supersedes": json.loads(existing["supersedes_json"]),
            })
            if stored_hash != payload_hash:
                raise ValueError("claim id is immutable")
            return {"claim_id": claim_id, "paused_orders": [], "replayed": True}
        antecedents = []
        for old_id in supersedes:
            old = self.op.db.execute(
                "SELECT * FROM outcome_claims WHERE claim_id=? AND venture_id=?",
                (old_id, venture_id)).fetchone()
            if not old or old["status"] != "active":
                raise ValueError("correction antecedent is missing or inactive")
            if old["subject"] != claim["subject"]:
                raise ValueError("correction subject differs from antecedent")
            if old["source_owner"] != claim["source_owner"]:
                raise PermissionDenied("correction source lacks authority over antecedent")
            antecedents.append(old)
        paused = []
        now = time.time()
        with self.op._tx("outcome_claim_recorded", "outcome_claim", None, actor,
                         claim_id=claim_id, supersedes=supersedes):
            self.op.db.execute(
                "INSERT INTO outcome_claims(claim_id,venture_id,subject,value_json,"
                "units,currency,period,source_id,source_owner,event_time,retrieval_time,"
                "report_id,provenance,verification_status,uncertainty,valid_until,"
                "supersedes_json,status,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (claim_id, venture_id, claim["subject"], _canonical(claim["value"]),
                 claim.get("units"), claim.get("currency"), claim.get("period"),
                 claim["source_id"], claim["source_owner"], float(claim["event_time"]),
                 float(claim["retrieval_time"]), claim["report_id"], claim["provenance"],
                 claim["verification_status"], uncertainty, claim.get("valid_until"),
                 _canonical(supersedes), "active", now))
            for old in antecedents:
                self.op.db.execute(
                    "UPDATE outcome_claims SET status='superseded' WHERE claim_id=?",
                    (old["claim_id"],))
                orders = self.op.db.execute(
                    "SELECT DISTINCT o.* FROM outcome_orders o "
                    "JOIN outcome_order_dependencies d ON d.order_id=o.order_id "
                    "WHERE d.claim_id=? AND o.venture_id=?",
                    (old["claim_id"], venture_id)).fetchall()
                for order in orders:
                    if order["status"] in ACTIVE_ORDER_STATES:
                        new_status = "paused_evidence_change"
                    elif order["status"] in ("accepted", "settlement_candidate"):
                        new_status = "disputed"
                    else:
                        continue
                    cur = self.op.db.execute(
                        "UPDATE outcome_orders SET status=?,updated_at=? WHERE order_id=? "
                        "AND status=?",
                        (new_status, now, order["order_id"],
                         order["status"]))
                    if cur.rowcount != 1:
                        raise ValueError(
                            f"order {order['order_id']} status changed "
                            "concurrently")
                    if order["task_id"] is not None:
                        self.op.db.execute(
                            "UPDATE tasks SET status='cancelled',updated_at=? "
                            "WHERE id=? AND status IN ('queued','claimed','running')",
                            (now, order["task_id"]))
                    self._transition(
                        order["order_id"], order["status"], new_status,
                        "supporting_claim_superseded", actor, [old["claim_id"], claim_id],
                        {"superseded_claim_id": old["claim_id"],
                         "replacement_claim_id": claim_id})
                    paused.append(order["order_id"])
        return {"claim_id": claim_id, "paused_orders": sorted(set(paused)),
                "replayed": False}

    def resolve_subject(self, venture_id: int, subject: str,
                        *, as_of: float | None = None,
                        principal_id: str | None = None) -> dict:
        self.op.require_tenant_read(
            venture_id, principal_id, "research")
        now = time.time() if as_of is None else as_of
        rows = self.op.db.execute(
            "SELECT * FROM outcome_claims WHERE venture_id=? AND subject=? "
            "AND status='active' AND verification_status='verified' "
            "AND event_time<=? AND retrieval_time<=? "
            "AND (valid_until IS NULL OR valid_until>=?) ORDER BY claim_id",
            (venture_id, subject, now, now, now)).fetchall()
        if not rows:
            return {"status": "unresolved", "subject": subject, "claim_ids": []}
        from .evidence_guard import report_snapshot
        valid_rows = []
        report_snapshots = {}
        stale_report_ids = []
        for row in rows:
            try:
                snapshot = report_snapshot(
                    self.op, row["report_id"], venture_id,
                    principal_id=principal_id)
            except PermissionError:
                stale_report_ids.append(row["report_id"])
                continue
            valid_rows.append(row)
            report_snapshots[row["claim_id"]] = snapshot
        rows = valid_rows
        if not rows:
            return {"status": "stale", "subject": subject, "claim_ids": [],
                    "stale_report_ids": sorted(stale_report_ids)}
        groups = {}
        for row in rows:
            key = _canonical({"value": json.loads(row["value_json"]),
                              "units": row["units"], "currency": row["currency"],
                              "period": row["period"]})
            groups.setdefault(key, []).append(row["claim_id"])
        if len(groups) != 1:
            return {"status": "conflict", "subject": subject,
                    "claim_ids": sorted(r["claim_id"] for r in rows),
                    "values": sorted(groups), "report_snapshots": report_snapshots,
                    "stale_report_ids": sorted(stale_report_ids)}
        key, ids = next(iter(groups.items()))
        return {"status": "supported", "subject": subject,
                "claim_ids": sorted(ids), "fact": json.loads(key),
                "report_snapshots": report_snapshots,
                "stale_report_ids": sorted(stale_report_ids)}

    def _package(self, venture_id: int, package_id: str, version: int):
        row = self.op.db.execute(
            "SELECT * FROM outcome_packages WHERE package_id=? AND version=? "
            "AND venture_id=? AND status='listed'", (package_id, version, venture_id)
        ).fetchone()
        if not row:
            raise PermissionDenied("listed package version is missing or foreign")
        return row, json.loads(row["contract_json"])

    def _resolve_required(self, venture_id: int, package: Mapping[str, Any],
                          *, principal_id: str | None = None) -> dict:
        results = [self.resolve_subject(
            venture_id, subject, principal_id=principal_id)
                   for subject in package["required_evidence_subjects"]]
        bad = [r for r in results if r["status"] != "supported"]
        if bad:
            raise ValueError("required evidence unresolved: " +
                             ", ".join(f"{r['subject']}={r['status']}" for r in bad))
        ids = sorted({claim_id for result in results for claim_id in result["claim_ids"]})
        snapshot = {result["subject"]: result for result in results}
        return {"claim_ids": ids, "snapshot": snapshot, "hash": _hash(snapshot)}

    def create_order(self, venture_id: int, package_id: str, version: int,
                     customer_id: str, order_terms: Mapping[str, Any], *,
                     idempotency_key: str, actor: str = "operator") -> dict:
        self._venture(venture_id)
        self.op.require(venture_id, "marketplace:order", 1, actor)
        package_row, package = self._package(venture_id, package_id, version)
        required = ("goal", "acceptance_criteria", "deadline", "consent_ref",
                    "consent_status", "authorized_budget", "currency")
        missing = [key for key in required if order_terms.get(key) in (None, "")]
        if missing:
            raise ValueError("order terms missing: " + ", ".join(missing))
        if order_terms["consent_status"] != "active":
            raise PermissionDenied("active customer consent is required")
        consent_expires_at = order_terms.get("consent_expires_at")
        if consent_expires_at is not None:
            if (not isinstance(consent_expires_at, (int, float)) or
                    isinstance(consent_expires_at, bool) or
                    not math.isfinite(consent_expires_at)):
                raise ValueError("consent expiry must be a finite timestamp")
            if consent_expires_at <= time.time():
                raise PermissionDenied("customer consent is expired")
        budget = order_terms["authorized_budget"]
        self.op._nonnegative(budget, "authorized budget")
        if budget > package["authorized_budget"]:
            raise ValueError("order budget exceeds package delivery budget")
        if order_terms["currency"] != package["currency"]:
            raise ValueError("order currency differs from package")
        terms = dict(order_terms)
        contract = {"package_id": package_id, "package_version": version,
                    "package_hash": package_row["contract_hash"],
                    "customer_id": customer_id, "terms": terms}
        contract_hash = _hash(contract)
        existing = self.op.db.execute(
            "SELECT * FROM outcome_orders WHERE venture_id=? AND idempotency_key=?",
            (venture_id, idempotency_key)).fetchone()
        if existing:
            if existing["contract_hash"] != contract_hash:
                raise ValueError("order idempotency key reused for different contract")
            return {"order_id": existing["order_id"], "status": existing["status"],
                    "replayed": True}
        evidence = self._resolve_required(
            venture_id, package, principal_id=actor)
        order_id = "ord-" + uuid.uuid4().hex[:16]
        now = time.time()
        try:
            with self.op._tx("outcome_order_created", "outcome_order", None, actor,
                             order_id=order_id, contract_hash=contract_hash):
                self.op.db.execute(
                    "INSERT INTO outcome_orders(order_id,venture_id,package_id,"
                    "package_version,customer_id,contract_json,contract_hash,"
                    "evidence_snapshot_hash,evidence_ids_json,consent_ref,"
                    "consent_status,budget_cap,currency,idempotency_key,task_id,"
                    "status,created_at,updated_at,consent_expires_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (order_id, venture_id, package_id, version, customer_id,
                     _canonical(contract), contract_hash, evidence["hash"],
                     _canonical(evidence["claim_ids"]), terms["consent_ref"],
                     terms["consent_status"], budget, terms["currency"],
                     idempotency_key, None, "quoted", now, now,
                     consent_expires_at))
                self._replace_dependencies(order_id, "quote", evidence["claim_ids"])
                self._transition(order_id, None, "quoted", "customer_order_created",
                                 actor, evidence["claim_ids"],
                                 {"contract_hash": contract_hash})
        except sqlite3.IntegrityError:
            existing = self.op.db.execute(
                "SELECT * FROM outcome_orders WHERE venture_id=? AND idempotency_key=?",
                (venture_id, idempotency_key)).fetchone()
            if existing and existing["contract_hash"] == contract_hash:
                return {"order_id": existing["order_id"],
                        "status": existing["status"], "replayed": True}
            raise
        return {"order_id": order_id, "status": "quoted", "replayed": False}

    def _claim_snapshot_hash(self, claim_id: str) -> str:
        row = self.op.db.execute(
            "SELECT * FROM outcome_claims WHERE claim_id=?", (claim_id,)).fetchone()
        if not row:
            raise ValueError("unknown evidence claim")
        return _hash(dict(row))

    def _replace_dependencies(self, order_id: str, kind: str, claim_ids) -> None:
        self.op.db.execute(
            "DELETE FROM outcome_order_dependencies WHERE order_id=? AND decision_kind=?",
            (order_id, kind))
        for claim_id in sorted(set(claim_ids)):
            self.op.db.execute(
                "INSERT INTO outcome_order_dependencies VALUES(?,?,?,?,?)",
                (order_id, kind, claim_id, self._claim_snapshot_hash(claim_id), time.time()))

    def _current_evidence(self, order, package,
                          *, principal_id: str | None = None) -> dict:
        current = self._resolve_required(
            order["venture_id"], package, principal_id=principal_id)
        return current

    def authorize_order(self, order_id: str, venture_id: int, *,
                        actor: str = "operator", review_notes: str = "") -> dict:
        self.op.require(venture_id, "order:authorize", 1, actor)
        order = self._order(order_id, venture_id)
        if (order["consent_expires_at"] is not None and
                order["consent_expires_at"] <= time.time()):
            raise PermissionDenied("customer consent is expired")
        if order["status"] not in ("quoted", "paused_evidence_change"):
            raise ValueError("order is not awaiting authorization")
        if order["status"] == "paused_evidence_change" and not review_notes.strip():
            raise ValueError("correction reauthorization requires review notes")
        _, package = self._package(venture_id, order["package_id"],
                                   order["package_version"])
        evidence = self._current_evidence(
            order, package, principal_id=actor)
        now = time.time()
        with self.op._tx("outcome_order_authorized", "outcome_order", None, actor,
                         order_id=order_id, evidence_snapshot_hash=evidence["hash"]):
            cur = self.op.db.execute(
                "INSERT INTO tasks(venture_id,kind,status,payload,depends_on,budget_cap,"
                "cost_incurred,budget_reserved,created_at,updated_at) "
                "VALUES(?,?,'queued',?,'[]',?,0,0,?,?)",
                (venture_id, "outcome_order", _canonical({"order_id": order_id}),
                 order["budget_cap"], now, now))
            task_id = cur.lastrowid
            cur = self.op.db.execute(
                "UPDATE outcome_orders SET task_id=?,status='authorized',"
                "evidence_snapshot_hash=?,evidence_ids_json=?,updated_at=? WHERE order_id=? "
                "AND status=?",
                (task_id, evidence["hash"], _canonical(evidence["claim_ids"]),
                 now, order_id, order["status"]))
            if cur.rowcount != 1:
                raise ValueError(
                    f"order {order_id} status changed concurrently")
            decision_kind = "reauthorization" if order["status"] == \
                "paused_evidence_change" else "authorization"
            self._replace_dependencies(order_id, decision_kind, evidence["claim_ids"])
            if decision_kind == "reauthorization":
                review_id = "rev-" + uuid.uuid4().hex[:16]
                self.op.db.execute(
                    "INSERT INTO outcome_order_reviews VALUES(?,?,?,?,?,?,?,?,?)",
                    (review_id, order_id, venture_id, actor, "evidence_reauthorized",
                     None, _canonical(evidence["claim_ids"]), review_notes, now))
            self._transition(order_id, order["status"], "authorized",
                             decision_kind, actor, evidence["claim_ids"],
                             {"task_id": task_id, "reviewed_snapshot": evidence["hash"],
                              "review_notes": review_notes})
        return {"order_id": order_id, "status": "authorized", "task_id": task_id,
                "evidence_snapshot_hash": evidence["hash"]}

    def start_order(self, order_id: str, venture_id: int, *,
                    actor: str = "operator") -> dict:
        self.op.require(venture_id, "order:execute", 1, actor)
        order = self._order(order_id, venture_id)
        if order["status"] != "authorized" or order["consent_status"] != "active":
            raise PermissionDenied("order is not authorized with active consent")
        if (order["consent_expires_at"] is not None and
                order["consent_expires_at"] <= time.time()):
            raise PermissionDenied("customer consent is expired")
        _, package = self._package(venture_id, order["package_id"],
                                   order["package_version"])
        evidence = self._current_evidence(
            order, package, principal_id=actor)
        if evidence["hash"] != order["evidence_snapshot_hash"]:
            raise PermissionDenied("order evidence changed after authorization")
        now = time.time()
        with self.op._tx("outcome_order_started", "outcome_order", None, actor,
                         order_id=order_id, task_id=order["task_id"]):
            self.op.db.execute(
                "UPDATE tasks SET status='running',updated_at=? WHERE id=? "
                "AND venture_id=? AND status='queued'", (now, order["task_id"], venture_id))
            if self.op.db.execute("SELECT changes()").fetchone()[0] != 1:
                raise PermissionDenied("order task is not executable")
            cur = self.op.db.execute(
                "UPDATE outcome_orders SET status='executing',updated_at=? WHERE order_id=? "
                "AND status='authorized'", (now, order_id))
            if cur.rowcount != 1:
                raise ValueError(
                    f"order {order_id} status changed concurrently")
            self._transition(order_id, "authorized", "executing",
                             "kernel_execution_started", actor,
                             evidence["claim_ids"], {"task_id": order["task_id"]})
        return {"order_id": order_id, "status": "executing",
                "task_id": order["task_id"]}

    def record_delivery(self, order_id: str, venture_id: int, payload: Mapping[str, Any],
                        *, artifact_hash: str, idempotency_key: str,
                        actor: str = "operator") -> dict:
        self.op.require(venture_id, "order:deliver", 1, actor)
        order = self._order(order_id, venture_id)
        request_hash = _hash({"payload": payload, "artifact_hash": artifact_hash})
        existing = self.op.db.execute(
            "SELECT * FROM outcome_delivery_receipts WHERE order_id=? "
            "AND idempotency_key=?", (order_id, idempotency_key)).fetchone()
        if existing:
            if existing["request_hash"] != request_hash:
                raise ValueError("delivery idempotency key reused")
            return {"receipt_id": existing["receipt_id"], "status": "review",
                    "replayed": True}
        if order["status"] != "executing":
            raise ValueError("order is not executing")
        receipt_id = "rcpt-" + uuid.uuid4().hex[:16]
        now = time.time()
        with self.op._tx("outcome_delivery_recorded", "outcome_order", None, actor,
                         order_id=order_id, receipt_id=receipt_id):
            self.op.db.execute(
                "INSERT INTO outcome_delivery_receipts VALUES(?,?,?,?,?,?,?,?,?,?)",
                (receipt_id, order_id, venture_id, order["task_id"], idempotency_key,
                 request_hash, "delivered", artifact_hash, _canonical(payload), now))
            self.op.db.execute(
                "UPDATE tasks SET status='done',updated_at=? WHERE id=?", (now, order["task_id"]))
            cur = self.op.db.execute(
                "UPDATE outcome_orders SET status='review',updated_at=? WHERE order_id=? "
                "AND status='executing'", (now, order_id))
            if cur.rowcount != 1:
                raise ValueError(
                    f"order {order_id} status changed concurrently")
            self._transition(order_id, "executing", "review", "delivery_recorded",
                             actor, json.loads(order["evidence_ids_json"]),
                             {"receipt_id": receipt_id, "artifact_hash": artifact_hash})
        return {"receipt_id": receipt_id, "status": "review", "replayed": False}

    def review_delivery(self, order_id: str, venture_id: int, *, reviewer: str,
                        decision: str, receipt_id: str, evidence_ids=(),
                        notes: str = "") -> dict:
        self.op.require(venture_id, "order:review", 1, reviewer)
        order = self._order(order_id, venture_id)
        if order["status"] != "review":
            raise ValueError("order is not awaiting review")
        if decision not in ("accept", "reject", "dispute"):
            raise ValueError("unknown review decision")
        receipt = self.op.db.execute(
            "SELECT 1 FROM outcome_delivery_receipts WHERE receipt_id=? "
            "AND order_id=? AND venture_id=?", (receipt_id, order_id, venture_id)).fetchone()
        if not receipt:
            raise PermissionDenied("delivery receipt is missing or foreign")
        for claim_id in evidence_ids:
            row = self.op.db.execute(
                "SELECT status,verification_status FROM outcome_claims "
                "WHERE claim_id=? AND venture_id=?", (claim_id, venture_id)).fetchone()
            if not row or row["status"] != "active" or row["verification_status"] != "verified":
                raise ValueError("review evidence is not current and verified")
        target = {"accept": "accepted", "reject": "rejected",
                  "dispute": "disputed"}[decision]
        review_id = "rev-" + uuid.uuid4().hex[:16]
        now = time.time()
        with self.op._tx("outcome_delivery_reviewed", "outcome_order", None, reviewer,
                         order_id=order_id, review_id=review_id, decision=decision):
            self.op.db.execute(
                "INSERT INTO outcome_order_reviews VALUES(?,?,?,?,?,?,?,?,?)",
                (review_id, order_id, venture_id, reviewer, decision, receipt_id,
                 _canonical(sorted(set(evidence_ids))), notes, now))
            cur = self.op.db.execute(
                "UPDATE outcome_orders SET status=?,updated_at=? WHERE order_id=? "
                "AND status='review'", (target, now, order_id))
            if cur.rowcount != 1:
                raise ValueError(
                    f"order {order_id} status changed concurrently")
            self._replace_dependencies(order_id, "acceptance", evidence_ids)
            self._transition(order_id, "review", target, "delivery_reviewed",
                             reviewer, evidence_ids,
                             {"review_id": review_id, "receipt_id": receipt_id,
                              "decision": decision, "notes": notes})
        return {"review_id": review_id, "status": target}

    def record_outcome(self, order_id: str, venture_id: int, *, metric: str,
                       baseline: Any, realized: Any, observed_at: float,
                       evidence_ids, verification_status: str,
                       actor: str = "operator") -> dict:
        self.op.require(venture_id, "order:outcome", 1, actor)
        order = self._order(order_id, venture_id)
        if order["status"] not in OUTCOME_RECORDABLE_STATES:
            raise ValueError(
                f"order in state {order['status']!r} has no delivery to "
                "record an outcome against")
        package = json.loads(self._package(
            venture_id, order["package_id"], order["package_version"])[0]["contract_json"])
        if metric != package["metric"]:
            raise ValueError("outcome metric differs from purchased package")
        if verification_status != "verified_observed":
            raise ValueError("outcome must be verified observed evidence")
        if not evidence_ids:
            raise ValueError("outcome evidence is required")
        for claim_id in evidence_ids:
            row = self.op.db.execute(
                "SELECT status,verification_status FROM outcome_claims WHERE claim_id=? "
                "AND venture_id=?", (claim_id, venture_id)).fetchone()
            if not row or row["status"] != "active" or row["verification_status"] != "verified":
                raise ValueError("outcome evidence is not current and verified")
        outcome_id = "out-" + uuid.uuid4().hex[:16]
        with self.op._tx("outcome_recorded", "outcome_order", None, actor,
                         order_id=order_id, outcome_id=outcome_id):
            self.op.db.execute(
                "INSERT INTO outcome_records VALUES(?,?,?,?,?,?,?,?,?,?)",
                (outcome_id, order_id, venture_id, metric, _canonical(baseline),
                 _canonical(realized), observed_at, verification_status,
                 _canonical(sorted(set(evidence_ids))), time.time()))
            self._replace_dependencies(order_id, "outcome", evidence_ids)
        return {"outcome_id": outcome_id, "order_status": order["status"],
                "customer_id": order["customer_id"]}

    def propose_settlement(self, order_id: str, venture_id: int, outcome_id: str,
                           *, amount: float, actor: str = "operator") -> dict:
        self.op.require(venture_id, "order:settle", 1, actor)
        self.op._nonnegative(amount, "settlement amount")
        order = self._order(order_id, venture_id)
        existing = self.op.db.execute(
            "SELECT * FROM outcome_settlements WHERE order_id=? AND venture_id=?",
            (order_id, venture_id)).fetchone()
        if existing:
            if existing["outcome_id"] != outcome_id or existing["amount"] != amount:
                raise ValueError("settlement retry differs from existing candidate")
            return {"settlement_id": existing["settlement_id"],
                    "status": order["status"], "payment_executed": False,
                    "replayed": True}
        if order["status"] != "accepted":
            raise ValueError("accepted delivery is required")
        outcome = self.op.db.execute(
            "SELECT * FROM outcome_records WHERE outcome_id=? AND order_id=? "
            "AND venture_id=? AND verification_status='verified_observed'",
            (outcome_id, order_id, venture_id)).fetchone()
        if not outcome:
            raise ValueError("verified observed outcome is required")
        package_row, package = self._package(
            venture_id, order["package_id"], order["package_version"])
        if amount > package["price"]:
            raise ValueError("settlement exceeds purchased package price")
        settlement_id = "set-" + uuid.uuid4().hex[:16]
        now = time.time()
        try:
            with self.op._tx("outcome_settlement_proposed", "outcome_order", None,
                             actor, order_id=order_id, settlement_id=settlement_id):
                self.op.db.execute(
                    "INSERT INTO outcome_settlements VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (settlement_id, order_id, venture_id, package_row["creator_id"],
                     order["currency"], amount, "candidate", outcome_id, now, now))
                cur = self.op.db.execute(
                    "UPDATE outcome_orders SET status='settlement_candidate',updated_at=? "
                    "WHERE order_id=? AND status='accepted'", (now, order_id))
                if cur.rowcount != 1:
                    raise ValueError(
                        f"order {order_id} status changed concurrently")
                self._transition(order_id, "accepted", "settlement_candidate",
                                 "verified_outcome_bound_to_settlement", actor,
                                 json.loads(outcome["evidence_ids_json"]),
                                 {"outcome_id": outcome_id,
                                  "settlement_id": settlement_id, "amount": amount})
        except sqlite3.IntegrityError:
            existing = self.op.db.execute(
                "SELECT * FROM outcome_settlements WHERE order_id=? AND venture_id=?",
                (order_id, venture_id)).fetchone()
            if existing and existing["outcome_id"] == outcome_id and \
                    existing["amount"] == amount:
                return {"settlement_id": existing["settlement_id"],
                        "status": self._order(order_id, venture_id)["status"],
                        "payment_executed": False, "replayed": True}
            raise
        return {"settlement_id": settlement_id,
                "status": "settlement_candidate", "payment_executed": False,
                "replayed": False}

    def cancel_order(self, order_id: str, venture_id: int, *, reason: str,
                     idempotency_key: str, actor: str = "operator") -> dict:
        """Cancel pending work without deleting its audit trail."""
        order = self._order(order_id, venture_id)
        if not reason.strip() or not idempotency_key.strip():
            raise ValueError("cancellation reason and idempotency key are required")
        if actor != order["customer_id"]:
            self.op.require(venture_id, "order:cancel", 1, actor)
        existing = self.op.db.execute(
            "SELECT data_json FROM outcome_order_transitions WHERE order_id=? "
            "AND reason='order_cancelled' ORDER BY id DESC LIMIT 1",
            (order_id,)).fetchone()
        if existing:
            data = json.loads(existing["data_json"])
            if data.get("idempotency_key") != idempotency_key or \
                    data.get("reason") != reason:
                raise ValueError("order is already cancelled by a different request")
            return {"order_id": order_id, "status": "cancelled", "replayed": True}
        if order["status"] not in ACTIVE_ORDER_STATES:
            raise ValueError("only pending work can be cancelled")
        now = time.time()
        with self.op._tx("outcome_order_cancelled", "outcome_order", None, actor,
                         order_id=order_id, idempotency_key=idempotency_key):
            cur = self.op.db.execute(
                "UPDATE outcome_orders SET status='cancelled',updated_at=? WHERE order_id=? "
                "AND status=?", (now, order_id, order["status"]))
            if cur.rowcount != 1:
                raise ValueError(
                    f"order {order_id} status changed concurrently")
            if order["task_id"] is not None:
                self.op.db.execute(
                    "UPDATE tasks SET status='cancelled',updated_at=? WHERE id=? "
                    "AND status IN ('queued','claimed','running')",
                    (now, order["task_id"]))
            self._transition(order_id, order["status"], "cancelled",
                             "order_cancelled", actor, (),
                             {"reason": reason, "idempotency_key": idempotency_key})
        return {"order_id": order_id, "status": "cancelled", "replayed": False}

    def open_dispute(self, order_id: str, venture_id: int, *, reason: str,
                     idempotency_key: str, actor: str = "operator") -> dict:
        order = self._order(order_id, venture_id)
        if not reason.strip() or not idempotency_key.strip():
            raise ValueError("dispute reason and idempotency key are required")
        if actor != order["customer_id"]:
            self.op.require(venture_id, "order:dispute", 1, actor)
        existing = self.op.db.execute(
            "SELECT * FROM outcome_disputes WHERE order_id=? AND idempotency_key=?",
            (order_id, idempotency_key)).fetchone()
        if existing:
            if existing["reason"] != reason:
                raise ValueError("dispute idempotency key reused")
            return {"dispute_id": existing["dispute_id"],
                    "status": existing["status"], "replayed": True}
        if order["status"] in ("deleted", "refunded"):
            raise ValueError("deleted or refunded orders cannot open a dispute")
        dispute_id = "dsp-" + uuid.uuid4().hex[:16]
        now = time.time()
        try:
            with self.op._tx("outcome_dispute_opened", "outcome_order", None, actor,
                             order_id=order_id, dispute_id=dispute_id):
                self.op.db.execute(
                    "INSERT INTO outcome_disputes VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (dispute_id, order_id, venture_id, actor, reason, "open", None,
                     idempotency_key, now, now))
                cur = self.op.db.execute(
                    "UPDATE outcome_orders SET status='disputed',updated_at=? WHERE order_id=? "
                    "AND status=?", (now, order_id, order["status"]))
                if cur.rowcount != 1:
                    raise ValueError(
                        f"order {order_id} status changed concurrently")
                self._transition(order_id, order["status"], "disputed",
                                 "dispute_opened", actor, (),
                                 {"dispute_id": dispute_id, "reason": reason})
        except sqlite3.IntegrityError:
            existing = self.op.db.execute(
                "SELECT * FROM outcome_disputes WHERE order_id=? AND idempotency_key=?",
                (order_id, idempotency_key)).fetchone()
            if existing and existing["reason"] == reason:
                return {"dispute_id": existing["dispute_id"],
                        "status": existing["status"], "replayed": True}
            raise
        return {"dispute_id": dispute_id, "status": "open", "replayed": False}

    def resolve_dispute(self, dispute_id: str, order_id: str, venture_id: int, *,
                        resolution: str, decision: str,
                        actor: str = "operator") -> dict:
        self.op.require(venture_id, "order:dispute", 1, actor)
        order = self._order(order_id, venture_id)
        dispute = self.op.db.execute(
            "SELECT * FROM outcome_disputes WHERE dispute_id=? AND order_id=? "
            "AND venture_id=?", (dispute_id, order_id, venture_id)).fetchone()
        if not dispute:
            raise PermissionDenied("dispute is missing or foreign")
        if dispute["status"] == "resolved":
            if dispute["resolution"] != resolution:
                raise ValueError("dispute was resolved differently")
            return {"dispute_id": dispute_id, "status": "resolved",
                    "order_status": order["status"], "replayed": True}
        targets = {"accept": "accepted", "reject": "rejected",
                   "cancel": "cancelled"}
        if decision not in targets or not resolution.strip():
            raise ValueError("resolution and accept, reject or cancel decision required")
        target = targets[decision]
        now = time.time()
        with self.op._tx("outcome_dispute_resolved", "outcome_order", None, actor,
                         order_id=order_id, dispute_id=dispute_id, decision=decision):
            dcur = self.op.db.execute(
                "UPDATE outcome_disputes SET status='resolved',resolution=?,updated_at=? "
                "WHERE dispute_id=? AND status='open'",
                (resolution, now, dispute_id))
            if dcur.rowcount != 1:
                raise ValueError(
                    f"dispute {dispute_id} status changed concurrently")
            cur = self.op.db.execute(
                "UPDATE outcome_orders SET status=?,updated_at=? WHERE order_id=? "
                "AND status=?", (target, now, order_id, order["status"]))
            if cur.rowcount != 1:
                raise ValueError(
                    f"order {order_id} status changed concurrently")
            self._transition(order_id, order["status"], target,
                             "dispute_resolved", actor, (),
                             {"dispute_id": dispute_id, "decision": decision,
                              "resolution": resolution})
        return {"dispute_id": dispute_id, "status": "resolved",
                "order_status": target, "replayed": False}

    def finalize_settlement(self, order_id: str, venture_id: int, *,
                            settlement_id: str, authorization_ref: str,
                            idempotency_key: str,
                            external_receipt_ref: str | None = None,
                            actor: str = "operator") -> dict:
        """Record final settlement; this method never calls a payment provider."""
        self.op.require(venture_id, "order:finalize", 1, actor)
        order = self._order(order_id, venture_id)
        settlement = self.op.db.execute(
            "SELECT * FROM outcome_settlements WHERE settlement_id=? AND order_id=? "
            "AND venture_id=?", (settlement_id, order_id, venture_id)).fetchone()
        if not settlement:
            raise PermissionDenied("settlement is missing or foreign")
        existing = self.op.db.execute(
            "SELECT * FROM outcome_settlement_receipts WHERE order_id=? "
            "AND idempotency_key=?", (order_id, idempotency_key)).fetchone()
        if existing:
            if existing["settlement_id"] != settlement_id or \
                    existing["authorization_ref"] != authorization_ref or \
                    existing["external_receipt_ref"] != external_receipt_ref:
                raise ValueError("finalization idempotency key reused")
            return {"finalization_id": existing["finalization_id"],
                    "status": "settled", "payment_executed": False,
                    "replayed": True}
        if order["status"] != "settlement_candidate" or \
                settlement["status"] != "candidate":
            raise ValueError("settlement candidate is required")
        if not authorization_ref.strip() or not idempotency_key.strip():
            raise ValueError("authorization and idempotency references are required")
        if settlement["amount"] > 0 and not external_receipt_ref:
            raise ValueError("positive settlement requires an external payment receipt")
        finalization_id = "fin-" + uuid.uuid4().hex[:16]
        now = time.time()
        try:
            with self.op._tx("outcome_settlement_finalized", "outcome_order", None,
                             actor, order_id=order_id,
                             settlement_id=settlement_id):
                self.op.db.execute(
                    "INSERT INTO outcome_settlement_receipts VALUES(?,?,?,?,?,?,?,?,?)",
                    (finalization_id, settlement_id, order_id, venture_id,
                     authorization_ref, external_receipt_ref, idempotency_key,
                     "recorded", now))
                cur = self.op.db.execute(
                    "UPDATE outcome_settlements SET status='settled',updated_at=? "
                    "WHERE settlement_id=? AND status='candidate'",
                    (now, settlement_id))
                if cur.rowcount != 1:
                    raise ValueError(
                        f"settlement {settlement_id} status changed "
                        "concurrently")
                cur = self.op.db.execute(
                    "UPDATE outcome_orders SET status='settled',updated_at=? WHERE order_id=? "
                    "AND status='settlement_candidate'", (now, order_id))
                if cur.rowcount != 1:
                    raise ValueError(
                        f"order {order_id} status changed concurrently")
                self._transition(order_id, "settlement_candidate", "settled",
                                 "settlement_finalized", actor, (),
                                 {"settlement_id": settlement_id,
                                  "finalization_id": finalization_id,
                                  "external_receipt_recorded": bool(external_receipt_ref)})
        except sqlite3.IntegrityError:
            existing = self.op.db.execute(
                "SELECT * FROM outcome_settlement_receipts WHERE settlement_id=?",
                (settlement_id,)).fetchone()
            if existing and existing["authorization_ref"] == authorization_ref and \
                    existing["external_receipt_ref"] == external_receipt_ref:
                return {"finalization_id": existing["finalization_id"],
                        "status": "settled", "payment_executed": False,
                        "replayed": True}
            raise
        return {"finalization_id": finalization_id, "status": "settled",
                "payment_executed": False, "replayed": False}

    def record_refund(self, order_id: str, venture_id: int, *, amount: float,
                      reason: str, authorization_ref: str,
                      idempotency_key: str, actor: str = "operator") -> dict:
        """Record an authorized refund; no provider call is made."""
        self.op.require(venture_id, "order:refund", 1, actor)
        self.op._nonnegative(amount, "refund amount")
        order = self._order(order_id, venture_id)
        existing = self.op.db.execute(
            "SELECT * FROM outcome_refunds WHERE order_id=? AND idempotency_key=?",
            (order_id, idempotency_key)).fetchone()
        if existing:
            if existing["amount"] != amount or existing["reason"] != reason or \
                    existing["authorization_ref"] != authorization_ref:
                raise ValueError("refund idempotency key reused")
            return {"refund_id": existing["refund_id"], "status": "refunded",
                    "payment_executed": False, "replayed": True}
        if order["status"] not in ("disputed", "rejected", "cancelled", "settled"):
            raise ValueError("refund requires a terminal or disputed order")
        settlement = self.op.db.execute(
            "SELECT * FROM outcome_settlements WHERE order_id=? AND venture_id=?",
            (order_id, venture_id)).fetchone()
        maximum = settlement["amount"] if settlement else 0.0
        if amount > maximum:
            raise ValueError("refund exceeds recorded settlement")
        if not reason.strip() or not authorization_ref.strip() or not idempotency_key.strip():
            raise ValueError("refund reason, authorization and idempotency key are required")
        refund_id = "ref-" + uuid.uuid4().hex[:16]
        now = time.time()
        try:
            with self.op._tx("outcome_refund_recorded", "outcome_order", None, actor,
                             order_id=order_id, refund_id=refund_id):
                self.op.db.execute(
                    "INSERT INTO outcome_refunds VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (refund_id, order_id, venture_id, order["currency"], amount,
                     reason, authorization_ref, idempotency_key, "recorded", now))
                if settlement:
                    cur = self.op.db.execute(
                        "UPDATE outcome_settlements SET status='refunded',updated_at=? "
                        "WHERE settlement_id=? AND status=?",
                        (now, settlement["settlement_id"],
                         settlement["status"]))
                    if cur.rowcount != 1:
                        raise ValueError(
                            "settlement "
                            f"{settlement['settlement_id']} status "
                            "changed concurrently")
                cur = self.op.db.execute(
                    "UPDATE outcome_orders SET status='refunded',updated_at=? WHERE order_id=? "
                    "AND status=?", (now, order_id, order["status"]))
                if cur.rowcount != 1:
                    raise ValueError(
                        f"order {order_id} status changed concurrently")
                self._transition(order_id, order["status"], "refunded",
                                 "refund_recorded", actor, (),
                                 {"refund_id": refund_id, "amount": amount,
                                  "payment_executed": False})
        except sqlite3.IntegrityError:
            existing = self.op.db.execute(
                "SELECT * FROM outcome_refunds WHERE order_id=? AND idempotency_key=?",
                (order_id, idempotency_key)).fetchone()
            if existing and existing["amount"] == amount and \
                    existing["reason"] == reason:
                return {"refund_id": existing["refund_id"],
                        "status": "refunded", "payment_executed": False,
                        "replayed": True}
            raise
        return {"refund_id": refund_id, "status": "refunded",
                "payment_executed": False, "replayed": False}

    def delete_claim(self, venture_id: int, claim_id: str, *, deletion_ref: str,
                     actor: str = "operator") -> dict:
        """Delete claim content, preserve a hash tombstone, and invalidate dependants."""
        self.op.require(venture_id, "evidence:delete", 1, actor)
        row = self.op.db.execute(
            "SELECT * FROM outcome_claims WHERE claim_id=? AND venture_id=?",
            (claim_id, venture_id)).fetchone()
        if not row:
            raise PermissionDenied("claim is missing or foreign")
        existing = self.op.db.execute(
            "SELECT * FROM outcome_deletions WHERE venture_id=? AND entity_kind='claim' "
            "AND entity_id=?", (venture_id, claim_id)).fetchone()
        if existing:
            if existing["deletion_ref"] != deletion_ref:
                raise ValueError("claim was deleted under another request")
            return {"claim_id": claim_id, "status": "deleted", "replayed": True}
        if not deletion_ref.strip():
            raise ValueError("deletion reference is required")
        digest = _hash(dict(row))
        deletion_id = "del-" + uuid.uuid4().hex[:16]
        orders = self.op.db.execute(
            "SELECT DISTINCT o.* FROM outcome_orders o JOIN outcome_order_dependencies d "
            "ON d.order_id=o.order_id WHERE d.claim_id=? AND o.venture_id=?",
            (claim_id, venture_id)).fetchall()
        now = time.time()
        affected = []
        with self.op._tx("outcome_claim_deleted", "outcome_claim", None, actor,
                         claim_id=claim_id, deletion_id=deletion_id):
            self.op.db.execute(
                "INSERT INTO outcome_deletions VALUES(?,?,?,?,?,?,?,?)",
                (deletion_id, venture_id, "claim", claim_id, deletion_ref,
                 digest, actor, now))
            self.op.db.execute(
                "UPDATE outcome_claims SET value_json='null',source_id='deleted',"
                "source_owner='deleted',status='deleted' WHERE claim_id=?", (claim_id,))
            for order in orders:
                if order["status"] in ACTIVE_ORDER_STATES:
                    target = "paused_evidence_change"
                elif order["status"] in ("accepted", "settlement_candidate", "settled"):
                    target = "disputed"
                else:
                    continue
                cur = self.op.db.execute(
                    "UPDATE outcome_orders SET status=?,updated_at=? WHERE order_id=? "
                    "AND status=?",
                    (target, now, order["order_id"], order["status"]))
                if cur.rowcount != 1:
                    raise ValueError(
                        f"order {order['order_id']} status changed "
                        "concurrently")
                if order["task_id"] is not None:
                    self.op.db.execute(
                        "UPDATE tasks SET status='cancelled',updated_at=? WHERE id=? "
                        "AND status IN ('queued','claimed','running')",
                        (now, order["task_id"]))
                self._transition(order["order_id"], order["status"], target,
                                 "supporting_claim_deleted", actor, [claim_id],
                                 {"claim_id": claim_id, "deletion_id": deletion_id})
                affected.append(order["order_id"])
        return {"claim_id": claim_id, "status": "deleted",
                "affected_orders": sorted(affected), "replayed": False}

    def delete_order_data(self, order_id: str, venture_id: int, *,
                          deletion_ref: str, actor: str = "operator") -> dict:
        """Irreversibly redact customer payloads while retaining audit hashes."""
        self.op.require(venture_id, "order:delete", 1, actor)
        order = self._order(order_id, venture_id)
        existing = self.op.db.execute(
            "SELECT * FROM outcome_deletions WHERE venture_id=? AND entity_kind='order' "
            "AND entity_id=?", (venture_id, order_id)).fetchone()
        if existing:
            if existing["deletion_ref"] != deletion_ref:
                raise ValueError("order was deleted under another request")
            return {"order_id": order_id, "status": "deleted", "replayed": True}
        if not deletion_ref.strip():
            raise ValueError("deletion reference is required")
        digest = _hash(dict(order))
        deletion_id = "del-" + uuid.uuid4().hex[:16]
        now = time.time()
        tombstone = _canonical({"deleted": True, "contract_hash": order["contract_hash"]})
        customer_tombstone = "deleted:" + hashlib.sha256(
            order["customer_id"].encode()).hexdigest()[:16]
        with self.op._tx("outcome_order_data_deleted", "outcome_order", None, actor,
                         order_id=order_id, deletion_id=deletion_id):
            self.op.db.execute(
                "INSERT INTO outcome_deletions VALUES(?,?,?,?,?,?,?,?)",
                (deletion_id, venture_id, "order", order_id, deletion_ref,
                 digest, actor, now))
            if order["task_id"] is not None:
                self.op.db.execute(
                    "UPDATE tasks SET status='cancelled',payload='{}',updated_at=? "
                    "WHERE id=? AND status IN ('queued','claimed','running')",
                    (now, order["task_id"]))
            self.op.db.execute(
                "UPDATE outcome_delivery_receipts SET payload_json='{}' WHERE order_id=?",
                (order_id,))
            self.op.db.execute(
                "UPDATE outcome_order_reviews SET notes='[deleted]' WHERE order_id=?",
                (order_id,))
            self.op.db.execute(
                "UPDATE outcome_records SET baseline_json='null',realized_json='null' "
                "WHERE order_id=?", (order_id,))
            self.op.db.execute(
                "UPDATE outcome_order_transitions SET data_json=? WHERE order_id=?",
                (_canonical({"deleted": True}), order_id))
            cur = self.op.db.execute(
                "UPDATE outcome_orders SET customer_id=?,contract_json=?,"
                "evidence_ids_json='[]',consent_ref='deleted',consent_status='deleted',"
                "status='deleted',updated_at=? WHERE order_id=? AND status=?",
                (customer_tombstone, tombstone, now, order_id,
                 order["status"]))
            if cur.rowcount != 1:
                raise ValueError(
                    f"order {order_id} status changed concurrently")
            self._transition(order_id, order["status"], "deleted",
                             "order_data_deleted", actor, (),
                             {"deletion_id": deletion_id})
        return {"order_id": order_id, "status": "deleted",
                "replayed": False, "recoverable": False}

    def withdraw_consent(self, order_id: str, venture_id: int, *,
                         consent_ref: str, actor: str) -> dict:
        """Customer or authorized-principal withdrawal stops pending work."""
        order = self._order(order_id, venture_id)
        if order["consent_status"] == "deleted":
            raise ValueError("order data is deleted")
        if actor != order["customer_id"]:
            decision = self.op.require_tenant_access(
                venture_id, actor, "order:consent:withdraw", 1)
            tenant_managed = decision["enforced"] and \
                decision["org_id"] is not None
            if not tenant_managed and actor != "operator":
                raise PermissionDenied(
                    "only the customer or operator may withdraw consent")
        if consent_ref != order["consent_ref"]:
            raise PermissionDenied("consent reference does not match this order")
        if order["consent_status"] == "withdrawn":
            return {"order_id": order_id, "status": order["status"],
                    "replayed": True}
        if order["status"] in ACTIVE_ORDER_STATES:
            target = "cancelled"
        elif order["status"] in ("accepted", "settlement_candidate", "settled"):
            target = "disputed"
        else:
            # already-terminal order: withdrawal is still recorded, but
            # the terminal status (rejected/refunded/cancelled) is kept
            target = order["status"]
        now = time.time()
        with self.op._tx("outcome_order_consent_withdrawn", "outcome_order", None,
                         actor, order_id=order_id, consent_ref=consent_ref):
            cur = self.op.db.execute(
                "UPDATE outcome_orders SET consent_status='withdrawn',status=?,"
                "updated_at=? WHERE order_id=? AND status=?",
                (target, now, order_id, order["status"]))
            if cur.rowcount != 1:
                raise ValueError(
                    f"order {order_id} status changed concurrently")
            if order["task_id"] is not None:
                self.op.db.execute(
                    "UPDATE tasks SET status='cancelled',updated_at=? WHERE id=? "
                    "AND status IN ('queued','claimed','running')",
                    (now, order["task_id"]))
            self._transition(order_id, order["status"], target,
                             "customer_consent_withdrawn", actor, (),
                             {"consent_ref": consent_ref})
        return {"order_id": order_id, "status": target, "replayed": False}

    def replay_order(self, order_id: str, venture_id: int, *,
                     principal_id: str | None = None) -> dict:
        self.op.require_tenant_read(venture_id, principal_id, "order")
        order = self._order(order_id, venture_id)
        transitions = [dict(row) for row in self.op.db.execute(
            "SELECT * FROM outcome_order_transitions WHERE order_id=? ORDER BY id",
            (order_id,)).fetchall()]
        for row in transitions:
            row["evidence_ids"] = json.loads(row.pop("evidence_ids_json"))
            row["data"] = json.loads(row.pop("data_json"))
        dependencies = [dict(row) for row in self.op.db.execute(
            "SELECT d.*,c.status AS claim_status,c.subject,c.verification_status,"
            "c.report_id,c.source_id,c.provenance,c.value_json,c.units,c.currency,"
            "c.period,c.valid_until "
            "FROM outcome_order_dependencies d JOIN outcome_claims c "
            "ON c.claim_id=d.claim_id WHERE d.order_id=? "
            "ORDER BY d.decision_kind,d.claim_id", (order_id,)).fetchall()]
        for dependency in dependencies:
            dependency["value"] = json.loads(dependency.pop("value_json"))
        reviews = [dict(row) for row in self.op.db.execute(
            "SELECT * FROM outcome_order_reviews WHERE order_id=? ORDER BY created_at",
            (order_id,)).fetchall()]
        receipts = [dict(row) for row in self.op.db.execute(
            "SELECT * FROM outcome_delivery_receipts WHERE order_id=? ORDER BY created_at",
            (order_id,)).fetchall()]
        outcomes = [dict(row) for row in self.op.db.execute(
            "SELECT * FROM outcome_records WHERE order_id=? ORDER BY created_at",
            (order_id,)).fetchall()]
        disputes = [dict(row) for row in self.op.db.execute(
            "SELECT * FROM outcome_disputes WHERE order_id=? ORDER BY created_at",
            (order_id,)).fetchall()]
        refunds = [dict(row) for row in self.op.db.execute(
            "SELECT * FROM outcome_refunds WHERE order_id=? ORDER BY created_at",
            (order_id,)).fetchall()]
        settlements = [dict(row) for row in self.op.db.execute(
            "SELECT * FROM outcome_settlements WHERE order_id=? ORDER BY created_at",
            (order_id,)).fetchall()]
        finalizations = [dict(row) for row in self.op.db.execute(
            "SELECT * FROM outcome_settlement_receipts WHERE order_id=? "
            "ORDER BY created_at", (order_id,)).fetchall()]
        deletions = [dict(row) for row in self.op.db.execute(
            "SELECT deletion_id,entity_kind,entity_id,deletion_ref,content_hash,"
            "actor,created_at FROM outcome_deletions WHERE venture_id=? AND "
            "((entity_kind='order' AND entity_id=?) OR (entity_kind='claim' AND "
            "entity_id IN (SELECT claim_id FROM outcome_order_dependencies "
            "WHERE order_id=?))) ORDER BY created_at",
            (venture_id, order_id, order_id)).fetchall()]
        task = None
        if order["task_id"] is not None:
            task_row = self.op.db.execute(
                "SELECT id,kind,status,budget_cap,cost_incurred,budget_reserved,"
                "created_at,updated_at FROM tasks WHERE id=? AND venture_id=?",
                (order["task_id"], venture_id)).fetchone()
            task = dict(task_row) if task_row else None
        corrections = [row for row in transitions
                       if row["reason"] in
                       ("supporting_claim_superseded", "supporting_claim_deleted")]
        return {"order_id": order_id, "current_status": order["status"],
                "contract_hash": order["contract_hash"],
                "contract": json.loads(order["contract_json"]),
                "consent": {"status": order["consent_status"],
                            "expires_at": order["consent_expires_at"]},
                "budget": {"cap": order["budget_cap"],
                           "currency": order["currency"]},
                "task": task,
                "transitions": transitions, "dependencies": dependencies,
                "correction_pauses": corrections, "operator_reviews": reviews,
                "delivery_receipts": receipts, "outcomes": outcomes,
                "disputes": disputes, "refunds": refunds,
                "settlements": settlements, "finalizations": finalizations,
                "deletions": deletions,
                "event_chain_valid": self.op.verify_event_chain()["ok"]}
