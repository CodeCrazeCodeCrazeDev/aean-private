"""Definitive citizens resolution: selected instance 6003 vs rules, n=30
fresh episodes (seeds 8-17, uncontaminated by validation or test). The n=9
deficit is one hard-seed episode - is it real at finer grain?"""
import sys, json, time
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")

def main():
    from env.economy import EconomyConfig
    from eval.baselines import draw_axes, evaluate_policy, rules_policy
    t0 = time.time()
    core = torch.load("data/ens_core_6003.pt", weights_only=False)
    core.distributional_imagination = True
    cfg = EconomyConfig(tom_competitors=True, citizen_population=64)
    out = {}
    for label, pol in (("neural", lambda env: core.decide(env, n_sims=8, depth=2)),
                       ("rules", rules_policy)):
        per = {}
        for es in range(8, 18):
            axes = draw_axes(3, 42 + es)
            res = evaluate_policy(label, pol, axes, cfg=cfg,
                                  horizon=24, seed_base=7000 + es * 100)
            per[es] = {"survival": res.survival_rate, "return": res.mean_return}
            print(f"{label} s{es}: surv {res.survival_rate:.2f} ret {res.mean_return:+.2f}", flush=True)
        out[label] = {"survival": sum(v["survival"] for v in per.values()) / 10,
                      "return": sum(v["return"] for v in per.values()) / 10,
                      "per_seed": per}
        print(f"AGG {label}: surv {out[label]['survival']:.3f} ret {out[label]['return']:+.3f}", flush=True)
    json.dump({"rows": out, "wall_time_s": time.time() - t0},
              open("data/both_resolution_v1.json", "w"), indent=1)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
