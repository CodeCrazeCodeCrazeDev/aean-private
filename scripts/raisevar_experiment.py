"""RAISE-VARIED identification experiment: repair the investor-approval
function's identifiability without rescue-manifold contamination.

Defect [MEASURED]: imagination overestimates brink-raise success (imagined
cash 1.60 vs real ~0.50) because successful-manifold training data has
survivorship bias - episodes with REJECTED raises mostly die and were
filtered out, so the model only observes approved raises.

Design vs the eliminated rescue-manifold experiment: that experiment added
failure-heavy COLLAPSE context (34/75 episodes died), reintroducing the
collapse prior. This experiment adds rejection TRANSITIONS while truncating
collapse tails: episodes follow successful-manifold policy with varied
raise timing; collection truncates near death so healthy:collapse ratio
stays high but rejection outcomes (which precede death) are retained.

Stage A (cheap, decisive): fit-level probe - does imagined raise outcome
at low traction match reality after training? Stage B: decision confirm."""
import sys, json, time
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
import random
from env.economy import EconomyEnv, EconomyConfig
from training.wm_pretrain import sample_axes

RAISE = 5

def rules_plus_price_raisevar(env):
    """successful-manifold base + price variation + raise-timing variation:
    sometimes delays raising below the rules threshold, sometimes attempts
    early - spanning the investor score spectrum."""
    from eval.baselines import rules_policy
    s = env.state
    rng = getattr(env, "_rv_rng", None)
    if rng is None:
        rng = env._rv_rng = random.Random(1234)
    # random-timed raise attempts spanning all states: crisis-triggered
    # raises are anti-identified [MEASURED: runway crisis anticorrelates
    # with growth - crisis companies are stagnant (rejected), growing
    # companies never need to raise]. Random timing samples the approval
    # boundary across the traction/growth spectrum while the base policy
    # keeps episodes on the success manifold.
    if rng.random() < 0.08 and not getattr(env, "_rv_raised_this_ep", False):
        env._rv_raised_this_ep = True
        return 5, [0.3 + rng.random() * 0.5, 0, 0, 0]
    return rules_policy(env)

def collect_raisevar(n_episodes, seed, horizon=24, cfg=None, truncate_cash=0.15):
    # note: env._rv_raised_this_ep reset per episode below
    """Collect with collapse-tail truncation: stop the episode recording
    when cash falls below truncate_cash (normalized units ~ cash/5<0.15),
    keeping rejection transitions but minimal collapse dynamics."""
    rng = random.Random(seed)
    base = cfg or EconomyConfig(horizon_months=horizon)
    env = EconomyEnv(EconomyConfig(**{**vars(base), "seed": seed}))
    pairs = []
    for _ in range(n_episodes):
        env.reset(axes=sample_axes(rng))
        env._rv_rng = random.Random(rng.random())
        env._rv_raised_this_ep = False
        for _ in range(horizon):
            if env.state.cash / 5 < truncate_cash:
                break  # collapse tail truncated - rejection already recorded
            obs_t = env.obs_features()
            a, p = rules_plus_price_raisevar(env)
            _, r, done, _ = env.step(a, p)
            pairs.append((obs_t, a, p, r, done, env.obs_features()))
            if done:
                break
    return pairs

def raise_calibration_probe(core, label):
    """fit-level: imagined vs real raise outcome at low-traction states.
    Forces RAISE in brink-ish states and compares imagined cash delta
    against real env replication."""
    rng = random.Random(900)
    env = EconomyEnv(EconomyConfig(seed=900, horizon_months=24))
    rows = []
    for seed in range(8):
        env2 = EconomyEnv(EconomyConfig(seed=seed + 500, horizon_months=24))
        env2.reset(axes=sample_axes(random.Random(seed + 500)))
        # walk to a low-traction mid-episode state with WAITs
        for _ in range(8):
            env2.step(10, [0.0] * 4)
        obs = env2.obs_features()
        traction = sum(env2.customers)
        hk = getattr(core.transition, "hist_k", 0)
        if hk:
            core.transition.set_history([(10, 0.0)] * min(5, hk))
        imagined = core.transition.next_cont(obs, RAISE, [0.5, 0, 0, 0])
        real_obs = env2.obs_features()
        env2.step(RAISE, [0.5, 0, 0, 0])
        real_next = env2.obs_features()
        rows.append({
            "traction": round(float(traction), 3),
            "imagined_cash_delta": round(float(imagined[0][0] - obs[0][0]), 4),
            "real_cash_delta": round(float(real_next[0][0] - real_obs[0][0]), 4),
        })
    return {"label": label, "rows": rows}

if __name__ == "__main__":
    t0 = time.time()
    print("collecting raise-varied truncated data ...", flush=True)
    pairs = collect_raisevar(20, seed=42)
    n_raise = sum(1 for p in pairs if p[1] == RAISE)
    print(f"collected {len(pairs)} pairs, {n_raise} raise attempts", flush=True)
    json.dump({"n_pairs": len(pairs), "n_raise": n_raise,
               "evidence": "[MEASURED] raisevar collection smoke"},
              open("data/raisevar_collection_smoke.json", "w"))
    print("SMOKE DONE", flush=True)


def full_experiment():
    """train the canonical clean-stack pipeline + raisevar augmentation,
    probe raise calibration (fit), then decision confirm on seeds 5-7."""
    import training.wm_pretrain as wm
    _ocp, _ocpm = wm.collect_pairs, wm.collect_pairs_mixed
    def cp_f(*a, **k): return wm.drop_reset_transients(_ocp(*a, **k))
    def cpm_f(*a, **k): return wm.drop_reset_transients(_ocpm(*a, **k))
    import scripts.train_cont_cache as tcc
    tcc.collect_pairs = cp_f
    tcc.collect_pairs_mixed = cpm_f
    import scripts.k3loop_pricevar_confirm as pvc
    pvc.collect_pairs = cp_f
    from training.ranker_pretrain import pretrain_ranker
    from eval.baselines import draw_axes, evaluate_policy, rules_policy
    t0 = time.time()
    print("training raisevar-augmented clean-stack instance ...", flush=True)
    torch.manual_seed(1001)
    core = tcc.build_cont_core()
    pvc.train_pricevar(core)
    # the single variable: raise-varied truncated augmentation
    rv = []
    for seed, cfgpop in ((401, 64), (402, 64), (403, 0)):
        cfg = EconomyConfig(citizen_population=cfgpop) if cfgpop else EconomyConfig()
        rv += collect_raisevar(8, seed=seed, cfg=cfg)
    print(f"raisevar augmentation: {len(rv)} pairs", flush=True)
    core.observe_many(rv)
    core.consolidate(wm_epochs=80)
    pretrain_ranker(core.ranker, list(core.buffer), epochs=3)
    core.unc_weight = 1.0
    torch.save({"transition": core.transition.state_dict(),
                "ranker": core.ranker.state_dict()},
               "data/raisevar_core_weights.pt")
    print("instance ready (weights cached); raise calibration probe:", flush=True)
    probe = raise_calibration_probe(core, "raisevar_augmented")
    for row in probe["rows"]:
        print(f"  traction {row['traction']}: imagined dcash {row['imagined_cash_delta']:+.4f} "
              f"real dcash {row['real_cash_delta']:+.4f}", flush=True)
    H = 24
    REGIMES = {
        "in_distribution": EconomyConfig(),
        "shifted_tom": EconomyConfig(tom_competitors=True),
        "shifted_citizens": EconomyConfig(citizen_population=64),
        "shifted_both": EconomyConfig(tom_competitors=True, citizen_population=64),
    }
    arms = {"k3loop_raisevar": lambda env: core.decide(env, n_sims=8, depth=2),
            "rules": rules_policy}
    per_seed = {}
    for seed in (5, 6, 7):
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
    for reg in REGIMES:
        agg[reg] = {}
        for name in arms:
            survs = [per_seed[s][reg][name]["survival"] for s in (5, 6, 7)]
            rets = [per_seed[s][reg][name]["return"] for s in (5, 6, 7)]
            agg[reg][name] = {"survival": sum(survs) / len(survs),
                              "return": sum(rets) / len(rets)}
    for reg in REGIMES:
        print(f"AGG {reg}: {agg[reg]}", flush=True)
    out = {"evidence_label": "[MEASURED] raisevar identification experiment - single variable vs cleanstack",
           "probe": probe, "per_seed": per_seed, "aggregate": agg,
           "wall_time_s": time.time() - t0}
    json.dump(out, open("data/raisevar_experiment_v1.json", "w"), indent=1)
    print("DONE", flush=True)


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "full":
    full_experiment()
