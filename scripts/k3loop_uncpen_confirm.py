"""POWERED confirm: CONTINUOUS-SUBSTRATE K3Loop + elasticity-identification
repair (price-varied successful-manifold data) vs rules, paired axes.

PREREGISTERED: identical protocol to k3loop_contstack_confirm (itself
pairing-corrected) - same seeds 2,3,4,5, axes, horizon/sims/depth,
seed_base 5000+seed*100. Single variable vs contstack: +40 price-varied
successful-manifold episodes in training data.

Criteria frozen as before."""
import json, time, sys
import random
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from env.economy import EconomyConfig
from eval.baselines import draw_axes, evaluate_policy, rules_policy
from training.wm_pretrain import collect_pairs
from scripts.train_cont_cache import build_cont_core, train_cont

H = 24
REGIMES = {
    "in_distribution": EconomyConfig(),
    "shifted_tom": EconomyConfig(tom_competitors=True),
    "shifted_citizens": EconomyConfig(citizen_population=64),
    "shifted_both": EconomyConfig(tom_competitors=True,
                                  citizen_population=64),
}

def rules_plus_price(env):
    if random.random() < 0.35:
        return 0, [random.choice([0.15, 0.3, 0.5]), 0, 0, 0]
    return rules_policy(env)

def train_pricevar(core):
    train_cont(core)
    cfg_cit = EconomyConfig(citizen_population=64)
    cfg_both = EconomyConfig(tom_competitors=True, citizen_population=64)
    cfg_tom = EconomyConfig(tom_competitors=True)
    obsf = lambda env: env.obs_features()
    for seed, cfg in ((301, cfg_cit), (302, cfg_cit), (303, cfg_both),
                      (304, EconomyConfig()), (305, cfg_tom)):
        core.observe_many(collect_pairs(8, seed=seed, horizon=H, cfg=cfg,
                                        explore_frac=0.3,
                                        policy_fn=rules_plus_price, obs_fn=obsf))
    return core.consolidate(wm_epochs=80)

def main():
    t0 = time.time()
    print("training continuous+pricevar core ...", flush=True)
    core = build_cont_core()
    rec = train_pricevar(core)
    print(f"  consolidated: buffer {rec['buffer_size']}, "
          f"wm loss {rec['wm_final_loss']}", flush=True)
    # ranker-staleness repair [MEASURED root cause]: the ranker's
    # reward/value/prior heads drive every PUCT decision but were only
    # pretrained on 8 collapse-dominated exploration episodes - the
    # evaluation model never saw a healthy company, so patient investment
    # was unvalued and degenerate exploits dominated. Retrain on the
    # full manifold buffer (behavioral probe: PRICE-degenerate deaths
    # become BUILD-led survival)
    from training.ranker_pretrain import pretrain_ranker
    pretrain_ranker(core.ranker, list(core.buffer), epochs=3)
    print("  ranker consolidated on full buffer", flush=True)

    core.unc_weight = 1.0
    def unified_pol(env):
        return core.decide(env, n_sims=8, depth=2)

    arms = {"k3loop": unified_pol, "rules": rules_policy}
    per_seed = {}
    for seed in (2, 3, 4, 5):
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
            survs = [per_seed[s][reg][name]["survival"] for s in (2, 3, 4, 5)]
            rets = [per_seed[s][reg][name]["return"] for s in (2, 3, 4, 5)]
            agg[reg][name] = {"survival": sum(survs) / len(survs),
                              "return": sum(rets) / len(rets)}
    for reg in REGIMES:
        print(f"AGG {reg}: {agg[reg]}", flush=True)

    def noninf(reg):
        return agg[reg]["k3loop"]["survival"] >= agg[reg]["rules"]["survival"] - 0.1
    def strict(reg):
        return agg[reg]["k3loop"]["survival"] > agg[reg]["rules"]["survival"] + 0.1
    ni = all(noninf(r) for r in REGIMES)
    sw = any(strict(r) for r in REGIMES)
    rni = all(agg[r]["k3loop"]["return"] >= agg[r]["rules"]["return"] - 0.1
              for r in REGIMES)
    rsw = any(agg[r]["k3loop"]["return"] > agg[r]["rules"]["return"] + 0.1
              for r in REGIMES)
    verdict = {
        "config_note": "UNCERTAINTY-PENALIZED search (unc_weight=1.0, untuned principled default) over continuous+elasticity+ranker-consolidated stack; single decision-time variable vs rankerret 4-seed run; mechanistic target: exploitation = trusting imagination where least accurate",
        "unified_non_inferior": ni,
        "unified_strict_win": sw,
        "unified_superior": ni and sw,
        "return_superior": rni and rsw,
        "aggregate": agg,
        "fresh_seed_replication": "seeds 2,3,4,5 - disjoint from training, 4-seed power",
        "structural_unification": {
            "regime_detection_at_decision_time": False,
            "routing": False,
            "one_world_model_all_regimes": True,
            "one_decision_path": True},
        "power_note": "4 seeds x 3 episodes, horizon 24, sims 8 depth 2"}
    print("VERDICT:", json.dumps(verdict), flush=True)
    out = {"evidence_label": "[MEASURED] synthetic-local paired-seed evaluation",
           "per_seed": per_seed, "verdict": verdict,
           "wall_time_s": time.time() - t0}
    json.dump(out, open("data/k3loop_uncpen_4seed_v1.json", "w"), indent=1)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
