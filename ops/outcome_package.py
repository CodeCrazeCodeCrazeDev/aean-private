"""Contracts for packaging expert knowledge as a purchasable outcome.

This module validates and evaluates listings.  It does not execute work, move
money, contact customers, or grant permissions; those remain kernel duties.
"""

from __future__ import annotations

import re
from typing import Mapping, Any

from aean.local_model_v2 import answer_from_evidence


_CURRENCY = re.compile(r"^[A-Z]{3}$")
_REQUIRED_TEXT = (
    "package_id", "expert_id", "venture_id", "title", "promised_outcome",
    "metric", "baseline", "target", "deadline", "procedure", "stop_rule",
    "refund_rule", "data_policy",
)


def validate_outcome_package(package: Mapping[str, Any]) -> dict:
    """Validate the immutable commercial and execution declaration."""
    errors = []
    for key in _REQUIRED_TEXT:
        if not isinstance(package.get(key), str) or not package[key].strip():
            errors.append(f"missing_or_empty:{key}")
    for key in ("price", "authorized_budget"):
        value = package.get(key)
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            errors.append(f"invalid_number:{key}")
        elif value < 0:
            errors.append(f"negative:{key}")
    currency = package.get("currency")
    if not isinstance(currency, str) or not _CURRENCY.fullmatch(currency):
        errors.append("invalid_currency")
    permissions = package.get("required_permissions")
    if not isinstance(permissions, list) or not all(
            isinstance(p, str) and p.strip() for p in permissions):
        errors.append("invalid_required_permissions")
    subjects = package.get("required_evidence_subjects")
    if not isinstance(subjects, list) or not subjects or not all(
            isinstance(s, str) and s.strip() for s in subjects):
        errors.append("invalid_required_evidence_subjects")
    if package.get("consent_required") is not True:
        errors.append("consent_must_be_required")
    if package.get("version", 0) < 1:
        errors.append("invalid_version")
    return {"valid": not errors, "errors": sorted(errors)}


def package_eligibility(package: Mapping[str, Any],
                        evidence_by_subject: Mapping[str, Mapping[str, str]]) -> dict:
    """Gate listing eligibility on resolved, cited evidence for every subject."""
    validation = validate_outcome_package(package)
    checks = []
    if validation["valid"]:
        for subject in package["required_evidence_subjects"]:
            docs = evidence_by_subject.get(subject, {})
            result = answer_from_evidence(f"What is the {subject}?", docs)
            checks.append({"subject": subject, "status": result.status,
                           "text": result.text, "audit": dict(result.audit)})
    unresolved = [c["subject"] for c in checks if c["status"] != "supported"]
    eligible = validation["valid"] and not unresolved and \
        len(checks) == len(package.get("required_evidence_subjects", []))
    return {"eligible": eligible, "validation": validation,
            "evidence_checks": checks, "unresolved_subjects": unresolved,
            "authority_granted": False,
            "reason": ("eligible_for_operator_review" if eligible else
                       "package_contract_or_evidence_incomplete")}


def settlement_candidate(package: Mapping[str, Any], outcome: Mapping[str, Any],
                         *, operator_approved: bool) -> dict:
    """Return a settlement recommendation, never a payment instruction."""
    required = ("package_id", "metric", "baseline", "realized", "observed_at",
                "evidence_ids", "verification_status")
    missing = [k for k in required if k not in outcome]
    matches = (not missing and outcome.get("package_id") == package.get("package_id")
               and outcome.get("metric") == package.get("metric"))
    verified = outcome.get("verification_status") == "verified_observed"
    candidate = bool(matches and verified and operator_approved)
    return {"settlement_candidate": candidate, "missing": missing,
            "matches_contract": matches, "verified_observed": verified,
            "operator_approved": bool(operator_approved),
            "payment_executed": False,
            "reason": ("candidate_for_kernel_authorization" if candidate else
                       "outcome_not_ready_for_settlement")}
