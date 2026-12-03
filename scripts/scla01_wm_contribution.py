"""SCLA-01 Task 7: does the world model materially influence decisions?

Same ranker, same planning budget, same probe states — only the
transition model varies: K3Loop neural vs persistence vs ridge.
If decisions don't diverge, the world model is decision-irrelevant
under the existing planner configuration — an architectural bottleneck
that gates the entire neural training program (Task 10).
"""
import sys, json, copy
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")

OUT = "data/scla01_wm_contribution.json"


class RidgeTransition:
    """wraps the phase7 ridge W as a PUCT-compatible transition."""
    def __init__(self, W):
        self.W = torch.tensor(W, dtype=torch.float32)

    def next_cont(self, obs, a, p):
        import numpy as np
        oh = obs.flatten().float()
        act = torch.zeros(11)
        act[int(a)] = 1.0
        pv = torch.tensor((list(p) + [0.0] * 4)[:4], dtype=torch.float32)
        x = torch.cat([oh, act, pv])
        delta = x @ self.W
        return (oh + delta).clamp(0.0, 1.0).unsqueeze(0)

    def next_tokens(self, obs, a, p):
        # token substrate: quantize input, step in continuous, requantize
        n_fields, bpf = 19, 16
        flat = obs.flatten().float()
        cont = (flat % bpf) / bpf if flat.max() > 1.5 else flat
        nxt = self.next_cont(cont.unsqueeze(0) if cont.dim() == 1 else cont, a, p)
        bins = (nxt.flatten() * bpf).round().clamp(0, bpf - 1).long()
        off = torch.arange(n_fields) * bpf
        return (off + bins).unsqueeze(0)


def build_probes():
    """compact probe set: 4 ordinary + 4 shifted + 4 crisis, same recipe
    as CEA-01 but fewer seeds for bounded cost."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "cea01d", "scripts/cea01_critical_state_diag.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    probes = mod.build_probes()
    # subsample: first 4 per stratum
    out = []
    for s in ("ordinary", "shifted", "crisis"):
        out.extend([p for p in probes if p["stratum"] == s][:4])
    return out


def main():
    from env.economy import EconomyEnv, EconomyConfig
    from eval.baselines import puct_ranker_cont, puct_ranker
    from functools import partial
    from aean.planner import puct_plan, persist_step
    from env.trace import action_grid
    from belief import PersistTransition

    out = {}
    core = torch.load("data/ens_core_6003.pt", weights_only=False)
    core.distributional_imagination = True

    # fit ridge on the same buffer
    import numpy as np
    X, Y = [], []
    for (o, a, p, r, d, nx) in list(core.buffer)[-4000:]:
        oh = (o.numpy() if hasattr(o, "numpy") else np.array(o)).flatten()
        nh = (nx.numpy() if hasattr(nx, "numpy") else np.array(nx)).flatten()
        act = np.zeros(11)
        act[int(a)] = 1.0
        pv = np.array((list(p) + [0.0] * 4)[:4] if p else np.zeros(4))
        X.append(np.concatenate([oh, act, pv]))
        Y.append(nh - oh)
    X = np.array(X)
    Y = np.array(Y)
    W = np.linalg.solve(X.T @ X + 1e-3 * np.eye(X.shape[1]), X.T @ Y)
    ridge = RidgeTransition(W)
    persist = PersistTransition()
    neural = core.transition

    print("building probes...", flush=True)
    probes = build_probes()

    def decide_with(transition, env, n_sims=8, depth=2):
        step = partial(persist_step, transition=transition)
        pr = puct_plan(core.ranker, env.obs_tokens(), action_grid(env),
                       n_sims=n_sims, depth=depth, step_fn=step,
                       memo_edges=True)
        return int(pr.action_idx), [round(float(x), 3) for x in pr.params][:4]

    rows = []
    for pi, pr in enumerate(probes):
        row = {"stratum": pr["stratum"], "probe": pi}
        for tag, trans in (("neural", neural), ("persist", persist),
                           ("ridge", ridge)):
            env = EconomyEnv(EconomyConfig(seed=pr["seed"]))
            env.restore(copy.deepcopy(pr["snap"]))
            a, pp = decide_with(trans, env)
            row[tag] = a
            row[tag + "_p"] = pp
        rows.append(row)
        print(pi, pr["stratum"], "neural", row["neural"], "persist", row["persist"], "ridge", row["ridge"], flush=True)

    # divergence analysis
    n = len(rows)
    div = {}
    for pair in (("neural", "persist"), ("neural", "ridge"), ("persist", "ridge")):
        a, b = pair
        div[f"{a}_vs_{b}"] = {
            "action_divergence": round(sum(1 for r in rows if r[a] != r[b]) / n, 3),
            "param_divergence_given_same_action": round(
                sum(1 for r in rows if r[a] == r[b] and r[a + "_p"] != r[b + "_p"]) / max(1, sum(1 for r in rows if r[a] == r[b])), 3),
        }
    per_stratum = {}
    for s in ("ordinary", "shifted", "crisis"):
        sub = [r for r in rows if r["stratum"] == s]
        per_stratum[s] = {
            "neural_vs_persist": round(sum(1 for r in sub if r["neural"] != r["persist"]) / len(sub), 3),
            "neural_vs_ridge": round(sum(1 for r in sub if r["neural"] != r["ridge"]) / len(sub), 3),
        }
    out["n_probes"] = n
    out["divergence"] = div
    out["per_stratum"] = per_stratum
    out["rows"] = rows
    # action distribution spread: are decisions constant regardless?
    out["neural_action_distribution"] = {str(a): sum(1 for r in rows if r["neural"] == a) for a in set(r["neural"] for r in rows)}
    json.dump(out, open(OUT, "w"), indent=1, default=str)
    print("divergence:", json.dumps(div), flush=True)
    print("per stratum:", json.dumps(per_stratum), flush=True)
    print("DONE wmcontrib", flush=True)


if __name__ == "__main__":
    main()
