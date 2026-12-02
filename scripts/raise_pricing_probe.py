"""RAISE pricing probe: in a low-cash state, what do the reward/value
heads and imagination say about RAISE vs WAIT - and does it match
ground truth? If imagination underprices the survival lever, the
planner is blind exactly where depth-2 search cannot compensate."""
import sys, torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from env.economy import EconomyConfig, EconomyEnv, with_action
from eval.baselines import rules_policy
from scripts.train_cont_cache import build_cont_core

def main():
    core = build_cont_core()
    cache = torch.load("data/cont_pricevar_rankerret_cache.pt", weights_only=True)
    core.transition.load_state_dict(cache["transition"])
    core.ranker.load_state_dict(cache["ranker"])
    cfg = EconomyConfig(citizen_population=64, seed=5600)
    env = EconomyEnv(cfg)
    env.reset()
    # drive the company toward a low-cash state with BUILD spending
    for i in range(10):
        a, p = (1, [0.3, 0, 0, 0]) if i % 3 == 0 and env.state.cash > 0.5 else (10, [0.0]*4)
        env.step(a, p)
    s = env.state
    print(f"probe state: cash {s.cash:.2f} burn {s.burn:.2f} runway {s.cash/max(s.burn,1e-3):.1f} "
          f"rev {s.revenue:.3f} equity {s.equity:.2f}", flush=True)
    obs = env.obs_features().clone()
    for a, name in ((5, "RAISE"), (10, "WAIT"), (1, "BUILD")):
        inp = with_action(obs, a, [0.4, 0, 0, 0])
        out = core.ranker(inp)
        # imagination unrolled x3
        core.transition.set_history([(10, 0.0)] * 5)
        cur = obs.clone()
        for _ in range(3):
            cur = core.transition.next_cont(cur, a, [0.4, 0, 0, 0])
        cash_im = cur[0, 0].item() * 5
        print(f"{name}: reward_pred {out['reward_pred'].item():+.3f} value {out['value'].item():+.3f} "
              f"unc {out['uncertainty'].item():.3f} | imagined cash after x3: {cash_im:.2f}", flush=True)
    # ground truth: branch real env, RAISE x3 and WAIT x3
    for a, name in ((5, "RAISE"), (10, "WAIT")):
        snap = env.snapshot()
        cashs = []
        for _ in range(3):
            env.step(a, [0.4, 0, 0, 0])
            cashs.append(round(env.state.cash, 2))
        env.restore(snap)
        print(f"REAL {name} x3 cash trajectory: {cashs}", flush=True)

if __name__ == "__main__":
    main()
