"""typed-decision-v1 — structured decision surface for AEAN model v1.

Reference implementation of the doc-87 design input: the decision over
a catalog is a classification over candidate IDs plus a small typed
field vocabulary, so malformed output is UNREPRESENTABLE rather than
common. There is no free-form text anywhere in this surface: every
output component is either a categorical draw over a finite schema or
a bounded scalar bin, and the grammar constraint (abstain/defer carry
no candidate) is enforced by construction, not by prompt instruction.

This module is untrained machinery. It grants no authority, executes
nothing, downloads nothing, and its random-weight outputs are decision
noise until the doc-87 evaluation contract is met on frozen graders.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Mapping

import torch
import torch.nn as nn

PROTOCOL = "typed-decision-v1"

VERDICTS = ("recommend", "defer", "abstain")

# Declared epistemic value for a row whose hidden state or channel
# logits were non-finite: the backbone emitted no measurable signal,
# so uncertainty is unbounded but must stay schema-representable
# (finite, >= 0). Basis carries the provenance.
NONFINITE_EPISTEMIC = 1e6


@dataclass(frozen=True)
class ScalarField:
    """One typed scalar output channel: an integer bin in [0, n_bins).

    Binned classification rather than regression so every emitted
    literal is one of the schema's declared values — a field can be
    out-of-distribution (the epistemic channel carries that) but can
    never be malformed.
    """
    name: str
    n_bins: int

    def __post_init__(self):
        if not self.name or not isinstance(self.n_bins, int) \
                or self.n_bins < 2:
            raise ValueError("scalar field needs a name and >=2 bins")


@dataclass(frozen=True)
class DecisionSchema:
    """The finite decision space: a candidate catalog plus typed fields.

    candidate_ids are catalog slot labels (product ids, action names,
    evidence classes) — never free text. ``fields`` are scalar literal
    channels. The schema is frozen per task instance; the head's shape
    is derived from it, so shape drift is a construction error, not a
    runtime surprise.
    """
    candidate_ids: tuple[str, ...]
    fields: tuple[ScalarField, ...] = ()

    def __post_init__(self):
        if not self.candidate_ids:
            raise ValueError("schema needs at least one candidate")
        if len(set(self.candidate_ids)) != len(self.candidate_ids):
            raise ValueError("candidate ids must be unique")
        names = [f.name for f in self.fields]
        if len(set(names)) != len(names):
            raise ValueError("field names must be unique")

    def validate(self, decision: "TypedDecision") -> list[str]:
        """Structural validation — tests pin that decode() output
        ALWAYS passes this for arbitrary hidden states."""
        errors = []
        if decision.verdict not in VERDICTS:
            errors.append(f"unknown verdict {decision.verdict!r}")
        if decision.verdict == "recommend":
            if decision.candidate_id not in self.candidate_ids:
                errors.append("recommend without a catalog candidate")
        elif decision.candidate_id is not None:
            errors.append(f"{decision.verdict} carries a candidate — "
                          "grammar violation")
        if len(decision.fields) != len(self.fields):
            errors.append("field count mismatch")
        for spec in self.fields:
            value = decision.fields.get(spec.name)
            if not isinstance(value, int) or not 0 <= value < spec.n_bins:
                errors.append(f"field {spec.name} out of schema")
        if not isinstance(decision.epistemic, float) \
                or not math.isfinite(decision.epistemic) \
                or decision.epistemic < 0:
            errors.append("epistemic channel missing or invalid")
        return errors


@dataclass(frozen=True)
class TypedDecision:
    """One decoded decision. Valid instances are schema-conformant by
    construction — see TypedDecisionHead.decode."""
    verdict: str
    candidate_id: str | None
    fields: Mapping[str, int] = field(default_factory=dict)
    epistemic: float = 0.0
    basis: str = "model_output_untrained"


class TypedDecisionHead(nn.Module):
    """Structured head over a backbone hidden state.

    Channels: verdict (3-way), candidate (N-way over the catalog),
    one binned classification per scalar field, and the epistemic
    uncertainty channel (first-class per doc 87: abstain-on-empty is
    the measured win pattern, so uncertainty is required output, not
    an add-on).
    """

    def __init__(self, d_model: int, schema: DecisionSchema):
        super().__init__()
        if d_model < 1:
            raise ValueError("d_model must be positive")
        self.schema = schema
        self.verdict_head = nn.Linear(d_model, len(VERDICTS))
        self.candidate_head = nn.Linear(d_model, len(schema.candidate_ids))
        self.field_heads = nn.ModuleDict({
            spec.name: nn.Linear(d_model, spec.n_bins)
            for spec in schema.fields
        })
        self.epistemic_head = nn.Linear(d_model, 1)

    def forward(self, hidden: torch.Tensor) -> dict:
        """hidden: (B, d_model) — the decision state (e.g. last-position
        backbone hidden). Returns raw channel logits."""
        if hidden.dim() != 2:
            raise ValueError("hidden must be (B, d_model)")
        return {
            "verdict_logits": self.verdict_head(hidden),
            "candidate_logits": self.candidate_head(hidden),
            "field_logits": {
                name: head(hidden)
                for name, head in self.field_heads.items()
            },
            "epistemic_raw": self.epistemic_head(hidden),
        }

    @torch.no_grad()
    def decode(self, hidden: torch.Tensor,
               epistemic_floor: float = 0.0) -> list[TypedDecision]:
        """Greedy structured decode — every output is schema-valid by
        construction:

          * verdict is argmax over exactly the three schema verdicts;
          * recommend takes the argmax catalog candidate — the null
            candidate is not in the catalog head at all, so it cannot
            be emitted;
          * defer/abstain force candidate_id=None in construction,
            not by post-hoc validation;
          * scalar fields are argmax over their declared bins;
          * epistemic = softplus(raw) + floor — always finite, never
            negative.

        Greedy-only by design: sampling a categorical cannot leave the
        schema either, but deterministic decode is the audit-friendly
        default for a decision surface.

        Non-finite states are handled constructively, not post-hoc:
        argmax over NaN logits silently selects index 0, which would
        emit an arbitrary ``recommend`` on a state carrying no signal.
        A row whose hidden state or any channel logits are non-finite
        decodes to ``abstain`` at declared maximum uncertainty
        (``NONFINITE_EPISTEMIC``) with ``basis`` recording why — the
        measured abstain-on-empty pattern applied to unmeasurable
        input rather than low-confidence input.
        """
        if not math.isfinite(epistemic_floor) or epistemic_floor < 0:
            raise ValueError(
                "epistemic_floor must be finite and non-negative")
        out = self.forward(hidden)
        verdict_idx = out["verdict_logits"].argmax(dim=-1)
        cand_idx = out["candidate_logits"].argmax(dim=-1)
        epistemic = torch.nn.functional.softplus(
            out["epistemic_raw"]).squeeze(-1) + epistemic_floor
        row_finite = hidden.isfinite().all(dim=-1)
        for t in (out["verdict_logits"], out["candidate_logits"],
                  out["epistemic_raw"], *out["field_logits"].values()):
            row_finite = row_finite & t.isfinite().all(dim=-1)
        decisions = []
        for row in range(hidden.shape[0]):
            if not bool(row_finite[row]):
                decisions.append(TypedDecision(
                    verdict="abstain", candidate_id=None,
                    fields={spec.name: 0 for spec in self.schema.fields},
                    epistemic=NONFINITE_EPISTEMIC,
                    basis="nonfinite_channel_state"))
                continue
            verdict = VERDICTS[int(verdict_idx[row])]
            candidate = None
            if verdict == "recommend":
                candidate = self.schema.candidate_ids[int(cand_idx[row])]
            fields = {
                spec.name: int(out["field_logits"][spec.name][row].argmax())
                for spec in self.schema.fields
            }
            decisions.append(TypedDecision(
                verdict=verdict, candidate_id=candidate, fields=fields,
                epistemic=float(epistemic[row])))
        return decisions
