"""Attention mechanisms for the AEAN backbone.

KimiDeltaAttention: gated delta-rule linear attention (K3-style). Maintains a
per-head recurrent memory matrix S; each token erases the memory component
along its key and writes (v - prediction). Linear in sequence length -> this
is what makes massive RL rollouts affordable.

Optional K3 parity features (all off by default):
  kda_conv_size       short causal conv on q/k/v before the delta rule
  kda_full_rank_gate  per-channel decay instead of a per-head scalar
  kda_gate_space='log'  alpha = exp(g), g clamped to [kda_log_gate_lb, 0]

GatedMLA: multi-head latent attention with an output gate. KV is compressed
to a latent c_kv; at inference only the latent needs caching.

Optional K3 parity features:
  mla_q_lora_rank   low-rank q compression (K3 q_lora_rank)
  qk_nope_dim/qk_rope_dim  NoPE+RoPE head split with a shared k_rope
  v_head_dim        value head width independent of the qk width

Both modules accept an optional per-layer cache dict for incremental
decoding: forward(x, pos, cache) -> (out, entry).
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


def rope_cache(seq_len: int, head_dim: int, theta: float, device,
               pos: int = 0) -> tuple:
    inv = 1.0 / theta ** (torch.arange(0, head_dim, 2, device=device).float() / head_dim)
    t = torch.arange(pos, pos + seq_len, device=device).float()
    freqs = torch.outer(t, inv)                       # (T, Dh/2)
    return freqs.cos(), freqs.sin()                   # applied to the x1/x2 halves


class KimiDeltaAttention(nn.Module):
    """Gated delta-rule linear attention.

    Recurrent form (O(T * H * dk * dv)); production uses the chunkwise
    parallel form, identical math. With a cached memory S, incremental
    steps are O(H * dk * dv) per token.
    """

    def __init__(self, cfg):
        super().__init__()
        self.h = cfg.n_heads
        self.dk = self.dv = cfg.head_dim
        self.decay_floor = cfg.kda_decay_floor
        self.gate_space = getattr(cfg, "kda_gate_space", "sigmoid")
        self.log_lb = getattr(cfg, "kda_log_gate_lb", -5.0)
        self.full_rank = getattr(cfg, "kda_full_rank_gate", False)
        d = cfg.d_model
        self.q = nn.Linear(d, self.h * self.dk, bias=False)
        self.k = nn.Linear(d, self.h * self.dk, bias=False)
        self.v = nn.Linear(d, self.h * self.dv, bias=False)
        self.beta = nn.Linear(d, self.h, bias=False)       # write strength
        gate_dim = self.h * self.dk if self.full_rank else self.h
        # K3 Eq.2: decay logits come from a low-rank projection plus a
        # per-head bias; 0 keeps the direct Linear.
        self.alpha_rank = getattr(cfg, "kda_alpha_rank", 0)
        if self.alpha_rank:
            self.alpha_down = nn.Linear(d, self.alpha_rank, bias=False)
            self.alpha_up = nn.Linear(self.alpha_rank, gate_dim, bias=False)
            self.alpha_bias = nn.Parameter(
                torch.zeros(self.h, self.dk if self.full_rank else 1))
        else:
            self.alpha = nn.Linear(d, gate_dim, bias=False)
        # K3 Eq.5: per-head log-scale A inside the bounded sigmoid decay
        if self.gate_space == "log":
            self.A = nn.Parameter(torch.zeros(self.h))
        self.out_gate = nn.Linear(d, self.h * self.dv, bias=False)
        self.out = nn.Linear(self.h * self.dv, d, bias=False)
        # K3 Eq.6: head-wise RMSNorm on the recurrent output inside the gate
        self.out_rms = RMSNorm(self.dv) \
            if getattr(cfg, "kda_out_norm", False) else None
        self.l2q = getattr(cfg, "kda_l2q", False)
        self.chunk_size = getattr(cfg, "kda_chunk_size", 0)
        self.conv_size = getattr(cfg, "kda_conv_size", 0)
        if self.conv_size:
            # depthwise causal conv over the concatenated q|k|v channels
            self.qkv_conv = nn.Conv1d(3 * self.h * self.dk, 3 * self.h * self.dk,
                                     self.conv_size, groups=3 * self.h * self.dk,
                                     bias=True)
        if getattr(cfg, "per_head_muon", False):
            for w in (self.q, self.k, self.v):
                w.weight.muon_per_head = self.h

    def _decay(self, x: torch.Tensor) -> torch.Tensor:
        """(B,T,H,1|dk) decay in (0,1]."""
        B, T = x.shape[:2]
        if self.alpha_rank:
            z = self.alpha_up(self.alpha_down(x)).view(B, T, self.h, -1) \
                + self.alpha_bias[None, None]
        else:
            z = self.alpha(x).view(B, T, self.h, -1)
        if self.gate_space == "log":
            # K3 Eq.5: g = g_min * sigmoid(e^A z); alpha = exp(g) in (e^gmin,1)
            A = self.A.exp().view(1, 1, self.h, 1)
            a = (self.log_lb * torch.sigmoid(z * A)).exp()
        else:
            a = self.decay_floor + (1 - self.decay_floor) * torch.sigmoid(z)
        return a

    def _conv(self, x: torch.Tensor, tail: torch.Tensor | None):
        """Project q|k|v, apply the optional short causal conv, return
        (q,k,v, new_tail). tail: (B,k-1,3C) raw projected rows."""
        B, T, _ = x.shape
        C3 = 3 * self.h * self.dk
        qkv = torch.cat([self.q(x), self.k(x), self.v(x)], dim=-1)  # (B,T,3C)
        if not self.conv_size:
            return qkv, None
        hist = torch.cat([tail, qkv], dim=1) if tail is not None \
            else F.pad(qkv, (0, 0, self.conv_size - 1, 0))
        mixed = F.silu(self.qkv_conv(hist.transpose(1, 2)))[:, :, -T:]
        qkv = mixed.transpose(1, 2)
        new_tail = hist[:, -(self.conv_size - 1):].detach() if self.conv_size > 1 else None
        return qkv, new_tail

    def forward(self, x: torch.Tensor, pos: int = 0,
                cache: dict | None = None) -> tuple:
        B, T, _ = x.shape
        tail = cache.get("conv_tail") if cache else None
        qkv, new_tail = self._conv(x, tail)
        q, k, v = qkv.chunk(3, dim=-1)
        q = q.view(B, T, self.h, self.dk)
        k = F.normalize(k.view(B, T, self.h, self.dk), dim=-1)
        if self.l2q:                                           # K3 Eq.2
            q = F.normalize(q, dim=-1)
        v = v.view(B, T, self.h, self.dv)
        beta = torch.sigmoid(self.beta(x))                     # (B,T,H)
        alpha = self._decay(x)                                 # (B,T,H,1|dk)
        S0 = cache.get("S") if cache else None
        if self.chunk_size and T > self.chunk_size:
            o, S = self._chunked(q, k, v, beta, alpha, S0)
        else:
            o, S = self._recurrent(q, k, v, beta, alpha, S0)
        if self.out_rms is not None:                           # K3 Eq.6
            o = self.out_rms(o)
        o = o.reshape(B, T, -1)
        return self.out(o * torch.sigmoid(self.out_gate(x))), \
            {"S": S, "conv_tail": new_tail}

    def _recurrent(self, q, k, v, beta, alpha, S0=None) -> tuple:
        B, T = q.shape[0], q.shape[1]
        S = S0 if S0 is not None else q.new_zeros(B, self.h, self.dk, self.dv)
        outs = []
        for t in range(T):
            kt = k[:, t]                                            # (B,H,dk)
            # decay, then erase old prediction along kt and write new value
            S = S * alpha[:, t].unsqueeze(-1)
            pred = torch.einsum("bhd,bhdv->bhv", kt, S)
            err = v[:, t] - pred
            S = S + beta[:, t].unsqueeze(-1).unsqueeze(-1) * torch.einsum(
                "bhd,bhv->bhdv", kt, err)
            outs.append(torch.einsum("bhd,bhdv->bhv", q[:, t], S))  # (B,H,dv)
        return torch.stack(outs, dim=1), S

    def _chunked(self, q, k, v, beta, alpha, S0=None) -> tuple:
        """Chunkwise delta rule via the UT transform (WY representation).

        Within each chunk, with B = tril(<k_i,k_j>, -1):
          forward solve  U = (I + diag(b)B)^{-1} (b V)   -- pseudo-values
          backward solve X = (b K)(I + B diag(b))^{-1}   -- pseudo-keys
                         R = (QK^T diag(b))(I + B diag(b))^{-1}
          o_i = [q_i - sum_j R_ij k_j]^T (decayed S0) + sum_{j<=i} <q_i,k_j> u_j
          S_next = decayed S0 - X^T (K S0) + K^T U

        Scalar decay (per head) folds via cumulative-alpha scaling (exact
        when alpha==1; for alpha<1 intra-chunk decay is a mild
        approximation -- the recurrent form remains the exact reference).
        Per-channel decay (full-rank gate) uses the exact key-space
        transform: K~ = k/Gamma, K^ = k*Gamma with Gamma = cumprod(alpha).
        """
        if self.full_rank:
            return self._chunked_fr(q, k, v, beta, alpha, S0)
        B, T, C = q.shape[0], q.shape[1], self.chunk_size
        n_pad = (C - T % C) % C
        if n_pad:
            def pad(t):
                # pad dim -3 (T) for (B,T,H,dim); dim -2 for (B,T,H)
                return F.pad(t, (0, 0, 0, 0, 0, n_pad) if t.dim() == 4
                             else (0, 0, 0, n_pad))
            q, k, v = pad(q), pad(k), pad(v)
            beta = F.pad(beta, (0, 0, 0, n_pad))
            alpha = F.pad(alpha, (0, 0, 0, 0, 0, n_pad), value=1.0)
        L = T + n_pad
        alpha = alpha.squeeze(-1)                          # (B,T,H)
        # reshape to (B, H, Nc, C, dim)
        qc = q.transpose(1, 2).reshape(B, self.h, L // C, C, self.dk)
        kc = k.transpose(1, 2).reshape(B, self.h, L // C, C, self.dk)
        vc = v.transpose(1, 2).reshape(B, self.h, L // C, C, self.dv)
        bc = beta.transpose(1, 2).reshape(B, self.h, L // C, C)
        ac = alpha.transpose(1, 2).reshape(B, self.h, L // C, C)

        lam = torch.cumprod(ac, dim=-1)                    # (B,H,Nc,C) chunk-local decay

        eye = torch.eye(C, device=q.device, dtype=q.dtype)
        S = S0 if S0 is not None else q.new_zeros(B, self.h, self.dk, self.dv)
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
        return o, S

    def _chunked_fr(self, q, k, v, beta, alpha, S0=None) -> tuple:
        """Chunkwise delta rule with per-channel decay (full-rank gate).

        Exact form: with Gamma_t = prod_{j<=t} alpha_j (elementwise, per
        channel), pairwise matrices use K^ = k*Gamma and K~ = k/Gamma.
        Two triangular solves per chunk: U for the value errors, W for the
        carried-state (S0) correction -- reads and the carry share W:

            o_t = sum_{i<=t} <q_t*G_t, k_i/G_i> u_i + (q_t*G_t)^T S_0
            S_C = diag(G_C) S_0 + sum_j (k_j * G_C/G_j) u_j^T
            u   = U - W

        No v-division trick is needed, so this stays exact for alpha<1.
        """
        B, T, C = q.shape[0], q.shape[1], self.chunk_size
        n_pad = (C - T % C) % C
        if n_pad:
            pad4 = lambda t: F.pad(t, (0, 0, 0, 0, 0, n_pad))
            q, k, v = pad4(q), pad4(k), pad4(v)
            beta = F.pad(beta, (0, 0, 0, n_pad))
            alpha = F.pad(alpha, (0, 0, 0, 0, 0, n_pad), value=1.0)
        L = T + n_pad
        qc = q.transpose(1, 2).reshape(B, self.h, L // C, C, self.dk)
        kc = k.transpose(1, 2).reshape(B, self.h, L // C, C, self.dk)
        vc = v.transpose(1, 2).reshape(B, self.h, L // C, C, self.dv)
        bc = beta.transpose(1, 2).reshape(B, self.h, L // C, C)
        ac = alpha.transpose(1, 2).reshape(B, self.h, L // C, C, self.dk)

        lam = torch.cumprod(ac, dim=-2)                    # (B,H,Nc,C,dk)
        eps = 1e-6
        eye = torch.eye(C, device=q.device, dtype=q.dtype)
        S = S0 if S0 is not None else q.new_zeros(B, self.h, self.dk, self.dv)
        outs = []
        for c in range(L // C):
            qc_, kc_, vc_, bc_, lc_ = (qc[:, :, c], kc[:, :, c],
                                       vc[:, :, c], bc[:, :, c], lam[:, :, c])
            Kdec = kc_ * lc_                                 # decayed keys k*G
            Kinv = kc_ / lc_.clamp_min(eps)                  # anti-decayed k/G
            D = Kdec @ Kinv.transpose(-1, -2)                # (B,H,C,C)
            Mf = eye + bc_.unsqueeze(-1) * D.tril(-1)
            U = torch.linalg.solve_triangular(
                Mf, vc_ * bc_.unsqueeze(-1), upper=False, unitriangular=True)
            KS0 = Kdec @ S                                   # (k_i*G_i)^T S0
            W = torch.linalg.solve_triangular(
                Mf, bc_.unsqueeze(-1) * KS0, upper=False,
                unitriangular=True)                          # -u^{(S0)}
            u = U - W                                        # total writes
            QD = (qc_ * lc_) @ Kinv.transpose(-1, -2)          # decayed reads
            outs.append(QD.tril(0) @ u + (qc_ * lc_) @ S)
            gC = lc_[:, :, -1:]                              # Gamma_C
            Kcarry = Kinv * gC                               # k_j * G_C/G_j
            S = (S * lc_[:, :, -1].unsqueeze(-1)
                 + Kcarry.transpose(-1, -2) @ u)
        o = torch.cat(outs, dim=2).reshape(B, self.h, L, self.dv)
        o = o[:, :, :T].transpose(1, 2)
        return o, S


class GatedMLA(nn.Module):
    """Multi-head latent attention with output gate (full causal attention
    over ~1/4 of layers; compressed KV keeps the rollout cache small).

    Legacy mode (qk_nope_dim=0): q,k,v all head_dim wide, RoPE on the full
    qk width. K3 mode (qk_nope_dim>0): per-head qk = nope + rope with a
    single shared k_rope projection, optional low-rank q (mla_q_lora_rank)
    and an independent value width (v_head_dim).
    """

    def __init__(self, cfg):
        super().__init__()
        self.h = cfg.n_heads
        self.dh = cfg.head_dim
        # K3 §2.1.2: NoPE on ALL MLA layers -- no positional encoding on
        # queries or keys; KDA layers carry the position signal.
        self.full_nope = getattr(cfg, "mla_full_nope", False)
        self.nope = getattr(cfg, "qk_nope_dim", 0)
        self.rope_dim = 0 if self.full_nope \
            else getattr(cfg, "qk_rope_dim", 0)
        if self.full_nope and not self.nope:
            self.nope = self.dh                          # all-content heads
        self.vd = getattr(cfg, "v_head_dim", 0) or cfg.head_dim
        self.q_lora = getattr(cfg, "mla_q_lora_rank", 0)
        d = cfg.d_model
        if self.nope:
            qk = self.nope + self.rope_dim
            self.qk_dim = qk
            if self.q_lora:
                self.q_down = nn.Linear(d, self.q_lora, bias=False)
                self.q_up = nn.Linear(self.q_lora, self.h * qk, bias=False)
            else:
                self.q = nn.Linear(d, self.h * qk, bias=False)
            self.kv_down = nn.Linear(d, cfg.kv_latent_dim, bias=False)
            self.k_nope_up = nn.Linear(cfg.kv_latent_dim,
                                       self.h * self.nope, bias=False)
            if self.rope_dim:
                # single rope key shared across heads (K3-style)
                self.k_rope = nn.Linear(d, self.rope_dim, bias=False)
            self.v_up = nn.Linear(cfg.kv_latent_dim, self.h * self.vd,
                                  bias=False)
            self.out_gate = nn.Linear(d, self.h * self.vd, bias=False)
            self.out = nn.Linear(self.h * self.vd, d, bias=False)
        else:
            self.qk_dim = self.dh
            self.q = nn.Linear(d, self.h * self.dh, bias=False)
            self.kv_down = nn.Linear(d, cfg.kv_latent_dim, bias=False)
            self.k_up = nn.Linear(cfg.kv_latent_dim, self.h * self.dh,
                                  bias=False)
            self.v_up = nn.Linear(cfg.kv_latent_dim, self.h * self.dh,
                                  bias=False)
            self.out_gate = nn.Linear(d, self.h * self.dh, bias=False)
            self.out = nn.Linear(self.h * self.dh, d, bias=False)
        self.theta = cfg.rope_theta
        if getattr(cfg, "per_head_muon", False):
            qw = self.q_up if getattr(self, "q_lora", 0) else self.q
            for w in ((qw, self.v_up) if self.nope
                      else (qw, self.k_up, self.v_up)):
                w.weight.muon_per_head = self.h

    def _project_q(self, x: torch.Tensor) -> torch.Tensor:
        if self.q_lora:
            return self.q_up(self.q_down(x))
        return self.q(x)

    def forward(self, x: torch.Tensor, pos: int = 0,
                cache: dict | None = None) -> tuple:
        B, T, _ = x.shape
        c_new = self.kv_down(x)                                # (B,T,latent)
        c_all = torch.cat([cache["c_kv"], c_new], dim=1) \
            if cache and "c_kv" in cache else c_new
        T_all = c_all.shape[1]

        if self.nope:
            qh = self._project_q(x).view(B, T, self.h, self.qk_dim)
            k_nope = self.k_nope_up(c_all).view(B, T_all, self.h, self.nope)
            if self.rope_dim:
                q_nope, q_rope = qh.split([self.nope, self.rope_dim], dim=-1)
                cos, sin = rope_cache(T, self.rope_dim, self.theta,
                                      x.device, pos)
                q = torch.cat([q_nope, rotary(q_rope, cos, sin)], dim=-1)
                kr = rotary(self.k_rope(x).view(B, T, 1, self.rope_dim),
                            cos, sin)
                kr_all = torch.cat([cache["k_rope"], kr], dim=1) \
                    if cache and "k_rope" in cache else kr
                k = torch.cat([k_nope,
                               kr_all.expand(-1, -1, self.h, -1)], dim=-1)
            else:                                        # full NoPE (K3)
                q = qh
                k, kr_all = k_nope, None
            v = self.v_up(c_all).view(B, T_all, self.h, self.vd)
        else:
            cos, sin = rope_cache(T, self.dh, self.theta, x.device, pos)
            q = rotary(self.q(x).view(B, T, self.h, self.dh), cos, sin)
            cos_k, sin_k = rope_cache(T_all, self.dh, self.theta, x.device, 0)
            k = rotary(self.k_up(c_all).view(B, T_all, self.h, self.dh),
                       cos_k, sin_k)
            v = self.v_up(c_all).view(B, T_all, self.h, self.dh)
            kr_all = None

        # causal mask over absolute positions: query p attends keys <= p
        kpos = torch.arange(T_all, device=x.device)
        qpos = torch.arange(pos, pos + T, device=x.device)
        mask = kpos[None, :] > qpos[:, None]                     # (T,T_all)
        scores = torch.einsum("bthd,bshd->bhts", q, k) * self.qk_dim ** -0.5
        scores = scores.masked_fill(mask[None, None], float("-inf"))
        o = torch.softmax(scores, dim=-1) @ v.transpose(1, 2)
        # (B,H,T,S) @ (B,H,S,vd) -> (B,H,T,vd)
        o = o.transpose(1, 2).reshape(B, T, -1)
        entry = {"c_kv": c_all}
        if self.nope:
            entry["k_rope"] = kr_all
        return self.out(o * torch.sigmoid(self.out_gate(x))), entry
