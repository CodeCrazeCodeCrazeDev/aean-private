"""Death-trajectory diagnostic: WHAT kills the k3loop policy in citizens
vs what rules does differently. Replays the exact paired axes episodes,
logging per-step cash, action, and survival for both policies."""
import json, sys
import numpy as np
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from ops.unified_core import UnifiedCognitiveCore, K3LoopTransition
from env.economy import EconomyConfig
from eval.baselines import draw_axes, rules_policy
from training.wm_pretrain import collect_pairs, collect_pairs_mixed
from training.ranker_pretrain import pretrain_ranker
from aean.ranker import make_ranker

H = 24
ACTIONS = {0: "PRICE", 1: "BUILD", 2: "BUY", 3: "HIRE", 4: "FIRE",
           5: "RAISE", 6: "SPEND", 7: "PARTNER", 8: "PIVOT", 9: "KILL", 10: "WAIT"}

def main():
    rk = make_ranker("gru")
    pretrain_ranker(rk, collect_pairs(8, seed=0, horizon=H), epochs=3)
    core = UnifiedCognitiveCore(rk)
    core.transition = K3LoopTransition(19, 11, h=256, n_experts=3,
                                       loop_passes=2, hist_k=5)
    mixed = collect_pairs_mixed(15, seed=11, horizon=H, explore_frac=0.8)
    core.observe_many(mixed)
    cfg_cit = EconomyConfig(citizen_population=64)
    for seed in (101, 102):
        core.observe_many(collect_pairs(10, seed=seed, horizon=H,
                                        cfg=cfg_cit, explore_frac=0.8))
    core.observe_many(collect_pairs(10, seed=104, horizon=H,
                                    cfg=EconomyConfig(tom_competitors=True),
                                    explore_frac=0.8))
    core.consolidate(wm_epochs=80)
    print("consolidated; replaying citizens episodes ...", flush=True)

    axes = draw_axes(3, 44)   # seed 2 axes: 42+2 (powered confirm axes)
    out = {"episodes": []}
    for ep, ax in enumerate(axes):
        for tag, pol in (("k3loop", lambda env: core.decide(env, n_sims=8, depth=2)),
                         ("rules", rules_policy)):
            from env.economy import EconomyEnv
            env = EconomyEnv(EconomyConfig(**{**vars(cfg_cit), "seed": 5200 + ep}))
            env.reset(axes=ax)
            traj = []
            done = False
            steps = 0
            while not done and steps < H:
                a, p = pol(env)
                obs_before = env.obs_tokens().float()
                off = torch.arange(19) * 16
                cash_bin = float((obs_before[0][1] - 16) / 16)
                _, r, done, _ = env.step(a, list(p))
                traj.append({"step": steps, "action": ACTIONS.get(a, str(a)),
                             "cash_bin": round(cash_bin, 2)})
                steps += 1
            acts = [t["action"] for t in traj]
            out["episodes"].append({
                "episode": ep, "policy": tag, "survived": not done or steps >= H,
                "steps": steps,
                "action_counts": {k: acts.count(k) for k in set(acts)},
                "cash_trajectory": [t["cash_bin"] for t in traj]})
            print(f"  ep{ep} {tag}: {'SURVIVED' if (not done or steps>=H) else 'DIED'} "
                  f"steps {steps} actions {out['episodes'][-1]['action_counts']}", flush=True)
            print(f"    cash: {[t['cash_bin'] for t in traj]}", flush=True)
    json.dump(out, open("data/citizens_death_diag_hist.json", "w"), indent=1)
    print("DONE")

if __name__ == "__main__":
    main()
