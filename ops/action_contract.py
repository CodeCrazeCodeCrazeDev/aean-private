"""Typed action-candidate contract for the Unified Cognitive Runtime.

AgentLoop deliberately remains a low-level experimental interface. The UCR
boundary is stricter: every utility term must be explicit, finite and numeric
so an omitted cost/risk cannot masquerade as a measured zero.
"""
from __future__ import annotations

import math

ACTION_KINDS = ("act", "investigate", "ask", "wait", "delegate", "abstain")
POSITIVE_FIELDS = ("goal_progress", "info_gain", "option_value",
                   "learning_value")
NEGATIVE_FIELDS = ("cost", "risk", "irreversibility")
SCORE_FIELDS = POSITIVE_FIELDS + NEGATIVE_FIELDS


def _finite_number(value, field: str) -> float:
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value)):
        raise ValueError(f"{field} must be an explicit finite number")
    return float(value)


def validate_action_candidate(candidate: dict) -> dict:
    """Return a normalized candidate or raise before ranking.

    Missing values are errors at this boundary, not silent zeros. Extra keys
    are preserved for provenance, predictions, rollback notes and evidence
    references, but the seven scalar utility terms are mandatory.
    """
    if not isinstance(candidate, dict):
        raise ValueError("action candidate must be a dict")
    kind = candidate.get("kind") or candidate.get("action")
    if kind not in ACTION_KINDS:
        raise ValueError(f"action kind must be one of {ACTION_KINDS}")
    missing = [f for f in SCORE_FIELDS if f not in candidate]
    if missing:
        raise ValueError("action candidate missing required estimate(s): "
                         + ",".join(missing))
    out = dict(candidate)
    out["kind"] = kind
    for field in SCORE_FIELDS:
        out[field] = _finite_number(candidate[field], field)
    domain = out.get("domain", "general")
    if not isinstance(domain, str) or not domain.strip():
        raise ValueError("domain must be nonempty text when supplied")
    out["domain"] = domain
    return out


def validate_action_candidates(candidates: list[dict]) -> list[dict]:
    if not isinstance(candidates, list):
        raise ValueError("candidates must be a list")
    return [validate_action_candidate(c) for c in candidates]
