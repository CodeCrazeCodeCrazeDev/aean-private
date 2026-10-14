"""Training scaffold on the v2 multi-agent economy, value-based edition.

  L = L_worldmodel   field-aligned next-state token prediction
    + L_policy       -logp(a) * TD advantage  (A = R_t - V(s_t), detached)
    + L_value        MSE(V(s_t), r_t + gamma * V(s_{t+1}))
    + L_calibration  Brier: sigmoid(belief_mean[:4]) vs normalized hidden truths
    + L_regret       counterfactual replay at a mid-episode branch point
    + L_deathmode    CE on the terminal step when the episode ends in death
    + L_aux          MoE load balancing

Optimizer: MuonClip (Muon on matrices, AdamW on the rest) + QK-clip.
Adversarial axis sampling steers episodes toward policy weaknesses;
every episode is traced for the calibration corpus.
"""

import torch
import torch.nn.functional as F

from aean import AEANModel, aean_tiny
from aean.optim import MuonClip, qk_clip
from env.economy import (EconomyEnv, EconomyConfig, DEATH_MODES,
                         with_action, BINS_PER_FIELD)
from env.generation import AdversarialSampler
from env.trace import TraceLogger, counterfactual_replay, action_grid

GAMMA = 0.99
# hidden-truth normalizers matching env scales (belief dims 0-3)
HIDDEN_NORM = {"market_size": 3.0, "price_sensitivity": 2.5,
               "competitor_strength": 1.5, "base_growth": 0.05}
BELIEF_KEYS = list(HIDDEN_NORM)


def run_episode(model, env, horizon=24, device="cpu"):
    env.reset()
    logprobs, values, rewards, obs_seq = [], [], [], []
    beliefs, gated, acts = [], 0, []
    mid_snap = None
    for _ in range(horizon):
        if env.state.month == horizon // 2:
            mid_snap = env.snapshot()        # branch point for regret supervision
        obs = env.obs_tokens().to(device)
        out = model(obs)
        dist = torch.distributions.Categorical(logits=out["action_logits"])
        a = dist.sample()
        _, r, done, info = env.step(
            a.item(), out["action_params"][0, a.item()].tolist())
        gated += int(info["gated"])
        logprobs.append(dist.log_prob(a))
        values.append(out["value"][0])
        beliefs.append(out["belief_mean"][0])
        rewards.append(r)
        obs_seq.append(obs)
        acts.append((a.item(), out["action_params"][0, a.item()].tolist()))
        if done:
            break
    return logprobs, values, rewards, obs_seq, beliefs, gated, mid_snap, acts


def regret_target(env, mid_snap, n_months=12):
    """Replay the action grid from the mid-episode snapshot; regret of the
    realized path = best counterfactual end value - realized end value."""
    import copy
    if mid_snap is None:
        return 0.0
    end_snap = env.snapshot()                # replay mutates env; restore after
    realized = mid_snap["trajectory"][-1]["val"] if mid_snap["trajectory"] else 0.0
    best = realized
    for a, p in action_grid(env):
        br = counterfactual_replay(env, copy.deepcopy(mid_snap), a, p,
                                   horizon=n_months)
        best = max(best, br.end_value)
    env.restore(copy.deepcopy(end_snap))
    return max(0.0, best - realized)


def train_step(model, env, opt, device="cpu"):
    logprobs, values, rewards, obs_seq, beliefs, gated, mid_snap, acts = \
        run_episode(model, env, device=device)
    n = len(rewards)

    # --- TD value loss + advantage policy loss ---
    l_value = torch.tensor(0.0, device=device)
    l_policy = torch.tensor(0.0, device=device)
    for t in range(n):
        v_next = (values[t + 1].detach() if t + 1 < n
                  else torch.tensor(0.0, device=device))
        target = rewards[t] + GAMMA * v_next
        adv = (target - values[t]).detach()
        l_value = l_value + (values[t] - target) ** 2
        l_policy = l_policy - logprobs[t] * adv
    l_value, l_policy = l_value / n, l_policy / n

    # --- world-model loss: action-conditioned next-state prediction ---
    l_wm = torch.tensor(0.0, device=device)
    if n > 1:
        for t in range(n - 1):
            out = model(with_action(obs_seq[t], *acts[t]))
            tgt_bins = obs_seq[t + 1][0] - torch.arange(
                obs_seq[t + 1].shape[1], device=obs_seq[t + 1].device
            ) * BINS_PER_FIELD
            l_wm = l_wm + F.cross_entropy(
                out["wm_logits"][0], tgt_bins)
        l_wm = l_wm / (n - 1)

    # --- calibration: final-step beliefs vs realized hidden truths ---
    hidden = env.spec
    y = torch.tensor([hidden.market_size / HIDDEN_NORM["market_size"],
                      hidden.price_sensitivity / HIDDEN_NORM["price_sensitivity"],
                      hidden.competitor_strength / HIDDEN_NORM["competitor_strength"],
                      hidden.base_growth / HIDDEN_NORM["base_growth"]],
                     device=device)
    l_brier = ((torch.sigmoid(beliefs[-1][:4]) - y.clamp(0, 1)) ** 2).mean()

    # --- regret supervision ---
    regret_t = regret_target(env, mid_snap)
    last_out = model(obs_seq[-1])
    l_regret = (last_out["regret"][0]
                - torch.tensor(regret_t, device=device)) ** 2

    # --- death-mode supervision ---
    l_death = torch.tensor(0.0, device=device)
    died = env.state.cash <= 0
    if died:
        name = env.trajectory[-1]["death"] or "bankrupt"
        idx = DEATH_MODES.index(name) if name in DEATH_MODES else len(DEATH_MODES) - 1
        l_death = F.cross_entropy(
            last_out["death_logits"], torch.tensor([idx], device=device))

    loss = (l_policy + l_value + l_wm + l_brier + 0.1 * l_regret
            + l_death + model.moe_aux_loss())
    opt.zero_grad()
    loss.backward()
    torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
    opt.step()
    qk_clip(model)
    return loss.item(), sum(rewards), gated, died


if __name__ == "__main__":
    torch.manual_seed(0)
    cfg = aean_tiny()
    model = AEANModel(cfg)
    sampler = AdversarialSampler()
    logger = TraceLogger("traces.jsonl")
    env = EconomyEnv(EconomyConfig(horizon_months=24, seed=0,
                                   adversarial_sampler=sampler))
    opt = MuonClip(model.parameters(), lr=3e-4, adam_lr=3e-4)
    for step in range(20):
        loss, ret, gated, died = train_step(model, env, opt)
        sampler.record(env.spec.axes, died)
        ep = logger.log_episode(env)
        if step % 5 == 0:
            print(f"step {step:3d}  loss {loss:8.3f}  return {ret:6.3f}  "
                  f"months {ep['outcome']['months']:3d}  died {died}  "
                  f"gated {gated}")
    print(f"traces written: {len(logger.episodes)} episodes -> traces.jsonl")
