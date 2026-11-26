"""Evidence-bound commercial-readiness gates for AEAN.

This contract checks whether required reviews and procedures are documented and
current.  It never determines legal compliance, grants authority, or authorizes
payments.  All evidence must already be committed through the independent
kernel report-verification path.
"""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import time
import uuid
from typing import Any, Mapping

from .evidence_guard import report_snapshot
from .kernel import PermissionDenied


CONTRACT = "commercial-readiness-v1"
DETERMINATIONS = {"present", "not_applicable", "unresolved", "rejected"}
REVIEW_DECISIONS = {"approved", "rejected"}
EVIDENCE_KINDS = {
    "authoritative_source", "professional_review", "provider_approval",
    "internal_procedure", "executed_agreement", "test_receipt",
}

# A globally valid evidence label is not automatically adequate for every
# control.  These Gate-A rules prevent an internal checklist from standing in
# for a professional data-role assessment, and prevent prose from standing in
# for executable no-commerce/deletion evidence.  Existing records are checked
# again during assessment so a database created under an older policy fails
# closed rather than being grandfathered silently.
RESEARCH_CONTROL_EVIDENCE_KINDS = {
    "consent_and_withdrawal": {"internal_procedure", "professional_review"},
    "data_role_and_odpc_assessment": {"professional_review"},
    "privacy_notice": {"internal_procedure", "professional_review"},
    "deletion_and_correction_procedure": {"test_receipt", "professional_review"},
    "direct_marketing_assessment": {"authoritative_source", "professional_review"},
    "incident_and_complaint_route": {"internal_procedure", "professional_review"},
    "no_commerce_execution_boundary": {"test_receipt"},
}

RESEARCH_CONTROLS = (
    ("consent_and_withdrawal", False),
    ("data_role_and_odpc_assessment", False),
    ("privacy_notice", False),
    ("deletion_and_correction_procedure", False),
    ("direct_marketing_assessment", True),
    ("incident_and_complaint_route", False),
    ("no_commerce_execution_boundary", False),
)
PAID_CONTROLS = RESEARCH_CONTROLS + (
    ("business_registration_review", False),
    ("tax_vat_etims_review", False),
    ("customer_terms_and_cancellation", False),
    ("invoice_and_financial_journal", False),
    ("merchant_provider_approval", False),
    ("provider_hosted_payment_data", False),
    ("cross_border_eligibility_procedure", True),
    ("contribution_margin_review", False),
)
MARKETPLACE_CONTROLS = PAID_CONTROLS + (
    ("vendor_distribution_agreements", False),
    ("marketplace_payment_provider_approval", False),
    ("payment_legal_classification", False),
    ("seller_kyb_sanctions_fraud", False),
    ("double_entry_reconciliation_reserves", False),
    ("entitlement_fulfillment_revocation", False),
    ("marketplace_terms_and_liability", False),
    ("settlement_refund_dispute_recovery", False),
    ("cross_border_data_transfer_review", False),
    ("independent_security_legal_review", False),
)
STAGES = {
    "research_pilot": RESEARCH_CONTROLS,
    "paid_advisory": PAID_CONTROLS,
    "marketplace_commerce": MARKETPLACE_CONTROLS,
}
KNOWN_CONTROLS = {name for controls in STAGES.values() for name, _ in controls}

SCHEMA = """
CREATE TABLE IF NOT EXISTS commercial_readiness_records(
  record_id TEXT PRIMARY KEY,
  venture_id INTEGER NOT NULL,
  control_name TEXT NOT NULL,
  determination TEXT NOT NULL,
  jurisdiction TEXT NOT NULL,
  evidence_kind TEXT NOT NULL,
  source_id TEXT NOT NULL,
  report_id INTEGER NOT NULL,
  report_snapshot_json TEXT NOT NULL,
  reviewed_by TEXT NOT NULL,
  reviewed_at REAL NOT NULL,
  expires_at REAL,
  notes TEXT NOT NULL,
  supersedes TEXT,
  lifecycle_status TEXT NOT NULL,
  idempotency_key TEXT NOT NULL,
  payload_hash TEXT NOT NULL,
  created_at REAL NOT NULL,
  UNIQUE(venture_id,idempotency_key));
CREATE UNIQUE INDEX IF NOT EXISTS commercial_readiness_one_active
  ON commercial_readiness_records(venture_id,control_name)
  WHERE lifecycle_status='active';
CREATE TABLE IF NOT EXISTS commercial_readiness_reviews(
  review_id TEXT PRIMARY KEY,
  venture_id INTEGER NOT NULL,
  stage TEXT NOT NULL,
  decision TEXT NOT NULL,
  control_snapshot_hash TEXT NOT NULL,
  assessment_json TEXT NOT NULL,
  reviewed_by TEXT NOT NULL,
  reviewed_at REAL NOT NULL,
  notes TEXT NOT NULL,
  idempotency_key TEXT NOT NULL,
  payload_hash TEXT NOT NULL,
  created_at REAL NOT NULL,
  UNIQUE(venture_id,idempotency_key));
CREATE INDEX IF NOT EXISTS commercial_readiness_review_stage
  ON commercial_readiness_reviews(venture_id,stage,created_at);
"""


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def _hash(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode()).hexdigest()


class CommercialReadinessService:
    def __init__(self, operator):
        self.op = operator
        self.op.db.execute("PRAGMA busy_timeout=5000")
        self.op.db.executescript(SCHEMA)
        self.op.db.commit()

    def _venture(self, venture_id: int) -> None:
        row = self.op.db.execute(
            "SELECT status FROM ventures WHERE id=?", (venture_id,)).fetchone()
        if not row or row["status"] != "active":
            raise PermissionDenied("venture is missing or inactive")

    def _binding(self, venture_id: int, report_id: int, source_id: str,
                 *, principal_id: str | None = None) -> dict:
        try:
            snapshot = report_snapshot(
                self.op, report_id, venture_id,
                principal_id=principal_id)
        except PermissionError as exc:
            raise PermissionDenied(
                "current independently reviewed report required") from exc
        artifact_ids = snapshot["artifact_ids"]
        if not artifact_ids:
            raise PermissionDenied("readiness report has no source artifact")
        placeholders = ",".join("?" for _ in artifact_ids)
        row = self.op.db.execute(
            "SELECT 1 FROM artifacts WHERE venture_id=? AND source_id=? "
            f"AND id IN ({placeholders})",
            [venture_id, source_id, *artifact_ids]).fetchone()
        if not row:
            raise PermissionDenied("source is absent from the reviewed report")
        verification = self.op.db.execute(
            "SELECT verifier_id FROM verifications WHERE report_id=? "
            "ORDER BY id DESC LIMIT 1", (report_id,)).fetchone()
        verifier_id = verification["verifier_id"] if verification else None
        if not verifier_id or self.op.agent_role(verifier_id) != "verifier":
            raise PermissionDenied(
                "commercial-readiness evidence requires a registered verifier")
        return {**snapshot, "verifier_id": verifier_id,
                "verifier_role": "verifier"}

    def _validate_control_record(self, venture_id: int,
                                 record: Mapping[str, Any], *,
                                 actor: str) -> dict:
        control = record.get("control_name")
        determination = record.get("determination")
        evidence_kind = record.get("evidence_kind")
        if control not in KNOWN_CONTROLS:
            raise ValueError("unknown commercial-readiness control")
        if determination not in DETERMINATIONS:
            raise ValueError("invalid determination")
        if evidence_kind not in EVIDENCE_KINDS:
            raise ValueError("invalid evidence kind")
        allowed_evidence = RESEARCH_CONTROL_EVIDENCE_KINDS.get(control)
        if allowed_evidence is not None and evidence_kind not in allowed_evidence:
            raise ValueError(
                f"{control} requires evidence kind in "
                f"{sorted(allowed_evidence)}")
        for name in ("jurisdiction", "source_id", "reviewed_by", "notes"):
            if not isinstance(record.get(name), str) or not record[name].strip():
                raise ValueError(f"{name} is required")
        reviewed_at = record.get("reviewed_at")
        expires_at = record.get("expires_at")
        for value, label in ((reviewed_at, "reviewed_at"),
                             (expires_at, "expires_at")):
            if value is not None and (isinstance(value, bool) or
                    not isinstance(value, (int, float)) or
                    not math.isfinite(value)):
                raise ValueError(f"{label} must be a finite timestamp")
        if reviewed_at is None:
            raise ValueError("reviewed_at is required")
        if reviewed_at > time.time() + 1:
            raise ValueError("reviewed_at cannot be in the future")
        if expires_at is not None and expires_at <= reviewed_at:
            raise ValueError("expires_at must be later than reviewed_at")
        report_id = record.get("report_id")
        if isinstance(report_id, bool) or not isinstance(report_id, int):
            raise ValueError("report_id must be an integer")
        binding = self._binding(
            venture_id, report_id, record["source_id"],
            principal_id=actor)
        if evidence_kind == "professional_review" and \
                record["reviewed_by"] != binding["verifier_id"]:
            raise PermissionDenied(
                "professional review must name the bound report verifier")
        return {
            "control_name": control, "determination": determination,
            "jurisdiction": record["jurisdiction"],
            "evidence_kind": evidence_kind, "source_id": record["source_id"],
            "report_id": report_id, "reviewed_by": record["reviewed_by"],
            "reviewed_at": float(reviewed_at), "expires_at": expires_at,
            "notes": record["notes"], "supersedes": record.get("supersedes"),
            "binding": binding,
        }

    @staticmethod
    def _control_payload(validated: Mapping[str, Any]) -> dict:
        return {
            "control_name": validated["control_name"],
            "determination": validated["determination"],
            "jurisdiction": validated["jurisdiction"],
            "evidence_kind": validated["evidence_kind"],
            "source_id": validated["source_id"],
            "report_id": validated["report_id"],
            "reviewed_by": validated["reviewed_by"],
            "reviewed_at": validated["reviewed_at"],
            "expires_at": validated["expires_at"],
            "notes": validated["notes"],
            "supersedes": validated["supersedes"],
        }

    def _idempotency_hit(self, venture_id: int, idempotency_key: str,
                         payload_hash: str) -> dict | None:
        existing = self.op.db.execute(
            "SELECT * FROM commercial_readiness_records WHERE venture_id=? "
            "AND idempotency_key=?", (venture_id, idempotency_key)).fetchone()
        if not existing:
            return None
        if existing["payload_hash"] != payload_hash:
            raise ValueError("readiness idempotency key reused")
        return {"record_id": existing["record_id"],
                "control_name": existing["control_name"],
                "determination": existing["determination"],
                "replayed": True}

    def _control_state(self, venture_id: int, control: str,
                       supersedes) -> dict | None:
        old = None
        if supersedes:
            old = self.op.db.execute(
                "SELECT * FROM commercial_readiness_records WHERE record_id=? "
                "AND venture_id=?", (supersedes, venture_id)).fetchone()
            if not old or old["lifecycle_status"] != "active":
                raise ValueError("superseded readiness record is missing or inactive")
            if old["control_name"] != control:
                raise PermissionDenied("correction changes readiness control")
        elif self.op.db.execute(
                "SELECT 1 FROM commercial_readiness_records WHERE venture_id=? "
                "AND control_name=? AND lifecycle_status='active'",
                (venture_id, control)).fetchone():
            raise ValueError("active control exists; record an explicit correction")
        return old

    def record_control(self, venture_id: int, record: Mapping[str, Any], *,
                       idempotency_key: str,
                       actor: str = "operator") -> dict:
        self._venture(venture_id)
        self.op.require(venture_id, "compliance:record", 1, actor)
        validated = self._validate_control_record(
            venture_id, record, actor=actor)
        payload = self._control_payload(validated)
        payload_hash = _hash(payload)
        replay = self._idempotency_hit(venture_id, idempotency_key,
                                       payload_hash)
        if replay:
            return replay
        old = self._control_state(
            venture_id, validated["control_name"], validated["supersedes"])
        record_id = "cr-" + uuid.uuid4().hex[:16]
        try:
            with self.op._tx("commercial_readiness_recorded",
                             "commercial_readiness", None, actor,
                             record_id=record_id,
                             control_name=validated["control_name"],
                             determination=validated["determination"]):
                if old:
                    self.op.db.execute(
                        "UPDATE commercial_readiness_records SET "
                        "lifecycle_status='superseded' WHERE record_id=?",
                        (validated["supersedes"],))
                self.op.db.execute(
                    "INSERT INTO commercial_readiness_records VALUES("
                    "?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (record_id, venture_id, validated["control_name"],
                     validated["determination"], validated["jurisdiction"],
                     validated["evidence_kind"], validated["source_id"],
                     validated["report_id"],
                     _canonical(validated["binding"]),
                     validated["reviewed_by"], validated["reviewed_at"],
                     validated["expires_at"], validated["notes"],
                     validated["supersedes"], "active", idempotency_key,
                     payload_hash, time.time()))
        except sqlite3.IntegrityError:
            existing = self.op.db.execute(
                "SELECT * FROM commercial_readiness_records WHERE venture_id=? "
                "AND idempotency_key=?", (venture_id, idempotency_key)).fetchone()
            if existing and existing["payload_hash"] == payload_hash:
                return {"record_id": existing["record_id"],
                        "control_name": existing["control_name"],
                        "determination": existing["determination"],
                        "replayed": True}
            raise
        return {"record_id": record_id,
                "control_name": validated["control_name"],
                "determination": validated["determination"],
                "replayed": False}

    def check_control(self, venture_id: int, record: Mapping[str, Any], *,
                      idempotency_key: str,
                      actor: str = "operator") -> dict:
        """Validate a control record exactly as ``record_control`` would,
        without writing a readiness record or emitting an event."""
        self._venture(venture_id)
        self.op.require(venture_id, "compliance:record", 1, actor)
        validated = self._validate_control_record(
            venture_id, record, actor=actor)
        payload = self._control_payload(validated)
        payload_hash = _hash(payload)
        existing = self.op.db.execute(
            "SELECT record_id,payload_hash,control_name,determination FROM "
            "commercial_readiness_records WHERE venture_id=? "
            "AND idempotency_key=?", (venture_id, idempotency_key)).fetchone()
        if existing:
            if existing["payload_hash"] != payload_hash:
                raise ValueError("readiness idempotency key reused")
            return {"status": "would_replay", "recorded": False,
                    "record_id": existing["record_id"],
                    "control_name": existing["control_name"],
                    "determination": existing["determination"],
                    "authority_granted": False, "payment_authorized": False,
                    "legal_clearance": False,
                    "pilot_execution_authorized": False}
        old = self._control_state(
            venture_id, validated["control_name"], validated["supersedes"])
        return {"status": "ready_to_record", "recorded": False,
                "control_name": validated["control_name"],
                "determination": validated["determination"],
                "evidence_kind": validated["evidence_kind"],
                "report_id": validated["report_id"],
                "reviewed_by": validated["reviewed_by"],
                "reviewed_at": validated["reviewed_at"],
                "expires_at": validated["expires_at"],
                "supersedes": validated["supersedes"],
                "supersedes_record_id": (old["record_id"] if old else None),
                "binding": validated["binding"],
                "authority_granted": False, "payment_authorized": False,
                "legal_clearance": False,
                "pilot_execution_authorized": False}

    def assess(self, venture_id: int, stage: str, *,
               actor: str = "operator", as_of: float | None = None) -> dict:
        self._venture(venture_id)
        self.op.require(venture_id, "compliance:assess", 1, actor)
        if stage not in STAGES:
            raise ValueError("unknown commercial stage")
        now = time.time() if as_of is None else as_of
        if isinstance(now, bool) or not isinstance(now, (int, float)) or \
                not math.isfinite(now):
            raise ValueError("as_of must be a finite timestamp")
        checks = []
        for control, allow_na in STAGES[stage]:
            row = self.op.db.execute(
                "SELECT * FROM commercial_readiness_records WHERE venture_id=? "
                "AND control_name=? AND lifecycle_status='active'",
                (venture_id, control)).fetchone()
            failures = []
            if row is None:
                determination = "missing"
                failures.append("missing_record")
                record_id = None
            else:
                determination = row["determination"]
                record_id = row["record_id"]
                allowed_evidence = RESEARCH_CONTROL_EVIDENCE_KINDS.get(control)
                if allowed_evidence is not None and \
                        row["evidence_kind"] not in allowed_evidence:
                    failures.append("evidence_kind_not_allowed")
                if row["expires_at"] is not None and row["expires_at"] <= now:
                    failures.append("review_expired")
                try:
                    current = self._binding(
                        venture_id, row["report_id"], row["source_id"],
                        principal_id=actor)
                    if _canonical(current) != row["report_snapshot_json"]:
                        failures.append("evidence_snapshot_changed")
                except PermissionDenied:
                    failures.append("reviewed_evidence_unavailable")
                if determination == "present":
                    pass
                elif determination == "not_applicable" and allow_na:
                    pass
                elif determination == "not_applicable":
                    failures.append("not_applicable_not_allowed")
                else:
                    failures.append(f"determination_{determination}")
            checks.append({
                "control_name": control, "record_id": record_id,
                "determination": determination,
                "evidence_kind": (None if row is None else row["evidence_kind"]),
                "allowed_evidence_kinds": sorted(
                    RESEARCH_CONTROL_EVIDENCE_KINDS.get(control, EVIDENCE_KINDS)),
                "allow_not_applicable": allow_na,
                "satisfied": not failures, "failures": sorted(failures),
            })
        blockers = [row for row in checks if not row["satisfied"]]
        snapshot = [(row["control_name"], row["record_id"],
                     row["determination"], row["evidence_kind"],
                     row["failures"]) for row in checks]
        control_snapshot_hash = _hash(snapshot)
        latest_review = self.op.db.execute(
            "SELECT review_id,decision,control_snapshot_hash,reviewed_by,"
            "reviewed_at,notes FROM commercial_readiness_reviews "
            "WHERE venture_id=? AND stage=? ORDER BY created_at DESC,review_id "
            "DESC LIMIT 1", (venture_id, stage)).fetchone()
        if latest_review is None:
            human_review = {"status": "not_reviewed", "review_id": None}
        elif latest_review["control_snapshot_hash"] != control_snapshot_hash:
            human_review = {
                "status": "stale", "review_id": latest_review["review_id"],
                "decision": latest_review["decision"],
                "reviewed_by": latest_review["reviewed_by"],
                "reviewed_at": latest_review["reviewed_at"],
                "notes": latest_review["notes"],
            }
        else:
            human_review = {
                "status": latest_review["decision"],
                "review_id": latest_review["review_id"],
                "decision": latest_review["decision"],
                "reviewed_by": latest_review["reviewed_by"],
                "reviewed_at": latest_review["reviewed_at"],
                "notes": latest_review["notes"],
            }
        return {
            "contract": CONTRACT, "venture_id": venture_id, "stage": stage,
            "status": ("ready_for_human_review" if not blockers else "blocked"),
            "checks": checks, "blocker_count": len(blockers),
            "control_snapshot_hash": control_snapshot_hash,
            "human_review": human_review,
            "event_chain_valid": self.op.verify_event_chain()["ok"],
            "readiness_only": True,
            "authority_granted": False,
            "payment_authorized": False,
            "legal_clearance": False,
            "pilot_execution_authorized": False,
        }

    def review(self, venture_id: int, stage: str, *, decision: str,
               expected_snapshot_hash: str, notes: str,
               idempotency_key: str, reviewed_by: str = "operator",
               actor: str = "operator") -> dict:
        """Bind a human decision to the current readiness snapshot.

        Review is evidence about an operator decision only. Even an approved
        review grants no legal clearance, payment permission, customer consent
        or authority to execute the pilot.
        """
        self._venture(venture_id)
        self.op.require(venture_id, "compliance:review", 1, actor)
        if stage not in STAGES:
            raise ValueError("unknown commercial stage")
        if decision not in REVIEW_DECISIONS:
            raise ValueError("invalid readiness review decision")
        for value, label in ((expected_snapshot_hash, "expected_snapshot_hash"),
                             (notes, "notes"),
                             (reviewed_by, "reviewed_by"),
                             (idempotency_key, "idempotency_key")):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{label} is required")

        payload = {
            "stage": stage, "decision": decision,
            "control_snapshot_hash": expected_snapshot_hash,
            "reviewed_by": reviewed_by, "notes": notes,
        }
        payload_hash = _hash(payload)
        existing = self.op.db.execute(
            "SELECT * FROM commercial_readiness_reviews WHERE venture_id=? "
            "AND idempotency_key=?", (venture_id, idempotency_key)).fetchone()
        if existing:
            if existing["payload_hash"] != payload_hash:
                raise ValueError("readiness review idempotency key reused")
            return {
                "review_id": existing["review_id"],
                "stage": existing["stage"], "decision": existing["decision"],
                "control_snapshot_hash": existing["control_snapshot_hash"],
                "replayed": True, "readiness_only": True,
                "authority_granted": False, "payment_authorized": False,
                "legal_clearance": False, "pilot_execution_authorized": False,
            }

        assessment = self.assess(venture_id, stage, actor=actor)
        if assessment["status"] != "ready_for_human_review":
            raise PermissionDenied(
                "blocked readiness assessment cannot be approved or rejected")
        if assessment["control_snapshot_hash"] != expected_snapshot_hash:
            raise PermissionDenied("readiness snapshot changed before review")
        reviewed_at = time.time()

        review_id = "crv-" + uuid.uuid4().hex[:16]
        assessment_json = _canonical(assessment)
        try:
            with self.op._tx(
                    "commercial_readiness_reviewed", "commercial_readiness",
                    None, actor, review_id=review_id, stage=stage,
                    decision=decision,
                    control_snapshot_hash=expected_snapshot_hash):
                self.op.db.execute(
                    "INSERT INTO commercial_readiness_reviews VALUES("
                    "?,?,?,?,?,?,?,?,?,?,?,?)",
                    (review_id, venture_id, stage, decision,
                     expected_snapshot_hash, assessment_json, reviewed_by,
                     reviewed_at, notes, idempotency_key, payload_hash,
                     reviewed_at))
        except sqlite3.IntegrityError:
            existing = self.op.db.execute(
                "SELECT * FROM commercial_readiness_reviews WHERE venture_id=? "
                "AND idempotency_key=?", (venture_id, idempotency_key)).fetchone()
            if existing and existing["payload_hash"] == payload_hash:
                return {
                    "review_id": existing["review_id"],
                    "stage": existing["stage"],
                    "decision": existing["decision"],
                    "control_snapshot_hash": existing["control_snapshot_hash"],
                    "replayed": True, "readiness_only": True,
                    "authority_granted": False, "payment_authorized": False,
                    "legal_clearance": False,
                    "pilot_execution_authorized": False,
                }
            raise
        return {
            "review_id": review_id, "stage": stage, "decision": decision,
            "control_snapshot_hash": expected_snapshot_hash,
            "replayed": False, "readiness_only": True,
            "authority_granted": False, "payment_authorized": False,
            "legal_clearance": False, "pilot_execution_authorized": False,
        }
