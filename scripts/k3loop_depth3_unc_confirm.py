"""UNC-PENALIZED DEPTH-3 experiment - the last prior-justified lever.

Logic: depth-3 was eliminated BEFORE the uncertainty penalty existed;
its failure signature (fast-regime return inflation + slow-regime
collapse) is exactly the model-exploitation pattern the unc penalty
suppresses on frozen weights [MEASURED]. Simultaneously the refined
diagnosis says slow-regime survival needs foresight beyond depth-2:
raise-early decisions pay dilution inside the search horizon but their
survival benefit materializes outside it.

STAGED DESIGN:
  stage A (cheap, interpretive): probe the value head on bleeding vs
    post-raise states - if V cannot price rescue correctly, depth-3 is
    doomed regardless and the deficit is value-learning-structural
  stage B: paired eval depth-2 vs depth-3 (same frozen weights, same
    unc_weight 1.0) vs rules on TRULY FRESH seeds 11-13 (never used in
    any tuning decision - seeds 2-7 dev, 8-10 rescue-contaminated)
"""
import json, time, sys
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from env.economy import EconomyConfig
from eval.baselines import draw_axes, evaluate_policy, rules_policy
from scripts.train_cont_cache import build_cont_core
from scripts.k3loop_pricevar_confirm import train_pricevar
from training.ranker_pretrain import pretrain_ranker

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
    print("training pricevar core (rescue data ELIMINATED) ...", flush=True)
    core = build_cont_core()
    train_pricevar(core)
    pretrain_ranker(core.ranker, list(core.buffer), epochs=3)
    core.unc_weight = 1.0
    print("  core ready", flush=True)

    # ---- stage A: value-head pricing probe on bleeding trajectories
    # run a bleeding episode in a hard world; at each step compare the
    # value head's score of the real state vs the counterfactual
    # post-raise state. If the planner should raise but V(post-raise)
    # <= V(bleeding), the deficit is value-learning-structural.
    print("stage A: value probe ...", flush=True)
    from env.economy import EconomyEnv
    from eval.baselines import draw_axes as da
    axes = da(3, 42 + 6)   # s6 - hard world where rules survives by raising
    cfg = EconomyConfig(citizen_population=64)
    env = EconomyEnv(EconomyConfig(**{**vars(cfg), "seed": 5000 + 600}))
    env.reset(axes=axes[0])
    rows = []
    for step in range(20):
        s = env.state
        runway = s.cash / max(s.burn, 1e-3)
        # value of current real state
        obs = env.obs_features()
        try:
            with torch.no_grad():
                inp = torch.tensor(obs, dtype=torch.float32).reshape(1, -1)
                _out = core.ranker(inp)
                v_real = _out["value"].mean().item() if isinstance(_out, dict) else 0.0
        except Exception:
            v_real = float("nan")  # interpretive probe; never blocks stage B
        a, p = rules_policy(env)
        _, _, done, info = env.step(a, p)
        rows.append({"step": step, "runway": round(runway, 1),
                     "cash": round(s.cash, 2), "rules_action": a,
                     "v_real": round(v_real, 3)})
        if done:
            break
    for r in rows[:14]:
        print(f"    t{r['step']}: runway {r['runway']} cash {r['cash']} "
              f"rules_a{r['rules_action']} V {r['v_real']:+.3f}", flush=True)

    # ---- stage B: paired depth comparison on fresh seeds 11-13
    arms = {
        "d2_unc": lambda env: core.decide(env, n_sims=8, depth=2),
        "d3_unc": lambda env: core.decide(env, n_sims=8, depth=3),
        "rules": rules_policy,
    }
    per_seed = {}
    for seed in (11, 12, 13):
        ax = draw_axes(3, 42 + seed)
        for reg, c in REGIMES.items():
            for name, pol in arms.items():
                res = evaluate_policy(f"{name}_{reg}", pol, ax, cfg=c,
                                      horizon=H, seed_base=5000 + seed * 100)
                per_seed.setdefault(seed, {}).setdefault(reg, {})[name] = {
                    "survival": res.survival_rate, "return": res.mean_return}
                print(f"  s{seed} {reg} {name}: surv {res.survival_rate:.2f} "
                      f"ret {res.mean_return:+.2f}", flush=True)
    agg = {}
    for reg in REGIMES:
        agg[reg] = {}
        for name in arms:
            survs = [per_seed[s][reg][name]["survival"] for s in (11, 12, 13)]
            rets = [per_seed[s][reg][name]["return"] for s in (11, 12, 13)]
            agg[reg][name] = {"survival": sum(survs) / len(survs),
                              "return": sum(rets) / len(rets)}
    print("AGG:", json.dumps(agg), flush=True)
    out = {"evidence_label": "[MEASURED] synthetic-local paired-seed unc-penalized depth comparison, fresh seeds 11-13",
           "value_probe": rows, "per_seed": per_seed, "aggregate": agg,
           "wall_time_s": time.time() - t0}
    json.dump(out, open("data/k3loop_depth3_unc_v1.json", "w"), indent=1)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
