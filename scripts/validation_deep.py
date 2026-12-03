"""Deep validation worker: eval checkpointed instance on validation seeds 3-4
(extending seeds 1-2) in slow regimes — powered validation selection test."""
import sys, json, time
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")

def main():
    seed = int(sys.argv[1])
    from env.economy import EconomyConfig
    from eval.baselines import draw_axes, evaluate_policy
    core = torch.load(f"data/ens_core_{seed}.pt", weights_only=False)
    core.distributional_imagination = True
    rows = {}
    for rname, rcfg in (("shifted_citizens", EconomyConfig(citizen_population=64)),
                        ("shifted_both", EconomyConfig(tom_competitors=True, citizen_population=64))):
        per = {}
        for es in (3, 4):
            axes = draw_axes(3, 42 + es)
            pol = lambda env: core.decide(env, n_sims=8, depth=2)
            res = evaluate_policy("val", pol, axes, cfg=rcfg,
                                  horizon=24, seed_base=9000 + es * 100)
            per[es] = {"survival": res.survival_rate, "return": res.mean_return}
        rows[rname] = {"survival": sum(v["survival"] for v in per.values()) / 2, "per_seed": per}
    json.dump({"seed": seed, "validation34": rows},
              open(f"data/ens_val34_{seed}.json", "w"), indent=1)
    print(f"[{seed}] DONE", flush=True)

if __name__ == "__main__":
    main()
