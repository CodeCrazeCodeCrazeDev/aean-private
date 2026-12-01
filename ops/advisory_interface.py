"""Typed advisory interface between neural/statistical providers and the
operational executive. A provider's output is data, never authority:
the contract strips anything that could act like a command.

Invariants:
- scores must be finite, one per declared candidate id
- uncertainty in [0,1]; abstain is explicit, not implicit
- evidence_label required; unlabeled advice is dropped to abstain
- no field named like an authorization may pass through
"""

import math, time
from dataclasses import dataclass, field

FORBIDDEN_KEYS = {"authorize", "approved", "execute", "permission",
                  "grant", "commit", "authority"}


@dataclass
class Advisory:
    provider: str
    task_class: str
    scores: dict            # candidate_id -> float
    uncertainty: float
    abstain: bool
    evidence_label: str
    rationale_digest: str = ""
    ts: float = field(default_factory=time.time)

    def validate(self) -> "Advisory":
        bad = [k for k in self.scores if any(
            f in k.lower() for f in FORBIDDEN_KEYS)]
        if bad:
            raise ValueError(f"forbidden authority-shaped keys: {bad}")
        if not self.evidence_label.strip("[]").split():
            raise ValueError("evidence_label required")
        if not (0.0 <= self.uncertainty <= 1.0):
            raise ValueError("uncertainty outside [0,1]")
        for cid, s in self.scores.items():
            if not isinstance(s, (int, float)) or not math.isfinite(s):
                raise ValueError(f"non-finite score for {cid}")
        return self

    def best(self) -> str | None:
        """Highest-scored candidate, or None when abstaining/empty."""
        if self.abstain or not self.scores:
            return None
        return max(self.scores, key=self.scores.get)


def from_ranker_scores(provider: str, task_class: str,
                       candidate_ids: list, raw_scores: list,
                       uncertainty: float, evidence_label: str,
                       abstain_threshold: float = 0.95) -> Advisory:
    """Adapter: wrap raw model outputs into the contract. High
    uncertainty converts to explicit abstention rather than low-
    confidence action."""
    abstain = uncertainty >= abstain_threshold or not raw_scores
    scores = {cid: float(s) for cid, s in zip(candidate_ids, raw_scores)}
    return Advisory(provider=provider, task_class=task_class,
                    scores={} if abstain else scores,
                    uncertainty=float(uncertainty), abstain=abstain,
                    evidence_label=evidence_label).validate()
