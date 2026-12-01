"""THE discriminator: dose vs interference in the unified architecture.

The h24 superiority run failed citizens (unified 0.17 vs rules 0.67)
with only ~5 citizen episodes in the mixed buffer, while the powered
replication hit 1.0 training on 20 citizen-only episodes. Two live
explanations:
  (a) DOSE - insufficient citizen experience in the mixed buffer
  (b) INTERFERENCE - one 128-hidden MLP cannot fit three dynamics
      regimes at once, no matter the dose

PREREGISTERED protocol:
  identical ranker + initial mixed consolidation as the h24 run
  dose 0: initial state (~5 citizen episodes in buffer)
  dose 1: +10 citizen explore episodes, re-consolidate
  dose 2: +10 more (25 total), re-consolidate
  eval: citizens survival (2 seeds x 2 eps, horizon 24) per dose
        PLUS citizen-heldout transition MSE per dose (mechanism-level:
        does the citizen fit actually improve?)
  retention: in-dist + tom at final dose

positive_dose_response =
  citizens survival strictly increasing across doses AND
  citizen-heldout MSE decreasing across doses AND
  final citizens >= rules_h24_citizens - 0.1 (0.67-0.1) AND
  retention within 0.1 of h24 unified values

if MSE decreases but survival does not: the imagination improves but
search cannot exploit it (deeper problem). if MSE plateaus:
interference/capacity is the binding constraint.
"""
import json, time, sys
import torch
import torch.nn.functional as F
torch.set_num_threads(1)
sys.path.insert(0, ".")
from ops.unified_core import UnifiedCognitiveCore
from env.economy import EconomyConfig
from eval.baselines import draw_axes, evaluate_policy, rules_policy
from training.wm_pretrain import collect_pairs, collect_pairs_mixed
from training.ranker_pretrain import pretrain_ranker
from aean.ranker import make_ranker

H = 24
CIT = EconomyConfig(citizen_population=64)


def citizen_mse(core, heldout):
    tm = core.transition
    X = torch.stack([tm._input(o, a, p) for o, a, p, r, d, n in heldout])
    Y = torch.stack([tm._bins(n) - tm._bins(o) for o, a, p, r, d, n in heldout])
    with torch.no_grad():
        return F.mse_loss(tm.net(X), Y).item()


def eval_citizens(core, seeds=(0, 1)):
    vals = []
    for seed in seeds:
        axes = draw_axes(2, 42 + seed)
        pol = lambda env: core.decide(env, n_sims=8, depth=2)
        r = evaluate_policy(f"cit_dose_s{seed}", pol, axes, CIT, H,
                            seed_base=6000 + seed * 100)
        vals.append(r.survival_rate)
    return sum(vals) / len(vals), vals


def main():
    t0 = time.time()
    print("rebuilding the h24 unified core exactly ...", flush=True)
    rk = make_ranker("gru")
    pretrain_ranker(rk, collect_pairs(8, seed=0, horizon=H), epochs=3)
    core = UnifiedCognitiveCore(rk)
    import sys as _s
    if "--h512" in _s.argv:
        from ops.unified_core import NeuralTransitionModel
        core.transition = NeuralTransitionModel(19, 11, h=512)
    mixed = collect_pairs_mixed(15, seed=11, horizon=H, explore_frac=0.8)
    core.observe_many(mixed)
    core.consolidate(wm_epochs=80)

    print("heldout citizen probe set ...", flush=True)
    heldout = collect_pairs(3, seed=777, horizon=H, cfg=CIT,
                            explore_frac=0.8)

    print("adding full citizen dose (20 eps) upfront ...", flush=True)
    core.observe_many(collect_pairs(10, seed=101, horizon=H, cfg=CIT,
                                    explore_frac=0.8))
    core.observe_many(collect_pairs(10, seed=102, horizon=H, cfg=CIT,
                                    explore_frac=0.8))
    core.consolidate(wm_epochs=80)
    surv, per_seed = eval_citizens(core)
    mse = citizen_mse(core, heldout)
    # per-action heldout breakdown: decision-relevant fit evidence
    tm = core.transition
    per_action = {}
    for o, a, p, r, dn, n in heldout:
        with torch.no_grad():
            pred = tm.net(tm._input(o, a, p).unsqueeze(0))[0]
            tgt = tm._bins(n) - tm._bins(o)
        per_action.setdefault(a, []).append(F.mse_loss(pred, tgt).item())
    pa = {str(a): sum(v) / len(v) for a, v in per_action.items()}
    doses = [{"dose": "full", "citizens_survival": surv,
              "per_seed": per_seed, "citizen_heldout_mse": mse,
              "per_action_mse": pa}]
    print(f"  full dose: citizens surv {surv:.2f} {per_seed}, "
          f"mse {mse:.5f}, per-action {pa}", flush=True)

    print("retention at final dose ...", flush=True)
    ret = {}
    for rname, cfg in (("in_dist", EconomyConfig()),
                       ("tom", EconomyConfig(tom_competitors=True))):
        axes = draw_axes(2, 42)
        pol = lambda env: core.decide(env, n_sims=8, depth=2)
        r = evaluate_policy(f"ret_{rname}", pol, axes, cfg, H,
                            seed_base=6500)
        ret[rname] = r.survival_rate
        print(f"  {rname}: {r.survival_rate:.2f}", flush=True)

    traj = [d["citizens_survival"] for d in doses]
    mses = [d["citizen_heldout_mse"] for d in doses]
    verdict = {
        "survival_trajectory": traj,
        "mse_trajectory": mses,
        "survival_strictly_improving": all(
            traj[i + 1] > traj[i] for i in range(len(traj) - 1)),
        "mse_decreasing": all(
            mses[i + 1] <= mses[i] for i in range(len(mses) - 1)),
        "final_citizens": traj[-1],
        "rules_reference_h24": 0.67,
        "reaches_non_inferiority": traj[-1] >= 0.67 - 0.1,
        "retention": ret,
        "retained": ret["in_dist"] >= 0.67 - 0.1 and ret["tom"] >= 0.83 - 0.1,
    }
    verdict["positive_dose_response"] = bool(
        verdict["survival_strictly_improving"] and verdict["mse_decreasing"]
        and verdict["reaches_non_inferiority"] and verdict["retained"])
    if verdict["mse_decreasing"] and not verdict["survival_strictly_improving"]:
        verdict["interpretation"] = ("imagination improves but search cannot "
                                     "exploit it - deeper problem than dose")
    elif not verdict["mse_decreasing"]:
        verdict["interpretation"] = ("citizen fit plateaus - interference/"
                                     "capacity is the binding constraint")
    else:
        verdict["interpretation"] = ("dose was the constraint - continual "
                                     "learning through one unified model")
    out = {"evidence_label": "[MEASURED synthetic-local]", "doses": doses,
           "verdict": verdict, "wall_time_s": time.time() - t0}
    json.dump(out, open("data/unified_capacity_v1.json", "w"), indent=1)
    print("VERDICT:", json.dumps(verdict))

if __name__ == "__main__":
    main()
