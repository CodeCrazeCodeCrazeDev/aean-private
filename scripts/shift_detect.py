"""E2: does a residual CUSUM flag regime shift earlier than the learned
uncertainty head?  Detection lag = first step the detector fires.
Lower is better; a detector that fires at step 0 on every episode is
useless (flag = meaningful only if it stays silent in-distribution).

    PYTHONPATH=. python scripts/shift_detect.py
"""
import random
import numpy as np
import torch

from aean import AEANModel, aean_tiny
from belief import PersistTransition, ResidualCusum
from env.economy import EconomyConfig, EconomyEnv
from env.generation import sample_axes
from training.wm_pretrain import scripted_founder

CONFIGS = [("aggregate", EconomyConfig()),
           ("citizens", EconomyConfig(citizen_population=64))]


def run(model, unc_ceiling, cusum_h, episodes=8, horizon=20,
        seed=9000):
    T = PersistTransition()
    out = {}
    for name, cfg in CONFIGS:
        unc_hits, cusum_hits = [], []
        rng = random.Random(seed)
        cfg.horizon_months = horizon
        env = EconomyEnv(cfg)
        for ep in range(episodes):
            env.reset(axes=sample_axes(rng))
            cu = ResidualCusum(h=cusum_h)
            first_unc = first_cu = None
            for step in range(horizon):
                obs = env.obs_tokens()
                with torch.no_grad():
                    unc = model(obs)["uncertainty"].item()
                if first_unc is None and unc > unc_ceiling:
                    first_unc = step
                a, p = scripted_founder(env.state, rng)
                _, _, done, _ = env.step(a, p)
                nxt = env.obs_tokens()
                if first_cu is None and cu.update(T, obs, a, p, nxt):
                    first_cu = step
                if done:
                    break
            unc_hits.append(first_unc if first_unc is not None
                            else horizon)
            cusum_hits.append(first_cu if first_cu is not None
                              else horizon)
        out[name] = {"unc": unc_hits, "cusum": cusum_hits}
    return out


def main():
    torch.manual_seed(0)
    model = AEANModel(aean_tiny())
    model.load_state_dict(
        torch.load("data/bakeoff_ckpt_19f.pt", weights_only=False)
        ["state"])
    model.eval()

    # ceilings from the measured separation: unc ~0.29 in-dist, ~0.85
    # under citizens. False-alarm check on aggregate.
    for unc_c, cu_h in [(0.5, 2.0), (0.4, 2.0), (0.5, 3.0)]:
        res = run(model, unc_c, cu_h)
        print(f"unc_ceiling={unc_c}  cusum_h={cu_h}")
        for name, d in res.items():
            print(f"  {name:<10} unc-lag   {d['unc']}")
            print(f"  {name:<10} cusum-lag {d['cusum']}")
        print()


if __name__ == "__main__":
    main()
