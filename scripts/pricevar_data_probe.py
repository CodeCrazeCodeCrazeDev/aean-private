"""Elasticity-identification repair probe: collect successful-manifold
data with PRICE VARIATION injected, retrain continuous core, test
whether imagination now shows demand destruction under price hikes
(the response that was unobservable in priceless training data)."""
import sys, random, torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import rules_policy
from training.wm_pretrain import collect_pairs
from scripts.train_cont_cache import build_cont_core, train_cont

def rules_plus_price(env, rng=None):
    """rules policy with price variation injected: the identification-
    repair instrument - elasticity is only learnable where price
    varies in companies that have demand to lose."""
    if random.random() < 0.35:
        return 0, [random.choice([0.15, 0.3, 0.5]), 0, 0, 0]
    return rules_policy(env)

def main():
    core = build_cont_core()
    rec0 = train_cont(core)  # canonical continuous recipe
    # identification repair: price-varied successful-manifold trajectories
    cfg_cit = EconomyConfig(citizen_population=64)
    cfg_both = EconomyConfig(tom_competitors=True, citizen_population=64)
    cfg_tom = EconomyConfig(tom_competitors=True)
    obsf = lambda env: env.obs_features()
    for seed, cfg in ((301, cfg_cit), (302, cfg_cit), (303, cfg_both),
                      (304, EconomyConfig()), (305, cfg_tom)):
        core.observe_many(collect_pairs(8, seed=seed, horizon=24, cfg=cfg,
                                        explore_frac=0.3, policy_fn=rules_plus_price,
                                        obs_fn=obsf))
    rec = core.consolidate(wm_epochs=80)
    print(f"consolidated buffer {rec['buffer_size']} loss {rec['wm_final_loss']:.5f}", flush=True)
    torch.save({"transition": core.transition.state_dict(),
                "ranker": core.ranker.state_dict()}, "data/cont_pricevar_cache.pt")

    # probe: from a healthy state, real vs imagined PRICE-hike response
    env = EconomyEnv(EconomyConfig(seed=5200))
    env.reset()
    for _ in range(8):
        a, p = rules_policy(env)
        env.step(a, list(p))
    hikes = [(0, [0.3, 0, 0, 0])] * 6 + [(10, [0.0] * 4)] * 6
    snap = env.snapshot()
    rr = []
    for a, p in hikes:
        env.step(a, list(p))
        rr.append(round(env.state.revenue, 3))
    env.restore(snap)
    core.transition.set_history([(10, 0.0)] * 5)
    cur = env.obs_features().clone()
    ir = []
    for a, p in hikes:
        cur = core.transition.next_cont(cur, a, p)
        ir.append(round(cur[0, 6].item() * 5, 3))
    print(f"REAL price-arm rev:    {rr}", flush=True)
    print(f"IMAG(pricevar) rev:    {ir}", flush=True)
    print(f"reference - before repair imag ended ~0.175 vs real 0.045", flush=True)

if __name__ == "__main__":
    main()
