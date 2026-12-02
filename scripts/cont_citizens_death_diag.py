"""Why does the CONTINUOUS substrate die in citizens? Replay citizens
episodes with the cached continuous core, log actions/cash/valuation,
compare against the token substrate's behavior."""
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
    cache = torch.load("data/cont_core_cache.pt", weights_only=True)
    core.transition.load_state_dict(cache["transition"])
    core.ranker.load_state_dict(cache["ranker"])
    print("cont core loaded", flush=True)
    cfg_cit = EconomyConfig(citizen_population=64)
    axes = draw_axes(3, 44)  # seed-2 axes
    for ep in range(3):
        for tag, pol in (("cont", lambda env: core.decide(env, n_sims=8, depth=2)),
                         ("rules", rules_policy)):
            env = EconomyEnv(EconomyConfig(**{**vars(cfg_cit), "seed": 5000 + 2 * 100 + ep}))
            env.reset(axes=axes[ep])
            traj, done, steps, total = [], False, 0, 0.0
            while not done and steps < H:
                a, p = pol(env)
                st = env.state
                snap = {"a": ACTIONS.get(a, str(a)), "cash": round(st.cash, 2),
                        "rev": round(st.revenue, 2),
                        "val": round(env.trajectory[-1]["val"], 2) if env.trajectory else 0.0}
                _, r, done, info = env.step(a, list(p))
                total += r
                traj.append(snap)
                steps += 1
            acts = [t["a"] for t in traj]
            print(f"ep{ep} {tag}: {'SURV' if not done or steps>=H else 'DIED:'+str(info.get('death'))} "
                  f"ret {total:+.2f} acts {dict((k, acts.count(k)) for k in sorted(set(acts)))}", flush=True)
            print(f"   cash: {[t['cash'] for t in traj]}", flush=True)
            print(f"   val:  {[t['val'] for t in traj]}", flush=True)

if __name__ == "__main__":
    main()
