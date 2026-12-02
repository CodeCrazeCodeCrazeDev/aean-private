"""VALIDATE-SELECT-TEST protocol measurement [MEASURED-pending]: the
deployment-honest architecture qualification the replication verdict demands.

Motivation [MEASURED]: instance variance dominates hostile-world performance
(original raisevar instance strong everywhere; replication instance weak on
hostile s6). Post-hoc n=2 evidence suggested validation ranking predicts
test ranking. This experiment measures formally, with fresh disjoint seeds
never used in any campaign decision:

  Phase 1: train 3 independent instances (seeds 3001/3002/3003), identical
           canonical raisevar-augmented clean-stack pipeline, weights saved.
  Phase 2: VALIDATION - evaluate all instances + rules on seeds {8, 9}
           across 4 regimes.
  Phase 3: SELECT - pick instance by validation mean survival (tie-break:
           mean return).
  Phase 4: TEST - evaluate the selected instance + rules on disjoint seeds
           {10, 11, 12}.

The test measurement is the honest deployment claim: what an operator gets
by training instances, selecting on validation, deploying selected.
Also reports the validation->test ranking correlation across instances
(does selection carry signal at all?) and per-instance test performance
for the full instance-variance distribution."""
import sys, json, time
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")

def train_instance(train_seed):
    """one canonical raisevar-augmented clean-stack instance; returns core."""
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
    torch.manual_seed(train_seed)
    core = tcc.build_cont_core()
    pvc.train_pricevar(core)
    rv = []
    for seed, cfgpop in ((401, 64), (402, 64), (403, 0)):
        cfg = EconomyConfig(citizen_population=cfgpop) if cfgpop else EconomyConfig()
        rv += collect_raisevar(8, seed=seed, cfg=cfg)
    core.observe_many(rv)
    core.consolidate(wm_epochs=80)
    pretrain_ranker(core.ranker, list(core.buffer), epochs=3)
    core.unc_weight = 1.0
    torch.save({"transition": core.transition.state_dict(),
                "ranker": core.ranker.state_dict()},
               f"data/vst_instance_{train_seed}_weights.pt")
    return core

def eval_instance(core, label, seeds, regimes, rules_policy, evaluate_policy, draw_axes, H=24):
    per_seed = {}
    for seed in seeds:
        axes = draw_axes(3, 42 + seed)
        for reg, cfg in regimes.items():
            for name, pol in ((label, lambda env: core.decide(env, n_sims=8, depth=2)),
                              ("rules", rules_policy)):
                res = evaluate_policy(f"{name}_{reg}", pol, axes, cfg=cfg,
                                      horizon=H, seed_base=5000 + seed * 100)
                per_seed.setdefault(str(seed), {}).setdefault(reg, {})[name] = {
                    "survival": res.survival_rate, "return": res.mean_return}
                print(f"  s{seed} {reg} {name}: surv {res.survival_rate:.2f} "
                      f"ret {res.mean_return:+.2f}", flush=True)
    return per_seed

def aggregate(per_seed, seeds, regimes, names):
    agg = {}
    for reg in regimes:
        agg[reg] = {}
        for name in names:
            vals = [per_seed[str(s)][reg][name] for s in seeds]
            agg[reg][name] = {
                "survival": sum(v["survival"] for v in vals) / len(vals),
                "return": sum(v["return"] for v in vals) / len(vals)}
    return agg

def main():
    from env.economy import EconomyConfig
    from eval.baselines import draw_axes, evaluate_policy, rules_policy
    t0 = time.time()
    REGIMES = {
        "in_distribution": EconomyConfig(),
        "shifted_tom": EconomyConfig(tom_competitors=True),
        "shifted_citizens": EconomyConfig(citizen_population=64),
        "shifted_both": EconomyConfig(tom_competitors=True, citizen_population=64),
    }
    VAL_SEEDS, TEST_SEEDS = [8, 9], [10, 11, 12]
    INSTANCE_SEEDS = [3001, 3002, 3003]
    out = {"evidence_label": "[MEASURED] validate-select-test protocol, fresh disjoint seeds",
           "val_seeds": VAL_SEEDS, "test_seeds": TEST_SEEDS,
           "instance_seeds": INSTANCE_SEEDS, "instances": {}}
    cores = {}
    # phase 1+2: train each instance, validate it, keep weights on disk
    for tseed in INSTANCE_SEEDS:
        print(f"=== training instance {tseed} ===", flush=True)
        core = train_instance(tseed)
        print(f"=== validating instance {tseed} ===", flush=True)
        label = f"inst{tseed}"
        per_seed = eval_instance(core, label, VAL_SEEDS, REGIMES,
                                 rules_policy, evaluate_policy, draw_axes)
        agg = aggregate(per_seed, VAL_SEEDS, REGIMES, [label, "rules"])
        mean_surv = sum(agg[r][label]["survival"] for r in REGIMES) / len(REGIMES)
        mean_ret = sum(agg[r][label]["return"] for r in REGIMES) / len(REGIMES)
        out["instances"][label] = {"train_seed": tseed, "val_per_seed": per_seed,
                                   "val_aggregate": agg, "val_mean_survival": mean_surv,
                                   "val_mean_return": mean_ret}
        print(f"=== instance {tseed} validation: mean surv {mean_surv:.3f} "
              f"mean ret {mean_ret:+.3f} ===", flush=True)
        json.dump(out, open("data/validate_select_test_v1.json", "w"), indent=1)
        cores[tseed] = core  # small models; kept for the test phase
    # phase 3: select
    sel = max(out["instances"].values(),
              key=lambda d: (d["val_mean_survival"], d["val_mean_return"]))
    sel_label = f"inst{sel['train_seed']}"
    out["selected"] = sel_label
    print(f"=== SELECTED: {sel_label} ===", flush=True)
    # phase 4: test all instances on disjoint seeds (selected one is the
    # deployment claim; others measure validation->test ranking signal)
    for tseed in INSTANCE_SEEDS:
        label = f"inst{tseed}"
        core = cores[tseed]
        per_seed = eval_instance(core, label, TEST_SEEDS, REGIMES,
                                 rules_policy, evaluate_policy, draw_axes)
        agg = aggregate(per_seed, TEST_SEEDS, REGIMES, [label, "rules"])
        out["instances"][label]["test_per_seed"] = per_seed
        out["instances"][label]["test_aggregate"] = agg
        mean_surv = sum(agg[r][label]["survival"] for r in REGIMES) / len(REGIMES)
        mean_ret = sum(agg[r][label]["return"] for r in REGIMES) / len(REGIMES)
        out["instances"][label]["test_mean_survival"] = mean_surv
        out["instances"][label]["test_mean_return"] = mean_ret
        print(f"=== instance {tseed} TEST: mean surv {mean_surv:.3f} "
              f"mean ret {mean_ret:+.3f} ===", flush=True)
        json.dump(out, open("data/validate_select_test_v1.json", "w"), indent=1)
    out["wall_time_s"] = time.time() - t0
    json.dump(out, open("data/validate_select_test_v1.json", "w"), indent=1)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
