"""Small continuous-input sequence forecasters for economic dynamics research.

These models are experimental diagnostics, not production architecture. They
predict the quantized 19-field next observation from a short continuous
history of (observation features, action, params). The diagonal SSM is a
bounded input-dependent state-space-inspired recurrence intended for CPU-scale
mechanism/memory tests.
"""
from __future__ import annotations

import torch
import torch.nn as nn

from env.economy import BINS_PER_FIELD, N_STATE_FIELDS

INPUT_DIM = N_STATE_FIELDS + 1 + 4
TARGET_DIM = N_STATE_FIELDS * BINS_PER_FIELD


class DiagonalSSMEncoder(nn.Module):
    """Input-dependent diagonal state-space encoder.

    a_t = sigmoid(W_a x_t + b_a)
    u_t = tanh(W_x x_t + b_x)
    h_t = a_t h_{t-1} + (1-a_t) u_t

    The convex coefficients bound the recurrence and make numerical stability
    explicit; this is not a full S4 implementation.
    """

    def __init__(self, input_dim: int = INPUT_DIM, hidden: int = 160):
        super().__init__()
        self.transition = nn.Linear(input_dim, hidden)
        self.candidate = nn.Linear(input_dim, hidden)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h = torch.zeros(x.shape[0], self.transition.out_features,
                        dtype=x.dtype, device=x.device)
        for step in range(x.shape[1]):
            a = torch.sigmoid(self.transition(x[:, step]))
            u = torch.tanh(self.candidate(x[:, step]))
            h = a * h + (1.0 - a) * u
        return h


class SequenceForecaster(nn.Module):
    """Shared token-bin forecasting heads over small sequence encoders."""

    def __init__(self, kind: str = "gru", input_dim: int = INPUT_DIM,
                 hidden: int = 96):
        super().__init__()
        self.kind = kind
        self.hidden = hidden
        if kind == "gru":
            self.encoder = nn.GRU(input_dim, hidden, batch_first=True)
        elif kind == "ssm":
            self.encoder = DiagonalSSMEncoder(input_dim, hidden)
        elif kind == "mlp":
            self.encoder = nn.Sequential(
                nn.Linear(input_dim, hidden), nn.SiLU())
        else:
            raise ValueError(f"unknown forecaster kind {kind!r}")
        self.norm = nn.LayerNorm(hidden)
        self.next_bins = nn.Linear(hidden, TARGET_DIM)

    def encode(self, x: torch.Tensor) -> torch.Tensor:
        if self.kind == "gru":
            out, _hn = self.encoder(x)
            return out[:, -1]
        if self.kind == "ssm":
            return self.encoder(x)
        # MLP control reads only the current/last step; it has no memory.
        return self.encoder(x[:, -1])

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h = self.norm(self.encode(x))
        return self.next_bins(h).view(
            x.shape[0], N_STATE_FIELDS, BINS_PER_FIELD)


def make_dynamics_forecaster(kind: str = "gru", hidden: int = 96,
                             input_dim: int = INPUT_DIM) -> SequenceForecaster:
    return SequenceForecaster(kind=kind, input_dim=input_dim, hidden=hidden)
