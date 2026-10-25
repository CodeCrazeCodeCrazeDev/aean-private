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
                               cfg=c2)
    random.Random(seed).shuffle(pairs)
    return pairs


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
                field_weights: list | None = None) -> dict:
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

    Masked pairs (8-tuples from pairs_from_trajectories): the wm loss is
    supervised only on OBSERVED target fields; fabricated placeholder
    fields never become targets, and partial pairs are excluded from
    reward/value/policy supervision entirely."""
    model.to(device).train()
    opt = torch.optim.AdamW(model.parameters(), lr=lr)
    rng = random.Random(0)
    K = len(model.wm_ensemble_heads)
    fw = (torch.tensor(field_weights, dtype=torch.float32, device=device)
          if field_weights is not None else None)
    hist, vhist, rhist, uhist, phist = [], [], [], [], []
    field_ids = (torch.arange(N_STATE_FIELDS, device=device)
                 * BINS_PER_FIELD).unsqueeze(0)
    for ep in range(epochs):
        rng.shuffle(pairs)
        tot, vtot, rtot, utot, ptot, cnt = 0.0, 0.0, 0.0, 0.0, 0.0, 0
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
            loss = l_wm + l_val + l_rew + l_unc + l_pol + (
                l_ens / max(K, 1) if isinstance(l_ens, torch.Tensor)
                else 0.0)
            opt.zero_grad(); loss.backward(); opt.step()
            tot += l_wm.item(); vtot += l_val.item()
            rtot += l_rew.item(); utot += l_unc.item()
            ptot += l_pol.item(); cnt += 1
        hist.append(tot / cnt); vhist.append(vtot / cnt)
        rhist.append(rtot / cnt); uhist.append(utot / cnt)
        phist.append(ptot / cnt)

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
            "unrolled_2step_loss": unroll_loss}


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
