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
                 bins_per_field=16, hist_k=0):
        super().__init__()
        self.n_fields, self.n_actions = n_fields, n_actions
        self.bins_per_field = bins_per_field
        # non-Markovian repair (measured: investment payoffs are invisible
        # in observable state - pending queue/marketing stock unobserved;
        # WAIT steps show nonzero quality drift 0.012, all quality jumps
        # trace to investments 1-4 steps back). hist_k>0 appends the last
        # hist_k (action one-hot + param) pairs to every input; feedback
        # delay is 1-5 months so hist_k=5 covers all in-flight effects.
        self.hist_k = hist_k
        self.hist_dim = hist_k * (n_actions + 1)
        self._hist_feat = torch.zeros(self.hist_dim)
        d_in = n_fields + n_actions + n_params + self.hist_dim
        self.net = torch.nn.Sequential(
            torch.nn.Linear(d_in, h),
            torch.nn.ReLU(),
            torch.nn.Linear(h, h), torch.nn.ReLU(),
            torch.nn.Linear(h, n_fields))

    def set_history(self, action_params):
        """decision-time context: recent executed (action, param0) pairs,
        most recent LAST. Static during a depth-2 search - imagined new
        investments cannot mature within the search horizon (delay 1-5),
        so the pending queue evolves only through real already-pending
        items, exactly what this window encodes."""
        feats = []
        for a, p0 in action_params[-self.hist_k:]:
            oh = [0.0] * self.n_actions
            if 0 <= int(a) < self.n_actions:
                oh[int(a)] = 1.0
            feats.extend(oh + [float(p0)])
        need = self.hist_dim - len(feats)
        self._hist_feat = torch.tensor([0.0] * need + feats
                                       if need > 0 else feats[:self.hist_dim])

    def historyless_copy_input(self, obs, a, p):
        return self._input(obs, a, p)

    def _bins(self, obs):
        if obs.dtype.is_floating_point:
            # continuous obs_features input (quantization-floor repair):
            # already in normalized scale, same as detokenized bins
            return obs[0].float()
        off = torch.arange(self.n_fields, device=obs.device) \
            * self.bins_per_field
        return (obs[0] - off).float() / self.bins_per_field

    @staticmethod
    def _is_continuous(obs):
        return bool(obs.dtype.is_floating_point)

    def _quantize_like_tokens(self, cont):
        """simulate deployment-time token quantization on continuous
        inputs: floor-binning exactly as env.obs_tokens does - training
        inputs then match decision-time inputs while TARGETS stay
        continuous (small-company economics is below the bin floor)."""
        return (cont * self.bins_per_field).floor().clamp(
            0, self.bins_per_field - 1) / self.bins_per_field

    def _input(self, obs, a, p, hist=None):
        base = torch.cat([
            self._bins(obs),
            F.one_hot(torch.tensor(a), self.n_actions).float(),
            torch.tensor((p or [0.0] * 4)[:4]).float()])
        if self.hist_dim:
            h = hist if hist is not None else self._hist_feat
            base = torch.cat([base, h])
        return base

    def _input_cont(self, obs, a, p, hist=None):
        """continuous-obs input with deployment-matched quantization of
        the STATE portion only (actions/params exact)."""
        q = self._quantize_like_tokens(obs[0].float())
        base = torch.cat([
            q,
            F.one_hot(torch.tensor(a), self.n_actions).float(),
            torch.tensor((p or [0.0] * 4)[:4]).float()])
        if self.hist_dim:
            h = hist if hist is not None else self._hist_feat
            base = torch.cat([base, h])
        return base

    def forward(self, x):
        return self.net(x)

    def train_pairs(self, pairs, epochs=60, lr=2e-3, batch=64,
                    investment_weight=1.0, seed=None):
        """continual consolidation step: replay-mixed batch training.
        investment_weight > 1 upweights investment-action transitions
        (BUILD/BUY/HIRE/SPEND = 1/2/3/6): measured per-action error is
        3-5x concentrated there while uniform exploration undersamples
        the continuous investment-parameter space. Returns final loss."""
        if len(pairs) < 10:
            # review finding 2: early return bypasses the zero-step gate;
            # record explicit state so callers cannot confuse no-training
            # with successful training
            self.last_train_steps_ok = 0
            self.last_train_insufficient_data = True
            return None
        hists = self._reconstruct_histories(pairs) if self.hist_dim             else [None] * len(pairs)
        cont = self._is_continuous(pairs[0][0])
        if cont:
            # fully continuous substrate: inputs AND targets continuous.
            # the continuous imagination stack perceives obs_features
            # directly at decision time (no quantization anywhere), so
            # unquantized inputs ARE the deployment-matched ones
            X = torch.stack([self._input(o, a, p, hists[i])
                             for i, (o, a, p, r, d, n) in enumerate(pairs)])
        else:
            X = torch.stack([self._input(o, a, p, hists[i])
                             for i, (o, a, p, r, d, n) in enumerate(pairs)])
        Y = torch.stack([self._bins(n) - self._bins(o)
                         for o, a, p, r, d, n in pairs])
        W = torch.tensor([investment_weight if a in (1, 2, 3, 6) else 1.0
                          for o, a, p, r, d, n in pairs])
        # NS07: validate input/target/weight tensors before any training
        if not (torch.isfinite(X).all() and torch.isfinite(Y).all()
                and torch.isfinite(W).all()):
            raise ValueError("train_pairs: non-finite input/target/weight "
                             "tensors - refusing to train (NS07)")
        if not bool((W > 0).all()):
            raise ValueError("train_pairs: non-positive sample weights - "
                             "finite is not valid; coverage would silently "
                             "distort (review finding 6)")
        opt = torch.optim.AdamW(self.parameters(), lr=lr)
        last = None
        steps_ok = 0
        # numerical-stability correctness fix (CEA-01 root cause):
        # unbounded NLL (err/exp(logvar)) plus unclipped gradients made
        # divergence to NaN a stochastic outcome of batch order. Once
        # NaN, training is vacuous and imagination degenerates - this,
        # not a learning-theoretic effect, caused the measured REPLAY/
        # HEADS economic collapse. Guards: logvar clamped INSIDE the
        # loss (inference semantics unchanged), non-finite losses skip
        # the step, gradients norm-clipped, final parameters validated.
        skipped = 0
        clamp_hits = 0
        clamp_total = 0
        gen = (torch.Generator().manual_seed(seed)
               if seed is not None else None)
        self.last_train_seed = seed
        for _ in range(epochs):
            perm = torch.randperm(len(X), generator=gen)
            for i in range(0, len(X), batch):
                b = perm[i:i + batch]
                if getattr(self, "use_nll", False):
                    mean, logvar = self._mean_var(X[b])
                    err = (mean - Y[b]) ** 2
                    lv = logvar.clamp(-11.0, 8.0)
                    # NS12: floor set from measurement - the frozen
                    # checkpoint's natural logvar range reaches -9.38 and
                    # a -8 floor saturated 45.5% of outputs (distorting
                    # precision learning); -11 bounds amplification at
                    # e^11 while leaving the natural range unsaturated
                    clamp_hits += int((logvar < -11.0).sum()
                                      + (logvar > 8.0).sum())
                    clamp_total += logvar.numel()
                    nll = 0.5 * (err / torch.exp(lv) + lv)
                    loss = (nll.mean(1) * W[b]).sum() / W[b].sum()
                else:
                    err = (self(X[b]) - Y[b]) ** 2
                    loss = (err.mean(1) * W[b]).sum() / W[b].sum()
                if not torch.isfinite(loss):
                    skipped += 1
                    opt.zero_grad()
                    continue
                opt.zero_grad()
                loss.backward()
                gn = torch.nn.utils.clip_grad_norm_(self.parameters(), 1.0)
                if not torch.isfinite(gn):
                    # NS02: clipping cannot sanitize non-finite gradients;
                    # reject the step entirely (NS01: finite loss does not
                    # guarantee finite gradients)
                    skipped += 1
                    opt.zero_grad()
                    continue
                opt.step()
                # NS03: validate parameters immediately after every update,
                # not only at end-of-training - early abort limits damage
                if not all(torch.isfinite(p).all()
                           for p in self.parameters()):
                    raise RuntimeError(
                        "train_pairs: non-finite parameters after optimizer "
                        "step - aborting mid-training (NS03)")
                steps_ok += 1
                last = loss.item()
        self.last_train_skipped_nonfinite = skipped
        finite = all(torch.isfinite(p).all() for p in self.parameters())
        self.last_train_finite = bool(finite)
        if not finite:
            raise RuntimeError(
                "train_pairs diverged: non-finite parameters after "
                f"training ({skipped} non-finite losses skipped). "
                "Do NOT evaluate or promote this model - restore from "
                "checkpoint instead.")
        if steps_ok == 0:
            raise RuntimeError(
                "train_pairs: zero successful optimizer steps - "
                "candidate carries no training effect; rejecting "
                "rather than evaluating an untrained model (NS06).")
        self.last_train_steps_ok = steps_ok
        n = len(pairs)
        self.last_train_coverage = round(
            steps_ok * batch / max(1, n * epochs), 4)
        self.last_train_clamp_saturation = (
            round(clamp_hits / max(1, clamp_total), 4)
            if clamp_total else None)
        # optimizer-state integrity from the actual Adam moments, not
        # inferred from finite parameters [independent audit finding]
        bad_moments = 0
        checked_moments = 0
        for st in opt.state.values():
            for kk in ("exp_avg", "exp_avg_sq"):
                v = st.get(kk)
                if v is not None:
                    checked_moments += 1
                    if not torch.isfinite(v).all():
                        bad_moments += 1
        self.last_train_optimizer_moments = {
            "checked": checked_moments, "nonfinite": bad_moments}
        if bad_moments:
            raise RuntimeError(
                f"train_pairs: {bad_moments} non-finite Adam moments - "
                "optimizer state corrupted even though stepwise parameter "
                "validation passed; candidate rejected")
        return last

    def _reconstruct_histories(self, pairs):
        """per-pair execution history: walk obs<-next chains; each
        transition's history = the (action, param0) pairs of the hist_k
        transitions preceding it in its episode. Zero-padded at episode
        starts. Falls back to zeros when chains can't be linked."""
        if not self.hist_dim:
            return [None] * len(pairs)
        def key(t):
            return tuple(torch.as_tensor(t).flatten().tolist())
        by_obs = {}
        for i, (o, a, p, r, d, n) in enumerate(pairs):
            by_obs.setdefault(key(o), []).append(i)
        # inverse link: who precedes me? predecessor's next == my obs
        pred = {}
        for i, (o, a, p, r, d, n) in enumerate(pairs):
            for j in by_obs.get(key(n), []):
                pred[j] = i
        out = []
        for i, (o, a, p, r, d, n) in enumerate(pairs):
            seq = []
            cur = i
            for _ in range(self.hist_k):
                if cur not in pred:
                    break
                cur = pred[cur]
                pa, pp = pairs[cur][1], pairs[cur][2]
                p0 = float(pp[0]) if pp else 0.0
                oh = [0.0] * self.n_actions
                if 0 <= int(pa) < self.n_actions:
                    oh[int(pa)] = 1.0
                seq = oh + [p0] + seq
            need = self.hist_dim - len(seq)
            out.append(torch.tensor([0.0] * need + seq))
        return out

    def train_pairs_unrolled(self, pairs, epochs=60, lr=2e-3, batch=64,
                             investment_weight=1.0, unroll=2,
                             step_weight=0.5, seed=None):
        """multi-step consistency training (MuZero-style): the planner
        unrolls the model depth>=2 in imagination, but one-step training
        never penalizes compounding error - measured: depth-3 rollouts
        amplify model error, all models underpredict action effects 10x.
        Chains are detected by exact obs<-next token linkage; unrolling
        proceeds in continuous normalized-bin space (differentiable).
        loss = loss_step1 + step_weight * loss_step2."""
        if len(pairs) < 10:
            # review finding 2: early return bypasses the zero-step gate;
            # record explicit state so callers cannot confuse no-training
            # with successful training
            self.last_train_steps_ok = 0
            self.last_train_insufficient_data = True
            return None
        # validate the COMPLETE input dataset before chain filtering:
        # invalid records otherwise silently unlink and drop out of the
        # filtered subset, bypassing the finiteness gate entirely
        # [independent audit: validation ordering defect]
        for idx, (o, a, p, r, d, nx) in enumerate(pairs):
            ot = torch.as_tensor(o).float()
            nt = torch.as_tensor(nx).float()
            if not (torch.isfinite(ot).all() and torch.isfinite(nt).all()):
                raise ValueError(
                    f"train_pairs_unrolled: non-finite tensor in record "
                    f"{idx} - explicitly rejected before chain filtering")
        # link chains: index pairs by obs-tuple, find continuation
        def key(t):
            if hasattr(t, 'flatten'):
                return tuple(torch.as_tensor(t).flatten().tolist())
            return tuple(torch.tensor(t).flatten().tolist())
        by_obs = {}
        for i, (o, a, p, r, d, n) in enumerate(pairs):
            by_obs.setdefault(key(o), i)
        chains = []
        for i, (o, a, p, r, d, n) in enumerate(pairs):
            j = by_obs.get(key(n))
            if j is not None and j != i:
                chains.append((i, j))
        if not chains:
            return self.train_pairs(pairs, epochs, lr, batch,
                                    investment_weight, seed=seed)
        X0 = torch.stack([self._input(*pairs[i][:3]) for i, j in chains])
        A1 = torch.stack([self._input(*pairs[j][:3]) for i, j in chains])
        Y1 = torch.stack([self._bins(pairs[i][5]) - self._bins(pairs[i][0])
                          for i, j in chains])
        Y2 = torch.stack([self._bins(pairs[j][5]) - self._bins(pairs[i][5])
                          for i, j in chains])
        W = torch.tensor([investment_weight if pairs[i][1] in (1, 2, 3, 6)
                          else 1.0 for i, j in chains])
        nf16 = self.bins_per_field
        nstate = self.n_fields
        # NS07/NS10: validate input/target/weight tensors before training
        if not (torch.isfinite(X0).all() and torch.isfinite(Y1).all()
                and torch.isfinite(Y2).all() and torch.isfinite(W).all()
                and torch.isfinite(A1).all()):
            raise ValueError("train_pairs_unrolled: non-finite tensors "
                             "(incl. A1 chain inputs) - refusing (NS07/NS10)")
        opt = torch.optim.AdamW(self.parameters(), lr=lr)
        last = None
        steps_ok = 0
        skipped = 0
        gen = (torch.Generator().manual_seed(seed)
               if seed is not None else None)
        self.last_train_seed = seed
        for _ in range(epochs):
            perm = torch.randperm(len(X0), generator=gen)
            for bi in range(0, len(X0), batch):
                b = perm[bi:bi + batch]
                d1 = self(X0[b])
                loss1 = ((d1 - Y1[b]) ** 2).mean(1)
                # unrolled step: continuous predicted state + true action
                pred1 = X0[b][:, :nstate] + d1     # normed bins evolve
                x1 = torch.cat([pred1, A1[b][:, nstate:]], dim=-1)
                d2 = self(x1)
                loss2 = ((d2 - Y2[b]) ** 2).mean(1)
                loss = ((loss1 + step_weight * loss2) * W[b]).sum() / W[b].sum()
                if not torch.isfinite(loss):
                    skipped += 1
                    opt.zero_grad()
                    continue
                opt.zero_grad()
                loss.backward()
                gn = torch.nn.utils.clip_grad_norm_(self.parameters(), 1.0)
                if not torch.isfinite(gn):
                    skipped += 1
                    opt.zero_grad()
                    continue
                opt.step()
                if not all(torch.isfinite(p).all()
                           for p in self.parameters()):
                    raise RuntimeError(
                        "train_pairs_unrolled: non-finite parameters after "
                        "optimizer step - aborting (NS03/NS10)")
                steps_ok += 1
                last = loss.item()
        self.last_train_skipped_nonfinite = skipped
        if steps_ok == 0:
            raise RuntimeError(
                "train_pairs_unrolled: zero successful steps (NS06/NS10)")
        self.last_train_steps_ok = steps_ok
        n = len(pairs)
        self.last_train_coverage = round(
            steps_ok * batch / max(1, n * epochs), 4)
        bad_moments = 0
        checked_moments = 0
        for st in opt.state.values():
            for kk in ("exp_avg", "exp_avg_sq"):
                v = st.get(kk)
                if v is not None:
                    checked_moments += 1
                    if not torch.isfinite(v).all():
                        bad_moments += 1
        self.last_train_optimizer_moments = {
            "checked": checked_moments, "nonfinite": bad_moments}
        if bad_moments:
            raise RuntimeError(
                "train_pairs_unrolled: non-finite Adam moments - "
                "candidate rejected")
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

    def next_cont(self, obs, a, p):
        """continuous imagination step: normalized-feature state in/out,
        no quantization anywhere in the recursion - sub-bin precision
        compounds across steps instead of being rounded away (measured:
        token recursion collapses small-company revenue/customers to
        bin 0 in ONE step, erasing the demand side from imagination).
        Output clamped to the token-representable normalized range."""
        with torch.no_grad():
            delta = self(self._input(obs, a, p).unsqueeze(0))[0]
        out = (obs[0].float() + delta).clamp(0.0, 1.0)
        if getattr(self, "ontology_constrained", False):
            # enforce exactly-validated hard constraints [MEASURED ontology
            # v2 2026-12-02]: month advances exactly one step; equity moves
            # only on RAISE(5); team moves only on HIRE(3)/FIRE(4). The
            # constraints are exact in real dynamics - enforcement removes
            # noise and closes imagination-exploitation channels.
            # granular flags support the decomposition experiment: the
            # bundle degraded slow-regime survival [MEASURED ontoconstr
            # confirm] - month exactness is the suspect (aging composition
            # interacts with value-horizon in slow-feedback worlds).
            oc = self.ontology_constrained
            fields = oc if isinstance(oc, (set, frozenset)) else {"month", "equity", "team"}
            horizon = getattr(self, "horizon_months", 24)
            if "month" in fields:
                out[9] = min(1.0, obs[0].float()[9] + 1.0 / horizon)
            if "equity" in fields and int(a) != 5:
                out[11] = obs[0].float()[11]
            if "team" in fields and int(a) not in (3, 4):
                out[2] = obs[0].float()[2]
        return out.unsqueeze(0)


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
                 bins_per_field=16, n_experts=3, hist_k=0):
        super().__init__(n_fields, n_actions, n_params, h,
                         bins_per_field, hist_k=hist_k)
        d_in = n_fields + n_actions + n_params + self.hist_dim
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
    """Kimi-K3-inspired x Loop architecture, parallel fusion (v3).

    Measured design basis - every component placed where measurement
    says it works:
      LOOP path (encoder -> weight-shared evidence-re-attending
        recurrent refinement -> state head): heldout MSE 0.0162 vs MoE
        0.0229 (-29%), overfit ratio 4.8x vs 62.5x - iterative weight-
        sharing regularizes state dynamics (data/k3loop_fit_probe.json)
      K3-MIXTURE path (soft-gated experts on raw input): action
        contrast 0.256 preserved - measured survival-critical causal
        signal for PUCT action ranking
      WHY parallel: contractive iterative mixing measurably DILUTES
        action contrast 3.3x (0.079 vs 0.260 - v2 serial fusion,
        data/k3loop_contrast_probe.json) even with input-skip heads;
        flat MLP contrast 0.2625 proves shrinkage is loop-specific.

    residual = loop_state(x) + moe_action(x) - one model, one forward
    pass, one input interface, no routing, no regime labels: the
    unification contract holds exactly as in a dense network. Loop
    contract holds: weight-sharing, bounded passes, full recomputation,
    drift audit; convergence never treated as correctness."""

    def __init__(self, n_fields, n_actions, n_params=4, h=256,
                 bins_per_field=16, n_experts=3, loop_passes=2,
                 d=64, alpha=0.5, hist_k=0):
        super().__init__(n_fields, n_actions, n_params, h,
                         bins_per_field, hist_k=hist_k)
        del self.net
        self.d, self.alpha = d, alpha
        self.loop_passes = min(loop_passes, 4)
        self.n_experts = n_experts
        d_in = n_fields + n_actions + n_params + self.hist_dim
        # ---- LOOP path: iterative refinement of state dynamics ----
        self.encoder = torch.nn.Sequential(
            torch.nn.Linear(d_in, d), torch.nn.SiLU())
        self.proj_in = torch.nn.Linear(d, d)
        self.pass_emb = torch.nn.Embedding(4, d)
        blk_in = d * 3                      # [z, c, e_k]
        self.loop_block = torch.nn.Sequential(
            torch.nn.Linear(blk_in, h), torch.nn.SiLU(),
            torch.nn.Linear(h, d))
        # optional regime-routed loop: dedicated citizen-regime block
        # [MEASURED motivation: residual interference after expert routing -
        # the shared loop path is the remaining cross-regime channel]
        self.loop_block_citizen = torch.nn.Sequential(
            torch.nn.Linear(blk_in, h), torch.nn.SiLU(),
            torch.nn.Linear(h, d))
        self.state_head = torch.nn.Linear(d, n_fields)
        self.var_head = torch.nn.Linear(d, n_fields)
        # ---- K3 path: mixture-of-experts action-conditional effects ----
        self.experts = torch.nn.ModuleList([
            torch.nn.Sequential(
                torch.nn.Linear(d_in, h), torch.nn.SiLU(),
                torch.nn.Linear(h, n_fields))
            for _ in range(n_experts)])
        self.gate = torch.nn.Sequential(
            torch.nn.Linear(d_in, h // 2), torch.nn.SiLU(),
            torch.nn.Linear(h // 2, n_experts))
        self.last_drifts = []

    def forward(self, x):
        mean, logvar = self._mean_var(x)
        if getattr(self, "sampled_imagination", False):
            mean = mean + torch.randn_like(mean) * torch.exp(0.5 * logvar)
        return mean

    def _mean_var(self, x):
        # LOOP path: evidence re-attention every pass
        c = self.encoder(x)
        z = self.proj_in(c)
        routed = getattr(self, "hard_loop_routing", False)
        if routed:
            cit = ((x[:, 16].abs() + x[:, 17].abs() + x[:, 18].abs()) > 0
                   ).float().unsqueeze(-1)                    # (B,1)
        for k in range(self.loop_passes):
            e = self.pass_emb.weight[k].expand_as(z)
            blk_in = torch.cat([z, c, e], dim=-1)
            if routed:
                u = cit * self.loop_block_citizen(blk_in) + (1.0 - cit) * self.loop_block(blk_in)
            else:
                u = self.loop_block(blk_in)
            z = z + self.alpha * u
            self.last_drifts.append(
                (self.alpha * u).norm(dim=-1).mean().item())
        self.last_drifts = self.last_drifts[-self.loop_passes:]
        state_part = self.state_head(z)
        # K3 path: soft-gated experts on raw input (contrast-preserving)
        w = torch.softmax(self.gate(x), dim=-1)
        if getattr(self, "hard_regime_routing", False):
            # hard regime routing [MEASURED motivation 2026-12-02]: soft
            # gating fails to specialize (near-uniform weights) and mixed
            # training degrades citizen-regime fit 3.6x (interference).
            # Regime is OBSERVABLE in the input: citizen summary fields
            # 16-18 are structurally zero in non-population regimes - so
            # learned gating is unnecessary. The ontology's regime taxonomy
            # wired in as structural prior: the last expert is dedicated to
            # citizen-regime transitions, the rest to non-citizen.
            cit = ((x[:, 16].abs() + x[:, 17].abs() + x[:, 18].abs()) > 0
                   ).float().unsqueeze(-1)                    # (B,1)
            mask = torch.ones_like(w)
            mask[:, -1] = 0.0
            noncit_w = w * mask
            noncit_w = noncit_w / noncit_w.sum(-1, keepdim=True).clamp(min=1e-9)
            cit_w = torch.zeros_like(w)
            cit_w[:, -1] = 1.0
            w = cit * cit_w + (1.0 - cit) * noncit_w
        outs = torch.stack([ex(x) for ex in self.experts])
        action_part = (outs * w.t().unsqueeze(-1)).sum(0)
        mean = state_part + action_part
        return mean, self.var_head(z)

    def gate_entropy(self, x):
        w = torch.softmax(self.gate(x), dim=-1)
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
        Advisory only - no authority semantics. Threads execution
        history into the transition when it is history-conditioned
        (non-Markovian repair): reset at episode start (month 0)."""
        if getattr(self.transition, "hist_dim", 0):
            month = int(getattr(env.state, "month", 0))
            if month == 0 or not hasattr(self, "_ephist"):
                self._ephist = []
            self.transition.set_history(self._ephist)
        _prev_samp = getattr(self.transition, "sampled_imagination", False)
        if getattr(self, "distributional_imagination", False):
            self.transition.sampled_imagination = True
        if getattr(self, "continuous", False):
            unc_w = getattr(self, "unc_weight", 0.0)
            if unc_w:
                from eval.baselines import puct_ranker_cont_unc
                pol = puct_ranker_cont_unc(self.ranker, self.transition,
                                           n_sims=n_sims, depth=depth,
                                           unc_weight=unc_w)
            else:
                from eval.baselines import puct_ranker_cont
                pol = puct_ranker_cont(self.ranker, self.transition,
                                       n_sims=n_sims, depth=depth)
        else:
            pol = puct_ranker(self.ranker, self.transition,
                              n_sims=n_sims, depth=depth)
        # exception-safe restoration: sampled_imagination is mutable
        # inference configuration owned by the caller's core, not by the
        # search - leaving it flipped leaks stochastic semantics into
        # subsequent non-sampling uses [independent audit finding]
        try:
            out = pol(env)
        finally:
            self.transition.sampled_imagination = _prev_samp
        if getattr(self.transition, "hist_dim", 0):
            a, p = out
            p0 = float(p[0]) if p else 0.0
            self._ephist = (getattr(self, "_ephist", [])
                            + [(int(a), p0)])[-self.transition.hist_k:]
        return out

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
                    ranker_epochs=0, lr=2e-3, investment_weight=1.0,
                    unrolled=False):
        """continual learning step: retrain the world model on
        accumulated experience MIXED with replay (measured zero-
        forgetting structure); optionally joint-update ranker heads.
        Checkpoints first - a harmful consolidation is reversible.
        Returns audit record."""
        self._checkpoint()
        trainset = list(self.buffer) + list(replay_pairs)
        trainer = (self.transition.train_pairs_unrolled if unrolled
                   else self.transition.train_pairs)
        wm_loss = trainer(trainset, epochs=wm_epochs, lr=lr,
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
