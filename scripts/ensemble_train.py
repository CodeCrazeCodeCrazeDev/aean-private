"""Instance-variance / ensemble experiment worker [MEASURED motivation:
instance-quality variance dominates outcomes more than any architectural
intervention]. Trains one canonical distributional instance per seed, saves
checkpoint, measures held-out citizen fit, evaluates individual in slow
regimes. Usage: seed arg."""
import sys, json, time
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")

def main():
    seed = int(sys.argv[1])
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
    torch.manual_seed(seed)
    import random as _r; _r.seed(seed)
    print(f"[{seed}] training ...", flush=True)
    core = tcc.build_cont_core()
    core.transition.hard_regime_routing = True
    pvc.train_pricevar(core)
    rv = []
    for s, cfgpop in ((401, 64), (402, 64), (403, 0)):
        cfg = EconomyConfig(citizen_population=cfgpop) if cfgpop else EconomyConfig()
        rv += collect_raisevar(8, seed=s, cfg=cfg)
    core.observe_many(rv)
    core.transition.use_nll = True
    core.consolidate(wm_epochs=80)
    pretrain_ranker(core.ranker, list(core.buffer), epochs=3)
    core.unc_weight = 1.0
    core.distributional_imagination = True
    torch.save(core, f"data/ens_core_{seed}.pt")
    print(f"[{seed}] checkpoint saved. measuring held-out citizen fit ...", flush=True)
    # held-out citizen fit: fresh episodes the model never trained on
    ho = collect_raisevar(4, seed=701, cfg=EconomyConfig(citizen_population=64))
    se, n = 0.0, 0
    for (o, a, p, r, dn, nx) in ho[:200]:
        try:
            with torch.no_grad():
                pred = core.transition.next_cont(o, a, p if p else [0.0] * 4)
                diff = (pred - nx).float()
                se += float((diff ** 2).mean()); n += 1
        except Exception:
            pass
    fit = se / max(n, 1)
    print(f"[{seed}] citizen fit {fit:.5f} (n={n}). evaluating ...", flush=True)
    rows = {"citizen_fit": fit}
    for rname, rcfg in (("shifted_citizens", EconomyConfig(citizen_population=64)),
                        ("shifted_both", EconomyConfig(tom_competitors=True, citizen_population=64))):
        per_seed = {}
        for es in (5, 6, 7):
            axes = draw_axes(3, 42 + es)
            pol = lambda env: core.decide(env, n_sims=8, depth=2)
            res = evaluate_policy("ind", pol, axes, cfg=rcfg,
                                  horizon=24, seed_base=5000 + es * 100)
            per_seed[es] = {"survival": res.survival_rate, "return": res.mean_return}
            print(f"[{seed}] {rname} s{es}: surv {res.survival_rate:.2f} ret {res.mean_return:+.2f}", flush=True)
        rows[rname] = {"survival": sum(v["survival"] for v in per_seed.values()) / 3,
                       "return": sum(v["return"] for v in per_seed.values()) / 3,
                       "per_seed": per_seed}
    json.dump({"seed": seed, "rows": rows, "wall_time_s": time.time() - t0},
              open(f"data/ens_ind_{seed}.json", "w"), indent=1)
    print(f"[{seed}] DONE " + " ".join(f"{k}: {v['survival']:.2f}" for k, v in rows.items() if k.startswith("shifted")), flush=True)

if __name__ == "__main__":
    main()
