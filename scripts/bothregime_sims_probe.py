"""Both-regime sims-scaling probe: is the residual failure Monte Carlo
estimation variance? [MEASURED motivation: both-regime per-cell noise
dominance in powered distributional; n_sims=8/depth=2 is a very small
sample for doubly-stochastic dynamics]. One distributional instance,
evaluated in shifted_both with n_sims 8/16/32. Monotonic improvement =
estimation variance confirmed and the repair is decision-time compute."""
import sys, json, time
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")

def main():
    import training.wm_pretrain as wm
    from env.economy import EconomyConfig
    _ocp, _ocpm = wm.collect_pairs, wm.collect_pairs_mixed
    def cp_f(*a, **k): return wm.drop_reset_transients(_ocp(*a, **k))
    def cpm_f(*a, **k): return wm.drop_reset_transients(_ocpm(*a, **k))
    import scripts.train_cont_cache as tcc
    tcc.collect_pairs = cp_f
    tcc.collect_pairs_mixed = cpm_f
    import scripts.k3loop_pricevar_confirm as pvc
    pvc.collect_pairs = cp_f
    from training.ranker_pretrain import pretrain_ranker
    from scripts.raisevar_replication import collect_raisevar
    from eval.baselines import draw_axes, evaluate_policy, rules_policy
    t0 = time.time()
    print("training distributional instance ...", flush=True)
    torch.manual_seed(6001)
    import random as _r; _r.seed(6001)
    core = tcc.build_cont_core()
    core.transition.hard_regime_routing = True
    core.transition.use_nll = True
    pvc.train_pricevar(core)
    rv = []
    for seed, cfgpop in ((401, 64), (402, 64), (403, 0)):
        cfg = EconomyConfig(citizen_population=cfgpop) if cfgpop else EconomyConfig()
        rv += collect_raisevar(8, seed=seed, cfg=cfg)
    core.observe_many(rv)
    core.consolidate(wm_epochs=80)
    pretrain_ranker(core.ranker, list(core.buffer), epochs=3)
    core.unc_weight = 1.0
    core.distributional_imagination = True
    print("trained. evaluating sims sweep in shifted_both ...", flush=True)
    cfg = EconomyConfig(tom_competitors=True, citizen_population=64)
    rows = {}
    for ns in (8, 16, 32):
        per_seed = {}
        for seed in (5, 6, 7):
            axes = draw_axes(3, 42 + seed)
            pol = lambda env: core.decide(env, n_sims=ns, depth=2)
            res = evaluate_policy(f"dist_s{ns}", pol, axes, cfg=cfg,
                                  horizon=24, seed_base=5000 + seed * 100)
            per_seed[seed] = {"survival": res.survival_rate, "return": res.mean_return}
            print(f"  sims{ns} s{seed}: surv {res.survival_rate:.2f} ret {res.mean_return:+.2f}", flush=True)
        rows[f"sims{ns}"] = {
            "survival": sum(v["survival"] for v in per_seed.values()) / 3,
            "return": sum(v["return"] for v in per_seed.values()) / 3}
    # rules reference
    rr = []
    for seed in (5, 6, 7):
        axes = draw_axes(3, 42 + seed)
        res = evaluate_policy("rules", rules_policy, axes, cfg=cfg,
                              horizon=24, seed_base=5000 + seed * 100)
        rr.append({"survival": res.survival_rate, "return": res.mean_return})
    rows["rules"] = {"survival": sum(v["survival"] for v in rr) / 3,
                     "return": sum(v["return"] for v in rr) / 3}
    for k, v in rows.items():
        print(f"AGG {k}: surv {v['survival']:.2f} ret {v['return']:+.2f}", flush=True)
    json.dump({"rows": rows, "wall_time_s": time.time() - t0},
              open("data/bothregime_sims_v1.json", "w"), indent=1)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
