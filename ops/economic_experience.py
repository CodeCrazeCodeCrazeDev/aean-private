"""EECLA Phase 1 — typed, versioned economic experience contract.

One record per decision cycle, evidence-classified end to end. The
contract makes it structurally impossible to record a synthetic outcome
as an observed commercial one: `evidence_class` is required, and the
realized consequence may only carry `observed`/`reported` status when
the class permits it.

Environment modes: synthetic | historical_replay | live_observational |
shadow_decision | authorized_intervention. The last requires an
authorization_reference; the contract REFUSES construction without one.
"""

import hashlib
import json
import time
from dataclasses import dataclass, field, asdict

ENV_MODES = {"synthetic", "historical_replay", "live_observational",
             "shadow_decision", "authorized_intervention"}
EVIDENCE_CLASSES = {"simulated", "inferred", "reported_by_source",
                    "observed", "operator_input"}
# outcome statuses that may claim observed commercial reality
OBSERVED_OK = {"observed", "reported_by_source", "operator_input"}
OUTCOME_MATURITY = {"pending", "partial", "mature", "unverifiable"}
VERIFICATION = {"unverified", "duplicate", "verified", "conflicting"}
CONTRACT_VERSION = 1


@dataclass
class EconomicExperience:
    experience_id: str
    venture_id: str
    environment_id: str
    env_mode: str
    evidence_class: str
    observed_at: float
    known_at: float
    initial_state: dict
    objective: str
    candidates: list
    selected: dict
    predicted: dict
    realized: dict | None = None
    authorization_reference: str | None = None
    execution_receipt: str | None = None
    outcome_maturity: str = "pending"
    verification_status: str = "unverified"
    attribution_uncertainty: float | None = None
    economic_costs: dict = field(default_factory=dict)
    policy_version: str = "unknown"
    model_version: str = "unknown"
    provenance: dict = field(default_factory=dict)
    data_use_restrictions: list = field(default_factory=list)
    contract_version: int = CONTRACT_VERSION

    def validate(self) -> "EconomicExperience":
        e = []
        if self.env_mode not in ENV_MODES:
            e.append(f"env_mode '{self.env_mode}' not in {ENV_MODES}")
        if self.evidence_class not in EVIDENCE_CLASSES:
            e.append(f"evidence_class '{self.evidence_class}' invalid")
        if self.known_at < self.observed_at:
            e.append("known_at precedes observed_at (future information)")
        if self.env_mode == "authorized_intervention" and \
                not self.authorization_reference:
            e.append("authorized_intervention without authorization_reference")
        if self.outcome_maturity not in OUTCOME_MATURITY:
            e.append(f"outcome_maturity '{self.outcome_maturity}' invalid")
        if self.verification_status not in VERIFICATION:
            e.append(f"verification '{self.verification_status}' invalid")
        if self.realized is not None:
            if self.evidence_class == "simulated" and \
                    self.verification_status == "verified":
                e.append("simulated experience may not be 'verified' as "
                         "observed — it can only be replayed as synthetic")
            if self.evidence_class not in OBSERVED_OK and \
                    self.realized.get("basis") == "observed":
                e.append(f"evidence_class '{self.evidence_class}' may not "
                         "carry realized basis 'observed'")
        if self.attribution_uncertainty is not None and not (
                0.0 <= self.attribution_uncertainty <= 1.0):
            e.append("attribution_uncertainty outside [0,1]")
        if not self.provenance.get("source"):
            e.append("provenance.source required")
        if e:
            raise ValueError("experience contract violations: " + "; ".join(e))
        return self

    def digest(self) -> str:
        d = asdict(self)
        return hashlib.sha256(json.dumps(d, sort_keys=True,
                                       default=str).encode()).hexdigest()


def from_decision_cycle(venture_id: str, env_id: str, env_mode: str,
                        evidence_class: str, initial_state: dict,
                        objective: str, candidates: list, selected: dict,
                        predicted: dict, source: str,
                        observed_at: float | None = None,
                        known_at: float | None = None, **kw) -> EconomicExperience:
    """Build a validated record from one decision cycle."""
    now = time.time()
    exp = EconomicExperience(
        experience_id=kw.pop("experience_id",
                             hashlib.sha256(
                                 f"{venture_id}:{env_id}:{observed_at or now}:"
                                 f"{json.dumps(selected, sort_keys=True, default=str)}"
                                 .encode()).hexdigest()[:16]),
        venture_id=venture_id, environment_id=env_id, env_mode=env_mode,
        evidence_class=evidence_class,
        observed_at=observed_at or now, known_at=known_at or now,
        initial_state=initial_state, objective=objective,
        candidates=candidates, selected=selected, predicted=predicted,
        provenance={"source": source, **kw.pop("provenance", {})}, **kw)
    return exp.validate()
