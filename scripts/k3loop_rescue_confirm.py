"""RESCUE-MANIFOLD completion experiment - the direct analog of the
price-elasticity identification repair, targeting the last measured
deficit: slow-regime hard-world survival.

Mechanism evidence [MEASURED]: across 150 random citizens worlds, 50%
of aggressive-growth episodes enter the brink (runway < 2.5); RAISE
approval at the brink is only 7% (investors reject in low traction);
rescue is rare but real (17/75 brink episodes). ALL of these states
and outcomes are absent from rules-generated training data because
rules raises at runway < 6 and never enters the near-death manifold.
The current model overestimates brink-raise success (imagined cash
1.60 vs real 0.50) - pure extrapolation artifact.

DESIGN: brink-stratified rejection sampling - growth_brink policy
episodes kept only if they enter runway < 2.5 and attempt RAISE there.
Kept episodes cover descent states, mostly-rejected raises, rare
rescues, deaths - honest causal coverage, not success-only curation.

EVALUATION PROTOCOL (frozen before training):
- seeds 5,6,7: development/test axes reused from the selected-artifact
  measurement (contaminated by prior iteration - interpret cautiously)
- seeds 8,9,10: CONFIRMATORY - never used in any tuning decision
- unc_weight 1.0, depth 2, n_sims 8, horizon 24, paired axes,
  seed_base 5000+seed*100, rules arm as pairing integrity check
Single variable vs selected-artifact: +rescue-manifold episodes."""
import json, time, sys, random
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import draw_axes, evaluate_policy, rules_policy
from training.wm_pretrain import sample_axes
from scripts.train_cont_cache import build_cont_core
from scripts.k3loop_pricevar_confirm import train_pricevar

H = 24
REGIMES = {
    "in_distribution": EconomyConfig(),
    "shifted_tom": EconomyConfig(tom_competitors=True),
    "shifted_citizens": EconomyConfig(citizen_population=64),
    "shifted_both": EconomyConfig(tom_competitors=True,
                                  citizen_population=64),
}

def growth_brink(env):
    s = env.state
    runway = s.cash / max(s.burn, 1e-3)
    if runway < 2.5:
        return 5, [0.4, 0.2, 0, 0]
    if runway < 5:
        return 10, [0.0] * 4
    if s.revenue > s.burn * 0.4 and s.team < 14:
        return 3, [0.25, 0, 0, 0]
    if s.product_quality < 0.7:
        return 1, [0.2, 0, 0, 0]
    return 10, [0.0] * 4

def collect_rescue_pairs(n_keep, seed, cfg, horizon=H, explore_frac=0.3,
                         max_attempts=400):
    """Brink-stratified rejection sampling: keep episodes that enter
    runway < 2.5 AND attempt RAISE there. explore_frac mixes random
    actions for counterfactual contrast at the brink (what non-raise
    actions do in bleeding states - the comparison the value head
    needs)."""
    rng = random.Random(seed)
    obsf = lambda e: e.obs_features()
    env = EconomyEnv(EconomyConfig(**{**vars(cfg), "seed": seed}))
    kept, attempts = [], 0
    while len(kept) < n_keep and attempts < max_attempts:
        attempts += 1
        env.reset(axes=sample_axes(rng))
        ep_pairs, entered, raised = [], False, False
        for _ in range(horizon):
            s = env.state
            runway = s.cash / max(s.burn, 1e-3)
            if runway < 2.5:
                entered = True
            obs_t = obsf(env)
            if rng.random() < explore_frac:
                a = rng.randint(0, 9)
                p = [rng.random() * 0.8] * 4
            else:
                a, p = growth_brink(env)
            if a == 5 and runway < 2.5:
                raised = True
            _, r, done, _ = env.step(a, p)
            ep_pairs.append((obs_t, a, p, r, done, obsf(env)))
            if done:
                break
        if entered and raised:
            kept.extend(ep_pairs)
    print(f"    rescue collection seed {seed}: {len(kept)} transitions "
          f"kept over {attempts} attempts", flush=True)
    return kept

def train_rescue(core):
    train_pricevar(core)
    cfg_cit = EconomyConfig(citizen_population=64)
    cfg_both = EconomyConfig(tom_competitors=True, citizen_population=64)
    for seed, cfg, n in ((401, cfg_cit, 10), (402, cfg_cit, 10),
                         (403, cfg_both, 10), (404, cfg_both, 10),
                         (405, EconomyConfig(), 6),
                         (406, EconomyConfig(tom_competitors=True), 6)):
        core.observe_many(collect_rescue_pairs(n, seed, cfg))
    return core.consolidate(wm_epochs=80)

def main():
    t0 = time.time()
    print("training continuous+pricevar+rescue core ...", flush=True)
    core = build_cont_core()
    rec = train_rescue(core)
    print(f"  consolidated: buffer {rec['buffer_size']}, "
          f"wm loss {rec['wm_final_loss']}", flush=True)
    from training.ranker_pretrain import pretrain_ranker
    pretrain_ranker(core.ranker, list(core.buffer), epochs=3)
    core.unc_weight = 1.0
    print("  ranker consolidated; unc_weight 1.0", flush=True)

    arms = {"k3loop_rescue": lambda env: core.decide(env, n_sims=8, depth=2),
            "rules": rules_policy}
    per_seed = {}
    for seed in (5, 6, 7, 8, 9, 10):
        axes = draw_axes(3, 42 + seed)
        for reg, cfg in REGIMES.items():
            for name, pol in arms.items():
                res = evaluate_policy(f"{name}_{reg}", pol, axes, cfg=cfg,
                                      horizon=H, seed_base=5000 + seed * 100)
                per_seed.setdefault(seed, {}).setdefault(reg, {})[name] = {
                    "survival": res.survival_rate, "return": res.mean_return}
                print(f"  s{seed} {reg} {name}: surv {res.survival_rate:.2f} "
                      f"ret {res.mean_return:+.2f}", flush=True)

    agg = {}
    splits = {"dev_5_6_7": (5, 6, 7), "confirmatory_8_9_10": (8, 9, 10)}
    for split, seeds in splits.items():
        agg[split] = {}
        for reg in REGIMES:
            agg[split][reg] = {}
            for name in arms:
                survs = [per_seed[s][reg][name]["survival"] for s in seeds]
                rets = [per_seed[s][reg][name]["return"] for s in seeds]
                agg[split][reg][name] = {"survival": sum(survs) / len(survs),
                                         "return": sum(rets) / len(rets)}
        print(f"AGG {split}: {json.dumps(agg[split])}", flush=True)
    out = {"evidence_label": "[MEASURED] synthetic-local paired-seed rescue-manifold experiment",
           "protocol": "seeds 5-7 dev (prior-contaminated), seeds 8-10 confirmatory-untouched; unc_weight 1.0 depth 2",
           "per_seed": per_seed, "aggregate": agg,
           "wall_time_s": time.time() - t0}
    json.dump(out, open("data/k3loop_rescue_confirm_v1.json", "w"), indent=1)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
