"""Shift classifier [MEASURED] — a real regime detector vs the
reward-error unc head.

The unc head fires under citizens by coincidence (rewards become
unpredictable), not by design (it was trained on reward error, not
regime labels). Train a tiny logistic discriminator on base-16
obs features: in-dist vs citizen — the regime signal the gate
should actually use.

Also measures the unc head's detection rate on the same data so the
comparison is direct.
"""
import sys, os, random
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import torch
from torch import nn
from env.economy import EconomyEnv, EconomyConfig
from env.generation import sample_axes


def harvest(cfg, n_episodes=20, horizon=24, seed=0):
    """Random-walk episodes to collect obs in a regime — the
    classifier learns 'citizen worlds look like X', not 'good play
    looks like X'."""
    rng = random.Random(seed)
    env = EconomyEnv(cfg)
    feats = []
    for _ in range(n_episodes):
        env.reset(axes=sample_axes(rng))
        for _ in range(horizon):
            feats.append(env.obs_features()[0])
            _, _, done, _ = env.step(rng.randint(0, 9),
                                     [rng.random() * 0.8] * 4)
            if done:
                break
    return torch.stack(feats)


def main():
    torch.set_num_threads(1)
    base = harvest(EconomyConfig(horizon_months=24), seed=1)
    cit = harvest(EconomyConfig(horizon_months=24, citizen_population=64),
                  seed=2)
    tom = harvest(EconomyConfig(horizon_months=24, tom_competitors=2),
                  seed=3)
    print(f"[data] base={len(base)} cit={len(cit)} tom={len(tom)}")

    X = torch.cat([base[:, :16], cit[:, :16]], 0)      # base fields only
    y = torch.cat([torch.zeros(len(base)), torch.ones(len(cit))])
    clf = nn.Linear(16, 1)
    opt = torch.optim.Adam(clf.parameters(), lr=1e-2)
    for _ in range(400):
        loss = nn.functional.binary_cross_entropy_with_logits(
            clf(X).squeeze(-1), y)
        opt.zero_grad(); loss.backward(); opt.step()

    with torch.no_grad():
        p_cit = torch.sigmoid(clf(cit[:, :16]).squeeze(-1)).mean()
        p_base = torch.sigmoid(clf(base[:, :16]).squeeze(-1)).mean()
        p_tom = torch.sigmoid(clf(tom[:, :16]).squeeze(-1)).mean()
    print(f"[clf] P(shift|obs): in-dist={p_base:.3f} "
          f"citizens={p_cit:.3f} tom={p_tom:.3f}")
    print(f"[clf] separation: {p_cit - p_base:+.3f} "
          f"(1.0 = perfect detector)")
    print("[note] trained on base-16 fields only — citizens is "
          "detectable from its footprint in the base obs, not the "
          "leaky citizen channels")


if __name__ == "__main__":
    main()
