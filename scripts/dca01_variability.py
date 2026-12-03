"""DCA-01 Task 5: evaluation variability measurement.
Separates environment variability (deterministic policy, independent worlds)
from planner sampling variability (same world, repeated planner evaluations).
Fresh seeds only (pilot seeds 9500-9503 are exposed and excluded).
"""
import sys, json, time
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")

def run_episode(env, pol, horizon=24):
    total_r, died, ndec, tdec = 0.0, False, 0, 0.0
    for _ in range(horizon):
        if env.state.cash <= 0:
            died = True; break
        t0 = time.time()
        act = pol(env)
        tdec += time.time() - t0; ndec += 1
        a, p = act if isinstance(act, tuple) else (act, [])
        _, r, done, info = env.step(a, list(p))
        total_r += float(r)
        if done or env.state.cash <= 0:
            died = env.state.cash <= 0; break
    return {"survived": not died, "return": round(total_r, 3),
            "mean_lat": round(tdec / max(1, ndec), 3)}

def main():
    from env.economy import EconomyEnv, EconomyConfig
    from eval.baselines import draw_axes, rules_policy, decide_eligible
    from aean.planner import PlannerConfig

    core = torch.load("data/ens_core_6003.pt", weights_only=False)
    core.distributional_imagination = True
    out = {}

    # --- part 1: environment variability, deterministic rules, fresh worlds
    envs = []
    for ep in range(24):
        seed = 20000 + ep   # fresh, non-pilot seeds
        axes = draw_axes(1, 42 + seed)
        env = EconomyEnv(EconomyConfig(seed=seed))
        env.reset(axes=axes[0])
        envs.append(run_episode(env, rules_policy))
    rets = [e["return"] for e in envs]
    surv = [e["survived"] for e in envs]
    m = sum(rets) / len(rets)
    var_env = sum((x - m) ** 2 for x in rets) / (len(rets) - 1)
    out["env_variability"] = {
        "n": len(rets), "mean_return": round(m, 3),
        "var_return": round(var_env, 3), "sd_return": round(var_env ** 0.5, 3),
        "survival_rate": sum(surv) / len(surv),
        "returns": rets}
    print("env variability done", out["env_variability"]["sd_return"], flush=True)

    # --- part 2: planner variability, SAME world repeated with corrected PUCT
    # monte_carlo semantics make planner stochasticity visible
    cfg = PlannerConfig(config_id="puct-elig-v1-mc16", selection="eligibility_v1",
                        n_sims=16, depth=2, edge_semantics="monte_carlo")
    pw = []
    for wrep in range(3):
        seed = 21000 + wrep
        reps = []
        for rep in range(3):
            axes = draw_axes(1, 42 + seed)
            env = EconomyEnv(EconomyConfig(seed=seed))
            env.reset(axes=axes[0])
            torch.manual_seed(1000 + rep)  # distinct planner streams
            def neural_pol(env, _cfg=cfg):
                r = decide_eligible(core.ranker, core.transition, env,
                                    fallback_pol=rules_policy, config=_cfg)
                return r["action"] if r["action"] else (0, [])
            reps.append(run_episode(env, neural_pol))
        pw.append({"seed": seed, "returns": [r["return"] for r in reps],
                   "survived": [r["survived"] for r in reps],
                   "mean_lat": round(sum(r["mean_lat"] for r in reps) / 3, 3)})
        print("planner world", seed, pw[-1]["returns"], flush=True)
    within = []
    for w in pw:
        mr = sum(w["returns"]) / len(w["returns"])
        if len(w["returns"]) > 1:
            within.append(sum((x - mr) ** 2 for x in w["returns"]) / (len(w["returns"]) - 1))
    out["planner_variability"] = {
        "worlds": pw,
        "mean_within_world_var": round(sum(within) / max(1, len(within)), 3),
        "note": "within-world variance across planner reps (same env)"}
    json.dump(out, open("data/dca01_variability.json", "w"), indent=1)
    print("DONE variability", flush=True)

if __name__ == "__main__":
    main()
