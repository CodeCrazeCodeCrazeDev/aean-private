"""Selected instance (6003) fast-regime confirm: in_distribution + shifted_tom,
test seeds 5-7. Completes the unified-claim measurement."""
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
    rows = {}
    for rname, rcfg in (("in_distribution", EconomyConfig()),
                        ("shifted_tom", EconomyConfig(tom_competitors=True))):
        for pol_label, pol in (("selected", lambda env: core.decide(env, n_sims=8, depth=2)),
                               ("rules", rules_policy)):
            per = {}
            for es in (5, 6, 7):
                axes = draw_axes(3, 42 + es)
                res = evaluate_policy(pol_label, pol, axes, cfg=rcfg,
                                      horizon=24, seed_base=5000 + es * 100)
                per[es] = {"survival": res.survival_rate, "return": res.mean_return}
            rows.setdefault(rname, {})[pol_label] = {
                "survival": sum(v["survival"] for v in per.values()) / 3,
                "return": sum(v["return"] for v in per.values()) / 3}
            print(f"{rname} {pol_label}: surv {rows[rname][pol_label]['survival']:.2f} ret {rows[rname][pol_label]['return']:+.2f}", flush=True)
    json.dump({"rows": rows, "wall_time_s": time.time() - t0},
              open("data/selected_fast_v1.json", "w"), indent=1)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
