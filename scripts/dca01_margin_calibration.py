"""DCA-01 margin-calibration diagnostic (Tasks 3-6).

For each stratified decision state: compute corrected PUCT best-eligible
action at n_sims 16/32 (recording margin/visit-margin/value/uncertainty/
coverage predictors), then measure PAIRED realized counterfactual outcomes
of executing neural-best vs rules vs ridge actions, continuation under
rules, horizon 15. Diagnostic only: executes best-eligible neural actions
regardless of deferral to measure what the gate would filter - this is
counterfactual measurement, not policy execution, and confers no
qualification evidence by itself.
"""
import sys, json, copy, time
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
import numpy as np

OUT = "data/dca01_margin_calibration.json"
LOG = "data/dca01_margin_calibration_log.txt"

def log(msg):
    print(msg, flush=True)
    open(LOG, "a").write(msg + "\n")

def rollout(env, first_action, cont_pol, horizon=15):
    a, p = first_action
    total_r = 0.0
    died = False
    acts = [(a, list(p))]
    _, r, done, info = env.step(int(a), list(p))
    total_r += float(r)
    if done or env.state.cash <= 0:
        return {"return": total_r, "survived": env.state.cash > 0 and not done, "steps": 1}
    for _ in range(horizon - 1):
        if env.state.cash <= 0:
            died = True; break
        act = cont_pol(env)
        ca, cp = act if isinstance(act, tuple) else (act, [])
        _, r, done, info = env.step(int(ca), list(cp))
        total_r += float(r)
        if done or env.state.cash <= 0:
            died = env.state.cash <= 0; break
    return {"return": round(total_r, 4), "survived": not died, "steps": horizon}

def main():
    from env.economy import EconomyEnv, EconomyConfig
    from eval.baselines import draw_axes, rules_policy
    from aean.planner import puct_plan, persist_step
    from env.trace import action_grid
    from functools import partial

    core = torch.load("data/ens_core_6003.pt", weights_only=False)
    core.distributional_imagination = True

    # ridge fit (same construction as pilot)
    X, Y = [], []
    for (o, a, p, r, d, nx) in list(core.buffer)[-4000:]:
        oh = (o.numpy() if hasattr(o, "numpy") else np.array(o)).flatten()
        nh = (nx.numpy() if hasattr(nx, "numpy") else np.array(nx)).flatten()
        act = np.zeros(11); act[int(a)] = 1.0
        pv = np.array((list(p) + [0.0] * 4)[:4] if p else np.zeros(4))
        X.append(np.concatenate([oh, act, pv])); Y.append(nh - oh)
    X = np.array(X); Y = np.array(Y)
    W = np.linalg.solve(X.T @ X + 1e-3 * np.eye(X.shape[1]), X.T @ Y)

    def ridge_action(env):
        best, bestv = (0, []), -1e18
        obs = env.obs_features()
        oh = (obs.numpy() if hasattr(obs, "numpy") else np.array(obs)).flatten()
        for (a, p) in action_grid(env):
            act = np.zeros(11); act[int(a)] = 1.0
            pv = np.array((list(p) + [0.0] * 4)[:4] if p else np.zeros(4))
            v = float((np.concatenate([oh, act, pv]) @ W)[0])
            if v > bestv: best, bestv = (int(a), list(p)), v
        return best

    # ---- collect stratified states: rollout rules in fresh worlds,
    # snapshot at steps 4/9/14 across inD + shifted regimes
    states = []
    for rname, rcfg in (("inD", EconomyConfig()), ("shifted", EconomyConfig(citizen_population=64))):
        for w in range(8):
            seed = 30000 + w + (100 if rname == "shifted" else 0)
            axes = draw_axes(1, 42 + seed)
            env = EconomyEnv(EconomyConfig(**{**vars(rcfg), "seed": seed}))
            env.reset(axes=axes[0])
            for step_i in range(15):
                if env.state.cash <= 0: break
                if step_i in (4, 9, 14):
                    states.append({"regime": rname, "seed": seed, "step": step_i,
                                   "snap": env.snapshot(), "cash": env.state.cash})
                act = rules_policy(env)
                a, p = act if isinstance(act, tuple) else (act, [])
                env.step(int(a), list(p))
    log(f"collected {len(states)} states")
    rows = []
    step_fn = partial(persist_step, transition=core.transition)
    for si, st in enumerate(states):
        env = EconomyEnv(EconomyConfig(seed=st["seed"]))
        env.restore(st["snap"])
        rec = {"regime": st["regime"], "seed": st["seed"], "step": st["step"],
               "cash": round(st["cash"], 2)}
        # plan at both budgets
        for ns in (16, 32):
            torch.manual_seed(7000 + si)
            t0 = time.time()
            pr = puct_plan(core.ranker, env.obs_tokens(), action_grid(env),
                           n_sims=ns, depth=2, step_fn=step_fn, memo_edges=True,
                           selection="eligibility_v1")
            lat = time.time() - t0
            order = sorted(range(len(pr.scores)), key=lambda i: pr.scores[i], reverse=True)
            best = order[0]
            second = order[1] if len(order) > 1 else order[0]
            grid = action_grid(env)
            rec[f"ns{ns}"] = {
                "status": pr.status, "margin": round(pr.scores[best] - pr.scores[second], 5),
                "value": round(pr.scores[best], 4), "uncertainty": round(pr.uncertainty, 3),
                "coverage": round(pr.coverage, 3), "n_visited": pr.n_visited,
                "n_eligible": pr.n_eligible, "escalate": pr.escalate,
                "reason": pr.escalate_reason[:60], "lat": round(lat, 3),
                "action": [int(pr.action_idx), [round(float(x), 3) for x in pr.params]],
                "visit_margin": None}
            vst = (pr.edge_stats or {}).get("visits", {})
            vv = sorted(vst.values(), reverse=True) if vst else [0]
            rec[f"ns{ns}"]["visit_margin"] = (vv[0] - vv[1]) if len(vv) > 1 else vv[0]
            rec[f"ns{ns}"]["action_id"] = int(pr.action_idx)
        # counterfactual rollouts: neural16-best, neural32-best, rules, ridge
        outcomes = {}
        ra = rules_policy(env)
        rules_act = ra if isinstance(ra, tuple) else (ra, [0.5, 0, 0, 0])
        ridge_act = ridge_action(env)
        branches = {
            "neural16": tuple(rec["ns16"]["action"]) if rec["ns16"]["n_eligible"] > 0 else None,
            "neural32": tuple(rec["ns32"]["action"]) if rec["ns32"]["n_eligible"] > 0 else None,
            "rules": (int(rules_act[0]), list(rules_act[1]) if len(rules_act) > 1 else []),
            "ridge": ridge_act,
        }
        for bname, bact in branches.items():
            if bact is None:
                outcomes[bname] = None; continue
            env2 = EconomyEnv(EconomyConfig(seed=st["seed"]))
            env2.restore(copy.deepcopy(st["snap"]))
            outcomes[bname] = rollout(env2, (int(bact[0]), list(bact[1])), rules_policy)
        rec["outcomes"] = outcomes
        rows.append(rec)
        if si % 8 == 0:
            log(f"state {si}/{len(states)} n16st {rec['ns16']['status']} n32st {rec['ns32']['status']}")
    json.dump({"states": rows}, open(OUT, "w"), indent=1, default=str)
    log(f"DONE calibration collection: {len(rows)} states")

if __name__ == "__main__":
    main()
