"""Decision-level confirm for the pairwise-ordering ranker repair: the
canonical gate after head-level promotion [MEASURED ranker-ordering-v1].

Single variable: pretrain_ranker_pairwise (with counterfactual pairs)
vs canonical pretrain_ranker, identical everything else. Paired seeds 5-7
across the four regimes, rules baseline. Preregistered: adopt iff survival
non-inferior in every regime and mean return superior in aggregate."""
import sys, json, time
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")

def main():
    import training.wm_pretrain as wm
    from env.economy import EconomyConfig
    from training.wm_pretrain import collect_cf_pairs
    _ocp, _ocpm = wm.collect_pairs, wm.collect_pairs_mixed
    def cp_f(*a, **k): return wm.drop_reset_transients(_ocp(*a, **k))
    def cpm_f(*a, **k): return wm.drop_reset_transients(_ocpm(*a, **k))
    import scripts.train_cont_cache as tcc
    tcc.collect_pairs = cp_f
    tcc.collect_pairs_mixed = cpm_f
    import scripts.k3loop_pricevar_confirm as pvc
    pvc.collect_pairs = cp_f
    from training.ranker_pretrain import pretrain_ranker, pretrain_ranker_pairwise
    from scripts.raisevar_replication import collect_raisevar
    from eval.baselines import draw_axes, evaluate_policy, rules_policy
    t0 = time.time()
    print("training pairwise-ranker instance ...", flush=True)
    torch.manual_seed(4001)
    core = tcc.build_cont_core()
    pvc.train_pricevar(core)
    rv = []
    for seed, cfgpop in ((401, 64), (402, 64), (403, 0)):
        cfg = EconomyConfig(citizen_population=cfgpop) if cfgpop else EconomyConfig()
        rv += collect_raisevar(8, seed=seed, cfg=cfg)
    core.observe_many(rv)
    core.consolidate(wm_epochs=80)
    # the single variable: pairwise cf supervision for the ranker
    obsf = lambda env: env.obs_features()
    pairs, cf = collect_cf_pairs(10, seed=601, horizon=24, explore_frac=0.5, n_alt=2,
                                 obs_fn=obsf)
    print(f"cf pairs: {len(cf)}; training ranker pairwise ...", flush=True)
    pretrain_ranker_pairwise(core.ranker, list(core.buffer), cf, epochs=3)
    core.unc_weight = 1.0
    torch.save({"transition": core.transition.state_dict(),
                "ranker": core.ranker.state_dict()}, "data/pairwise_core_weights.pt")
    H = 24
    REGIMES = {
        "in_distribution": EconomyConfig(),
        "shifted_tom": EconomyConfig(tom_competitors=True),
        "shifted_citizens": EconomyConfig(citizen_population=64),
        "shifted_both": EconomyConfig(tom_competitors=True, citizen_population=64),
    }
    arms = {"k3loop_pairwise": lambda env: core.decide(env, n_sims=8, depth=2),
            "rules": rules_policy}
    per_seed = {}
    for seed in (5, 6, 7):
        axes = draw_axes(3, 42 + seed)
        for reg, cfg in REGIMES.items():
            for name, pol in arms.items():
                res = evaluate_policy(f"{name}_{reg}", pol, axes, cfg=cfg,
                                      horizon=H, seed_base=5000 + seed * 100)
                per_seed.setdefault(str(seed), {}).setdefault(reg, {})[name] = {
                    "survival": res.survival_rate, "return": res.mean_return}
                print(f"  s{seed} {reg} {name}: surv {res.survival_rate:.2f} "
                      f"ret {res.mean_return:+.2f}", flush=True)
    agg = {}
    for reg in REGIMES:
        agg[reg] = {}
        for name in arms:
            vals = [per_seed[str(s)][reg][name] for s in (5, 6, 7)]
            agg[reg][name] = {
                "survival": sum(v["survival"] for v in vals) / len(vals),
                "return": sum(v["return"] for v in vals) / len(vals)}
    for reg in REGIMES:
        print(f"AGG {reg}: {agg[reg]}", flush=True)
    out = {"evidence_label": "[MEASURED] pairwise-ranker decision confirm - single variable vs raisevar cleanstack",
           "per_seed": per_seed, "aggregate": agg, "wall_time_s": time.time() - t0}
    json.dump(out, open("data/pairwise_confirm_v1.json", "w"), indent=1)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
