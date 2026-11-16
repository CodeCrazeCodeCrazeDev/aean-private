"""AEAN model: explicit compact Kimi-K3-style backbone + decision heads.

The backbone (KDA / Gated-MLA / AttnRes / LatentMoE) is shared across three
roles: language I/O, the learned world model, and the policy. On top sit the
EFM heads -- beliefs, action distribution, value, regret, calibration, and
the nearest-death-mode classifier.
"""

import torch
import torch.nn as nn

from .backbone import KimiK3Backbone
from .actions import ACTION_NAMES


class AEANModel(KimiK3Backbone):
    def __init__(self, cfg):
        # Keep the original initialization order and flat checkpoint keys.
        super().__init__(cfg, initialize_state=False)

        # language head -- tied embeddings (K3 unties; opt-in via config)
        self.lm_head = nn.Linear(cfg.d_model, cfg.vocab_size, bias=False)
        if not getattr(cfg, "untied_lm_head", False):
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
        self._init_state_path()
        if getattr(cfg, "media_encoders", False):
            self._init_media_path()

    def forward(self, input_ids: torch.Tensor,
                state: torch.Tensor | None = None,
                contrast: tuple | None = None,
                media: dict | None = None,
                cache=None, use_cache: bool = False) -> dict:
        if contrast is None:
            h = self.backbone(input_ids, state, media, cache, use_cache)
            prev = None
        else:
            h, prev = self.backbone(input_ids, state, media, cache,
                                    use_cache, return_prev=True)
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
            "last_hidden": last,                                        # (B,d)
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

    def generate(self, input_ids: torch.Tensor, max_new_tokens: int = 16,
                 temperature: float = 1.0, eos_id: int | None = None,
                 state: torch.Tensor | None = None) -> torch.Tensor:
        from .generate import generate
        return generate(self, input_ids, max_new_tokens, temperature,
                        eos_id, state)

    def _ap_shape(self):
        return (self.cfg.n_action_types, self.cfg.n_action_params)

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


def build_model(cfg) -> nn.Module:
    """Dispatch on cfg.backbone_architecture.

    'kimi_k3_compact' -> AEANModel (local, trains on this box).
    HF route names    -> that module's AEANHFModel (pretrained HF
                       backbone + same EFM heads); pretrained weights
                       load lazily and only from a local snapshot dir —
                       never auto-downloaded. Registered in
                       aean.hf_route.ROUTES.
    """
    arch = getattr(cfg, "backbone_architecture", "kimi_k3_compact")
    if arch == "kimi_k3_compact":
        return AEANModel(cfg)
    from .hf_route import ROUTES, module_for
    if arch in ROUTES:
        return module_for(arch).AEANHFModel(cfg)
    raise ValueError(f"unsupported backbone_architecture: {arch}")
