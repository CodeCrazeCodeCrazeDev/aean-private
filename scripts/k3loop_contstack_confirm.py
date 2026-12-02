"""POWERED confirm: CONTINUOUS-SUBSTRATE K3Loop (RankerCont + continuous
recursion) vs rules, paired on identical axes to all prior confirms.

PREREGISTERED single variable vs fullbal token run: the substrate
precision. Same seeds 2,3,4,5, same axes, same horizon/sims/depth,
same training data recipe (continuous obs throughout).

Criteria (frozen):
  non_inferior: k3loop >= rules - 0.1 survival in ALL four regimes
  strict_win:   k3loop > rules + 0.1 survival in at least one regime
  superior:     both
  return_superior: non-inferior everywhere + strict win on mean return
"""
import json, time, sys
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from env.economy import EconomyConfig
from eval.baselines import draw_axes, evaluate_policy, rules_policy
from scripts.train_cont_cache import build_cont_core, train_cont

H = 24
REGIMES = {
    "in_distribution": EconomyConfig(),
    "shifted_tom": EconomyConfig(tom_competitors=True),
    "shifted_citizens": EconomyConfig(citizen_population=64),
    "shifted_both": EconomyConfig(tom_competitors=True,
                                  citizen_population=64),
}

def main():
    t0 = time.time()
    print("training continuous core ...", flush=True)
    core = build_cont_core()
    rec = train_cont(core)
    print(f"  consolidated: buffer {rec['buffer_size']}, "
          f"wm loss {rec['wm_final_loss']}", flush=True)

    def unified_pol(env):
        return core.decide(env, n_sims=8, depth=2)

    arms = {"k3loop": unified_pol, "rules": rules_policy}
    table = {}
    per_seed = {}
    for seed in (2, 3, 4, 5):
        axes = draw_axes(3, 42 + seed)
        for reg, cfg in REGIMES.items():
            for name, pol in arms.items():
                res = evaluate_policy(f"{name}_{reg}", pol, axes, cfg=cfg,
                                      horizon=H, seed_base=5000 + seed * 100)
                table.setdefault(reg, {})[name] = res
                per_seed.setdefault(seed, {}).setdefault(reg, {})[name] = {
                    "survival": res.survival_rate,
                    "return": res.mean_return}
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
        "config_note": "CONTINUOUS-SUBSTRATE K3Loop: RankerCont + continuous recursion (no quantization anywhere); paired-identical axes to fullbal token run (seed_base 5000+seed*100, corrected after v1 protocol violation) - single variable is substrate precision",
        "unified_non_inferior": ni,
        "unified_strict_win": sw,
        "unified_superior": ni and sw,
        "return_superior": rni and rsw,
        "aggregate": agg,
        "fresh_seed_replication": "seeds 2,3,4,5 - disjoint from training, 4-seed power, identical axes to fullbal token confirm",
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
    json.dump(out, open("data/k3loop_contstack_4seed_v1.json", "w"), indent=1)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
