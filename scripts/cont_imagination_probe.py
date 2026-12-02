"""Stage-A validation: does the CONTINUOUS imagination keep the demand
side alive where token imagination collapsed everything to bin 0?
Same price-hike protocol as price_exploit_probe, continuous substrate."""
import sys, torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import rules_policy
from scripts.train_cont_cache import build_cont_core

def main():
    core = build_cont_core()
    cache = torch.load("data/cont_core_cache.pt", weights_only=True)
    core.transition.load_state_dict(cache["transition"])
    core.ranker.load_state_dict(cache["ranker"])
    print("cont core loaded", flush=True)

    env = EconomyEnv(EconomyConfig(seed=5200))
    env.reset()
    for _ in range(8):
        a, p = rules_policy(env)
        env.step(a, list(p))
    print(f"base: rev {env.state.revenue:.3f} price {env.state.price:.2f} "
          f"cust {sum(env.customers):.3f}", flush=True)

    # REAL branches (same as before)
    def rollout_real(actlist):
        snap = env.snapshot()
        revs, custs = [], []
        for a, p in actlist:
            env.step(a, list(p))
            revs.append(round(env.state.revenue, 3))
            custs.append(round(sum(env.customers), 3))
        env.restore(snap)
        return revs, custs
    price_hikes = [(0, [0.3, 0, 0, 0])] * 6 + [(10, [0.0] * 4)] * 6
    waits = [(10, [0.0] * 4)] * 12
    rr, rc = rollout_real(price_hikes)
    wr, wc = rollout_real(waits)
    print(f"REAL price-then-wait: rev  {rr}", flush=True)
    print(f"                      cust {rc}", flush=True)
    print(f"REAL wait-only:       rev  {wr}", flush=True)

    # CONTINUOUS IMAGINATION unrolled
    core.transition.set_history([(10, 0.0)] * 5)
    cur = env.obs_features().clone()
    irev, icust = [], []
    for a, p in price_hikes:
        cur = core.transition.next_cont(cur, a, p)
        irev.append(round(cur[0, 6].item() * 5, 3))
        icust.append(round(cur[0, 12].item() * 5, 3))
    print(f"IMAG-CONT price:      rev  {irev}", flush=True)
    print(f"                      cust {icust}", flush=True)
    cur = env.obs_features().clone()
    core.transition.set_history([(10, 0.0)] * 5)
    wrev, wcust = [], []
    for a, p in waits:
        cur = core.transition.next_cont(cur, a, p)
        wrev.append(round(cur[0, 6].item() * 5, 3))
        wcust.append(round(cur[0, 12].item() * 5, 3))
    print(f"IMAG-CONT wait-only:  rev  {wrev}", flush=True)
    print(f"                      cust {wcust}", flush=True)
    nonzero = sum(1 for v in irev if v > 0.001)
    print(f"VERDICT: imagined revenue nonzero in {nonzero}/12 steps "
          f"(token substrate: 0/12) - {'COLLAPSE REPAIRED' if nonzero >= 10 else 'STILL COLLAPSED'}", flush=True)

if __name__ == "__main__":
    main()
