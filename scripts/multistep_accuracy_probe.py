"""Multi-step accuracy probe: does the REPAIRED continuous model hold
accuracy over depth-2/3/4 unrolling, or still amplify error? Compares
unrolled imagination vs real WAIT continuations at increasing depth -
the measurement that decides whether deeper search is now justified."""
import sys, torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import rules_policy
from scripts.train_cont_cache import build_cont_core

def main():
    core = build_cont_core()
    cache = torch.load("data/cont_pricevar_rankerret_cache.pt", weights_only=True)
    core.transition.load_state_dict(cache["transition"])
    core.ranker.load_state_dict(cache["ranker"])
    errs = {1: [], 2: [], 3: [], 4: []}
    for seed in (5200, 5201, 5202):
        env = EconomyEnv(EconomyConfig(citizen_population=64, seed=seed))
        env.reset()
        for _ in range(6):
            a, p = rules_policy(env)
            env.step(a, list(p))
        snap = env.snapshot()
        real = []
        for _ in range(4):
            env.step(10, [0.0]*4)
            real.append(env.state.revenue)
        env.restore(snap)
        core.transition.set_history([(10, 0.0)] * 5)
        cur = env.obs_features().clone()
        for d in range(1, 5):
            cur = core.transition.next_cont(cur, 10, [0.0]*4)
            errs[d].append(abs(cur[0, 6].item() * 5 - real[d-1]))
    for d in (1, 2, 3, 4):
        m = sum(errs[d]) / len(errs[d])
        print(f"depth {d}: mean abs revenue error {m:.4f}  (n={len(errs[d])})", flush=True)
    ratios = [sum(errs[d])/max(sum(errs[1]),1e-9) for d in (1,2,3,4)]
    print(f"error growth ratio vs depth-1: {[round(r,2) for r in ratios]}", flush=True)

if __name__ == "__main__":
    main()
