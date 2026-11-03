"""LatentMoE block, AttnRes depth attention, and the backbone block."""

import torch
import torch.nn as nn
import torch.nn.functional as F

from .attention import RMSNorm


class SiTU_GLU(nn.Module):
    """Gated unit. Two modes:

    'legacy' (default): gate input rescaled by a learnable per-channel
    temperature, then Swish gate * linear up.

    'situ' (K3 Eq.12): SiTU-GLU(x) =
        [b1*tanh(Wg x/b1) * sigmoid(Wg x)] * [b2*tanh(Wu x/b2)]
    with soft-cap hyperparameters b1=4 (gate) and b2=25 (up). Bounded
    product |f| <= b1*b2 -- the activation-outlier control K3 uses.
    """

    def __init__(self, in_dim: int, hidden: int, out_dim: int, cfg=None):
        super().__init__()
        self.gate = nn.Linear(in_dim, hidden, bias=False)
        self.up = nn.Linear(in_dim, hidden, bias=False)
        self.down = nn.Linear(hidden, out_dim, bias=False)
        self.mode = getattr(cfg, "glu_act", "legacy") if cfg else "legacy"
        self.b1 = getattr(cfg, "situ_beta1", 4.0) if cfg else 4.0
        self.b2 = getattr(cfg, "situ_beta2", 25.0) if cfg else 25.0
        if self.mode == "legacy":
            self.gate_temp = nn.Parameter(torch.ones(hidden))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        g, u = self.gate(x), self.up(x)
        if self.mode == "situ":
            gv = self.b1 * torch.tanh(g / self.b1) * torch.sigmoid(g)
            uv = self.b2 * torch.tanh(u / self.b2)
            return self.down(gv * uv)
        return self.down(F.silu(g * self.gate_temp) * u)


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
            SiTU_GLU(cfg.latent_moe_dim, cfg.expert_hidden,
                     cfg.latent_moe_dim, cfg)
            for _ in range(cfg.n_experts))
        self.shared_fw = getattr(cfg, "shared_full_width", False)
        sw_in = cfg.d_model if self.shared_fw else cfg.latent_moe_dim
        sw_out = cfg.d_model if self.shared_fw else cfg.latent_moe_dim
        self.shared = nn.ModuleList(
            SiTU_GLU(sw_in, cfg.expert_hidden, sw_out, cfg)
            for _ in range(cfg.n_shared))
        self.aux_loss_coef = cfg.moe_aux_loss_coef
        self.register_buffer("last_aux_loss", torch.tensor(0.0))
        # aux-loss-free quantile balancing: a per-expert bias nudged each
        # training step toward equal share (K3-style balancing; the aux
        # loss above stays as a small regularizer unless moe_aux_free)
        self.register_buffer("router_bias", torch.zeros(cfg.n_experts))
        self.balance_lr = 0.001
        # --- K3 parity routing options (defaults preserve legacy path) ---
        self.router_act = getattr(cfg, "moe_router_act", "softmax")
        self.group_topk = getattr(cfg, "moe_group_topk", 0)
        self.topk_group = getattr(cfg, "moe_topk_group", 0)
        self.renorm = getattr(cfg, "moe_renormalize", True)
        self.routed_scaling = getattr(cfg, "routed_scaling", 1.0)
        self.aux_free = getattr(cfg, "moe_aux_free", False)
        self.qb = getattr(cfg, "moe_qb", False)
        # K3's normalized LatentMoE (Eq.11) RMSNorms the AGGREGATED routed
        # representation u before W_up, not the router input.
        if getattr(cfg, "latent_moe_norm", False):
            self.up_norm = RMSNorm(cfg.latent_moe_dim, cfg.rms_eps)

    def _qb_update(self, s: torch.Tensor, sel: torch.Tensor):
        """Quantile Balancing (K3 Eq.13-14): compute the next bias from this
        batch's margin quantiles; applied to the buffer AFTER the forward
        so a batch never routes with a bias derived from itself.

        cutoff alpha_i = (k+1)-th largest biased score per token;
        margin_ij = s_ij - alpha_i; target load q = m*k/n;
        b_new_j = -(q+1)-th largest margin, then recentered."""
        m, n = s.shape
        q = max(1, round(m * self.top_k / n))
        with torch.no_grad():
            k1 = min(self.top_k + 1, n)
            alpha = sel.topk(k1, dim=-1).values[:, -1:]       # (m,1) cutoff
            margin = s - alpha                                 # (m,E)
            msorted = margin.sort(0, descending=True).values
            idx = min(q, m - 1)                                # (q+1)-th largest
            b_new = -msorted[idx]
            self.router_bias.copy_(b_new - b_new.mean())

    def _group_mask(self, sel: torch.Tensor) -> torch.Tensor:
        """(BT,E) bool mask of experts inside the top selected groups."""
        g = self.group_topk
        per = self.n_experts // g
        gs = sel.view(-1, g, per)
        group_score = gs.topk(min(2, per), dim=-1).values.sum(-1)
        keep = group_score.topk(self.topk_group, dim=-1).indices  # (BT,tg)
        gmask = torch.zeros(sel.shape[0], g, dtype=torch.bool,
                            device=sel.device)
        gmask.scatter_(1, keep, True)
        return gmask.repeat_interleave(per, dim=-1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        B, T, D = x.shape
        z = self.down(x)                                   # (B,T,latent)
        flat = z.reshape(B * T, -1)

        if self.router_act == "sigmoid":
            # K3/DeepSeek-style: sigmoid scores; bias shifts SELECTION
            # only, weights come from the unbiased score (Eq.13).
            s = torch.sigmoid(self.router(flat))
            sel = s + self.router_bias
            if self.group_topk:
                sel = sel.masked_fill(~self._group_mask(sel),
                                      float("-inf"))
            top_w, top_e = sel.topk(self.top_k, dim=-1)
            top_w = s.gather(1, top_e) * self.routed_scaling
            if self.renorm:
                top_w = top_w / top_w.sum(-1, keepdim=True).clamp_min(1e-9)
            probs = s
        else:
            probs = F.softmax(self.router(flat) + self.router_bias, dim=-1)
            top_w, top_e = probs.topk(self.top_k, dim=-1)  # (BT,k)
            if self.renorm:
                top_w = top_w / top_w.sum(-1, keepdim=True).clamp_min(1e-9)

        out = torch.zeros_like(flat)
        for e in range(self.n_experts):
            mask = top_e == e                              # (BT,k)
            tok_idx, slot = mask.nonzero(as_tuple=True)
            if tok_idx.numel() == 0:
                continue
            contrib = self.experts[e](flat[tok_idx]) * top_w[tok_idx, slot].unsqueeze(-1)
            out.index_add_(0, tok_idx, contrib)

        # Eq.11: y = sum_j E_shared_j(x) + W_up RMSNorm(u). With
        # shared_full_width the shared experts run on x at model width;
        # otherwise they run inside the latent space (legacy).
        if self.shared_fw:
            routed = self.up_norm(out) if hasattr(self, "up_norm") else out
            y = self.up(routed).view(B, T, D)
            for s_ in self.shared:
                y = y + s_(x)
        else:
            for s_ in self.shared:
                out = out + s_(flat)
            routed = self.up_norm(out) if hasattr(self, "up_norm") else out
            y = self.up(routed).view(B, T, D)

        # Switch-style load-balancing aux loss (stands in for Quantile
        # Balancing; at 64 experts balancing is a tame problem). Dropped
        # entirely under aux-free (K3 noaux_tc) routing.
        tokens_per_expert = (top_e.flatten().bincount(minlength=self.n_experts)
                             .float() / (B * T * self.top_k))
        mean_prob = probs.mean(0)
        self.last_aux_loss = flat.new_zeros(()) if self.aux_free else \
            self.aux_loss_coef * self.n_experts * (
                tokens_per_expert * mean_prob).sum()

        if self.training:
            if self.qb and self.router_act == "sigmoid":
                self._qb_update(s, sel)
            elif not self.qb:
                # legacy incremental balancing nudge
                with torch.no_grad():
                    err = tokens_per_expert - 1.0 / self.n_experts
                    self.router_bias -= self.balance_lr * err
        return y


class DenseFFN(nn.Module):
    """Wide FFN for the dense first layer (K3 keeps one dense layer)."""

    def __init__(self, cfg):
        super().__init__()
        self.ffn = SiTU_GLU(cfg.d_model, cfg.dense_ffn_hidden, cfg.d_model,
                            cfg)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.ffn(x)


class AttnRes(nn.Module):
    """Attention Residuals across the depth axis. Two modes:

    'add' (legacy): token-projected q/k/v at attn_res_dim, context added to
    the residual stream. attn_res_block pools previous outputs into blocks.

    'k3' (K3 Eq.8-10): a per-layer learned pseudo-query w (a d-vector, not
    token-projected) scores RMSNorm'ed sources; values are the sources
    themselves, and the softmax mixture REPLACES the residual input --
    attention is the residual, not an addition to it. The backbone builds
    the source list (embedding + completed block sums + current partial).
    """

    def __init__(self, cfg):
        super().__init__()
        self.mode = getattr(cfg, "attn_res_mode", "add")
        self.block = getattr(cfg, "attn_res_block", 0)
        if self.mode == "k3":
            self.qvec = nn.Parameter(torch.randn(cfg.d_model) * 0.02)
            self.knorm = RMSNorm(cfg.d_model, cfg.rms_eps)
        else:
            self.q = nn.Linear(cfg.d_model, cfg.attn_res_dim, bias=False)
            self.k = nn.Linear(cfg.d_model, cfg.attn_res_dim, bias=False)
            self.v = nn.Linear(cfg.d_model, cfg.attn_res_dim, bias=False)
            self.o = nn.Linear(cfg.attn_res_dim, cfg.d_model, bias=False)
            self.scale = cfg.attn_res_dim ** -0.5

    def forward(self, x: torch.Tensor, prev: list) -> torch.Tensor:
        """x: (B,T,D); prev: 'add' = previous block outputs; 'k3' = the
        source list (embedding + block sums + partial) built by backbone."""
        if not prev:
            return x
        if self.mode == "k3":
            P = torch.stack(prev, dim=2)                   # (B,T,Nsrc,D)
            w = F.softmax((self.knorm(P) * self.qvec).sum(-1), dim=-1)
            return (w.unsqueeze(-1) * P).sum(2)            # replaces x
        if self.block:
            prev = [torch.stack(prev[i:i + self.block]).mean(0)
                    for i in range(0, len(prev), self.block)]
        P = torch.stack(prev, dim=2)                       # (B,T,Lprev|Blk,D)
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
        self.is_mla = (layer_idx % cfg.mla_period) == (cfg.mla_period - 1) \
            or (getattr(cfg, "final_mla", False)
                and layer_idx == cfg.n_layers - 1)
        self.attn = GatedMLA(cfg) if self.is_mla else KimiDeltaAttention(cfg)
        self.is_moe = layer_idx >= cfg.n_dense_layers
        self.mlp = LatentMoE(cfg) if self.is_moe else DenseFFN(cfg)

    def forward(self, x: torch.Tensor, prev: list, pos: int = 0,
                cache: dict | None = None) -> tuple:
        x = self.attn_res(x, prev)
        a, entry = self.attn(self.norm1(x), pos, cache)
        x = x + a
        x = x + self.mlp(self.norm2(x))
        return x, entry
