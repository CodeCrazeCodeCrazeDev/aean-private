"""Stage 1: world-model pretraining on the trajectory corpus.

Trains the action-conditioned next-state head: (obs_t, a_t) -> obs_{t+1},
plus a value head on the same states (reward proxy for imagined rollouts).
This is what turns the MCTS 'worldmodel' substrate from a proven interface
into a measured capability.

Also measures fidelity, the number that decides whether search inside the
learned model is worth anything:

  * per-field next-state bin accuracy (1-step and h-step compounding)
  * Spearman rank correlation between wm_rollout scores and true-env
    rollout scores across the action grid -- i.e., does searching the
    imagined world rank actions the same way searching the real world does?
"""

import json
import random

import torch
import torch.nn.functional as F

from aean import AEANModel, aean_tiny
from env.economy import (EconomyEnv, EconomyConfig, with_action,
                         N_STATE_FIELDS, BINS_PER_FIELD)
from env.generation import sample_axes
from env.trace import action_grid
from env.trajectories import load_trajectories, scripted_founder
from aean.planner import wm_rollout, wm_step


def collect_pairs(n_episodes: int, seed: int = 0, horizon: int = 36,
                  explore_frac: float = 0.5,
                  cfg: EconomyConfig | None = None,
                  policy_fn=None, obs_fn=None) -> list:
    """(obs_t, action, params, reward, done, obs_t1) supervision pairs,
    full 16-field obs taken live from the env.

    explore_frac mixes uniform-random actions into the scripted-founder
    policy. This matters: a narrow behavior policy mostly emits WAIT, so
    the world model never sees what BUILD-at-0.8 does -- and the planner's
    search is exactly over those rarely-taken actions. Coverage of the
    action space is what world-model data is *for*.

    cfg overrides the default EconomyConfig -- mixed-dynamics collection
    is the honest way to train for shifted evaluation."""
    rng = random.Random(seed)
    base = cfg or EconomyConfig(horizon_months=horizon)
    env = EconomyEnv(EconomyConfig(**{**vars(base), "seed": seed}))
    pairs = []
    for _ in range(n_episodes):
        env.reset(axes=sample_axes(rng))
        for _ in range(horizon):
            obs_t = env.obs_tokens() if obs_fn is None else obs_fn(env)
            if rng.random() < explore_frac:
                a = rng.randint(0, 9)               # never explore KILL
                p = [rng.random() * 0.8] * 4        # broad magnitudes
            else:
                a, p = (scripted_founder(env.state, rng)
                        if policy_fn is None else policy_fn(env))
            _, r, done, _ = env.step(a, p)
            pairs.append((obs_t, a, p, r, done,
                          env.obs_tokens() if obs_fn is None
                          else obs_fn(env)))
            if done:
                break
    return pairs


def collect_pairs_mixed(n_episodes: int, seed: int = 0,
                        horizon: int = 36, explore_frac: float = 0.5,
                        configs: list | None = None,
                        policy_fn=None, obs_fn=None) -> list:
    """Episodes drawn round-robin across env configs -- the training
    distribution the shifted-table experiment actually needs. Default
    covers the three failure conditions found by the bakeoff ablation;
    the caller can hold out specific combos for evaluation."""
    cfgs = configs if configs is not None else [
        EconomyConfig(horizon_months=horizon),
        EconomyConfig(horizon_months=horizon, tom_competitors=2),
        EconomyConfig(horizon_months=horizon, citizen_population=64),
    ]
    per = max(1, n_episodes // len(cfgs))
    pairs = []
    for i, c in enumerate(cfgs):
        c2 = EconomyConfig(**{**vars(c), "horizon_months": horizon})
        pairs += collect_pairs(n_episodes=per, seed=seed + i * 1000,
                               horizon=horizon, explore_frac=explore_frac,
                               cfg=c2, policy_fn=policy_fn, obs_fn=obs_fn)
    random.Random(seed).shuffle(pairs)
    return pairs


def _cf_rollout(env, snap, a, p, depth, follow_fn, gamma: float = 0.95):
    """One counterfactual branch: restore the pre-decision snapshot,
    take (a, p), then follow `follow_fn` for depth-1 more steps.
    Returns (discounted branch return, first-step reward, done_first).
    Both branches restore the SAME snapshot -> identical noise stream
    -> the return difference is a paired multi-step ordering label."""
    env.restore(snap)
    _, r1, done, info = env.step(a, list(p))
    total, disc = r1, gamma
    for _ in range(depth - 1):
        if done:
            break
        na, np_ = follow_fn(env)
        _, r, done, info = env.step(na, list(np_))
        total += disc * r
        disc *= gamma
    return total, r1, done


def collect_cf_pairs(n_episodes: int, seed: int = 0, horizon: int = 36,
                     explore_frac: float = 0.5,
                     cfg: EconomyConfig | None = None,
                     policy_fn=None, obs_fn=None, n_alt: int = 2,
                     alt_grid=None, cf_depth: int = 1,
                     follow_fn=None) -> tuple:
    """Counterfactual supervision pairs: at each state, realize the
    behavior action AND n_alt alternatives from the SAME snapshot --
    giving (obs, a1,p1,r1, a2,p2,r2, d_ret) tuples where the realized
    reward/return difference is a paired ordering label. This is the
    label the decision audit found missing: the reward head cannot
    order spend-vs-defensive actions because single-branch pairs never
    show what the road-not-taken paid.

    cf_depth > 1 rolls BOTH branches `cf_depth` months under follow_fn
    (default: rules_policy) -- the multi-step label that catches
    reward-myopic actions (e.g. PRICE+10%/month spam) that look fine
    at 1 step. cf_depth=1 reduces to the 1-step label (d_ret = r2-r1).

    Returns (pairs, cf): `pairs` are the standard single-step tuples
    for the existing losses; `cf` tuples add the counterfactual arm.
    Alternatives are drawn from `alt_grid` (default action_grid(env))
    excluding the taken action+param combination."""
    if follow_fn is None:
        from eval.baselines import rules_policy
        follow_fn = rules_policy
    rng = random.Random(seed)
    base = cfg or EconomyConfig(horizon_months=horizon)
    env = EconomyEnv(EconomyConfig(**{**vars(base), "seed": seed}))
    pairs, cf = [], []
    for _ in range(n_episodes):
        env.reset(axes=sample_axes(rng))
        for _ in range(horizon):
            obs_t = env.obs_tokens() if obs_fn is None else obs_fn(env)
            snap = env.snapshot()
            trlen = len(env.trace)
            if rng.random() < explore_frac:
                a1 = rng.randint(0, 9)
                p1 = [rng.random() * 0.8] * 4
            else:
                a1, p1 = (scripted_founder(env.state, rng)
                          if policy_fn is None else policy_fn(env))
            grid = [c for c in (alt_grid or action_grid(env))
                    if not (c[0] == a1
                            and abs(c[1][0] - p1[0]) < 0.05)]
            alts = rng.sample(grid, min(n_alt, len(grid)))
            ret1, r1, _ = _cf_rollout(env, snap, a1, p1, cf_depth,
                                      follow_fn)
            for a2, p2 in alts:
                ret2, r2, _ = _cf_rollout(env, snap, a2, p2, cf_depth,
                                          follow_fn)
                cf.append((obs_t, a1, p1, r1, a2, p2, r2,
                           ret2 - ret1))
            env.restore(snap)
            del env.trace[trlen:]
            _, r1b, done, _ = env.step(a1, list(p1))
            nxt1 = (env.obs_tokens() if obs_fn is None else obs_fn(env))
            pairs.append((obs_t, a1, p1, r1, done, nxt1))
            if done:
                break
    return pairs, cf


def collect_price_focus_cf(n_episodes: int, seed: int = 0,
                           horizon: int = 36,
                           cfg: EconomyConfig | None = None,
                           cf_depth: int = 12,
                           harm_action=(0, [0.6] * 4),
                           follow_fn=None) -> list:
    """Harm-state-restricted counterfactual pairs: at every step, pair
    the diagnosed harm arm (action=harm_action, default PRICE p0=0.6)
    against follow_fn's choice at the SAME snapshot, rolled cf_depth
    months. Generic cf collection undersamples exactly the (state,
    PRICE-spam) cells the decision audit named -- this collector puts
    the harm arm on every pair so the ordering loss sees it densely."""
    if follow_fn is None:
        from eval.baselines import rules_policy
        follow_fn = rules_policy
    rng = random.Random(seed)
    base = cfg or EconomyConfig(horizon_months=horizon)
    env = EconomyEnv(EconomyConfig(**{**vars(base), "seed": seed}))
    cf = []
    a1, p1 = harm_action
    for _ in range(n_episodes):
        env.reset(axes=sample_axes(rng))
        for _ in range(horizon):
            obs_t = env.obs_tokens()
            snap = env.snapshot()
            trlen = len(env.trace)
            a2, p2 = follow_fn(env)
            ret1, r1, _ = _cf_rollout(env, snap, a1, list(p1),
                                      cf_depth, follow_fn)
            ret2, r2, _ = _cf_rollout(env, snap, a2, list(p2),
                                      cf_depth, follow_fn)
            if a2 != a1 or abs(p2[0] - p1[0]) > 0.05:
                cf.append((obs_t, a1, list(p1), r1, a2, p2, r2,
                           ret2 - ret1))
            env.restore(snap)
            del env.trace[trlen:]
            _, _, done, _ = env.step(a2, list(p2))
            if done:
                break
    return cf


def collect_segments(n_episodes: int, seed: int = 0, horizon: int = 36,
                     explore_frac: float = 0.5, policy_fn=None,
                     obs_fn=None) -> list:
    """Episode-segmented supervision: each element is an ordered list of
    (obs_t, a, p, r, done, obs_t1) pairs from ONE episode. Needed for
    multi-step consistency training -- unrolled prediction at step 2 is
    supervised against the realized s_{t+2}."""
    rng = random.Random(seed)
    env = EconomyEnv(EconomyConfig(horizon_months=horizon, seed=seed))
    segs = []
    for _ in range(n_episodes):
        env.reset(axes=sample_axes(rng))
        seg = []
        for _ in range(horizon):
            obs_t = env.obs_tokens() if obs_fn is None else obs_fn(env)
            if rng.random() < explore_frac:
                a = rng.randint(0, 9)
                p = [rng.random() * 0.8] * 4
            else:
                a, p = (scripted_founder(env.state, rng)
                        if policy_fn is None else policy_fn(env))
            _, r, done, _ = env.step(a, p)
            seg.append((obs_t, a, p, r, done,
                        env.obs_tokens() if obs_fn is None
                        else obs_fn(env)))
            if done:
                break
        segs.append(seg)
    return segs


def pairs_from_trajectories(path: str) -> list:
    """Same supervision pairs but rebuilt from logged (partial) obs --
    this is the shape real historical data arrives in, so the same code
    path serves the real corpus unchanged.

    Pairs are 8-tuples: (obs_t, a, p, r, done, obs_t1, mask_t, mask_t1).
    The masks mark which fields were actually OBSERVED in the logged
    state -- unobserved fields are bin-0 placeholders in the input
    (information hiding) and must NEVER be supervised as targets:
    missing is not zero. pretrain_wm masks the wm loss with them and
    skips value/reward on partially-observed pairs."""
    eps = load_trajectories(path)
    return pairs_from_episode_records(eps)


def pairs_from_episode_records(eps):
    """Convert already-admitted episode snapshots without rereading source files."""
    pairs = []
    for ep in eps:
        steps = ep["steps"]
        for t in range(len(steps) - 1):
            tok_t, mask_t = _obs_to_tokens(steps[t]["obs"])
            tok_t1, mask_t1 = _obs_to_tokens(steps[t + 1]["obs"])
            # a pair needs at least one field observed at BOTH ends --
            # the mask supervises whatever real overlap exists; nothing
            # unobserved is ever a target
            if not any(a and b for a, b in zip(mask_t, mask_t1)):
                continue
            done = steps[t].get("death") is not None or t == len(steps) - 2
            pairs.append((tok_t, steps[t]["action"], steps[t]["params"],
                          steps[t]["reward"], done, tok_t1,
                          mask_t, mask_t1))
    return pairs


def _obs_to_tokens(obs: dict) -> tuple:
    """Logged obs subset -> (field-quantized tokens, observed-field mask).

    Only fields actually present in the record are marked observed; every
    other input field is a placeholder the model must infer around --
    the mask keeps that placeholder out of the loss."""
    f = [0.0] * N_STATE_FIELDS
    mask = [False] * N_STATE_FIELDS
    cust = obs.get("customers")
    cand = [(0, obs.get("cash")), (6, obs.get("revenue")),
            (7, obs.get("burn")),
            (12, sum(cust) if isinstance(cust, (list, tuple)) else cust),
            (15, obs.get("share"))]
    scales = {0: 5, 6: 5, 7: 2, 12: 5, 15: 1}
    for fld, v in cand:
        if v is None:
            continue
        f[fld] = v / scales[fld]
        mask[fld] = True
    ids = [fld * BINS_PER_FIELD + min(BINS_PER_FIELD - 1,
           max(0, int(v * BINS_PER_FIELD)))
           for fld, v in enumerate(f)]
    return torch.tensor([ids], dtype=torch.long), mask


def pretrain_wm(model, pairs: list, epochs: int = 3, batch: int = 64,
                lr: float = 1e-3, gamma: float = 0.95,
                device: str = "cpu", segments: list | None = None,
                field_weights: list | None = None,
                align_weight: float = 0.0,
                jepa_weight: float = 0.0, jepa_mode: str = "channel",
                sigreg_weight: float = 0.0, before_update=None) -> dict:
    """World-model training, three objectives:

    1. 1-step CE on every next-state field. field_weights (e.g. from
       ErrorEngine.priority_weights) upweights fields the model keeps
       getting wrong -- idea 20, learn hardest from largest errors.
    2. Ensemble heads trained on bootstrap bags: each head sees a random
       ~2/3 of pairs, so disagreement is real epistemic signal (deep
       ensembles), not init noise.
    3. Multi-step consistency (when segments given): feed the model's own
       argmax prediction back as input and supervise step-2 against the
       realized s_{t+2}. Scheduled-sampling-style -- directly attacks the
       compounding-error frontier the fidelity sweep measured.
    4. Reward head: MSE on realized reward conditioned on (s,a) --
       the MuZero value-equivalent ingredient.
    5. TD bootstrap on the value head (V -> r + gamma*V', detached).
    6. Uncertainty head: MSE against the model's OWN realized error rate
       (fraction of fields missed) -- self-calibration. Without this the
       'uncertainty' in every sandbox certificate and escalation gate is
       untrained init noise; with it, the number means 'predicted share
       of fields I will get wrong'.
    7. Policy head: behavior cloning on the recorded actions (complete
       pairs only). Without it `policy_argmax` is init noise and any
       bakeoff comparing it to rules measures the wrong thing. Note the
       target is the corpus policy (scripted + exploration) -- imitation,
       not an optimized policy.
    8. Optional PRH alignment loss (align_weight > 0): pulls the batch's
       decision-state similarity structure toward the ridge
       featurization's via differentiable CKA -- the repr_alignment audit
       measured the two spaces as largely unconverged (CKA ~0.25,
       stitch residual ~0.85). This is the hypothesis that the forecast
       gap is representational; measure, don't assume.
    9. Optional JEPA loss (jepa_weight > 0), per the PRH-with-JEPAs
       result: encoders trained on GOOD views -- two observations of
       one underlying state -- converge to a shared representation.
       This repo's good views are the tokenized obs and the typed
       state-encoder channel ('channel' mode: predict the pooled state
       embedding from the decision state) and adjacent world states
       ('temporal' mode: predict the next obs's embedding). A
       SIGReg-style isotropic-Gaussian penalty (sigreg_weight) keeps
       the latent from collapsing -- the constant-embedding failure
       mode.

    Masked pairs (8-tuples from pairs_from_trajectories): the wm loss is
    supervised only on OBSERVED target fields; fabricated placeholder
    fields never become targets, and partial pairs are excluded from
    reward/value/policy supervision entirely."""
    model.to(device).train()
    jepa_pred = sigreg = None
    if jepa_weight > 0:
        from aean.jepa import JEPAPredictor, SIGReg
        jepa_pred = JEPAPredictor(model.cfg.d_model).to(device)
        sigreg = SIGReg(model.cfg.d_model).to(device) \
            if sigreg_weight > 0 else None
    opt = torch.optim.AdamW(
        list(model.parameters())
        + (list(jepa_pred.parameters()) if jepa_pred else []), lr=lr)
    rng = random.Random(0)
    K = len(model.wm_ensemble_heads)
    fw = (torch.tensor(field_weights, dtype=torch.float32, device=device)
          if field_weights is not None else None)
    if align_weight > 0:
        from aean.repr_align import linear_cka_torch
        from belief.forecaster import featurize as _featurize
    hist, vhist, rhist, uhist, phist, ahist, jhist = \
        [], [], [], [], [], [], []
    field_ids = (torch.arange(N_STATE_FIELDS, device=device)
                 * BINS_PER_FIELD).unsqueeze(0)
    for ep in range(epochs):
        rng.shuffle(pairs)
        tot, vtot, rtot, utot, ptot, atot, jtot, cnt = \
            0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0
        for i in range(0, len(pairs), batch):
            chunk = pairs[i:i + batch]
            B = len(chunk)
            rew = torch.tensor([c[3] for c in chunk], dtype=torch.float32,
                               device=device)
            done = torch.tensor([c[4] for c in chunk], dtype=torch.float32,
                                device=device)
            tgt = torch.cat([c[5] for c in chunk]).to(device)
            inp = torch.cat([with_action(c[0], c[1], c[2])
                             for c in chunk]).to(device)
            out = model(inp)
            tgt_bins = tgt - field_ids
            # per-field CE -> optional observed-field mask + weighting
            ce = F.cross_entropy(
                out["wm_logits"].transpose(1, 2), tgt_bins,
                reduction="none")                             # (B,F)
            m = torch.tensor(
                [c[7] if len(c) > 6 else [True] * N_STATE_FIELDS
                 for c in chunk], dtype=torch.float32, device=device)
            ce = (ce * m).sum(0) / m.sum(0).clamp_min(1)        # (F,)
            l_wm = (ce * fw).sum() / fw.sum() if fw is not None else ce.mean()
            # ensemble: each extra head trains on a bootstrap bag, and
            # only on OBSERVED fields -- placeholders stay out of every
            # loss, not just the canonical head's
            l_ens = 0.0
            for k, head in enumerate(model.wm_ensemble_heads):
                bag = torch.tensor([rng.random() < 0.67 for _ in range(B)],
                                   dtype=torch.bool, device=device)
                if bag.any():
                    last = out["wm_ensemble"][:, k]
                    ce_k = F.cross_entropy(
                        last[bag].transpose(1, 2), tgt_bins[bag],
                        reduction="none")                     # (B',F)
                    mk = m[bag]
                    l_ens = l_ens + (ce_k * mk).sum() / mk.sum().clamp_min(1)
            # reward/value/uncertainty only where the state is real:
            # partially-observed pairs (fabricated fields) are excluded
            complete = torch.tensor(
                [(len(c) <= 6) or (all(c[6]) and all(c[7]))
                 for c in chunk], dtype=torch.bool, device=device)
            l_rew = l_val = l_unc = l_pol = torch.zeros((), device=device)
            if complete.any():
                # learned reward: r_head sees (s,a) through last position
                l_rew = F.mse_loss(out["reward_pred"][complete],
                                   rew[complete])
                with torch.no_grad():
                    v_next = model(tgt[complete])["value"]
                v_target = rew[complete] + gamma * (1 - done[complete]) \
                    * v_next
                l_val = F.mse_loss(out["value"][complete], v_target)
                # uncertainty: predict your own realized error rate
                with torch.no_grad():
                    miss = (out["wm_logits"].argmax(-1) != tgt_bins
                            ).float().mean(-1)
                l_unc = F.mse_loss(out["uncertainty"], miss)
                # policy: clone the recorded action + its params
                acts = torch.tensor([c[1] for c in chunk],
                                    dtype=torch.long, device=device)
                l_pol = F.cross_entropy(out["action_logits"][complete],
                                        acts[complete])
                prm = torch.tensor([c[2] for c in chunk],
                                   dtype=torch.float32,
                                   device=device)[:, :4]
                ap_pred = out["action_params"][complete].gather(
                    1, acts[complete].view(-1, 1, 1).expand(-1, 1, 4)
                    ).squeeze(1)
                l_pol = l_pol + F.mse_loss(ap_pred, prm[complete])
            l_align = torch.zeros((), device=device)
            if align_weight > 0:
                fx = torch.tensor(
                    _featurize([c[:6] for c in chunk])[0],
                    dtype=torch.float32, device=device)
                l_align = 1.0 - linear_cka_torch(
                    out["last_hidden"], fx)
            l_jepa = torch.zeros((), device=device)
            if jepa_weight > 0:
                if jepa_mode == "channel":
                    from aean.jepa import state_channel_embedding
                    obs = torch.cat([c[0] for c in chunk]).to(device)
                    with torch.no_grad():
                        target = state_channel_embedding(
                            model, obs, field_ids, BINS_PER_FIELD)
                else:                                   # temporal
                    with torch.no_grad():
                        target = model.backbone(tgt)[:, -1]
                l_jepa = F.mse_loss(
                    jepa_pred(out["last_hidden"]), target)
                if sigreg is not None:
                    l_jepa = l_jepa + sigreg_weight * sigreg(
                        out["last_hidden"])
            loss = l_wm + l_val + l_rew + l_unc + l_pol + (
                l_ens / max(K, 1) if isinstance(l_ens, torch.Tensor)
                else 0.0) + align_weight * l_align \
                + jepa_weight * l_jepa
            opt.zero_grad(); loss.backward()
            if before_update is not None:before_update()
            opt.step()
            tot += l_wm.item(); vtot += l_val.item()
            rtot += l_rew.item(); utot += l_unc.item()
            ptot += l_pol.item(); atot += l_align.item()
            jtot += l_jepa.item(); cnt += 1
        hist.append(tot / cnt); vhist.append(vtot / cnt)
        rhist.append(rtot / cnt); uhist.append(utot / cnt)
        phist.append(ptot / cnt); ahist.append(atot / cnt)
        jhist.append(jtot / cnt)

    # ---- multi-step consistency pass: unroll through own predictions ----
    unroll_loss = None
    if segments:
        ms_hist = []
        opt2 = torch.optim.AdamW(model.parameters(), lr=lr)
        rng2 = random.Random(1)
        consec = []
        for seg in segments:
            for t in range(len(seg) - 2):
                if not seg[t][4]:                            # not terminal
                    consec.append((seg[t], seg[t + 1]))
        rng2.shuffle(consec)
        for i in range(0, len(consec), batch):
            chunk = consec[i:i + batch]
            inp = torch.cat([with_action(c[0][0], c[0][1], c[0][2])
                             for c in chunk]).to(device)
            out = model(inp)
            # model's own argmax prediction becomes the next input
            pred_bins = out["wm_logits"].argmax(-1)
            pred_obs = pred_bins + field_ids
            inp2 = torch.cat([with_action(pred_obs[j:j+1], c[1][1], c[1][2])
                              for j, c in enumerate(chunk)]).to(device)
            out2 = model(inp2)
            tgt2 = torch.cat([c[1][5] for c in chunk]).to(device) - field_ids
            l_ms = F.cross_entropy(out2["wm_logits"].transpose(1, 2), tgt2)
            opt2.zero_grad(); l_ms.backward(); opt2.step()
            ms_hist.append(l_ms.item())
        unroll_loss = sum(ms_hist) / max(len(ms_hist), 1)
    return {"wm_loss_history": hist, "value_loss_history": vhist,
            "reward_loss_history": rhist, "unc_loss_history": uhist,
            "policy_loss_history": phist,
            "align_loss_history": ahist if align_weight > 0 else None,
            "jepa_loss_history": jhist if jepa_weight > 0 else None,
            "jepa_predictor": jepa_pred,
            "unrolled_2step_loss": unroll_loss}


def wm_head_warmstart(model, pairs: list, lam: float = 1.0,
                      batch: int = 64) -> dict:
    """Warm-start wm_head from the closed-form ridge probe on the
    model's own hidden states.

    The probe audit (scripts/forecast_baselines.py 'probe' row and
    scripts/head_fix_experiment.py) measured a ridge readout FROM the
    backbone decision state beating the gradient-trained head in every
    regime -- the head under-exploits the representation. This copies
    the probe's solution into wm_head: free (zero gradient steps),
    deterministic, and by construction no worse than the probe it
    replicates. Returns the probe's fit diagnostics."""
    import torch.nn.functional as Fn
    from belief.forecaster import featurize as _featurize
    from aean.repr_align import probe_predict
    model.eval()
    H = []
    with torch.no_grad():
        for i in range(0, len(pairs), batch):
            ch = pairs[i:i + batch]
            inp = torch.cat([with_action(c[0], c[1], c[2])
                             for c in ch])
            H.append(model.backbone(inp)[:, -1])
    H = torch.cat(H)
    _, _, Y = _featurize(pairs)
    Yt = torch.as_tensor(Y, dtype=torch.long)
    Xb = torch.cat([H, torch.ones(len(H), 1)], 1).double()
    A = Xb.T @ Xb + lam * torch.eye(Xb.shape[1], dtype=torch.float64)
    pinv = torch.linalg.solve(A, Xb.T)
    with torch.no_grad():
        for f in range(N_STATE_FIELDS):
            W = pinv @ Fn.one_hot(
                Yt[:, f], BINS_PER_FIELD).double()
            model.wm_head.weight[
                f * BINS_PER_FIELD:(f + 1) * BINS_PER_FIELD] = \
                W[:-1].T.float()
            model.wm_head.bias[
                f * BINS_PER_FIELD:(f + 1) * BINS_PER_FIELD] = \
                W[-1].float()
    train_acc = float((torch.as_tensor(
        probe_predict(H.numpy(), Ytr := Y, H.numpy()) == Ytr)
        .float().mean()))
    return {"n_pairs": len(pairs), "train_bin_acc": train_acc,
            "basis": "simulated", "ground_truth": False}


def weights_from_error_engine(engine) -> list:
    """Idea 20 wired: error-priority field weights for the WM loss.
    ErrorEngine.priority_weights() (dict by field name) -> ordered list
    in FIELD_SCHEMA order, normalized to mean 1."""
    from aean.worldstate import FIELD_SCHEMA
    w = engine.priority_weights()
    ws = [w.get(FIELD_SCHEMA[f][1], 1.0) for f in range(len(FIELD_SCHEMA))]
    m = sum(ws) / len(ws)
    if m < 1e-9:                      # no error history yet -> uniform
        return [1.0] * len(ws)
    return [x / m for x in ws]


def measure_fidelity(model, env, n_states: int = 8, horizon: int = 8,
                     seed: int = 1234) -> dict:
    """Compare imagined-world rankings against true-env rankings.

    For n_states mid-episode states, score every grid action two ways --
    wm_rollout() vs a real env rollout following the argmax policy -- then
    report the Spearman correlation and 1-step / compounding bin accuracy.
    """
    import copy
    rng = random.Random(seed)
    model.eval()

    # -- 1-step and compounding bin accuracy --
    one_step_hit = comp_hit = comp_n = 0
    rank_corrs, fld_corrs = [], []
    for _ in range(n_states):
        env.reset(axes=sample_axes(rng))
        for _ in range(rng.randint(2, 6)):                # mid-episode state
            env.step(rng.randint(0, 9), [0.2] * 4)
            if env.state.cash <= 0:
                env.reset(axes=sample_axes(rng))
        obs = env.obs_tokens()
        snap = env.snapshot()

        # 1-step accuracy on the argmax action (same path as the planner)
        with torch.no_grad():
            o = model(obs)
            a = o["action_logits"].argmax(-1).item()
            ap = o["action_params"][0, a].tolist()
        pred, _, _, _ = wm_step(model, obs, a, ap)
        env.step(a, list(ap))                # execute what was simulated
        true = env.obs_tokens()[0]
        one_step_hit += int(pred[0, 0].item() == true[0].item())

        # compounding: h imagined steps vs h true steps (same argmax policy)
        env.restore(copy.deepcopy(snap))
        cur_obs, cur_true = obs, obs
        for _h in range(3):
            with torch.no_grad():
                oi = model(cur_obs)
                ai = oi["action_logits"].argmax(-1).item()
                api = oi["action_params"][0, ai].tolist()
                ot = model(cur_true)
                aj = ot["action_logits"].argmax(-1).item()
                apj = ot["action_params"][0, aj].tolist()
            nxt, _, _, _ = wm_step(model, cur_obs, ai, api)
            env.step(aj, list(apj))          # execute what was simulated
            cur_obs, cur_true = nxt, env.obs_tokens()
            comp_hit += int(nxt[0, 0].item() == cur_true[0, 0].item())
            comp_n += 1
        env.restore(copy.deepcopy(snap))

        # ranking correlation over the action grid, both reward proxies
        # (one imagined rollout each, scored by both heads)
        grid = action_grid(env)
        wm_scores, fld_scores, env_scores = [], [], []
        for act, p in grid:
            vs, fs = wm_rollout(model, obs, act, p, horizon, 0.95,
                                reward="both")
            wm_scores.append(vs)
            fld_scores.append(fs)
            env.restore(copy.deepcopy(snap))
            total, disc, done = 0.0, 1.0, False
            _, r, done, _ = env.step(act, list(p))
            total += r
            for _ in range(horizon - 1):
                if done:
                    break
                disc *= 0.95
                with torch.no_grad():
                    o = model(env.obs_tokens())
                    na = o["action_logits"].argmax(-1).item()
                _, r, done, _ = env.step(na, o["action_params"][0, na].tolist())
                total += disc * r
            env_scores.append(total)
        env.restore(copy.deepcopy(snap))
        rank_corrs.append(spearman(wm_scores, env_scores))
        fld_corrs.append(spearman(fld_scores, env_scores))

    return {"one_step_cash_bin_acc": one_step_hit / n_states,
            "compounding_cash_bin_acc": comp_hit / max(comp_n, 1),
            "mean_spearman_value": sum(rank_corrs) / len(rank_corrs),
            "mean_spearman_fields": sum(fld_corrs) / len(fld_corrs),
            "per_state": rank_corrs}


# minimal Spearman without scipy
import math
def _ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2.0
        i = j + 1
    return r

def spearman(a, b):
    ra, rb = _ranks(a), _ranks(b)
    n = len(ra)
    ma, mb = sum(ra) / n, sum(rb) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = math.sqrt(sum((x - ma) ** 2 for x in ra))
    vb = math.sqrt(sum((y - mb) ** 2 for y in rb))
    return cov / (va * vb + 1e-9)

if __name__ == "__main__":
    torch.manual_seed(0)
    model = AEANModel(aean_tiny())
    print("collecting supervision pairs ...")
    pairs = collect_pairs(n_episodes=60)
    print(f"{len(pairs)} (obs,action)->obs' pairs")
    res = pretrain_wm(model, pairs, epochs=3)
    print("wm loss:", [round(x, 3) for x in res["wm_loss_history"]])
    print("value loss:", [round(x, 3) for x in res["value_loss_history"]])
    env = EconomyEnv(EconomyConfig(horizon_months=36, seed=99))
    fid = measure_fidelity(model, env)
    print(json.dumps({k: v for k, v in fid.items() if k != "per_state"},
                     indent=2))


def drop_reset_transients(pairs: list) -> list:
    """Filter first-step transitions (month==0 in obs_t) - reset artifacts.

    reset() initializes only cash; burn/churn carry dataclass placeholder
    values until the first market clearing, so first-step transitions are
    off-manifold initialization noise rather than economic dynamics
    [MEASURED 2026-12-02, ontology validation]. ~4% of collected pairs.
    Opt-in for training ingestion; measurement code keeps raw pairs.
    month is field index 9 in both obs_tokens and obs_features layouts."""
    MONTH_IDX = 9
    clean = []
    for tup in pairs:
        obs_t = tup[0]
        row = obs_t[0] if obs_t.dim() > 1 else obs_t
        if float(row[MONTH_IDX]) > 0.0:
            clean.append(tup)
    return clean
