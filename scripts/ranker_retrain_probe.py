"""Ranker-staleness probe: does retraining the ranker on the full
manifold buffer change the degenerate behavior? Train continuous
core once, replay citizens episodes BEFORE and AFTER ranker
consolidation (ranker_epochs=3) - same world model both times."""
import sys, torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import draw_axes, rules_policy
from training.ranker_pretrain import pretrain_ranker
from scripts.train_cont_cache import build_cont_core
from scripts.k3loop_pricevar_confirm import train_pricevar

H = 24
ACTIONS = {0: "PRICE", 1: "BUILD", 2: "BUY", 3: "HIRE", 4: "FIRE",
           5: "RAISE", 6: "SPEND", 7: "PARTNER", 8: "PIVOT", 9: "KILL", 10: "WAIT"}

def replay(core, tag, n_eps=2):
    cfg_cit = EconomyConfig(citizen_population=64)
    axes = draw_axes(3, 44)
    for ep in range(n_eps):
        env = EconomyEnv(EconomyConfig(**{**vars(cfg_cit), "seed": 5200 + ep}))
        env.reset(axes=axes[ep])
        acts, done, steps = [], False, 0
        while not done and steps < H:
            a, p = core.decide(env, n_sims=8, depth=2)
            _, r, done, _ = env.step(a, list(p))
            acts.append(ACTIONS.get(a, str(a)))
            steps += 1
        counts = {k: acts.count(k) for k in sorted(set(acts))}
        print(f"  {tag} ep{ep}: {'SURV' if not done or steps>=H else 'DIED'} steps {steps} {counts}", flush=True)

def main():
    core = build_cont_core()
    rec = train_pricevar(core)
    print(f"trained; buffer {rec['buffer_size']}", flush=True)
    print("BEFORE ranker retrain:", flush=True)
    replay(core, "before")
    pretrain_ranker(core.ranker, list(core.buffer), epochs=3)
    print("AFTER ranker retrain on full buffer (3 epochs):", flush=True)
    replay(core, "after")
    torch.save({"transition": core.transition.state_dict(),
                "ranker": core.ranker.state_dict()},
               "data/cont_pricevar_rankerret_cache.pt")
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
