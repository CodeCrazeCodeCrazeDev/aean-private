"""Typed state encoder: the structured stocks/flows/beliefs/context input
head. Each state field gets a learned type embedding plus a linear value
projection -- the stocks-vs-flows distinction is architectural, not learned
from scratch in token space.
"""

import torch
import torch.nn as nn

FIELD_TYPES = ["stock", "flow", "context"]          # belief fields join later
N_TYPES = len(FIELD_TYPES)


class TypedStateEncoder(nn.Module):
    """state: (B, T, F) normalized floats -> (B, T, d_model) embeddings."""

    def __init__(self, cfg, n_fields: int = 19):
        super().__init__()
        self.n_fields = n_fields
        self.val = nn.Linear(1, cfg.d_model, bias=False)     # per-field value
        self.field_emb = nn.Embedding(n_fields, cfg.d_model) # which field
        self.type_emb = nn.Embedding(N_TYPES, cfg.d_model)   # stock/flow/ctx
        # field -> type mapping matches env.obs_tokens ordering:
        # fields 0-5 stocks, 6-8 flows, 9+ context (incl. citizen aggregates)
        self.register_buffer(
            "field_type",
            torch.tensor([0] * 6 + [1] * 3 + [2] * (n_fields - 9)))

    def forward(self, state: torch.Tensor) -> torch.Tensor:
        B, T, Fn = state.shape
        Fidx = torch.arange(Fn, device=state.device).clamp(max=self.n_fields - 1)
        e = (self.val(state.unsqueeze(-1))
             + self.field_emb(Fidx)[None, None]
             + self.type_emb(self.field_type[Fidx])[None, None])
        return e                                            # (B,T,F,d)


class TypedStatePool(nn.Module):
    """Pool field embeddings into a single state token appended to the
    token stream (cross-attend over fields with a learned query)."""

    def __init__(self, cfg, n_fields: int = 19):
        super().__init__()
        self.q = nn.Parameter(torch.randn(cfg.d_model) * 0.02)
        self.k = nn.Linear(cfg.d_model, cfg.d_model, bias=False)
        self.v = nn.Linear(cfg.d_model, cfg.d_model, bias=False)
        self.n_fields = n_fields

    def forward(self, field_embs: torch.Tensor) -> torch.Tensor:
        B, T, Fn, D = field_embs.shape
        k = self.k(field_embs)
        w = torch.softmax((self.q * k).sum(-1) / (D ** 0.5), dim=-1)  # (B,T,F)
        return (w.unsqueeze(-1) * self.v(field_embs)).sum(2)          # (B,T,D)
