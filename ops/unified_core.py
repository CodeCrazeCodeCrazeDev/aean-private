"""UnifiedCognitiveCore: ONE architecture for all regimes.

Every design decision here is derived from a measured result, not
architectural preference:

  [MEASURED] persist-imagination is the citizen-collapse cause:
    actions have no effects in search imagination, so investment can
    never pay off (wm_continual_v1: 0.0 -> 1.0 when fixed)
  [MEASURED] a neural action-conditional transition beats persistence
    3.5x on cash prediction (neural_transition_probe_v3)
  [MEASURED] BC-prior consolidation cannot override wrong backup
    values - the imagination itself must be correct
    (consolidation_veto_v1)
  [MEASURED] replay-mixed retraining has zero forgetting
    (consolidation runs: in-dist retention 1.0 -> 1.0)
  [MEASURED] episodic retrieval memory is regime-specific and harms
    cross-regime transfer (retrieval_confirmation_v1) - memory here is
    the training BUFFER, not a decision-time override
  [MEASURED] routing/hybrid patching becomes unnecessary when the
    imagination is unified (wm_continual_powered_v1)

Unification contract:
  ONE imagination   - neural action-conditional world model
  ONE decision path - PUCT over that imagination, same every regime
  ONE memory        - typed experience buffer feeding consolidation
  ONE learner       - replay-mixed retraining, checkpointed, with
                      rollback (governance-native: a bad consolidation
                      is reversible, unlike deployment-time routing)

This module is advisory infrastructure: decide() returns an action
PROPOSAL. It carries no authority, budget, or execution semantics
(ops/advisory_interface.py governs how proposals may be consumed).
"""
import copy
import torch
import torch.nn.functional as F

from eval.baselines import puct_ranker
from belief import PersistTransition
from training.ranker_pretrain import pretrain_ranker


class NeuralTransitionModel(torch.nn.Module):
    """Residual-over-persistence action-conditional transition.
    Input: normed bins | action one-hot | params. Output: next-state
    residual. The probe-measured winning structure."""

    def __init__(self, n_fields, n_actions, n_params=4, h=128,
                 bins_per_field=16):
        super().__init__()
        self.n_fields, self.n_actions = n_fields, n_actions
        self.bins_per_field = bins_per_field
        self.net = torch.nn.Sequential(
            torch.nn.Linear(n_fields + n_actions + n_params, h),
            torch.nn.ReLU(),
            torch.nn.Linear(h, h), torch.nn.ReLU(),
            torch.nn.Linear(h, n_fields))

    def _bins(self, obs):
        off = torch.arange(self.n_fields, device=obs.device) \
            * self.bins_per_field
        return (obs[0] - off).float() / self.bins_per_field

    def _input(self, obs, a, p):
        return torch.cat([
            self._bins(obs),
            F.one_hot(torch.tensor(a), self.n_actions).float(),
            torch.tensor((p or [0.0] * 4)[:4]).float()])

    def forward(self, x):
        return self.net(x)

    def train_pairs(self, pairs, epochs=60, lr=2e-3, batch=64,
                    investment_weight=1.0):
        """continual consolidation step: replay-mixed batch training.
        investment_weight > 1 upweights investment-action transitions
        (BUILD/BUY/HIRE/SPEND = 1/2/3/6): measured per-action error is
        3-5x concentrated there while uniform exploration undersamples
        the continuous investment-parameter space. Returns final loss."""
        if len(pairs) < 10:
            return None
        X = torch.stack([self._input(o, a, p) for o, a, p, r, d, n in pairs])
        Y = torch.stack([self._bins(n) - self._bins(o)
                         for o, a, p, r, d, n in pairs])
        W = torch.tensor([investment_weight if a in (1, 2, 3, 6) else 1.0
                          for o, a, p, r, d, n in pairs])
        opt = torch.optim.AdamW(self.parameters(), lr=lr)
        last = None
        for _ in range(epochs):
            perm = torch.randperm(len(X))
            for i in range(0, len(X), batch):
                b = perm[i:i + batch]
                err = (self(X[b]) - Y[b]) ** 2
                loss = (err.mean(1) * W[b]).sum() / W[b].sum()
                opt.zero_grad()
                loss.backward()
                opt.step()
                last = loss.item()
        return last

    # -- planner transition interface (persist_step protocol) --
    def next_tokens(self, obs, a, p):
        with torch.no_grad():
            delta = self(self._input(obs, a, p).unsqueeze(0))[0]
        nb = (self._bins(obs) + delta) * self.bins_per_field
        bins = nb.round().clamp(0, self.bins_per_field - 1).long()
        off = torch.arange(self.n_fields) * self.bins_per_field
        return (off + bins).unsqueeze(0)

    def next_bins(self, obs, a, p):
        with torch.no_grad():
            delta = self(self._input(obs, a, p).unsqueeze(0))[0]
        return ((self._bins(obs) + delta) * self.bins_per_field).numpy()


class MoETransitionModel(NeuralTransitionModel):
    """Mixture-of-experts action-conditional transition: the measured
    answer to the zero-sum data-allocation treadmill (unified v2/v3/v4:
    strict wins in every regime but mutually exclusive in one flat MLP).

    UNIFICATION INVARIANT: the gating network is part of the forward
    pass - continuous, learned from the input state alone, with NO
    regime labels and NO decision-time routing. One model, one input
    interface, internal soft specialization: the architecture remains
    a single unified world model exactly as a dense network is, just
    with conditional computation inside it."""

    def __init__(self, n_fields, n_actions, n_params=4, h=128,
                 bins_per_field=16, n_experts=3):
        super().__init__(n_fields, n_actions, n_params, h,
                         bins_per_field)
        d_in = n_fields + n_actions + n_params
        self.n_experts = n_experts
        self.experts = torch.nn.ModuleList([
            torch.nn.Sequential(
                torch.nn.Linear(d_in, h), torch.nn.ReLU(),
                torch.nn.Linear(h, h), torch.nn.ReLU(),
                torch.nn.Linear(h, n_fields))
            for _ in range(n_experts)])
        self.gate = torch.nn.Sequential(
            torch.nn.Linear(d_in, h), torch.nn.ReLU(),
            torch.nn.Linear(h, n_experts))
        # replace the inherited dense net reference point: forward()
        # uses experts+gate; keep self.net for interface compat
        del self.net

    def forward(self, x):
        w = torch.softmax(self.gate(x), dim=-1)          # (B, E)
        outs = torch.stack([e(x) for e in self.experts]) # (E, B, F)
        return (outs * w.t().unsqueeze(-1)).sum(0)       # (B, F)

    def gate_entropy(self, x):
        """audit: how specialized is the gating? high entropy = uniform
        (no specialization learned); low = experts dividing regimes"""
        w = torch.softmax(self.gate(x), dim=-1)
        return -(w * (w + 1e-9).log()).sum(-1).mean().item()


class K3LoopTransition(NeuralTransitionModel):
    """Kimi-K3-inspired x Loop architecture, fused (v2 - corrected).

    Naive v1 (measured regression, data/k3loop_spotcheck_naive_negative.json)
    refined the MoE's 19-dim OUTPUT blind: the loop never saw the input
    evidence, violating the recurrent core's own contract
    u_k = B(z_k, c, e_k). v2 implements the actual fusion:

        c  = encoder(x)                    immutable evidence embedding
        z0 = proj_in(c)                    initial representation
        u_k = MoE-B(z_k, c, e_k)           weight-shared mixture-of-experts
                                           block, re-attending to evidence
                                           EVERY pass (K3-style conditional
                                           computation inside the loop)
        z_{k+1} = z_k + alpha * u_k        bounded alpha-gated refinement
        residual = head(z_final)           decode to 19-dim state residual

    Loop contract preserved: weight-sharing across passes, bounded pass
    count, full recomputation, per-pass drift exposed for audit;
    convergence never treated as correctness. Unification contract
    preserved: gating inside forward, no regime labels, no routing -
    one model, one input interface, one decision path."""

    def __init__(self, n_fields, n_actions, n_params=4, h=256,
                 bins_per_field=16, n_experts=3, loop_passes=2,
                 d=64, alpha=0.5):
        super().__init__(n_fields, n_actions, n_params, h,
                         bins_per_field)
        del self.net
        self.d, self.alpha = d, alpha
        self.loop_passes = min(loop_passes, 4)
        self.n_experts = n_experts
        d_in = n_fields + n_actions + n_params
        self.encoder = torch.nn.Sequential(
            torch.nn.Linear(d_in, d), torch.nn.SiLU())
        self.proj_in = torch.nn.Linear(d, d)
        self.pass_emb = torch.nn.Embedding(4, d)
        blk_in = d * 3                      # [z, c, e_k]
        self.experts = torch.nn.ModuleList([
            torch.nn.Sequential(
                torch.nn.Linear(blk_in, h), torch.nn.SiLU(),
                torch.nn.Linear(h, d))
            for _ in range(n_experts)])
        self.gate = torch.nn.Sequential(
            torch.nn.Linear(blk_in, h // 2), torch.nn.SiLU(),
            torch.nn.Linear(h // 2, n_experts))
        self.head = torch.nn.Linear(d, n_fields)
        self.last_drifts = []

    def forward(self, x):
        c = self.encoder(x)                       # immutable evidence
        z = self.proj_in(c)
        for k in range(self.loop_passes):
            e = self.pass_emb.weight[k].expand_as(z)
            blk_in = torch.cat([z, c, e], dim=-1)  # evidence re-attention
            w = torch.softmax(self.gate(blk_in), dim=-1)
            outs = torch.stack([ex(blk_in) for ex in self.experts])
            u = (outs * w.t().unsqueeze(-1)).sum(0)
            z = z + self.alpha * u
            self.last_drifts.append(
                (self.alpha * u).norm(dim=-1).mean().item())
        self.last_drifts = self.last_drifts[-self.loop_passes:]
        return self.head(z)

    def gate_entropy(self, x):
        c = self.encoder(x)
        z = self.proj_in(c)
        e = self.pass_emb.weight[0].expand_as(z)
        blk_in = torch.cat([z, c, e], dim=-1)
        w = torch.softmax(self.gate(blk_in), dim=-1)
        return -(w * (w + 1e-9).log()).sum(-1).mean().item()


class UnifiedCognitiveCore:
    """The one-architecture cognitive core.

    State:
      ranker      - prior/value/reward/uncertainty heads
      transition  - neural action-conditional world model
      buffer      - typed experience transitions, append-only,
                    regime-tagged (regime tags are metadata for
                    analysis, NOT a routing signal)
      checkpoints - consolidation rollback stack (governance)
    """

    def __init__(self, ranker, n_fields=19, n_actions=11,
                 bins_per_field=16, max_checkpoints=4):
        self.ranker = ranker
        self.transition = NeuralTransitionModel(
            n_fields, n_actions, bins_per_field=bins_per_field)
        self.buffer = []
        self.checkpoints = []
        self.max_checkpoints = max_checkpoints
        self.consolidation_log = []

    # -- ONE decision path, all regimes --
    def decide(self, env, n_sims=8, depth=2):
        """action proposal via PUCT over the learned imagination.
        Advisory only - no authority semantics."""
        pol = puct_ranker(self.ranker, self.transition,
                          n_sims=n_sims, depth=depth)
        return pol(env)

    # -- ONE memory --
    def observe(self, transition):
        """append a typed experience transition
        (obs, a, params, reward, done, next_obs). Regime tags live in
        the transition metadata if the caller adds them - they are
        analysis metadata, never routing signals."""
        self.buffer.append(transition)

    def observe_many(self, pairs):
        self.buffer.extend(pairs)

    # -- ONE learner, governed --
    def consolidate(self, replay_pairs=(), wm_epochs=60,
                    ranker_epochs=0, lr=2e-3, investment_weight=1.0):
        """continual learning step: retrain the world model on
        accumulated experience MIXED with replay (measured zero-
        forgetting structure); optionally joint-update ranker heads.
        Checkpoints first - a harmful consolidation is reversible.
        Returns audit record."""
        self._checkpoint()
        trainset = list(self.buffer) + list(replay_pairs)
        wm_loss = self.transition.train_pairs(
            trainset, epochs=wm_epochs, lr=lr,
            investment_weight=investment_weight)
        rec = {"buffer_size": len(self.buffer),
               "replay_size": len(replay_pairs),
               "wm_final_loss": wm_loss,
               "ranker_updated": False}
        if ranker_epochs and len(trainset) >= 10:
            pretrain_ranker(self.ranker, trainset, epochs=ranker_epochs,
                            lr=3e-4)
            rec["ranker_updated"] = True
        self.consolidation_log.append(rec)
        return rec

    # -- governance --
    def _checkpoint(self):
        snap = {"transition": copy.deepcopy(self.transition.state_dict()),
                "ranker": copy.deepcopy(self.ranker.state_dict()),
                "buffer_size": len(self.buffer)}
        self.checkpoints.append(snap)
        if len(self.checkpoints) > self.max_checkpoints:
            self.checkpoints.pop(0)

    def rollback(self):
        """undo the most recent consolidation. Governance invariant:
        a harmful candidate is reversible, never promoted silently."""
        if not self.checkpoints:
            raise RuntimeError("no checkpoint to roll back to")
        snap = self.checkpoints.pop()
        self.transition.load_state_dict(snap["transition"])
        self.ranker.load_state_dict(snap["ranker"])
        return {"restored_buffer_size": snap["buffer_size"]}

    def persist_fallback_policy(self, n_sims=8, depth=2):
        """comparison baseline: the SAME ranker over persistence -
        the measured-collapse configuration, kept for A/B evidence."""
        return puct_ranker(self.ranker, PersistTransition(),
                           n_sims=n_sims, depth=depth)
