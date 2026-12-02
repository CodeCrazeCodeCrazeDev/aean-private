"""Behavioral sanity: what does the return-superior policy actually DO?
Replay in-dist and tom episodes with the cached ranker-consolidated core."""
import sys, torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import draw_axes
from scripts.train_cont_cache import build_cont_core

H = 24
ACTIONS = {0: "PRICE", 1: "BUILD", 2: "BUY", 3: "HIRE", 4: "FIRE",
           5: "RAISE", 6: "SPEND", 7: "PARTNER", 8: "PIVOT", 9: "KILL", 10: "WAIT"}

def main():
    core = build_cont_core()
    cache = torch.load("data/cont_pricevar_rankerret_cache.pt", weights_only=True)
    core.transition.load_state_dict(cache["transition"])
    core.ranker.load_state_dict(cache["ranker"])
    print("loaded", flush=True)
    axes = draw_axes(3, 44)
    for reg, cfg in (("in_dist", EconomyConfig()), ("tom", EconomyConfig(tom_competitors=True))):
        env = EconomyEnv(EconomyConfig(**{**vars(cfg), "seed": 5200}))
        env.reset(axes=axes[0])
        acts, done, steps, total = [], False, 0, 0.0
        vals = []
        while not done and steps < H:
            a, p = core.decide(env, n_sims=8, depth=2)
            acts.append(ACTIONS.get(a, str(a)))
            vals.append(round(env.trajectory[-1]["val"], 2) if env.trajectory else 0.0)
            _, r, done, _ = env.step(a, list(p))
            total += r
            steps += 1
        counts = {k: acts.count(k) for k in sorted(set(acts))}
        print(f"{reg}: {'SURV' if not done or steps>=H else 'DIED'} ret {total:+.2f} {counts}", flush=True)
        print(f"  sequence: {acts}", flush=True)
        print(f"  val: {vals}", flush=True)

if __name__ == "__main__":
    main()
