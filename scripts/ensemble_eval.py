"""Phase 2: ensemble-of-instances evaluation [MEASURED motivation: instance
variance dominates]. Loads checkpointed instances, builds majority-vote
ensemble policy (modal action_idx, mean params of voters, lowest-index
tiebreak), evaluates in slow regimes. Compares against individual mean,
artifact distributional, rules."""
import sys, json, time
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")

def main():
    seeds = [int(x) for x in sys.argv[1:]] or [6001, 6002, 6003, 6004]
    from env.economy import EconomyConfig
    from eval.baselines import draw_axes, evaluate_policy, rules_policy
    t0 = time.time()
    cores = []
    for s in seeds:
        core = torch.load(f"data/ens_core_{s}.pt", weights_only=False)
        core.distributional_imagination = True
        cores.append(core)
        print(f"loaded instance {s}", flush=True)
    def ensemble_pol(env):
        votes = [c.decide(env, n_sims=8, depth=2) for c in cores]
        idxs = [v[0] for v in votes]
        # modal action_idx, lowest-index tiebreak
        best, bestc = idxs[0], 0
        for a in sorted(set(idxs)):
            c_ = idxs.count(a)
            if c_ > bestc:
                best, bestc = a, c_
        ps = [v[1] for v in votes if v[0] == best]
        params = [sum(p[i] for p in ps) / len(ps) for i in range(len(ps[0]))] if ps and ps[0] else (votes[0][1] or [])
        return best, list(params)
    rows = {}
    for rname, rcfg in (("shifted_citizens", EconomyConfig(citizen_population=64)),
                        ("shifted_both", EconomyConfig(tom_competitors=True, citizen_population=64))):
        per_seed = {}
        for es in (5, 6, 7):
            axes = draw_axes(3, 42 + es)
            res = evaluate_policy("ensemble", ensemble_pol, axes, cfg=rcfg,
                                  horizon=24, seed_base=5000 + es * 100)
            per_seed[es] = {"survival": res.survival_rate, "return": res.mean_return}
            print(f"ensemble {rname} s{es}: surv {res.survival_rate:.2f} ret {res.mean_return:+.2f}", flush=True)
        rows[rname] = {"survival": sum(v["survival"] for v in per_seed.values()) / 3,
                       "return": sum(v["return"] for v in per_seed.values()) / 3,
                       "per_seed": per_seed}
    for rname, rcfg in rows.items():
        pass
    json.dump({"seeds": seeds, "rows": rows, "wall_time_s": time.time() - t0},
              open("data/ensemble_v1.json", "w"), indent=1)
    print("DONE " + " ".join(f"{k}: surv {v['survival']:.2f} ret {v['return']:+.2f}" for k, v in rows.items()), flush=True)

if __name__ == "__main__":
    main()
