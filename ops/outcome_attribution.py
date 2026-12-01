"""EECLA Phase 2 — outcome verification and economic credit assignment.

Turns a realized consequence into a typed attribution record. Enforces the
four-way distinction the directive requires: an observed financial outcome
is NOT evidence the decision caused it — contribution class is separate
from outcome status.
"""

import hashlib
import json
import time

CONTRIBUTION = {"observed_financial", "estimated_contribution",
                "simulated_counterfactual", "unverified_hypothesis"}
VERIFY = {"verified", "duplicate", "conflicting", "pending",
          "unverifiable", "missing"}


def outcome_digest(realized: dict) -> str:
    return hashlib.sha256(json.dumps(realized, sort_keys=True,
                                     default=str).encode()).hexdigest()


def verify_outcome(experience, realized: dict, prior_digests: set | None = None,
                   conflicting: bool = False) -> dict:
    """Classify a realized outcome's verification status.
    Duplicate = identical digest seen before. Conflicting = a conflicting
    record exists for the same window."""
    dg = outcome_digest(realized)
    if prior_digests and dg in prior_digests:
        status = "duplicate"
    elif conflicting:
        status = "conflicting"
    elif realized.get("unmeasurable"):
        status = "unverifiable"
    elif experience.evidence_class in ("observed", "reported_by_source",
                                       "operator_input"):
        status = "verified"
    else:  # simulated/inferred experiences can only ever be pending truth
        status = "pending"
    return {"digest": dg, "verification": status,
            "evidence_class": experience.evidence_class}


def attribute(experience, realized: dict, *,
              counterfactual: dict | None = None,
              confounders: list | None = None) -> dict:
    """Credit-assignment record: what class of claim is supportable.

    observed outcome + paired counterfactual + no known confounders
      -> estimated_contribution
    observed outcome without counterfactual -> unverified_hypothesis
    simulated -> simulated_counterfactual (never upgraded)
    """
    v = verify_outcome(experience, realized)
    if experience.evidence_class == "simulated":
        cls = "simulated_counterfactual"
    elif v["verification"] != "verified":
        cls = "unverified_hypothesis"
    elif counterfactual is not None and not confounders:
        cls = "estimated_contribution"
    else:
        cls = "unverified_hypothesis"
    err = None
    if realized and "cash" in realized and "cash" in (
            experience.predicted or {}):
        err = abs(realized["cash"] - experience.predicted["cash"])
    return {
        "experience_id": experience.experience_id,
        "attribution_class": cls,
        "verification": v["verification"],
        "confounders": list(confounders or []),
        "prediction_error_cash": err,
        "uncertainty": experience.attribution_uncertainty,
        "ts": time.time(),
        "claim_note": "observed success does not prove decision caused it",
    }
