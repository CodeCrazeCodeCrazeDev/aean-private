"""Final citizens death diagnosis: replay s2/s6 citizens episodes with
the ranker-consolidated continuous core. What kills the policy now -
and what does rules do differently in the same worlds?"""
import sys, torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import draw_axes, rules_policy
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
    cfg_cit = EconomyConfig(citizen_population=64)
    for seed, seedbase in ((2, 5000 + 200), (6, 5000 + 600)):
        axes = draw_axes(3, 42 + seed)
        for ep in range(3):
            rows = {}
            for tag, pol in (("k3loop", lambda env: core.decide(env, n_sims=8, depth=2)),
                             ("rules", rules_policy)):
                env = EconomyEnv(EconomyConfig(**{**vars(cfg_cit), "seed": seedbase + ep}))
                env.reset(axes=axes[ep])
                acts, vals, cashs, done, steps, total = [], [], [], False, 0, 0.0
                death = None
                while not done and steps < H:
                    a, p = pol(env)
                    acts.append(ACTIONS.get(a, str(a)))
                    vals.append(round(env.trajectory[-1]["val"], 2) if env.trajectory else 0.0)
                    cashs.append(round(env.state.cash, 2))
                    _, r, done, info = env.step(a, list(p))
                    total += r
                    steps += 1
                    if done:
                        death = info.get("death")
                rows[tag] = (acts, vals, cashs, total, death, steps)
            for tag in ("k3loop", "rules"):
                acts, vals, cashs, total, death, steps = rows[tag]
                counts = {k: acts.count(k) for k in sorted(set(acts))}
                print(f"s{seed} ep{ep} {tag}: {'DIED:'+str(death) if death else 'SURV'} ret {total:+.2f} {counts}", flush=True)
                print(f"   cash: {cashs}", flush=True)
                print(f"   val:  {vals}", flush=True)

if __name__ == "__main__":
    main()
