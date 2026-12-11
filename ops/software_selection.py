"""Evidence-bound software selection for AEAN's first procurement service.

This is a recommendation workflow, not a purchasing or provisioning system.
Products and offers are separate records; vendors and payment recipients are
separate identities. Every consequential product/price assertion is bound to
an independently reviewed kernel report. A review approves the quality of the
recommendation only and never grants purchase authority.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import time
import uuid
from collections import defaultdict
from typing import Any, Mapping

from .evidence_guard import report_snapshot
from .kernel import PermissionDenied


CONTRACT = "software-selection-v1"
_ID = re.compile(r"^[a-z0-9][a-z0-9._:@-]*$")
_CURRENCY = re.compile(r"^[A-Z]{3}$")
_PERIODS = {"one_time", "month", "year", "usage"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS software_products(
  product_id TEXT NOT NULL, version INTEGER NOT NULL,
  venture_id INTEGER NOT NULL, vendor_id TEXT NOT NULL,
  name TEXT NOT NULL, category TEXT NOT NULL, product_type TEXT NOT NULL,
  status TEXT NOT NULL, created_at REAL NOT NULL,
  PRIMARY KEY(product_id,version,venture_id));
CREATE TABLE IF NOT EXISTS software_product_claims(
  claim_id TEXT PRIMARY KEY, venture_id INTEGER NOT NULL,
  product_id TEXT NOT NULL, product_version INTEGER NOT NULL,
  subject TEXT NOT NULL, value_json TEXT NOT NULL,
  asserted_by TEXT NOT NULL, source_id TEXT NOT NULL,
  report_id INTEGER NOT NULL, report_snapshot_json TEXT NOT NULL,
  provenance TEXT NOT NULL, valid_until REAL,
  supersedes TEXT, status TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS software_offers(
  offer_id TEXT PRIMARY KEY, venture_id INTEGER NOT NULL,
  product_id TEXT NOT NULL, product_version INTEGER NOT NULL,
  vendor_id TEXT NOT NULL, payment_recipient_id TEXT NOT NULL,
  amount_minor INTEGER NOT NULL, currency TEXT NOT NULL,
  billing_period TEXT NOT NULL, effective_from REAL NOT NULL,
  effective_until REAL, resale_rights_status TEXT NOT NULL,
  source_id TEXT NOT NULL, report_id INTEGER NOT NULL,
  report_snapshot_json TEXT NOT NULL, status TEXT NOT NULL,
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS software_selection_cases(
  case_id TEXT PRIMARY KEY, venture_id INTEGER NOT NULL,
  customer_alias TEXT NOT NULL, requirements_json TEXT NOT NULL,
  consent_ref TEXT NOT NULL, consent_status TEXT NOT NULL,
  consent_expires_at REAL NOT NULL, budget_minor INTEGER NOT NULL,
  currency TEXT NOT NULL, billing_period TEXT NOT NULL,
  idempotency_key TEXT NOT NULL, status TEXT NOT NULL,
  created_at REAL NOT NULL, updated_at REAL NOT NULL,
  UNIQUE(venture_id,idempotency_key));
CREATE TABLE IF NOT EXISTS software_selection_results(
  result_id TEXT PRIMARY KEY, case_id TEXT NOT NULL,
  venture_id INTEGER NOT NULL, idempotency_key TEXT NOT NULL,
  request_hash TEXT NOT NULL, decision TEXT NOT NULL,
  comparison_json TEXT NOT NULL, dependency_hash TEXT NOT NULL,
  status TEXT NOT NULL, created_at REAL NOT NULL,
  UNIQUE(case_id,idempotency_key));
CREATE TABLE IF NOT EXISTS software_selection_dependencies(
  result_id TEXT NOT NULL, dependency_kind TEXT NOT NULL,
  dependency_id TEXT NOT NULL, snapshot_hash TEXT NOT NULL,
  PRIMARY KEY(result_id,dependency_kind,dependency_id));
CREATE TABLE IF NOT EXISTS software_selection_reviews(
  review_id TEXT PRIMARY KEY, result_id TEXT NOT NULL,
  case_id TEXT NOT NULL, venture_id INTEGER NOT NULL,
  reviewer TEXT NOT NULL, decision TEXT NOT NULL,
  notes TEXT NOT NULL, created_at REAL NOT NULL);
"""


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def _hash(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode()).hexdigest()


def _slug(value: Any, label: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError(f"{label} must be a lowercase identifier")
    return value


def _minor(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{label} must be a nonnegative integer in minor units")
    return value


class SoftwareSelectionService:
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

    def _product(self, venture_id: int, product_id: str, version: int):
        row = self.op.db.execute(
            "SELECT * FROM software_products WHERE venture_id=? AND product_id=? "
            "AND version=?", (venture_id, product_id, version)).fetchone()
        if not row:
            raise PermissionDenied("product is missing or belongs to another venture")
        return row

    def _case(self, venture_id: int, case_id: str):
        row = self.op.db.execute(
            "SELECT * FROM software_selection_cases WHERE venture_id=? AND case_id=?",
            (venture_id, case_id)).fetchone()
        if not row:
            raise PermissionDenied("selection case is missing or foreign")
        return row

    def _binding(self, venture_id: int, report_id: int, source_id: str,
                 *, principal_id: str | None = None) -> dict:
        try:
            snapshot = report_snapshot(
                self.op, report_id, venture_id,
                principal_id=principal_id)
        except PermissionError as exc:
            raise PermissionDenied("current independently reviewed report required") from exc
        placeholders = ",".join("?" for _ in snapshot["artifact_ids"])
        if not placeholders:
            raise PermissionDenied("report has no source artifact")
        params = [venture_id, source_id, *snapshot["artifact_ids"]]
        row = self.op.db.execute(
            "SELECT 1 FROM artifacts WHERE venture_id=? AND source_id=? "
            f"AND id IN ({placeholders})", params).fetchone()
        if not row:
            raise PermissionDenied("source is absent from the reviewed report")
        return snapshot

    def register_product(self, venture_id: int, product: Mapping[str, Any], *,
                         actor: str = "operator") -> dict:
        self._venture(venture_id)
        self.op.require(venture_id, "software:catalog", 1, actor)
        product_id = _slug(product.get("product_id"), "product_id")
        vendor_id = _slug(product.get("vendor_id"), "vendor_id")
        version = product.get("version")
        if isinstance(version, bool) or not isinstance(version, int) or version < 1:
            raise ValueError("version must be an integer >= 1")
        for field in ("name", "category", "product_type"):
            if not isinstance(product.get(field), str) or not product[field].strip():
                raise ValueError(f"{field} is required")
        existing = self.op.db.execute(
            "SELECT * FROM software_products WHERE venture_id=? AND product_id=? "
            "AND version=?", (venture_id, product_id, version)).fetchone()
        payload = {key: product[key] for key in
                   ("product_id", "version", "vendor_id", "name", "category",
                    "product_type")}
        if existing:
            stored = {key: existing[key] for key in payload}
            if stored != payload:
                raise ValueError("product version is immutable")
            return {**payload, "status": existing["status"], "replayed": True}
        now = time.time()
        with self.op._tx("software_product_registered", "software_product", None,
                         actor, product_id=product_id, version=version):
            self.op.db.execute(
                "INSERT INTO software_products VALUES(?,?,?,?,?,?,?,?,?)",
                (product_id, version, venture_id, vendor_id, product["name"],
                 product["category"], product["product_type"], "listed", now))
        return {**payload, "status": "listed", "replayed": False}

    def record_claim(self, venture_id: int, claim: Mapping[str, Any], *,
                     actor: str = "operator") -> dict:
        self._venture(venture_id)
        self.op.require(venture_id, "software:catalog", 1, actor)
        claim_id = _slug(claim.get("claim_id"), "claim_id")
        product_id = _slug(claim.get("product_id"), "product_id")
        version = claim.get("product_version")
        product = self._product(venture_id, product_id, version)
        subject = claim.get("subject")
        if not isinstance(subject, str) or not subject.strip():
            raise ValueError("claim subject is required")
        if "value" not in claim:
            raise ValueError("claim value is required; unknown is not zero")
        if claim.get("asserted_by") != product["vendor_id"]:
            raise PermissionDenied("claim assertion authority differs from product vendor")
        provenance = claim.get("provenance")
        if provenance not in ("observed", "reported_by_source"):
            raise ValueError("catalog claims require empirical provenance")
        valid_until = claim.get("valid_until")
        if valid_until is not None and (isinstance(valid_until, bool) or
                not isinstance(valid_until, (int, float)) or
                not math.isfinite(valid_until)):
            raise ValueError("valid_until must be a finite timestamp")
        binding = self._binding(
            venture_id, int(claim.get("report_id")), claim.get("source_id"),
            principal_id=actor)
        if binding["provenance"] != provenance:
            raise ValueError("claim provenance differs from reviewed report")
        supersedes = claim.get("supersedes")
        old = None
        if supersedes:
            old = self.op.db.execute(
                "SELECT * FROM software_product_claims WHERE claim_id=? AND venture_id=?",
                (supersedes, venture_id)).fetchone()
            if not old or old["status"] != "active":
                raise ValueError("superseded claim is missing or inactive")
            if (old["product_id"], old["product_version"], old["subject"],
                    old["asserted_by"]) != (product_id, version, subject,
                                             claim["asserted_by"]):
                raise PermissionDenied("correction authority or subject differs")
        payload = {
            "product_id": product_id, "product_version": version,
            "subject": subject, "value": claim["value"],
            "asserted_by": claim["asserted_by"], "source_id": claim["source_id"],
            "report_id": int(claim["report_id"]), "provenance": provenance,
            "valid_until": valid_until, "supersedes": supersedes,
        }
        existing = self.op.db.execute(
            "SELECT * FROM software_product_claims WHERE claim_id=?", (claim_id,)).fetchone()
        if existing:
            stored = {
                "product_id": existing["product_id"],
                "product_version": existing["product_version"],
                "subject": existing["subject"],
                "value": json.loads(existing["value_json"]),
                "asserted_by": existing["asserted_by"],
                "source_id": existing["source_id"], "report_id": existing["report_id"],
                "provenance": existing["provenance"],
                "valid_until": existing["valid_until"],
                "supersedes": existing["supersedes"],
            }
            if stored != payload:
                raise ValueError("claim id is immutable")
            return {"claim_id": claim_id, "replayed": True, "stale_results": []}
        now = time.time()
        stale_results = []
        with self.op._tx("software_claim_recorded", "software_claim", None, actor,
                         claim_id=claim_id, supersedes=supersedes):
            self.op.db.execute(
                "INSERT INTO software_product_claims VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (claim_id, venture_id, product_id, version, subject,
                 _canonical(claim["value"]), claim["asserted_by"], claim["source_id"],
                 int(claim["report_id"]), _canonical(binding), provenance, valid_until,
                 supersedes, "active", now))
            if old:
                superseded = self.op.db.execute(
                    "UPDATE software_product_claims SET status='superseded' "
                    "WHERE claim_id=? AND status='active'", (supersedes,))
                if superseded.rowcount != 1:
                    raise PermissionDenied(
                        "superseded claim is no longer active")
                rows = self.op.db.execute(
                    "SELECT DISTINCT r.result_id,r.case_id FROM software_selection_results r "
                    "JOIN software_selection_dependencies d ON d.result_id=r.result_id "
                    "WHERE d.dependency_kind='claim' AND d.dependency_id=? "
                    "AND r.status IN ('pending_review','reviewed')", (supersedes,)).fetchall()
                for row in rows:
                    self.op.db.execute(
                        "UPDATE software_selection_results SET status='stale' "
                        "WHERE result_id=? AND status IN "
                        "('pending_review','reviewed')", (row["result_id"],))
                    self.op.db.execute(
                        "UPDATE software_selection_cases SET status='needs_reassessment',"
                        "updated_at=? WHERE case_id=?", (now, row["case_id"]))
                    stale_results.append(row["result_id"])
        return {"claim_id": claim_id, "replayed": False,
                "stale_results": sorted(stale_results)}

    def register_offer(self, venture_id: int, offer: Mapping[str, Any], *,
                       actor: str = "operator") -> dict:
        self._venture(venture_id)
        self.op.require(venture_id, "software:catalog", 1, actor)
        offer_id = _slug(offer.get("offer_id"), "offer_id")
        product_id = _slug(offer.get("product_id"), "product_id")
        version = offer.get("product_version")
        product = self._product(venture_id, product_id, version)
        vendor_id = _slug(offer.get("vendor_id"), "vendor_id")
        recipient = _slug(offer.get("payment_recipient_id"), "payment_recipient_id")
        if vendor_id != product["vendor_id"]:
            raise PermissionDenied("offer vendor differs from product vendor")
        amount = _minor(offer.get("amount_minor"), "amount_minor")
        currency = offer.get("currency")
        period = offer.get("billing_period")
        if not isinstance(currency, str) or not _CURRENCY.fullmatch(currency):
            raise ValueError("currency must be a three-letter uppercase code")
        if period not in _PERIODS:
            raise ValueError("unknown billing period")
        effective_from = offer.get("effective_from")
        effective_until = offer.get("effective_until")
        for value, label in ((effective_from, "effective_from"),
                             (effective_until, "effective_until")):
            if value is not None and (isinstance(value, bool) or
                    not isinstance(value, (int, float)) or not math.isfinite(value)):
                raise ValueError(f"{label} must be a finite timestamp")
        if effective_from is None:
            raise ValueError("effective_from is required")
        rights = offer.get("resale_rights_status")
        if rights not in ("unknown", "not_required_direct_purchase", "verified"):
            raise ValueError("invalid resale rights status")
        binding = self._binding(
            venture_id, int(offer.get("report_id")), offer.get("source_id"),
            principal_id=actor)
        payload = {
            "offer_id": offer_id, "product_id": product_id,
            "product_version": version, "vendor_id": vendor_id,
            "payment_recipient_id": recipient, "amount_minor": amount,
            "currency": currency, "billing_period": period,
            "effective_from": float(effective_from),
            "effective_until": effective_until,
            "resale_rights_status": rights, "source_id": offer["source_id"],
            "report_id": int(offer["report_id"]),
        }
        existing = self.op.db.execute(
            "SELECT * FROM software_offers WHERE offer_id=?", (offer_id,)).fetchone()
        if existing:
            stored = {key: existing[key] for key in payload}
            if stored != payload:
                raise ValueError("offer id is immutable")
            return {"offer_id": offer_id, "status": existing["status"],
                    "replayed": True}
        with self.op._tx("software_offer_registered", "software_offer", None,
                         actor, offer_id=offer_id, product_id=product_id):
            self.op.db.execute(
                "INSERT INTO software_offers VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (offer_id, venture_id, product_id, version, vendor_id, recipient,
                 amount, currency, period, float(effective_from), effective_until,
                 rights, offer["source_id"], int(offer["report_id"]),
                 _canonical(binding), "active", time.time()))
        return {"offer_id": offer_id, "status": "active", "replayed": False}

    def open_case(self, venture_id: int, customer_alias: str,
                  requirements: Mapping[str, Any], *, idempotency_key: str,
                  actor: str = "operator") -> dict:
        self._venture(venture_id)
        self.op.require(venture_id, "software:selection", 1, actor)
        customer_alias = _slug(customer_alias, "customer_alias")
        required = ("goal", "required_capabilities", "required_integrations",
                    "preferred_capabilities", "excluded_vendors", "non_goals",
                    "budget_minor", "currency", "billing_period", "consent_ref",
                    "consent_status", "consent_expires_at")
        missing = [key for key in required if key not in requirements]
        if missing:
            raise ValueError("requirements missing: " + ", ".join(missing))
        for key in ("required_capabilities", "required_integrations",
                    "preferred_capabilities", "excluded_vendors", "non_goals"):
            if not isinstance(requirements[key], list) or \
                    any(not isinstance(item, str) or not item.strip()
                        for item in requirements[key]):
                raise ValueError(f"{key} must be a list of nonempty strings")
        budget = _minor(requirements["budget_minor"], "budget_minor")
        currency = requirements["currency"]
        period = requirements["billing_period"]
        if not isinstance(currency, str) or not _CURRENCY.fullmatch(currency):
            raise ValueError("currency must be a three-letter uppercase code")
        if period not in _PERIODS:
            raise ValueError("unknown billing period")
        expiry = requirements["consent_expires_at"]
        if (requirements["consent_status"] != "active" or
                isinstance(expiry, bool) or not isinstance(expiry, (int, float)) or
                not math.isfinite(expiry) or expiry <= time.time()):
            raise PermissionDenied("active unexpired customer consent is required")
        if not requirements["consent_ref"] or not requirements["goal"]:
            raise ValueError("goal and consent reference are required")
        normalized = dict(requirements)
        for key in ("required_capabilities", "required_integrations",
                    "preferred_capabilities", "excluded_vendors", "non_goals"):
            normalized[key] = sorted(set(requirements[key]))
        request_hash = _hash({"customer_alias": customer_alias,
                              "requirements": normalized})
        existing = self.op.db.execute(
            "SELECT * FROM software_selection_cases WHERE venture_id=? "
            "AND idempotency_key=?", (venture_id, idempotency_key)).fetchone()
        if existing:
            stored_hash = _hash({
                "customer_alias": existing["customer_alias"],
                "requirements": json.loads(existing["requirements_json"])})
            if stored_hash != request_hash:
                raise ValueError("case idempotency key reused for different requirements")
            return {"case_id": existing["case_id"], "status": existing["status"],
                    "replayed": True}
        case_id = "sel-" + uuid.uuid4().hex[:16]
        now = time.time()
        try:
            with self.op._tx("software_selection_case_opened", "selection_case", None,
                             actor, case_id=case_id, customer_alias=customer_alias):
                self.op.db.execute(
                    "INSERT INTO software_selection_cases VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (case_id, venture_id, customer_alias, _canonical(normalized),
                     normalized["consent_ref"], normalized["consent_status"],
                     float(expiry), budget, currency, period, idempotency_key,
                     "open", now, now))
        except sqlite3.IntegrityError:
            existing = self.op.db.execute(
                "SELECT * FROM software_selection_cases WHERE venture_id=? "
                "AND idempotency_key=?", (venture_id, idempotency_key)).fetchone()
            if existing and _hash({"customer_alias": existing["customer_alias"],
                    "requirements": json.loads(existing["requirements_json"])}) == request_hash:
                return {"case_id": existing["case_id"],
                        "status": existing["status"], "replayed": True}
            raise
        return {"case_id": case_id, "status": "open", "replayed": False}

    def _claim_state(self, row, now: float, *,
                     principal_id: str | None = None) -> tuple[str, Any, str]:
        if row["status"] != "active":
            return "stale", None, "claim_not_active"
        if row["valid_until"] is not None and row["valid_until"] < now:
            return "stale", None, "claim_expired"
        try:
            current = self._binding(row["venture_id"], row["report_id"],
                                    row["source_id"],
                                    principal_id=principal_id)
        except PermissionDenied:
            return "stale", None, "reviewed_source_changed"
        if _canonical(current) != row["report_snapshot_json"]:
            return "stale", None, "report_snapshot_changed"
        return "current", json.loads(row["value_json"]), ""

    def _offer_state(self, row, now: float, *,
                     principal_id: str | None = None) -> tuple[str, str]:
        if row["status"] != "active":
            return "stale", "offer_not_active"
        if row["effective_from"] > now:
            return "stale", "offer_not_yet_effective"
        if row["effective_until"] is not None and row["effective_until"] < now:
            return "stale", "offer_expired"
        try:
            current = self._binding(row["venture_id"], row["report_id"],
                                    row["source_id"],
                                    principal_id=principal_id)
        except PermissionDenied:
            return "stale", "offer_source_changed"
        if _canonical(current) != row["report_snapshot_json"]:
            return "stale", "offer_snapshot_changed"
        return "current", ""

    def compare(self, case_id: str, venture_id: int, *, idempotency_key: str,
                actor: str = "operator", as_of: float | None = None) -> dict:
        self.op.require(venture_id, "software:selection", 1, actor)
        case = self._case(venture_id, case_id)
        now = time.time() if as_of is None else as_of
        if case["consent_status"] != "active" or case["consent_expires_at"] <= now:
            raise PermissionDenied("selection consent is inactive or expired")
        requirements = json.loads(case["requirements_json"])
        request_hash = _hash({"case_id": case_id, "requirements": requirements,
                              "as_of": as_of})
        existing = self.op.db.execute(
            "SELECT * FROM software_selection_results WHERE case_id=? "
            "AND idempotency_key=?", (case_id, idempotency_key)).fetchone()
        if existing:
            if existing["request_hash"] != request_hash:
                raise ValueError("comparison idempotency key reused")
            return {"result_id": existing["result_id"],
                    "decision": existing["decision"],
                    "comparison": json.loads(existing["comparison_json"]),
                    "status": existing["status"], "replayed": True}
        products = self.op.db.execute(
            "SELECT * FROM software_products WHERE venture_id=? AND status='listed' "
            "ORDER BY product_id,version", (venture_id,)).fetchall()
        comparisons, dependencies = [], []
        for product in products:
            reasons = []
            if product["vendor_id"] in requirements["excluded_vendors"]:
                reasons.append("vendor_excluded_by_customer")
            claims = self.op.db.execute(
                "SELECT * FROM software_product_claims WHERE venture_id=? "
                "AND product_id=? AND product_version=? AND status='active' "
                "ORDER BY claim_id",
                (venture_id, product["product_id"], product["version"])).fetchall()
            by_subject = defaultdict(list)
            for claim in claims:
                state, value, why = self._claim_state(
                    claim, now, principal_id=actor)
                if state == "current":
                    by_subject[claim["subject"]].append((claim, value))
                else:
                    reasons.append(f"{claim['subject']}:{why}")
            needed = [("capability:" + item, item) for item in
                      requirements["required_capabilities"]]
            needed += [("integration:" + item, item) for item in
                       requirements["required_integrations"]]
            matched_required = []
            for subject, label in needed:
                rows = by_subject.get(subject, [])
                values = {_canonical(value) for _, value in rows}
                if not rows:
                    reasons.append(f"missing:{subject}")
                elif len(values) != 1:
                    reasons.append(f"conflict:{subject}")
                elif rows[0][1] is not True:
                    reasons.append(f"unsupported:{subject}")
                else:
                    matched_required.append(label)
                    dependencies.extend(("claim", row["claim_id"],
                                         _hash(json.loads(row["report_snapshot_json"])))
                                        for row, _ in rows)
            preferred_matches = []
            for item in requirements["preferred_capabilities"]:
                subject = "capability:" + item
                rows = by_subject.get(subject, [])
                values = {_canonical(value) for _, value in rows}
                if len(values) == 1 and rows[0][1] is True:
                    preferred_matches.append(item)
                    dependencies.extend(("claim", row["claim_id"],
                                         _hash(json.loads(row["report_snapshot_json"])))
                                        for row, _ in rows)
                elif len(values) > 1:
                    reasons.append(f"conflict:{subject}")
            offers = self.op.db.execute(
                "SELECT * FROM software_offers WHERE venture_id=? AND product_id=? "
                "AND product_version=? ORDER BY amount_minor,offer_id",
                (venture_id, product["product_id"], product["version"])).fetchall()
            eligible_offers = []
            for offer in offers:
                state, why = self._offer_state(
                    offer, now, principal_id=actor)
                if state != "current":
                    reasons.append(f"{offer['offer_id']}:{why}")
                elif offer["currency"] != case["currency"]:
                    reasons.append(f"{offer['offer_id']}:currency_mismatch")
                elif offer["billing_period"] != case["billing_period"]:
                    reasons.append(f"{offer['offer_id']}:period_mismatch")
                elif offer["amount_minor"] > case["budget_minor"]:
                    reasons.append(f"{offer['offer_id']}:over_budget")
                else:
                    eligible_offers.append(offer)
            if not eligible_offers:
                reasons.append("no_current_offer_within_budget")
            eligible = not reasons
            selected_offer = eligible_offers[0] if eligible_offers else None
            score = None
            if eligible:
                preference = (len(preferred_matches) /
                              max(1, len(requirements["preferred_capabilities"])))
                if case["budget_minor"] == 0:
                    affordability = 1.0 if selected_offer["amount_minor"] == 0 else 0.0
                else:
                    affordability = 1 - selected_offer["amount_minor"] / case["budget_minor"]
                score = round(0.6 * preference + 0.4 * affordability, 12)
                dependencies.append(("offer", selected_offer["offer_id"],
                                     _hash(json.loads(
                                         selected_offer["report_snapshot_json"]))))
            comparisons.append({
                "product_id": product["product_id"], "version": product["version"],
                "name": product["name"], "vendor_id": product["vendor_id"],
                "eligible": eligible, "score": score,
                "matched_required": sorted(matched_required),
                "preferred_matches": sorted(preferred_matches),
                "offer": None if not selected_offer else {
                    "offer_id": selected_offer["offer_id"],
                    "amount_minor": selected_offer["amount_minor"],
                    "currency": selected_offer["currency"],
                    "billing_period": selected_offer["billing_period"],
                    "payment_recipient_id": selected_offer["payment_recipient_id"],
                    "resale_rights_status": selected_offer["resale_rights_status"],
                },
                "exclusion_reasons": sorted(set(reasons)),
            })
        eligible = sorted((row for row in comparisons if row["eligible"]),
                          key=lambda row: (-row["score"], row["product_id"],
                                           row["version"]))
        if not eligible:
            decision, recommendation = "abstain_no_eligible_product", None
        elif len(eligible) > 1 and eligible[0]["score"] == eligible[1]["score"]:
            decision, recommendation = "abstain_tie", None
        else:
            decision = "recommend_for_human_purchase_decision"
            recommendation = {
                "product_id": eligible[0]["product_id"],
                "version": eligible[0]["version"],
                "offer_id": eligible[0]["offer"]["offer_id"],
                "score": eligible[0]["score"],
                "purchase_authorized": False,
                "commerce_mode": "direct_customer_purchase",
            }
        comparison = {
            "contract": CONTRACT, "case_id": case_id,
            "requirements": requirements, "candidates": comparisons,
            "decision": decision, "recommendation": recommendation,
            "customer_retains_final_authority": True,
            "purchase_or_provisioning_executed": False,
            "unknowns": ["customer benefit remains unmeasured",
                         "vendor terms and eligibility require customer confirmation"],
        }
        dep_rows = sorted(set(dependencies))
        dependency_hash = _hash(dep_rows)
        result_id = "selr-" + uuid.uuid4().hex[:16]
        created = time.time()
        with self.op._tx("software_selection_compared", "selection_result", None,
                         actor, result_id=result_id, case_id=case_id,
                         decision=decision):
            self.op.db.execute(
                "INSERT INTO software_selection_results VALUES(?,?,?,?,?,?,?,?,?,?)",
                (result_id, case_id, venture_id, idempotency_key, request_hash,
                 decision, _canonical(comparison), dependency_hash,
                 "pending_review", created))
            for kind, dependency_id, snapshot_hash in dep_rows:
                self.op.db.execute(
                    "INSERT INTO software_selection_dependencies VALUES(?,?,?,?)",
                    (result_id, kind, dependency_id, snapshot_hash))
            compared = self.op.db.execute(
                "UPDATE software_selection_cases SET status='compared',updated_at=? "
                "WHERE case_id=? AND status=?",
                (created, case_id, case["status"]))
            if compared.rowcount != 1:
                raise PermissionDenied("selection case changed concurrently")
        return {"result_id": result_id, "decision": decision,
                "comparison": comparison, "status": "pending_review",
                "replayed": False}

    def review(self, result_id: str, case_id: str, venture_id: int, *,
               decision: str, notes: str, reviewer: str = "operator") -> dict:
        self.op.require(venture_id, "software:review", 1, reviewer)
        case = self._case(venture_id, case_id)
        result = self.op.db.execute(
            "SELECT * FROM software_selection_results WHERE result_id=? "
            "AND case_id=? AND venture_id=?", (result_id, case_id, venture_id)).fetchone()
        if not result:
            raise PermissionDenied("selection result is missing or foreign")
        if result["status"] != "pending_review":
            raise ValueError("result is not awaiting review")
        if decision not in ("approve", "reject") or not notes.strip():
            raise ValueError("approve/reject and review notes are required")
        current = self.replay(
            result_id, case_id, venture_id, principal_id=reviewer)
        if not current["current"]:
            raise PermissionDenied("stale recommendation cannot be reviewed")
        review_id = "selv-" + uuid.uuid4().hex[:16]
        now = time.time()
        target = "reviewed" if decision == "approve" else "rejected"
        with self.op._tx("software_selection_reviewed", "selection_result", None,
                         reviewer, result_id=result_id, decision=decision):
            self.op.db.execute(
                "INSERT INTO software_selection_reviews VALUES(?,?,?,?,?,?,?,?)",
                (review_id, result_id, case_id, venture_id, reviewer, decision,
                 notes, now))
            reviewed = self.op.db.execute(
                "UPDATE software_selection_results SET status=? WHERE "
                "result_id=? AND status='pending_review'",
                (target, result_id))
            if reviewed.rowcount != 1:
                raise PermissionDenied(
                    "selection result changed concurrently")
            cased = self.op.db.execute(
                "UPDATE software_selection_cases SET status=?,updated_at=? "
                "WHERE case_id=? AND status=?",
                (target, now, case_id, case["status"]))
            if cased.rowcount != 1:
                raise PermissionDenied(
                    "selection case changed concurrently")
        return {"review_id": review_id, "status": target,
                "purchase_authorized": False,
                "purchase_or_provisioning_executed": False}

    def replay(self, result_id: str, case_id: str, venture_id: int, *,
               principal_id: str | None = None) -> dict:
        self.op.require_tenant_read(venture_id, principal_id, "selection")
        case = self._case(venture_id, case_id)
        result = self.op.db.execute(
            "SELECT * FROM software_selection_results WHERE result_id=? "
            "AND case_id=? AND venture_id=?", (result_id, case_id, venture_id)).fetchone()
        if not result:
            raise PermissionDenied("selection result is missing or foreign")
        failures = []
        now = time.time()
        if case["consent_status"] != "active" or case["consent_expires_at"] <= now:
            failures.append("consent_inactive_or_expired")
        dependencies = self.op.db.execute(
            "SELECT * FROM software_selection_dependencies WHERE result_id=? "
            "ORDER BY dependency_kind,dependency_id", (result_id,)).fetchall()
        for dep in dependencies:
            if dep["dependency_kind"] == "claim":
                row = self.op.db.execute(
                    "SELECT * FROM software_product_claims WHERE claim_id=? "
                    "AND venture_id=?", (dep["dependency_id"], venture_id)).fetchone()
                if not row:
                    failures.append(f"claim:{dep['dependency_id']}:missing")
                    continue
                state, _, why = self._claim_state(
                    row, now, principal_id=principal_id)
                if state != "current":
                    failures.append(f"claim:{dep['dependency_id']}:{why}")
                elif _hash(json.loads(row["report_snapshot_json"])) != dep["snapshot_hash"]:
                    failures.append(f"claim:{dep['dependency_id']}:snapshot_changed")
            else:
                row = self.op.db.execute(
                    "SELECT * FROM software_offers WHERE offer_id=? AND venture_id=?",
                    (dep["dependency_id"], venture_id)).fetchone()
                if not row:
                    failures.append(f"offer:{dep['dependency_id']}:missing")
                    continue
                state, why = self._offer_state(
                    row, now, principal_id=principal_id)
                if state != "current":
                    failures.append(f"offer:{dep['dependency_id']}:{why}")
                elif _hash(json.loads(row["report_snapshot_json"])) != dep["snapshot_hash"]:
                    failures.append(f"offer:{dep['dependency_id']}:snapshot_changed")
        reviews = [dict(row) for row in self.op.db.execute(
            "SELECT * FROM software_selection_reviews WHERE result_id=? "
            "ORDER BY created_at", (result_id,)).fetchall()]
        return {
            "result_id": result_id, "case_id": case_id,
            "status": result["status"], "decision": result["decision"],
            "comparison": json.loads(result["comparison_json"]),
            "dependencies": [dict(row) for row in dependencies],
            "reviews": reviews, "current": not failures,
            "failures": sorted(failures),
            "purchase_authorized": False,
            "purchase_or_provisioning_executed": False,
            "event_chain_valid": self.op.verify_event_chain()["ok"],
        }
