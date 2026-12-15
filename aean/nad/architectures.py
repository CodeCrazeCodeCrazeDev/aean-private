"""Level-1 trainable sequence architecture prototypes for AEAN NAD.

Common contract: inputs are ``(batch, time, input_dim)`` continuous histories;
``forward`` returns a dict with ``prediction``, ``log_variance`` and ``latent``.
These are small research mechanisms for controlled diagnostics. They are not
qualified economic intelligence and do not alter AEAN's training suspension.
"""
from __future__ import annotations

import torch
import torch.nn as nn

ARCHITECTURE_FAMILIES = {
    "flat_mlp": {
        "family": "control",
        "objective": "next-step continuous prediction",
        "mechanism": "full-window flattened nonlinear readout; information-matched control",
    },
    "compact_transformer": {
        "family": "NAD-A transformer intelligence",
        "objective": "next-step continuous prediction",
        "mechanism": "one-layer causal self-attention over projected history",
    },
    "adaptive_recurrent": {
        "family": "NAD-C recurrent intelligence",
        "objective": "next-step continuous prediction",
        "mechanism": "GRU summary plus input-conditioned soft depth selection over iterative refinements",
    },
    "diagonal_ssm": {
        "family": "NAD-B state-space intelligence",
        "objective": "next-step continuous prediction",
        "mechanism": "bounded input-dependent diagonal recurrence",
    },
    "structured_residual": {
        "family": "NAD-F structured residual intelligence",
        "objective": "next-step continuous prediction",
        "mechanism": "linear last-state structural readout plus learned recurrent residual",
    },
}


def parameter_count(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters() if p.requires_grad)


class NADSequenceModel(nn.Module):
    """Small encoder-plus-head chassis implementing the common NAD contract."""

    def __init__(self, input_dim: int, output_dim: int, hidden: int):
        super().__init__()
        self.input_dim = int(input_dim)
        self.output_dim = int(output_dim)
        self.hidden = int(hidden)
        self.norm = nn.LayerNorm(hidden)
        self.head = nn.Linear(hidden, output_dim)
        self.logvar_head = nn.Linear(hidden, output_dim)

    def encode(self, x: torch.Tensor) -> torch.Tensor:
        raise NotImplementedError

    def forward(self, x: torch.Tensor) -> dict[str, torch.Tensor]:
        latent = self.norm(self.encode(x))
        return {
            "prediction": self.head(latent),
            "log_variance": self.logvar_head(latent).clamp(-8.0, 8.0),
            "latent": latent,
        }


class FlatMLPModel(NADSequenceModel):
    """Information-matched control: sees the whole flattened window."""

    def __init__(self, input_dim: int, output_dim: int, seq_len: int,
                 hidden: int):
        super().__init__(input_dim, output_dim, hidden)
        self.encoder = nn.Sequential(
            nn.Linear(seq_len * input_dim, hidden), nn.SiLU(),
            nn.Linear(hidden, hidden), nn.SiLU())

    def encode(self, x: torch.Tensor) -> torch.Tensor:
        return self.encoder(x.flatten(1))


class CausalTransformerEncoder(nn.Module):
    """One causal attention block with explicit upper-triangular masking."""

    def __init__(self, input_dim: int, seq_len: int, hidden: int):
        super().__init__()
        heads = 4 if hidden % 4 == 0 else (2 if hidden % 2 == 0 else 1)
        self.input = nn.Linear(input_dim, hidden)
        self.pos = nn.Parameter(torch.randn(seq_len, hidden) * 0.02)
        self.attn = nn.MultiheadAttention(hidden, heads, batch_first=True,
                                          dropout=0.0)
        self.norm1 = nn.LayerNorm(hidden)
        self.norm2 = nn.LayerNorm(hidden)
        self.mlp = nn.Sequential(
            nn.Linear(hidden, hidden * 2), nn.SiLU(), nn.Linear(hidden * 2, hidden))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        z = self.input(x) + self.pos[:x.shape[1]]
        t = z.shape[1]
        mask = torch.full((t, t), float("-inf"), device=z.device, dtype=z.dtype)
        mask = torch.triu(mask, diagonal=1)
        a, _ = self.attn(z, z, z, attn_mask=mask, need_weights=False)
        z = self.norm1(z + a)
        z = self.norm2(z + self.mlp(z))
        return z


class CompactTransformerModel(NADSequenceModel):
    def __init__(self, input_dim: int, output_dim: int, seq_len: int,
                 hidden: int):
        super().__init__(input_dim, output_dim, hidden)
        self.encoder = CausalTransformerEncoder(input_dim, seq_len, hidden)

    def encode(self, x: torch.Tensor) -> torch.Tensor:
        return self.encoder(x)[:, -1]


class AdaptiveRecurrentModel(NADSequenceModel):
    """GRU history encoder with bounded adaptive iterative refinement."""

    def __init__(self, input_dim: int, output_dim: int, hidden: int,
                 refinement_steps: int = 2):
        super().__init__(input_dim, output_dim, hidden)
        self.rnn = nn.GRU(input_dim, hidden, batch_first=True)
        self.refine = nn.Linear(hidden * 2, hidden)
        self.gate = nn.Linear(hidden * 2, hidden)
        self.depth_logits = nn.Linear(hidden, int(refinement_steps))
        self.refinement_steps = int(refinement_steps)

    def encode(self, x: torch.Tensor) -> torch.Tensor:
        out, _ = self.rnn(x)
        h = out[:, -1]
        context = out.mean(1)
        refined = []
        for _ in range(self.refinement_steps):
            joint = torch.cat([h, context], dim=-1)
            update = torch.tanh(self.refine(joint))
            gate = torch.sigmoid(self.gate(joint))
            h = (1.0 - gate) * h + gate * update
            refined.append(h)
        weights = torch.softmax(self.depth_logits(context), dim=-1)
        return (torch.stack(refined, dim=1) * weights.unsqueeze(-1)).sum(1)


class DiagonalSSMEncoder(nn.Module):
    """Stable diagonal recurrence h_t = a_t h_{t-1} + (1-a_t) u_t."""

    def __init__(self, input_dim: int, hidden: int):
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


class DiagonalSSMModel(NADSequenceModel):
    def __init__(self, input_dim: int, output_dim: int, hidden: int):
        super().__init__(input_dim, output_dim, hidden)
        self.encoder = DiagonalSSMEncoder(input_dim, hidden)

    def encode(self, x: torch.Tensor) -> torch.Tensor:
        return self.encoder(x)


class StructuredResidualModel(NADSequenceModel):
    """Linear structural readout plus a learned recurrent residual.

    The first-order computation is explicit and inspectable; neural capacity is
    reserved for dynamics the linear state readout leaves unexplained.
    """

    def __init__(self, input_dim: int, output_dim: int, hidden: int):
        super().__init__(input_dim, output_dim, hidden)
        self.base = nn.Linear(input_dim, output_dim)
        self.rnn = nn.GRU(input_dim, hidden, batch_first=True)
        self.residual_scale = nn.Parameter(torch.tensor(0.1))

    def encode(self, x: torch.Tensor) -> torch.Tensor:
        out, _ = self.rnn(x)
        return out[:, -1]

    def forward(self, x: torch.Tensor) -> dict[str, torch.Tensor]:
        latent = self.norm(self.encode(x))
        residual = self.head(latent)
        prediction = self.base(x[:, -1]) + self.residual_scale * residual
        return {
            "prediction": prediction,
            "log_variance": self.logvar_head(latent).clamp(-8.0, 8.0),
            "latent": latent,
        }


def make_model(kind: str, input_dim: int, output_dim: int = 1,
               seq_len: int = 16, hidden: int = 32) -> NADSequenceModel:
    if kind == "flat_mlp":
        return FlatMLPModel(input_dim, output_dim, seq_len, hidden)
    if kind == "compact_transformer":
        return CompactTransformerModel(input_dim, output_dim, seq_len, hidden)
    if kind == "adaptive_recurrent":
        return AdaptiveRecurrentModel(input_dim, output_dim, hidden)
    if kind == "diagonal_ssm":
        return DiagonalSSMModel(input_dim, output_dim, hidden)
    if kind == "structured_residual":
        return StructuredResidualModel(input_dim, output_dim, hidden)
    raise ValueError(f"unknown NAD architecture kind {kind!r}")


def nll_loss(output: dict[str, torch.Tensor], target: torch.Tensor) -> torch.Tensor:
    """Heteroscedastic Gaussian negative log likelihood, constant omitted."""
    pred = output["prediction"]
    logvar = output["log_variance"]
    return 0.5 * ((target - pred).square() * torch.exp(-logvar) + logvar).mean()
