"""POWERED DISTRIBUTIONAL CONFIRM - the last unfalsified mechanism: sampled
stochastic imagination vs certainty-equivalent mean rollouts. Pre-registered:
PROMOTE iff distributional beats paired control in citizens+both survival
aggregate and >= 2/3 pairs, fast regimes not sacrificed. Adapted from; original:: paired-init test of the post-routing data repair.
Fit-level: routed+3x citizen data reaches 0.0095 (past ceiling) with base
improving [MEASURED postrouting]. Decision-level is the qualification gate.
Both arms hard-routed, paired seeds, eval 5-7 x 4 regimes. ~45min autonomous.
Original protocol note:
Instance variance dominates single-instance experiments [MEASURED: replication
spread citizens 0.78-0.89 identical worlds]. Paired-init design: each arm pair
shares manual_seed (same init, same data order) so comparison variance reflects
the intervention direct effect. 3 replication pairs x 2 arms (routing on/off),
eval seeds 5-7 x 4 regimes. Incremental JSON writes. Est ~5-6h autonomous."""
import sys, json, time
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")

def train_one(train_seed, hard):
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
    import random as _r; _r.seed(train_seed)  # deterministic data collection [REPO: wm_pretrain uses global random]
    core = tcc.build_cont_core()
    core.transition.hard_regime_routing = True  # both arms routed
    pvc.train_pricevar(core)
    rv = []
    cfgs = [(401, 64, False), (402, 64, False), (403, 0, False)]
    for seed, cfgpop, tom in cfgs:
        cfg = EconomyConfig(citizen_population=cfgpop, tom_competitors=tom) if cfgpop else EconomyConfig()
        rv += collect_raisevar(8, seed=seed, cfg=cfg)
    core.observe_many(rv)
    if hard:  # distributional arm: NLL training + sampled imagination
        core.transition.use_nll = True
    core.consolidate(wm_epochs=80)
    pretrain_ranker(core.ranker, list(core.buffer), epochs=3)
    core.unc_weight = 1.0
    if hard:
        core.distributional_imagination = True
    return core

def eval_core(core, label):
    from env.economy import EconomyConfig
    from eval.baselines import draw_axes, evaluate_policy, rules_policy
    REGIMES = {
        "in_distribution": EconomyConfig(),
        "shifted_tom": EconomyConfig(tom_competitors=True),
        "shifted_citizens": EconomyConfig(citizen_population=64),
        "shifted_both": EconomyConfig(tom_competitors=True, citizen_population=64),
    }
    per_seed = {}
    for seed in (5, 6, 7):
        axes = draw_axes(3, 42 + seed)
        for reg, cfg in REGIMES.items():
            pol = lambda env: core.decide(env, n_sims=8, depth=2)
            res = evaluate_policy(f"{label}_{reg}", pol, axes, cfg=cfg,
                                  horizon=24, seed_base=5000 + seed * 100)
            per_seed.setdefault(str(seed), {}).setdefault(reg, {})[label] = {
                "survival": res.survival_rate, "return": res.mean_return}
    return per_seed

def merge(dst, src):
    for s, regs in src.items():
        for reg, arms in regs.items():
            dst.setdefault(s, {}).setdefault(reg, {}).update(arms)

def main():
    import json, time
    from eval.baselines import draw_axes, evaluate_policy, rules_policy
    from env.economy import EconomyConfig
    t0 = time.time()
    REGIMES = {
        "in_distribution": EconomyConfig(),
        "shifted_tom": EconomyConfig(tom_competitors=True),
        "shifted_citizens": EconomyConfig(citizen_population=64),
        "shifted_both": EconomyConfig(tom_competitors=True, citizen_population=64),
    }
    out = {"evidence_label": "[MEASURED] powered paired-init protocol: hard-routing both-augmentation single variable, 3 replication pairs",
           "pairs": {}}
    # rules baselines once (shared across arms - paired worlds)
    rules_seed = {}
    for seed in (5, 6, 7):
        axes = draw_axes(3, 42 + seed)
        for reg, cfg in REGIMES.items():
            res = evaluate_policy(f"rules_{reg}", rules_policy, axes, cfg=cfg,
                                  horizon=24, seed_base=5000 + seed * 100)
            rules_seed.setdefault(str(seed), {}).setdefault(reg, {})["rules"] = {
                "survival": res.survival_rate, "return": res.mean_return}
    for pair_seed in (5001, 5002, 5003):
        print(f"=== pair {pair_seed} ===", flush=True)
        pair_data = {"seeds": {}}
        for hard, arm in ((False, "hard"), (True, "distributional")):
            print(f"  training {arm} (seed {pair_seed}) ...", flush=True)
            core = train_one(pair_seed, hard)
            print(f"  evaluating {arm} ...", flush=True)
            res = eval_core(core, arm)
            merge(pair_data["seeds"], res)
            del core
        merge(pair_data["seeds"], rules_seed)
        out["pairs"][str(pair_seed)] = pair_data
        # incremental aggregate across pairs so far
        agg = {}
        for reg in REGIMES:
            agg[reg] = {}
            for arm in ("hard", "hard_distributional", "rules"):
                vals = []
                for pdat in out["pairs"].values():
                    for s in ("5", "6", "7"):
                        vals.append(pdat["seeds"][s][reg][arm])
                agg[reg][arm] = {
                    "survival": sum(v["survival"] for v in vals) / len(vals),
                    "return": sum(v["return"] for v in vals) / len(vals)}
        out["aggregate_so_far"] = agg
        out["wall_time_s"] = time.time() - t0
        json.dump(out, open("data/powered_distributional_v1.json", "w"), indent=1)
        print(f"=== pair {pair_seed} complete; incremental agg: "
              + "; ".join(f"{r}: distributional {agg[r]['hard_distributional']['survival']:.2f} hard {agg[r]['hard']['survival']:.2f} rules {agg[r]['rules']['survival']:.2f}" for r in REGIMES)
              + " ===", flush=True)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
