"""Evaluation harness.

Tier 1: held-out simulated economies -- survival rate, terminal value.
        Necessary but not sufficient (the design doc is explicit that
        winning here proves little).
Calibration: Brier score of emitted beliefs vs. realized hidden truths.
Baselines: any callable policy(env) -> (action, params); RandomPolicy and
        GreedyHeuristicPolicy are the floor. Tier 2 (historical replay)
        needs the trajectory corpus; Tier 3 needs real time.
"""

import random
from dataclasses import dataclass, field

import torch

from env.economy import EconomyEnv, EconomyConfig
from env.generation import sample_axes, SectorAxes


@dataclass
class Tier1Result:
    episodes: int
    survival_rate: float
    mean_terminal_value: float
    mean_months: float
    mean_reward: float
    death_mode_counts: dict


def tier1_benchmark(policy_fn, seed: int = 12345, n_episodes: int = 10,
                    horizon: int = 36) -> Tier1Result:
    """Held-out axis distribution: a fixed RNG stream the training never
    sees. policy_fn(env) -> (action_idx, params)."""
    rng = random.Random(seed)
    env = EconomyEnv(EconomyConfig(horizon_months=horizon, seed=seed))
    deaths = {}
    surv, vals, months, rets = 0, [], [], []
    for _ in range(n_episodes):
        env.reset(axes=sample_axes(rng))
        total_r = 0.0
        for _ in range(horizon):
            a, p = policy_fn(env)
            _, r, done, info = env.step(a, list(p))
            total_r += r
            if done:
                if info["death"]:
                    deaths[info["death"]] = deaths.get(info["death"], 0) + 1
                else:
                    surv += 1
                break
        vals.append(info["valuation"])
        months.append(env.state.month)
        rets.append(total_r)
    n = n_episodes
    return Tier1Result(n, surv / n, sum(vals) / n, sum(months) / n,
                       sum(rets) / n, deaths)


def brier_calibration(model, env, n_episodes: int = 5, horizon: int = 24,
                      seed: int = 999) -> float:
    """Mean squared error between sigmoid(belief_mean[:4]) and the
    normalized realized hidden truths, averaged over episodes."""
    from training.loop import HIDDEN_NORM, BELIEF_KEYS
    rng = random.Random(seed)
    total, cnt = 0.0, 0
    for _ in range(n_episodes):
        env.reset(axes=sample_axes(rng))
        last_beliefs = None
        for _ in range(horizon):
            out = model(env.obs_tokens())
            last_beliefs = torch.sigmoid(out["belief_mean"][0, :4])
            a = out["action_logits"].argmax(-1).item()
            _, _, done, _ = env.step(a, out["action_params"][0, a].tolist())
            if done:
                break
        h = env.spec
        y = torch.tensor([h.market_size / HIDDEN_NORM["market_size"],
                          h.price_sensitivity / HIDDEN_NORM["price_sensitivity"],
                          h.competitor_strength / HIDDEN_NORM["competitor_strength"],
                          h.base_growth / HIDDEN_NORM["base_growth"]],
                         device=last_beliefs.device)
        total += ((last_beliefs - y.clamp(0, 1)) ** 2).mean().item()
        cnt += 1
    return total / max(cnt, 1)


def tier2_replay(model, trajectories: list, max_steps: int = 200) -> dict:
    """Historical replay with information hiding.

    For each fully observed logged step the model predicts next-step
    cash and revenue bins. Missing fields are skipped rather than replaced
    with fabricated zeros; inferred actions are excluded from action-match
    metrics. This is a replay scaffold, not a real-world causal score.
    """
    from env.economy import N_STATE_FIELDS, BINS_PER_FIELD, with_action

    def partial_tokens(obs: dict) -> torch.Tensor:
        """Map the logged obs subset onto the field layout; unknown fields
        stay zero -- the model must infer them (information hiding)."""
        f = [0.0] * N_STATE_FIELDS
        f[0] = obs["cash"] / 5
        f[6] = obs["revenue"] / 5
        f[7] = obs["burn"] / 2
        f[12] = sum(obs["customers"]) / 5
        f[15] = obs["share"]
        return torch.tensor([[fld * BINS_PER_FIELD + min(BINS_PER_FIELD - 1,
                              max(0, int(v * BINS_PER_FIELD)))
                              for fld, v in enumerate(f)]],
                            dtype=torch.long)

    cash_hit = rev_hit = act_match = n = n_action = skipped_missing = 0
    required = ("cash", "revenue", "burn", "customers", "share")
    for ep in trajectories:
        steps = ep["steps"]
        dev = next(model.parameters()).device
        for t in range(min(len(steps) - 1, max_steps)):
            if any(steps[i]["obs"].get(k) is None
                   for i in (t, t + 1) for k in required):
                skipped_missing += 1
                continue
            obs_t = partial_tokens(steps[t]["obs"]).to(dev)
            obs_t1 = partial_tokens(steps[t + 1]["obs"]).to(dev)
            with torch.no_grad():
                out = model(with_action(obs_t, steps[t]["action"],
                                        steps[t]["params"]))
            pred = out["wm_logits"][0].argmax(-1)
            t1_bins = obs_t1[0] - torch.arange(
                N_STATE_FIELDS, device=dev) * BINS_PER_FIELD
            cash_hit += int(pred[0].item() == t1_bins[0].item())
            rev_hit += int(pred[6].item() == t1_bins[6].item())
            if steps[t].get("action_basis", "observed") != "inferred":
                act_match += int(out["action_logits"].argmax(-1).item()
                                 == steps[t]["action"])
                n_action += 1
            n += 1
    return {"steps": n, "skipped_missing": skipped_missing,
            "observed_action_steps": n_action,
            "cash_bin_acc": cash_hit / n if n else None,
            "revenue_bin_acc": rev_hit / n if n else None,
            "action_match_rate": act_match / n_action if n_action else None}


# ---------------- baselines ----------------

def random_policy(env):
    return random.randint(0, 9), [random.random()] * 4


def greedy_heuristic_policy(env):
    """Simple survival heuristic: raise when runway is short, build when
    quality lags, wait otherwise. The floor a trained policy must beat."""
    s = env.state
    runway = s.cash / max(s.burn, 1e-3)
    if runway < 4:
        return 5, [0.4, 0.2, 0, 0]
    if s.product_quality < 0.6:
        return 1, [0.1, 0, 0, 0]
    if runway < 8:
        return 4, [0.1, 0, 0, 0]
    return 10, [0.0, 0, 0, 0]


def model_policy(model):
    def fn(env):
        with torch.no_grad():
            out = model(env.obs_tokens())
        a = out["action_logits"].argmax(-1).item()
        return a, out["action_params"][0, a].tolist()
    return fn


if __name__ == "__main__":
    torch.manual_seed(0)
    from aean import AEANModel, aean_tiny
    model = AEANModel(aean_tiny())
    print("baseline (random):   ", tier1_benchmark(random_policy, n_episodes=8))
    print("baseline (heuristic):", tier1_benchmark(greedy_heuristic_policy,
                                                  n_episodes=8))
    print("model (untrained):   ", tier1_benchmark(model_policy(model),
                                                  n_episodes=8))
    print("brier (untrained):   ",
          round(brier_calibration(model, EconomyEnv(EconomyConfig(
              horizon_months=24)), n_episodes=3), 4))
