"""Calibration probe: is continuous imagination systematically OPTIMISTIC
about demand growth, and is the bias regime-specific? For each regime:
grow with rules 8 steps, then compare imagined vs real WAIT-only
continuation (no action noise) for revenue/customers."""
import sys, torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import rules_policy
from scripts.train_cont_cache import build_cont_core

REGIMES = {
    "in_dist": EconomyConfig(seed=5200),
    "tom": EconomyConfig(seed=5200, tom_competitors=True),
    "citizens": EconomyConfig(seed=5200, citizen_population=64),
    "both": EconomyConfig(seed=5200, tom_competitors=True, citizen_population=64),
}

def main():
    core = build_cont_core()
    cache = torch.load("data/cont_core_cache.pt", weights_only=True)
    core.transition.load_state_dict(cache["transition"])
    core.ranker.load_state_dict(cache["ranker"])
    for reg, cfg in REGIMES.items():
        env = EconomyEnv(cfg)
        env.reset()
        for _ in range(8):
            a, p = rules_policy(env)
            env.step(a, list(p))
        # real WAIT continuation 8 steps
        snap = env.snapshot()
        real_rev = []
        for _ in range(8):
            env.step(10, [0.0] * 4)
            real_rev.append(round(env.state.revenue, 3))
        env.restore(snap)
        # imagined WAIT continuation
        core.transition.set_history([(10, 0.0)] * 5)
        cur = env.obs_features().clone()
        im_rev = []
        for _ in range(8):
            cur = core.transition.next_cont(cur, 10, [0.0] * 4)
            im_rev.append(round(cur[0, 6].item() * 5, 3))
        err = [round(i - r, 3) for i, r in zip(im_rev, real_rev)]
        print(f"{reg}: real {real_rev}", flush=True)
        print(f"{reg}: imag {im_rev}", flush=True)
        print(f"{reg}: err  {err}  mean_bias {sum(err)/len(err):+.3f}", flush=True)

if __name__ == "__main__":
    main()
