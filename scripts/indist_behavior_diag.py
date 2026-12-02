"""Behavior comparison in-distribution: WHERE does the k3loop return
deficit vs rules come from? Canonical token-target fullbal training
recipe, then replay paired in-dist episodes logging actions, cash,
revenue, quality, valuation per step for both policies."""
import json, sys
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from ops.unified_core import UnifiedCognitiveCore, K3LoopTransition
from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import draw_axes, rules_policy
from training.wm_pretrain import collect_pairs, collect_pairs_mixed
from training.ranker_pretrain import pretrain_ranker
from aean.ranker import make_ranker

H = 24
ACTIONS = {0: "PRICE", 1: "BUILD", 2: "BUY", 3: "HIRE", 4: "FIRE",
           5: "RAISE", 6: "SPEND", 7: "PARTNER", 8: "PIVOT", 9: "KILL", 10: "WAIT"}


def train_canonical():
    rk = make_ranker("gru")
    pretrain_ranker(rk, collect_pairs(8, seed=0, horizon=H), epochs=3)
    core = UnifiedCognitiveCore(rk)
    core.transition = K3LoopTransition(19, 11, h=256, n_experts=3,
                                       loop_passes=2, hist_k=5)
    core.observe_many(collect_pairs_mixed(15, seed=11, horizon=H, explore_frac=0.8))
    cfg_cit = EconomyConfig(citizen_population=64)
    cfg_tom = EconomyConfig(tom_competitors=True)
    cfg_both = EconomyConfig(tom_competitors=True, citizen_population=64)
    core.observe_many(collect_pairs(10, seed=101, horizon=H, cfg=cfg_cit, explore_frac=0.8))
    core.observe_many(collect_pairs(10, seed=102, horizon=H, cfg=cfg_cit, explore_frac=0.8))
    core.observe_many(collect_pairs(10, seed=104, horizon=H, cfg=cfg_tom, explore_frac=0.8))
    core.observe_many(collect_pairs(10, seed=201, horizon=H, cfg=cfg_cit, explore_frac=0.3, policy_fn=rules_policy))
    core.observe_many(collect_pairs(10, seed=202, horizon=H, cfg=cfg_cit, explore_frac=0.3, policy_fn=rules_policy))
    core.observe_many(collect_pairs(10, seed=203, horizon=H, cfg=cfg_both, explore_frac=0.3, policy_fn=rules_policy))
    core.observe_many(collect_pairs(10, seed=204, horizon=H, cfg=cfg_both, explore_frac=0.3, policy_fn=rules_policy))
    core.observe_many(collect_pairs(10, seed=205, horizon=H, cfg=cfg_tom, explore_frac=0.3, policy_fn=rules_policy))
    rec = core.consolidate(wm_epochs=80)
    print(f"consolidated buffer {rec['buffer_size']}", flush=True)
    return core


def replay(core, seed0=5200, n_eps=4):
    axes = draw_axes(3, 44)
    out = []
    for ep in range(n_eps):
        for tag, pol in (("k3loop", lambda env: core.decide(env, n_sims=8, depth=2)),
                         ("rules", rules_policy)):
            env = EconomyEnv(EconomyConfig(seed=seed0 + ep))
            env.reset(axes=axes[ep % len(axes)])
            traj, done, steps, total = [], False, 0, 0.0
            while not done and steps < H:
                a, p = pol(env)
                st = env.state
                snap = {"step": steps, "a": ACTIONS.get(a, str(a)),
                        "cash": round(st.cash, 2), "rev": round(st.revenue, 2),
                        "qual": round(st.product_quality, 2),
                        "burn": round(st.burn, 2), "team": st.team,
                        "val": round(env.trajectory[-1]["val"], 2) if env.trajectory else 0.0}
                _, r, done, _ = env.step(a, list(p))
                total += r
                traj.append(snap)
                steps += 1
            acts = [t["a"] for t in traj]
            rec = {"episode": ep, "policy": tag,
                   "survived": not done or steps >= H, "steps": steps,
                   "return": round(total, 2),
                   "action_counts": {k: acts.count(k) for k in sorted(set(acts))},
                   "trajectory": traj}
            out.append(rec)
            print(f"ep{ep} {tag}: {'SURV' if rec['survived'] else 'DIED'} "
                  f"ret {total:+.2f} acts {rec['action_counts']}", flush=True)
            print(f"   val: {[t['val'] for t in traj]}", flush=True)
            print(f"   cash:{[t['cash'] for t in traj]}", flush=True)
            print(f"   rev: {[t['rev'] for t in traj]}", flush=True)
    json.dump({"episodes": out, "evidence_label": "[MEASURED] synthetic-local"},
              open("data/indist_behavior_diag_v1.json", "w"), indent=1)
    print("DONE", flush=True)


if __name__ == "__main__":
    core = train_canonical()
    replay(core)
