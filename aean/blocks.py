"""LatentMoE block, AttnRes depth attention, and the backbone block."""

import torch
import torch.nn as nn
import torch.nn.functional as F

from .attention import RMSNorm


class SiTU_GLU(nn.Module):
    """Gated unit with a learnable per-channel gate temperature
    (SiTU-style: gate input is rescaled before the nonlinearity, letting
    each channel choose its own sharpness)."""

    def __init__(self, in_dim: int, hidden: int, out_dim: int):
        super().__init__()
        self.gate = nn.Linear(in_dim, hidden, bias=False)
        self.up = nn.Linear(in_dim, hidden, bias=False)
        self.down = nn.Linear(hidden, out_dim, bias=False)
        self.gate_temp = nn.Parameter(torch.ones(hidden))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        g = self.gate(x) * self.gate_temp
        return self.down(F.silu(g) * self.up(x))


class LatentMoE(nn.Module):
    """Stable-LatentMoE at 3B scale: project tokens to a latent width, route
    top-k over fine-grained experts, add one always-on shared expert.

    Sparsity at this scale buys rollout throughput and business-function
    specialization -- not knowledge storage.
    """

    def __init__(self, cfg):
        super().__init__()
        self.n_experts = cfg.n_experts
        self.top_k = cfg.top_k
        self.down = nn.Linear(cfg.d_model, cfg.latent_moe_dim, bias=False)
        self.up = nn.Linear(cfg.latent_moe_dim, cfg.d_model, bias=False)
        self.router = nn.Linear(cfg.latent_moe_dim, cfg.n_experts, bias=False)
        self.experts = nn.ModuleList(
            SiTU_GLU(cfg.latent_moe_dim, cfg.expert_hidden, cfg.latent_moe_dim)
            for _ in range(cfg.n_experts))
        self.shared = nn.ModuleList(
            SiTU_GLU(cfg.latent_moe_dim, cfg.expert_hidden, cfg.latent_moe_dim)
            for _ in range(cfg.n_shared))
        self.aux_loss_coef = cfg.moe_aux_loss_coef
        self.register_buffer("last_aux_loss", torch.tensor(0.0))
        # aux-loss-free quantile balancing: a per-expert bias nudged each
        # training step toward equal share (K3-style balancing; the aux
        # loss above stays as a small regularizer)
        self.register_buffer("router_bias", torch.zeros(cfg.n_experts))
        self.balance_lr = 0.001

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        B, T, D = x.shape
        z = self.down(x)                                   # (B,T,latent)
        flat = z.reshape(B * T, -1)

        logits = self.router(flat) + self.router_bias      # (BT,E)
        probs = F.softmax(logits, dim=-1)
        top_w, top_e = probs.topk(self.top_k, dim=-1)      # (BT,k)
        top_w = top_w / top_w.sum(-1, keepdim=True).clamp_min(1e-9)

        out = torch.zeros_like(flat)
        for e in range(self.n_experts):
            mask = top_e == e                              # (BT,k)
            tok_idx, slot = mask.nonzero(as_tuple=True)
            if tok_idx.numel() == 0:
                continue
            contrib = self.experts[e](flat[tok_idx]) * top_w[tok_idx, slot].unsqueeze(-1)
            out.index_add_(0, tok_idx, contrib)

        for s in self.shared:
            out = out + s(flat)

        # Switch-style load-balancing aux loss (stands in for Quantile
        # Balancing; at 64 experts balancing is a tame problem).
        tokens_per_expert = (top_e.flatten().bincount(minlength=self.n_experts)
                             .float() / (B * T * self.top_k))
        mean_prob = probs.mean(0)
        self.last_aux_loss = self.aux_loss_coef * self.n_experts * (
            tokens_per_expert * mean_prob).sum()

        # quantile balancing update: push bias down on over-selected
        # experts, up on under-selected (inference-time free)
        if self.training:
            with torch.no_grad():
                err = tokens_per_expert - 1.0 / self.n_experts
                self.router_bias -= self.balance_lr * err

        return self.up(out).view(B, T, D)


class DenseFFN(nn.Module):
    """Wide FFN for the dense first layer (K3 keeps one dense layer)."""

    def __init__(self, cfg):
        super().__init__()
        self.ffn = SiTU_GLU(cfg.d_model, cfg.dense_ffn_hidden, cfg.d_model)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.ffn(x)


class AttnRes(nn.Module):
    """Attention Residuals: each layer attends over compressed versions of
    all previous block outputs along the depth axis. Depth efficiency for a
    shallow 28-layer net -- nearly free in parameters."""

    def __init__(self, cfg):
        super().__init__()
        self.q = nn.Linear(cfg.d_model, cfg.attn_res_dim, bias=False)
        self.k = nn.Linear(cfg.d_model, cfg.attn_res_dim, bias=False)
        self.v = nn.Linear(cfg.d_model, cfg.attn_res_dim, bias=False)
        self.o = nn.Linear(cfg.attn_res_dim, cfg.d_model, bias=False)
        self.scale = cfg.attn_res_dim ** -0.5

    def forward(self, x: torch.Tensor, prev: list) -> torch.Tensor:
        """x: (B,T,D); prev: list of (B,T,D) block outputs so far."""
        if not prev:
            return x
        P = torch.stack(prev, dim=2)                       # (B,T,Lprev,D)
        q = self.q(x).unsqueeze(2)                         # (B,T,1,r)
        k = self.k(P)                                      # (B,T,Lprev,r)
        w = F.softmax((q * k).sum(-1) * self.scale, dim=-1)  # (B,T,Lprev)
        ctx = (w.unsqueeze(-1) * self.v(P)).sum(2)         # (B,T,r)
        return x + self.o(ctx)


class Block(nn.Module):
    """Pre-norm block: AttnRes -> attention (KDA or GatedMLA) -> MLP (dense or MoE)."""

    def __init__(self, cfg, layer_idx: int):
        super().__init__()
        from .attention import KimiDeltaAttention, GatedMLA
        self.attn_res = AttnRes(cfg)
        self.norm1 = RMSNorm(cfg.d_model, cfg.rms_eps)
        self.norm2 = RMSNorm(cfg.d_model, cfg.rms_eps)
        self.is_mla = (layer_idx % cfg.mla_period) == (cfg.mla_period - 1)
        self.attn = GatedMLA(cfg) if self.is_mla else KimiDeltaAttention(cfg)
        self.is_moe = layer_idx >= cfg.n_dense_layers
        self.mlp = LatentMoE(cfg) if self.is_moe else DenseFFN(cfg)

    def forward(self, x: torch.Tensor, prev: list) -> torch.Tensor:
        x = self.attn_res(x, prev)
        x = x + self.attn(self.norm1(x))
        x = x + self.mlp(self.norm2(x))
        return x
