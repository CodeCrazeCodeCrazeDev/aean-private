"""E3: small learned action-ranker — a GRU over the token sequence or a
position-agnostic MLP pool, with only the heads PUCT actually consumes:
action prior, reward, value, uncertainty. No world-model state head:
the transition is supplied externally (persist/ridge), which is exactly
the interface puct_plan(step_fn=...) exposes. ~120k params vs 2.15M.

If this matches the full model's PUCT behavior on the same protocol,
the neural contribution lives in these heads — and it is 18x cheaper.
"""
import torch
import torch.nn as nn

from env.economy import N_STATE_FIELDS, BINS_PER_FIELD, ACTION_TOKEN_BASE

N_ACTION_TYPES = 11
# vocab: F*B field tokens + 16 action tokens + 4*16 param tokens
VOCAB = N_STATE_FIELDS * BINS_PER_FIELD + 16 + 4 * BINS_PER_FIELD


class _RankerBase(nn.Module):
    def __init__(self, emb: int = 64, hidden: int = 128):
        super().__init__()
        self.embed = nn.Embedding(VOCAB, emb)
        self.norm = nn.LayerNorm(hidden)
        self.policy_head = nn.Linear(hidden, N_ACTION_TYPES)
        self.value_head = nn.Linear(hidden, 1)
        self.reward_head = nn.Linear(hidden, 1)
        self.unc_head = nn.Linear(hidden, 1)
        self.belief_head = nn.Linear(hidden, 32)   # 16 means + 16 logvars

    def feats(self, toks: torch.Tensor) -> torch.Tensor:
        raise NotImplementedError

    def forward(self, input_ids: torch.Tensor,
                state: torch.Tensor | None = None,
                contrast=None) -> dict:
        h = self.norm(self.feats(input_ids))
        bel = self.belief_head(h)
        return {
            "action_logits": self.policy_head(h),
            "value": self.value_head(h).squeeze(-1),
            "reward_pred": self.reward_head(h).squeeze(-1),
            "uncertainty": nn.functional.softplus(self.unc_head(h))
            .squeeze(-1) + 1e-4,
            "belief_mean": bel[..., :16],
            "belief_logvar": bel[..., 16:].clamp(-8, 8),
        }


class RankerGRU(_RankerBase):
    """Sequence model over the 24 observation+action tokens: field
    order and action/params are positions in a readout stream, so the
    GRU can build interactions between specific (field, action) pairs."""

    def __init__(self, emb: int = 64, hidden: int = 128):
        super().__init__(emb, hidden)
        # time-major layout: bitwise-identical output, ~1.7x faster on
        # the CPU build in use (measured x2 cost probe 2026-11-26)
        self.gru = nn.GRU(emb, hidden, batch_first=False)

    def feats(self, toks):
        h, _ = self.gru(self.embed(toks).transpose(0, 1).contiguous())
        return h[-1]


class RankerGRUTwoPass(RankerGRU):
    """Two-pass shared-weight GRU (X2 looped-deliberation arm): read the
    token sequence forward, then read it backward through the SAME GRU
    seeded by the forward pass's final hidden state; take the backward
    pass's last hidden for the shared heads. No new parameters —
    identical state_dict to RankerGRU; only the readout path differs."""

    def feats(self, toks):
        emb = self.embed(toks).transpose(0, 1).contiguous()   # (T, B, E)
        h1, _ = self.gru(emb)                     # pass 1: forward
        h0 = h1[-1].unsqueeze(0)                  # (1, B, hidden)
        h2, _ = self.gru(emb.flip(0), h0)         # pass 2: backward
        return h2[-1]


class RankerMLP(_RankerBase):
    """Orderless control: mean-pool token embeddings -> MLP. If it
    matches the GRU, sequence position isn't doing the work."""

    def __init__(self, emb: int = 64, hidden: int = 128):
        super().__init__(emb, hidden)
        self.mlp = nn.Sequential(nn.Linear(emb, hidden), nn.SiLU())

    def feats(self, toks):
        return self.mlp(self.embed(toks).mean(1))


class RankerCont(_RankerBase):
    """Continuous-input control: the obs_features float vector, not
    quantized tokens. Same heads — isolates the quantization handicap:
    if this beats RankerGRU on identical data, the 16-bin bottleneck
    was real."""

    def __init__(self, emb: int = 64, hidden: int = 128):
        super().__init__(emb, hidden)
        self.inp = nn.Linear(1, emb)     # each field scalar -> emb
        self.gru = nn.GRU(emb, hidden, batch_first=True)

    def feats(self, toks):
        # toks: (B, T) float features — one scalar per position
        x = self.inp(toks.float().unsqueeze(-1))
        h, _ = self.gru(x)
        return h[:, -1]


def make_ranker(kind: str = "gru", emb: int = 64,
                hidden: int = 128) -> _RankerBase:
    return {"gru": RankerGRU, "gru2": RankerGRUTwoPass,
            "mlp": RankerMLP,
            "cont": RankerCont}[kind](emb=emb, hidden=hidden)
