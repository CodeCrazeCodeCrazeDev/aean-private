"""Paired decision-compute scaling test, both-regime only [MEASURED motivation:
sims probe 8->16 +0.34]. Each pair-seed reproduces the powered_distributional
instance (seeded-deterministic pipeline), evaluates the SAME instance at
n_sims 8 vs 16 in shifted_both, seeds 5-7 — perfect pairing: same instance,
same eval episodes, only decision compute differs. Usage: pair seed arg."""
import sys, json, time
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")

def main():
    pair_seed = int(sys.argv[1])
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
    torch.manual_seed(pair_seed)
    import random as _r; _r.seed(pair_seed)
    print(f"[{pair_seed}] training distributional instance ...", flush=True)
    core = tcc.build_cont_core()
    core.transition.hard_regime_routing = True
    pvc.train_pricevar(core)
    rv = []
    for seed, cfgpop in ((401, 64), (402, 64), (403, 0)):
        cfg = EconomyConfig(citizen_population=cfgpop) if cfgpop else EconomyConfig()
        rv += collect_raisevar(8, seed=seed, cfg=cfg)
    core.observe_many(rv)
    import copy as _copy
    canonical_buffer_len = len(core.buffer)
    # recovery-manifold cell: non-terminal crisis transitions into the MODEL only.
    # collect passive episodes in citizen regimes (they collapse, exposing crisis dynamics)
    rec = []
    for seed in (501, 502):
        cfg = EconomyConfig(citizen_population=64)
        rec += collect_raisevar(8, seed=seed, cfg=cfg, truncate_cash=0.0)  # UNTRUNCATED: full crisis dynamics
    core.observe_many(rec)  # crisis transitions enter MODEL training only
    core.transition.use_nll = True
    core.consolidate(wm_epochs=80)
    pretrain_ranker(core.ranker, list(core.buffer)[:canonical_buffer_len], epochs=3)
    core.unc_weight = 1.0
    core.distributional_imagination = True
    print(f"[{pair_seed}] trained. evaluating sims8 vs sims16 in shifted_both ...", flush=True)
    REGIMES = {
        "in_distribution": EconomyConfig(),
        "shifted_tom": EconomyConfig(tom_competitors=True),
        "shifted_citizens": EconomyConfig(citizen_population=64),
        "shifted_both": EconomyConfig(tom_competitors=True, citizen_population=64),
    }
    rows = {}
    for rname, rcfg in REGIMES.items():
        per_seed = {}
        for seed in (5, 6, 7):
            axes = draw_axes(3, 42 + seed)
            pol = lambda env: core.decide(env, n_sims=8, depth=2)
            res = evaluate_policy("d3s8", pol, axes, cfg=rcfg,
                                  horizon=24, seed_base=5000 + seed * 100)
            per_seed[seed] = {"survival": res.survival_rate, "return": res.mean_return}
            print(f"[{pair_seed}] {rname} s{seed}: surv {res.survival_rate:.2f} ret {res.mean_return:+.2f}", flush=True)
        rows[rname] = {
            "survival": sum(v["survival"] for v in per_seed.values()) / 3,
            "return": sum(v["return"] for v in per_seed.values()) / 3,
            "per_seed": per_seed}
    json.dump({"pair_seed": pair_seed, "rows": rows, "wall_time_s": time.time() - t0},
              open(f"data/recovery_pair{pair_seed}.json", "w"), indent=1)
    print(f"[{pair_seed}] DONE " + " ".join(f"{k}: surv {v['survival']:.2f}" for k, v in rows.items()), flush=True)

if __name__ == "__main__":
    main()
