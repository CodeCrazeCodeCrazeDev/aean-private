"""Joint-Embedding Predictive Architecture machinery -- applied per
'Proving and Improving the Platonic Representation Hypothesis with JEPAs'
(arXiv:2610.39302).

The paper's representation theorem: encoders trained separately on
different modalities converge to the same representation UP TO ONE
ROTATION when their positive pairs are GOOD VIEWS -- two distinct
observations of one underlying state. Corruptions of a single
observation (masked spans, prefix->continuation, NTP) are BAD views:
alignment is bounded and needs ~42x more samples in their experiments.

Good views available in this repo:
  * 'channel'  -- the tokenized obs stream and the typed state-encoder
                 pooled token are two encodings of the SAME state
                 (measured: CKA 0.55-0.73 without any alignment term)
  * 'temporal' -- (obs_t, a) and obs_{t+1} are two observations of the
                 same venture one step apart -> predict the next
                 state's embedding, not just its bins

Collapse is the failure mode of latent prediction, so a SIGReg-style
regularizer keeps the encoder's output near an isotropic Gaussian:
project the batch onto fixed random directions and match the empirical
characteristic function to N(0,1)'s, in the spirit of the Epps-Pulley
statistic used by LeJEPA/SIGReg (Balestriero & LeCun 2025).
"""

import torch
import torch.nn as nn
import torch.nn.functional as F


class JEPAPredictor(nn.Module):
    """Small latent predictor: context representation -> target view's
    representation. Kept shallow -- a deep predictor can absorb the
    structure instead of the encoder learning it."""

    def __init__(self, d_model: int, hidden: int | None = None):
        super().__init__()
        h = hidden or d_model
        self.net = nn.Sequential(
            nn.Linear(d_model, h), nn.GELU(), nn.Linear(h, d_model))

    def forward(self, z: torch.Tensor) -> torch.Tensor:
        return self.net(z)


def jepa_loss(pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
    """||pred - sg(target)||^2 -- the caller stops grad on the target
    (or passes a detached tensor)."""
    return F.mse_loss(pred, target)


class SIGReg(nn.Module):
    """Sketched isotropic-Gaussian regularizer.

    For random fixed directions v: project embeddings z -> <v,z> and
    penalize the squared distance between the empirical characteristic
    function and the standard normal's, integrated over a fixed grid of
    frequencies t with Epps-Pulley-style weights e^{-t^2/2}.
    Constant (collapsed) embeddings score far from zero; N(0,1)
    embeddings score ~zero."""

    def __init__(self, dim: int, n_dirs: int = 128, n_t: int = 17,
                 t_max: float = 4.0, seed: int = 0):
        super().__init__()
        g = torch.Generator().manual_seed(seed)
        dirs = F.normalize(torch.randn(n_dirs, dim, generator=g), dim=1)
        t = torch.linspace(0.1, t_max, n_t)
        self.register_buffer("dirs", dirs)                     # (K,d)
        self.register_buffer("t", t)                           # (T,)
        self.register_buffer("w", torch.exp(-t ** 2 / 2))      # (T,)
        self.register_buffer("cf_n", torch.exp(-t ** 2 / 2))   # N(0,1) cf

    def forward(self, z: torch.Tensor) -> torch.Tensor:
        p = z @ self.dirs.T                                    # (B,K)
        ph = p.unsqueeze(-1) * self.t                          # (B,K,T)
        cf = torch.exp(1j * ph).mean(0)                        # (K,T)
        # |cf - cf_n|^2, NOT (cf - cf_n)^2: the complex square is
        # x^2 - y^2, which drops the imaginary-part error AND goes
        # negative on near-Gaussian embeddings (measured -2e-4 on
        # N(0,1) input) -- the penalty would push embeddings AWAY from
        # isotropy. The Epps-Pulley statistic penalizes the modulus.
        return ((cf - self.cf_n.to(cf.dtype)).abs() ** 2
                * self.w).mean()


def state_channel_embedding(model, obs_tokens: torch.Tensor,
                            field_offsets: torch.Tensor,
                            bins: int) -> torch.Tensor:
    """Pooled typed-state-encoder embedding of the same obs -- the
    'other view' for the channel JEPA. obs (B,F) or (B,1,F) bin
    tokens -> normalized floats -> state_encoder -> state_pool
    -> (B,d)."""
    if obs_tokens.ndim == 2:
        obs_tokens = obs_tokens.unsqueeze(1)                  # (1->B,1,F)
    st = (obs_tokens - field_offsets.to(obs_tokens.device)
          ).float() / bins                                    # (B,1,F)
    emb = model.state_pool(model.state_encoder(st))            # (B,1,d)
    return emb.squeeze(1)


def channel_consistency(model, predictor, obs_tokens, action_idx,
                        params=None, device=None) -> float:
    """Good-views consistency score for ONE (obs, action, params).

    After JEPA-channel training the decision state and the pooled
    typed-state token are two converged views of the same underlying
    state; corruption that reaches only one channel breaks the pair.
    Score = cosine(predictor(decision_state), state_channel_embedding)
    -- higher means the two channels still tell the same story.

    Use as an input-integrity gate: calibrate on clean held-out obs
    (e.g. flag below the 5th percentile) rather than trusting a fixed
    threshold."""
    from env.economy import (BINS_PER_FIELD, N_STATE_FIELDS,
                             with_action)
    offs = torch.arange(N_STATE_FIELDS) * BINS_PER_FIELD
    if device is not None:
        obs_tokens = obs_tokens.to(device)
        offs = offs.to(device)
    inp = with_action(obs_tokens, action_idx, params)
    with torch.no_grad():
        h = model.backbone(inp)[:, -1]
        t = state_channel_embedding(model, obs_tokens, offs,
                                    BINS_PER_FIELD)
        p = predictor(h)
    return F.cosine_similarity(p, t, dim=-1).mean().item()


def temporal_consistency(model, predictor, obs_prev, action_idx,
                         params, obs_next, device=None) -> float:
    """Temporal good-view consistency: does the embedding of obs_next
    match what the (obs_prev, action) decision state predicted?

    Unlike the channel pair, the two views here are INDEPENDENT
    observations -- corrupting obs_next alone breaks the pair, which is
    exactly what the channel gate cannot see. Score = cosine(
    predictor(h(s_prev,a)), h(s_next))."""
    from env.economy import with_action
    if device is not None:
        obs_prev = obs_prev.to(device)
        obs_next = obs_next.to(device)
    inp = with_action(obs_prev, action_idx, params)
    with torch.no_grad():
        h_prev = model.backbone(inp)[:, -1]
        h_next = model.backbone(obs_next)[:, -1]
        p = predictor(h_prev)
    return F.cosine_similarity(p, h_next, dim=-1).mean().item()
