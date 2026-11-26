"""aean-model-v1-skeleton — reference composition for doc 87.

The v1 structured-decision surface: the existing K3 backbone + EFM
heads (the measured-justified seat of learned computation) plus the
typed-decision head (typed-decision-v1) that makes malformed output
unrepresentable. UNTRAINED reference machinery — random init, no
training run, no evaluation, no promotion, no authority of any kind.
The doc-87 evaluation contract (beat the rules arm on frozen graders)
is untouched and unmet; nothing here changes that.

No auto-download, no remote code, no HF dependency: the v1 skeleton is
composed entirely from repository-local torch modules.
"""
from __future__ import annotations

import dataclasses

import torch

from .config import kimi_k3_compact
from .model import AEANModel, param_count
from .typed_decision import (
    PROTOCOL as TYPED_PROTOCOL,
    DecisionSchema,
    ScalarField,
    TypedDecision,
    TypedDecisionHead,
)

PROTOCOL = "aean-model-v1-skeleton"
PARAM_TARGET_MAX = 200_000_000  # doc-87 size target for the surface


def procurement_schema(candidate_ids: tuple[str, ...],
                       n_evidence_bins: int = 4,
                       n_cost_tiers: int = 4) -> DecisionSchema:
    """The RHI-procurement-shaped decision space: a product catalog plus
    evidence-strength and cost-tier scalar channels. Catalog contents
    come from the task — the schema never invents them."""
    return DecisionSchema(
        candidate_ids=tuple(candidate_ids),
        fields=(ScalarField("evidence_strength", n_evidence_bins),
                ScalarField("cost_tier", n_cost_tiers)))


class AEANModelV1(AEANModel):
    """K3 backbone + EFM heads + typed-decision head.

    The decision surface consumes ``last_hidden`` — the same decision
    state the EFM heads use — so the world model and the structured
    output share one substrate, as doc 87 specifies.
    """

    def __init__(self, cfg, decision_schema: DecisionSchema):
        super().__init__(cfg)
        self.decision_schema = decision_schema
        self.typed_decision_head = TypedDecisionHead(cfg.d_model,
                                                     decision_schema)

    def forward(self, *args, **kwargs) -> dict:
        out = super().forward(*args, **kwargs)
        out["typed_decision"] = self.typed_decision_head(out["last_hidden"])
        return out

    @torch.no_grad()
    def decode_decision(self, input_ids: torch.Tensor,
                        **forward_kwargs) -> list[TypedDecision]:
        """Structured greedy decode of the decision surface for the
        final position. Schema-valid by construction; semantically
        meaningless until trained and evaluated per doc 87."""
        out = self.forward(input_ids, **forward_kwargs)
        return self.typed_decision_head.decode(out["last_hidden"])


def aean_v1_tiny(schema: DecisionSchema | None = None) -> AEANModelV1:
    """CPU-safe skeleton config for tests and bring-up."""
    schema = schema or procurement_schema(("prod-a", "prod-b", "prod-c"))
    return AEANModelV1(kimi_k3_compact("tiny"), schema)


def aean_v1_surface_cfg():
    """The v1 decision-surface trunk config: mid-scale K3 dimensions
    with a domain vocabulary.

    Measured sizing fact (meta-device construction, 2026-11-26): the
    seed preset even at vocab 4096 is ~895.7M params — the full-scale
    LatentMoE (64 experts x latent 1024 x hidden 320) dominates and the
    doc-87 <=200M target is NOT reachable by vocabulary reduction alone.
    The surface therefore starts at mid scale (~15M); scale-up is an
    evaluation-contract question, never an assumption."""
    return dataclasses.replace(kimi_k3_compact("mid"), vocab_size=4096)


def head_param_count(schema: DecisionSchema, d_model: int) -> int:
    """Exact typed-decision-head parameter count for a schema."""
    total = (d_model * 3 + 3)                      # verdict
    total += d_model * len(schema.candidate_ids) + len(schema.candidate_ids)
    for spec in schema.fields:                     # scalar field channels
        total += d_model * spec.n_bins + spec.n_bins
    total += d_model + 1                           # epistemic
    return total


def surface_param_budget(schema: DecisionSchema, preset: str = "seed") -> dict:
    """Analytical budget: backbone preset params + head params vs the
    doc-87 target. Construction of the backbone is NOT required for the
    head's share; backbone counts come from instantiating the config
    only in tests that opt into the cost."""
    return {
        "preset": preset,
        "head_params_exact": head_param_count(
            schema, kimi_k3_compact(preset).d_model),
        "target_max": PARAM_TARGET_MAX,
        "protocol": PROTOCOL,
        "typed_decision_protocol": TYPED_PROTOCOL,
    }

