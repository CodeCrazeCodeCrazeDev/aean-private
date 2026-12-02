"""IMAGINATION AUDIT probe: how often does the trained world model
imagine economically impossible transitions? Rolls imagination forward
from real episode-start states under both random and policy-like action
sequences, audits every imagined transition against validated ontology
hard constraints [MEASURED ontology v2]. Interpretable defect measure:
violation rate by constraint class, per depth step - deep imagination
should degrade if compounding error is structural."""
import sys, json, time
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from ontology.imagination_audit import audit_transition
import random

def audit_core(core, n_episodes=12, horizon=12, seed=0, label="core"):
    """Roll imagined trajectories from real initial obs, audit each step."""
    from env.economy import EconomyEnv, EconomyConfig
    from training.wm_pretrain import sample_axes
    rng = random.Random(seed)
    env = EconomyEnv(EconomyConfig(seed=seed, horizon_months=24))
    counts, per_depth, total = {}, {}, 0
    hk = getattr(core.transition, "hist_k", 0)
    for ep in range(n_episodes):
        env.reset(axes=sample_axes(rng))
        obs = env.obs_features()
        hist = []
        for step in range(horizon):
            a = rng.randint(0, 9)
            p = [rng.random() * 0.8] * 4
            t = obs[0].tolist()
            if hk:
                core.transition.set_history(list(hist))
            nxt = core.transition.next_cont(obs, a, p)
            t1 = nxt[0].tolist()
            for cid, detail in audit_transition(t, t1, a):
                counts[cid] = counts.get(cid, 0) + 1
                per_depth.setdefault(step, {}).setdefault(cid, 0)
                per_depth[step][cid] += 1
            total += 1
            obs = nxt
            hist = (hist + [(a, float(p[0]))])[-hk:] if hk else hist
    rate = sum(counts.values()) / max(total, 1)
    return {"label": label, "transitions": total, "violation_counts": counts,
            "violation_rate": rate, "per_depth": {str(k): v for k, v in per_depth.items()}}

if __name__ == "__main__":
    # audit the ADOPTED clean-stack configuration: reset-filtered training data
    import training.wm_pretrain as wm
    _ocp, _ocpm = wm.collect_pairs, wm.collect_pairs_mixed
    def cp_f(*a, **k): return wm.drop_reset_transients(_ocp(*a, **k))
    def cpm_f(*a, **k): return wm.drop_reset_transients(_ocpm(*a, **k))
    import scripts.train_cont_cache as tcc
    tcc.collect_pairs = cp_f
    tcc.collect_pairs_mixed = cpm_f
    import scripts.k3loop_pricevar_confirm as pvc
    pvc.collect_pairs = cp_f
    t0 = time.time()
    print("training probe core (small, canonical pipeline) ...", flush=True)
    torch.manual_seed(1001)
    from scripts.train_cont_cache import build_cont_core  # patched clean
    from scripts.k3loop_pricevar_confirm import train_pricevar
    from training.ranker_pretrain import pretrain_ranker
    core = build_cont_core()
    train_pricevar(core)
    rep = audit_core(core, label="canonical_pricevar_core")
    print(json.dumps({k: v for k, v in rep.items() if k != 'per_depth'}, indent=1), flush=True)
    out = {"evidence_label": "[MEASURED] imagination audit on canonical trained core",
           "report": rep, "wall_time_s": time.time() - t0}
    json.dump(out, open("data/imagination_audit_v1.json", "w"), indent=1)
    print("DONE", flush=True)
