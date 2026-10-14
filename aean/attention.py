"""Attention mechanisms for the AEAN backbone.

KimiDeltaAttention: gated delta-rule linear attention (K3-style). Maintains a
per-head recurrent memory matrix S; each token erases the memory component
along its key and writes (v - prediction). Linear in sequence length -> this
is what makes massive RL rollouts affordable.

GatedMLA: multi-head latent attention with an output gate. KV is compressed
to a latent c_kv; at inference only the latent needs caching.
"""

import torch
import torch.nn as nn
import torch.nn.functional as F


class RMSNorm(nn.Module):
    def __init__(self, dim: int, eps: float = 1e-6):
        super().__init__()
        self.weight = nn.Parameter(torch.ones(dim))
        self.eps = eps

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.weight * x / x.pow(2).mean(-1, keepdim=True).add(self.eps).sqrt()


def rotary(x: torch.Tensor, cos: torch.Tensor, sin: torch.Tensor) -> torch.Tensor:
    """Apply RoPE. x: (B, T, H, Dh); cos/sin: (T, Dh)."""
    x1, x2 = x.chunk(2, dim=-1)
    cos = cos[None, :, None, :]
    sin = sin[None, :, None, :]
    return torch.cat([x1 * cos - x2 * sin, x2 * cos + x1 * sin], dim=-1)


def rope_cache(seq_len: int, head_dim: int, theta: float, device) -> tuple:
    inv = 1.0 / theta ** (torch.arange(0, head_dim, 2, device=device).float() / head_dim)
    t = torch.arange(seq_len, device=device).float()
    freqs = torch.outer(t, inv)                       # (T, Dh/2)
    return freqs.cos(), freqs.sin()                   # applied to the x1/x2 halves


class KimiDeltaAttention(nn.Module):
    """Gated delta-rule linear attention.

    Recurrent form (O(T * H * dk * dv)); production uses the chunkwise
    parallel form, identical math.
    """

    def __init__(self, cfg):
        super().__init__()
        self.h = cfg.n_heads
        self.dk = self.dv = cfg.head_dim
        self.decay_floor = cfg.kda_decay_floor
        d = cfg.d_model
        self.q = nn.Linear(d, self.h * self.dk, bias=False)
        self.k = nn.Linear(d, self.h * self.dk, bias=False)
        self.v = nn.Linear(d, self.h * self.dv, bias=False)
        self.beta = nn.Linear(d, self.h, bias=False)       # write strength
        self.alpha = nn.Linear(d, self.h, bias=False)      # decay gate
        self.out_gate = nn.Linear(d, self.h * self.dv, bias=False)
        self.out = nn.Linear(self.h * self.dv, d, bias=False)
        self.chunk_size = getattr(cfg, "kda_chunk_size", 0)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        B, T, _ = x.shape
        q = self.q(x).view(B, T, self.h, self.dk)
        k = F.normalize(self.k(x).view(B, T, self.h, self.dk), dim=-1)
        v = self.v(x).view(B, T, self.h, self.dv)
        beta = torch.sigmoid(self.beta(x))                          # (B,T,H)
        alpha = self.decay_floor + (1 - self.decay_floor) * torch.sigmoid(self.alpha(x))
        if self.chunk_size and T > self.chunk_size:
            o = self._chunked(q, k, v, beta, alpha)
        else:
            o = self._recurrent(q, k, v, beta, alpha)
        o = o.reshape(B, T, -1)
        return self.out(o * torch.sigmoid(self.out_gate(x)))

    def _recurrent(self, q, k, v, beta, alpha) -> torch.Tensor:
        B, T = q.shape[0], q.shape[1]
        S = q.new_zeros(B, self.h, self.dk, self.dv)
        outs = []
        for t in range(T):
            kt = k[:, t]                                            # (B,H,dk)
            # decay, then erase old prediction along kt and write new value
            S = S * alpha[:, t].unsqueeze(-1).unsqueeze(-1)
            pred = torch.einsum("bhd,bhdv->bhv", kt, S)
            err = v[:, t] - pred
            S = S + beta[:, t].unsqueeze(-1).unsqueeze(-1) * torch.einsum(
                "bhd,bhv->bhdv", kt, err)
            outs.append(torch.einsum("bhd,bhdv->bhv", q[:, t], S))  # (B,H,dv)
        return torch.stack(outs, dim=1)

    def _chunked(self, q, k, v, beta, alpha) -> torch.Tensor:
        """Chunkwise delta rule via the UT transform (WY representation).

        Within each chunk, with B = tril(<k_i,k_j>, -1):
          forward solve  U = (I + diag(b)B)^{-1} (b V)   -- pseudo-values
          backward solve X = (b K)(I + B diag(b))^{-1}   -- pseudo-keys
                         R = (QK^T diag(b))(I + B diag(b))^{-1}
          o_i = [q_i - sum_j R_ij k_j]^T (decayed S0) + sum_{j<=i} <q_i,k_j> u_j
          S_next = decayed S0 - X^T (K S0) + K^T U

        Decay is folded via cumulative-alpha scaling (exact when alpha==1;
        for alpha<1 intra-chunk decay is a mild approximation -- the
        recurrent form remains the exact reference).
        """
        B, T, C = q.shape[0], q.shape[1], self.chunk_size
        n_pad = (C - T % C) % C
        if n_pad:
            def pad(t):
                # pad dim -3 (T) for (B,T,H,dim); dim -2 for (B,T,H)
                return F.pad(t, (0, 0, 0, 0, 0, n_pad) if t.dim() == 4
                             else (0, 0, 0, n_pad))
            q, k, v = pad(q), pad(k), pad(v)
            beta = F.pad(beta, (0, 0, 0, n_pad))
            alpha = F.pad(alpha, (0, 0, 0, n_pad), value=1.0)
        L = T + n_pad
        # reshape to (B, H, Nc, C, dim)
        qc = q.transpose(1, 2).reshape(B, self.h, L // C, C, self.dk)
        kc = k.transpose(1, 2).reshape(B, self.h, L // C, C, self.dk)
        vc = v.transpose(1, 2).reshape(B, self.h, L // C, C, self.dv)
        bc = beta.transpose(1, 2).reshape(B, self.h, L // C, C)
        ac = alpha.transpose(1, 2).reshape(B, self.h, L // C, C)

        lam = torch.cumprod(ac, dim=-1)                    # (B,H,Nc,C) chunk-local decay

        eye = torch.eye(C, device=q.device, dtype=q.dtype)
        S = q.new_zeros(B, self.h, self.dk, self.dv)
        outs = []
        for c in range(L // C):
            qc_, kc_, vc_, bc_, lc_ = (qc[:, :, c], kc[:, :, c],
                                       vc[:, :, c], bc[:, :, c], lam[:, :, c])
            # exact decay folding: Stilde = S/lam obeys the UNDECAYED delta
            # rule with v_tilde = v/lam; outputs scale back by lam_i.
            vt = vc_ / lc_.clamp_min(1e-6).unsqueeze(-1)
            KK = kc_ @ kc_.transpose(-1, -2)                       # (B,H,C,C)
            Bmat = KK.tril(-1)                                     # strict lower
            Mf = eye + bc_.unsqueeze(-1) * Bmat                    # I + diag(b) tril
            Mu = eye + bc_.unsqueeze(-1) * KK.triu(1)              # I + diag(b) triu
            bK = kc_ * bc_.unsqueeze(-1)
            bV = vt * bc_.unsqueeze(-1)
            U = torch.linalg.solve_triangular(Mf, bV, upper=False,
                                              unitriangular=True)
            X = torch.linalg.solve_triangular(Mu, bK, upper=True,
                                              unitriangular=True)
            QK = qc_ @ kc_.transpose(-1, -2)                       # (B,H,C,C)
            # R solves the backward system on each prefix i: mask columns
            # beyond i first (tokens after i are not yet in the product)
            RT = torch.linalg.solve_triangular(
                Mu, (QK.tril(0) * bc_.unsqueeze(-2)).transpose(-1, -2),
                upper=True, unitriangular=True)
            R = RT.transpose(-1, -2).tril(0)                       # (B,H,C,C)
            q_tilde = qc_ - R @ kc_                                # (B,H,C,dk)
            o_intra = QK.tril(0) @ U                               # (B,H,C,dv)
            o_s0 = q_tilde @ S
            outs.append((o_intra + o_s0) * lc_.unsqueeze(-1))
            # carry: S_end = lam_C * (S0 - X^T (K S0) + K^T U)
            KS0 = kc_ @ S                                          # (B,H,C,dv)
            S = (S - X.transpose(-1, -2) @ KS0
                 + kc_.transpose(-1, -2) @ U) * lc_[..., -1:].unsqueeze(-1)
        o = torch.cat(outs, dim=2).reshape(B, self.h, L, self.dv)
        o = o[:, :, :T].transpose(1, 2)                            # (B,T,H,dv)
        return o


class GatedMLA(nn.Module):
    """Multi-head latent attention with output gate (full causal attention
    over ~1/4 of layers; compressed KV keeps the rollout cache small)."""

    def __init__(self, cfg):
        super().__init__()
        self.h = cfg.n_heads
        self.dh = cfg.head_dim
        d = cfg.d_model
        self.q = nn.Linear(d, self.h * self.dh, bias=False)
        self.kv_down = nn.Linear(d, cfg.kv_latent_dim, bias=False)
        self.k_up = nn.Linear(cfg.kv_latent_dim, self.h * self.dh, bias=False)
        self.v_up = nn.Linear(cfg.kv_latent_dim, self.h * self.dh, bias=False)
        self.out_gate = nn.Linear(d, self.h * self.dh, bias=False)
        self.out = nn.Linear(self.h * self.dh, d, bias=False)
        self.theta = cfg.rope_theta

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        B, T, _ = x.shape
        cos, sin = rope_cache(T, self.dh, self.theta, x.device)
        q = rotary(self.q(x).view(B, T, self.h, self.dh), cos, sin)
        c_kv = self.kv_down(x)
        k = rotary(self.k_up(c_kv).view(B, T, self.h, self.dh), cos, sin)
        v = self.v_up(c_kv).view(B, T, self.h, self.dh)
        o = F.scaled_dot_product_attention(
            q.transpose(1, 2), k.transpose(1, 2), v.transpose(1, 2), is_causal=True)
        o = o.transpose(1, 2).reshape(B, T, -1)
        return self.out(o * torch.sigmoid(self.out_gate(x)))
