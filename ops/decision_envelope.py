"""Normalize AEAN decision outputs without granting execution authority.

The adapter preserves the complete source result and its hash. It exists so
the Executive Core and operator UI can distinguish investigate, clarify,
review, stop, pivot and abstain consistently across existing decision engines.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping, Sequence


CONTRACT = "decision-envelope-v1"
SOURCE_STATUS_FIELDS = {
    "business_gate": "action",
    "software_selection": "decision",
    "economic_model": "decision",
    "executive_core": "verdict",
}
STATUS_MAP = {
    "business_gate": {
        "stop": "stop",
        "kill_or_pivot_proposal": "pivot",
        "research_the_pain": "investigate",
        "measure_unit_economics": "investigate",
        "clarify": "clarify",
        "review_small_experiment": "review",
    },
    "software_selection": {
        "abstain_no_eligible_product": "abstain",
        "abstain_tie": "abstain",
        "recommend_for_human_purchase_decision": "review",
    },
    "economic_model": {
        "gather_missing_evidence": "investigate",
        "eligible_for_separate_commercial_authorization_review": "review",
        "sensitivity_positive_but_unverified": "defer",
        "fails_preliminary_economic_gate": "stop",
    },
    "executive_core": {
        "blocked": "blocked",
        "no_candidates": "abstain",
    },
}
DISPOSITIONS = {
    "investigate", "clarify", "review", "defer", "abstain",
    "stop", "pivot", "blocked",
}
AUTHORITY_FIELDS = (
    "authority_granted", "build_authorized", "purchase_authorized",
    "payment_authorized", "action_authorized",
    "external_actions_authorized",
)


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def _hash(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _strings(values: Any) -> list[str]:
    if not isinstance(values, Sequence) or isinstance(values, (str, bytes)):
        return []
    return sorted(set(str(value) for value in values if str(value).strip()))


def _software_blockers(result: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    comparison = result.get("comparison")
    candidates = (comparison.get("candidates", [])
                  if isinstance(comparison, Mapping) else [])
    missing, conflicts = [], []
    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            continue
        for reason in candidate.get("exclusion_reasons", []):
            if not isinstance(reason, str):
                continue
            if reason.startswith("missing:"):
                missing.append(reason.removeprefix("missing:"))
            elif reason.startswith("conflict:"):
                conflicts.append(reason.removeprefix("conflict:"))
    return sorted(set(missing)), sorted(set(conflicts))


def normalize_decision(
        source_kind: str, result: Mapping[str, Any], *,
        evidence_refs: Sequence[str] | None = None,
) -> dict[str, Any]:
    if source_kind not in SOURCE_STATUS_FIELDS:
        raise ValueError("unsupported decision source")
    if not isinstance(result, Mapping):
        raise TypeError("decision result must be an object")
    status_field = SOURCE_STATUS_FIELDS[source_kind]
    status = result.get(status_field)
    known = isinstance(status, str) and status in STATUS_MAP[source_kind]
    disposition = STATUS_MAP[source_kind].get(status, "abstain")
    asserted_authority = sorted(
        field for field in AUTHORITY_FIELDS if result.get(field) is True)
    if asserted_authority:
        disposition = "blocked"

    missing = _strings(result.get("missing_inputs"))
    conflicts: list[str] = []
    if source_kind == "software_selection":
        source_missing, conflicts = _software_blockers(result)
        missing = sorted(set([*missing, *source_missing]))
    elif source_kind == "economic_model":
        conflicts = _strings(result.get("unresolved_vendor_obligations"))
    elif source_kind == "business_gate":
        operating = result.get("operating_constraints")
        if isinstance(operating, Mapping):
            conflicts = _strings(operating.get("blockers"))
    elif source_kind == "executive_core":
        stages = result.get("stages")
        if isinstance(stages, list):
            conflicts = sorted({
                str(item.get("rule"))
                for stage in stages if isinstance(stage, Mapping)
                for item in stage.get("hard_violations", [])
                if isinstance(item, Mapping) and item.get("rule")})
        if status == "no_candidates":
            missing = sorted(set([*missing, "candidate_actions"]))

    if asserted_authority:
        reason = "source attempted to grant authority; independent kernel review required"
    elif not known:
        reason = f"unknown or missing {status_field}; abstain and inspect source"
    else:
        reason = str(result.get("reason") or status)
    state = (
        "ready_for_operator_review" if disposition == "review" else
        "terminal_stop" if disposition == "stop" else
        "pivot_candidate" if disposition == "pivot" else
        "blocked_by_policy" if disposition == "blocked" else
        "blocked_on_information")
    return {
        "contract": CONTRACT,
        "source_kind": source_kind,
        "source_status_field": status_field,
        "source_status": status,
        "source_status_recognized": known,
        "source_snapshot_sha256": _hash(result),
        "source_result": dict(result),
        "disposition": disposition,
        "decision_state": state,
        "reason": reason,
        "missing_inputs": missing,
        "conflicts_or_constraints": conflicts,
        "evidence_refs": _strings(evidence_refs or []),
        "requires_clarification": disposition in {
            "investigate", "clarify", "defer", "abstain"},
        "eligible_for_operator_review": disposition == "review",
        "source_authority_claim_rejected": bool(asserted_authority),
        "rejected_authority_fields": asserted_authority,
        "authority_granted": False,
        "build_authorized": False,
        "purchase_authorized": False,
        "payment_authorized": False,
        "external_actions_authorized": False,
        "new_spending_authorized": False,
    }
