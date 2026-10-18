"""AEAN model: K3-mini backbone + entrepreneurial decision heads.

The backbone (KDA / Gated-MLA / AttnRes / LatentMoE) is shared across three
roles: language I/O, the learned world model, and the policy. On top sit the
EFM heads -- beliefs, action distribution, value, regret, calibration, and
the nearest-death-mode classifier.
"""

import torch
import torch.nn as nn

from .attention import RMSNorm
from .blocks import Block
from .actions import ACTION_NAMES


class AEANModel(nn.Module):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.embed = nn.Embedding(cfg.vocab_size, cfg.d_model)
        self.blocks = nn.ModuleList(Block(cfg, i) for i in range(cfg.n_layers))
        self.norm = RMSNorm(cfg.d_model, cfg.rms_eps)

        # language head -- tied embeddings
        self.lm_head = nn.Linear(cfg.d_model, cfg.vocab_size, bias=False)
        self.lm_head.weight = self.embed.weight

        # --- EFM heads (read from the last hidden state) ---
        r = cfg.attn_res_dim
        self.belief_head = nn.Linear(cfg.d_model, 2 * cfg.n_beliefs)   # mean, logvar
        self.action_head = nn.Linear(cfg.d_model, cfg.n_action_types)
        self.action_param_head = nn.Linear(
            cfg.d_model, cfg.n_action_types * cfg.n_action_params)
        self.value_head = nn.Linear(cfg.d_model, 1)
        self.regret_head = nn.Linear(cfg.d_model, 1)
        self.calibration_head = nn.Linear(cfg.d_model, 1)              # -> sigma
        self.death_head = nn.Linear(cfg.d_model, cfg.n_death_modes)
        # world-model head: from the LAST hidden state (which attends to
        # obs + action + params) predict every next-state field's bin in
        # parallel -- the LM head can't do this: causal obs positions
        # can't see an action token appended after them
        self.wm_head = nn.Linear(
            cfg.d_model, cfg.wm_state_fields * cfg.wm_bins)
        # ensemble world-model heads (deep ensembles, Lakshminarayanan
        # 2017): same backbone, independent heads. Their disagreement is
        # the epistemic signal -- where heads agree, aleatoric spread in
        # each head's softmax is the irreducible uncertainty.
        self.wm_ensemble_heads = nn.ModuleList(
            nn.Linear(cfg.d_model, cfg.wm_state_fields * cfg.wm_bins)
            for _ in range(max(0, cfg.n_wm_heads - 1)))
        # learned reward head (MuZero-style): the last hidden state sees
        # obs+action+params, so r_head(s,a) predicts the immediate reward --
        # the value-equivalent model ingredient the hand-coded imagined_
        # valuation was standing in for
        self.reward_head = nn.Linear(cfg.d_model, 1)

        # typed structured-state input path (stocks/flows/context)
        from .state_encoder import TypedStateEncoder, TypedStatePool
        self.state_encoder = TypedStateEncoder(cfg)
        self.state_pool = TypedStatePool(cfg)

    def backbone(self, input_ids: torch.Tensor,
                 state: torch.Tensor | None = None,
                 return_prev: bool = False) -> torch.Tensor:
        x = self.embed(input_ids)
        if state is not None:
            s = self.state_pool(self.state_encoder(state))   # (B,Ts,D)
            x = torch.cat([x, s], dim=1)                   # append state tokens
        prev = []
        for blk in self.blocks:
            x = blk(x, prev)
            prev.append(x)
        out = self.norm(x)
        return (out, prev) if return_prev else out

    def forward(self, input_ids: torch.Tensor,
                state: torch.Tensor | None = None,
                contrast: tuple | None = None) -> dict:
        if contrast is None:
            h = self.backbone(input_ids, state)   # (B,T[+Ts],D)
            prev = None
        else:
            h, prev = self.backbone(input_ids, state, return_prev=True)
        last = h[:, -1]                           # decision state

        beliefs_raw = self.belief_head(last)
        n = self.cfg.n_beliefs
        wm_logits = self.wm_head(last).view(
            -1, self.cfg.wm_state_fields, self.cfg.wm_bins)
        if contrast is not None and prev is not None:
            # depth-contrastive decoding (LoopCD-style, adapted: the
            # backbone is not looped, but intermediate block outputs
            # give aligned weak/strong predictions for free).
            # contrast=(layer_idx, alpha): logits = logsoftmax(final)
            # - alpha * logsoftmax(norm(prev[layer]) last).
            layer, alpha = contrast
            early = self.wm_head(
                self.norm(prev[layer])[:, -1]).view(
                    -1, self.cfg.wm_state_fields, self.cfg.wm_bins)
            wm_logits = torch.log_softmax(wm_logits, -1) \
                - alpha * torch.log_softmax(early, -1)
        return {
            "logits": self.lm_head(h),                                  # (B,T,V)
            "belief_mean": beliefs_raw[..., :n],
            "belief_logvar": beliefs_raw[..., n:].clamp(-8, 8),
            "action_logits": self.action_head(last),                    # (B,A)
            "action_params": torch.sigmoid(
                self.action_param_head(last)).view(-1, *self._ap_shape()),
            "value": self.value_head(last).squeeze(-1),
            "regret": self.regret_head(last).squeeze(-1),
            "uncertainty": F_softplus(self.calibration_head(last)).squeeze(-1),
            "death_logits": self.death_head(last),                      # (B,K)
            "reward_pred": self.reward_head(last).squeeze(-1),          # (B,)
            "wm_logits": wm_logits,                                    # (B,F,bins)
            # ensemble members beyond the canonical head -- (B,K-1,F,bins)
            "wm_ensemble": torch.stack(
                [h(last) for h in self.wm_ensemble_heads], 1).view(
                    -1, max(0, self.cfg.n_wm_heads - 1),
                    self.cfg.wm_state_fields, self.cfg.wm_bins)
            if self.wm_ensemble_heads else None,
        }

    def _ap_shape(self):
        return (self.cfg.n_action_types, self.cfg.n_action_params)

    def moe_aux_loss(self) -> torch.Tensor:
        losses = [b.mlp.last_aux_loss for b in self.blocks if b.is_moe]
        losses = [l for l in losses if isinstance(l, torch.Tensor)]
        if not losses:
            return torch.zeros((), device=self.embed.weight.device)
        return torch.stack(losses).sum()

    def act(self, input_ids: torch.Tensor, temperature: float = 1.0) -> dict:
        """Sample a structured action + read out beliefs/aux heads."""
        out = self.forward(input_ids)
        logits = out["action_logits"] / max(temperature, 1e-6)
        a = torch.distributions.Categorical(logits=logits).sample()
        return {
            "action": ACTION_NAMES[a.item()],
            "action_idx": a.item(),
            "params": out["action_params"][0, a.item()].tolist(),
            "value": out["value"].item(),
            "regret": out["regret"].item(),
            "uncertainty": out["uncertainty"].item(),
            "belief_mean": out["belief_mean"].tolist(),
            "death_probs": torch.softmax(out["death_logits"], -1).tolist(),
        }


def F_softplus(x: torch.Tensor) -> torch.Tensor:
    return nn.functional.softplus(x) + 1e-4


def param_count(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters())
