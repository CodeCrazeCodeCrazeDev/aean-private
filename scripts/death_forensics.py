"""Death forensics [MEASURED] — how does each policy actually die?

Runs frozen candidates on a few episodes per regime and classifies:
  - death mode (from env)
  - the last 3 pre-death states (what was happening when it died)
  - action histogram (was it doing something degenerate — e.g.
    RAISE-spam while the product rotted?)

Answers the RAISE-hacking suspicion directly: does v2's return
come from a real strategy or a degenerate exploit?

Usage: PYTHONPATH=. python scripts/death_forensics.py
"""
import sys, os, json, random
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import torch
from aean.ranker import make_ranker
from belief import PersistTransition
from env.economy import EconomyEnv, EconomyConfig
from env.generation import sample_axes
from eval.baselines import rules_policy, draw_axes, evaluate_policy

NAMES = ["PRICE","BUILD","BUY","HIRE","FIRE","RAISE","SPEND",
         "PARTNER","PIVOT","KILL","WAIT"]


def autopsy(policy, cfg, seed, n_eps=4, horizon=24):
    env = EconomyEnv(cfg)
    deaths, actions, pre = Counter(), Counter(), []
    for i in range(n_eps):
        env.reset(axes=draw_axes(n_eps, seed)[i])
        for _ in range(horizon):
            a, p = policy(env)
            actions[NAMES[a]] += 1
            _, _, done, info = env.step(a, list(p))
            if done:
                deaths[info["death"] or "survived"] += 1
                pre.append(info.get("trace", [])[-3:])
                break
    return deaths, actions, pre


def main():
    env_cfg = EconomyConfig(horizon_months=24, citizen_population=64)
    print("[rules under citizens]")
    d, a, _ = autopsy(rules_policy, env_cfg, 5555)
    print("  deaths:", dict(d))
    print("  actions:", dict(a.most_common()))

    ck = torch.load("data/ranker_v2.pt", map_location="cpu",
                    weights_only=False)
    rk = make_ranker("gru"); rk.load_state_dict(ck["ranker_state"])
    rk.eval()
    from eval.baselines import puct_guarded
    pol = puct_guarded(rk, PersistTransition(), n_sims=8, depth=2,
                       unc_ceiling=ck["unc_ceiling"])
    print("[v2 under citizens]")
    d, a, _ = autopsy(pol, env_cfg, 5555)
    print("  deaths:", dict(d))
    print("  actions:", dict(a.most_common()))

    print("[v2 in-dist]")
    d, a, _ = autopsy(pol, EconomyConfig(horizon_months=24), 5555)
    print("  deaths:", dict(d))
    print("  actions:", dict(a.most_common()))


if __name__ == "__main__":
    main()
