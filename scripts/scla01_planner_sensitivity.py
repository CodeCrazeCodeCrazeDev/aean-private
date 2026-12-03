"""SCLA-01 gate measurement: planner-sensitivity scan.

Does transition content EVER influence decisions as search budget grows?
neural-vs-persistence divergence on 6 probes (2/stratum) across
n_sims in {8,32} x depth in {1,2,4}. Positive control: oracle depth-1
anchor (real dynamics) per probe.
"""
import sys, json, copy
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")

OUT = "data/scla01_planner_sensitivity.json"


def main():
    from env.economy import EconomyEnv, EconomyConfig
    from aean.planner import puct_plan, persist_step
    from env.trace import action_grid
    from belief import PersistTransition
    from functools import partial
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "cea01d", "scripts/cea01_critical_state_diag.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    allprobes = mod.build_probes()
    probes = []
    for s in ("ordinary", "shifted", "crisis"):
        probes.extend([p for p in allprobes if p["stratum"] == s][:2])

    core = torch.load("data/ens_core_6003.pt", weights_only=False)
    neural = core.transition
    persist = PersistTransition()

    def decide_with(transition, env, n_sims, depth):
        step = partial(persist_step, transition=transition)
        pr = puct_plan(core.ranker, env.obs_tokens(), action_grid(env),
                       n_sims=n_sims, depth=depth, step_fn=step,
                       memo_edges=True)
        return int(pr.action_idx)

    rows = []
    for pi, pr in enumerate(probes):
        row = {"stratum": pr["stratum"], "probe": pi, "cells": {}}
        for n_sims in (8, 32):
            for depth in (1, 2, 4):
                cell = {}
                for tag, trans in (("neural", neural), ("persist", persist)):
                    env = EconomyEnv(EconomyConfig(seed=pr["seed"]))
                    env.restore(copy.deepcopy(pr["snap"]))
                    cell[tag] = decide_with(trans, env, n_sims, depth)
                cell["divergent"] = int(cell["neural"] != cell["persist"])
                row["cells"][f"s{n_sims}_d{depth}"] = cell
        # oracle depth-1 anchor
        env = EconomyEnv(EconomyConfig(seed=pr["seed"]))
        env.restore(copy.deepcopy(pr["snap"]))
        snap = env.snapshot()
        best, bestv = None, -1e18
        from aean.planner import with_action
        for a, p in action_grid(env):
            env.restore(copy.deepcopy(snap))
            _, r_real, done, _ = env.step(a, list(p))
            nxt = env.obs_tokens()
            with torch.no_grad():
                v = float(core.ranker(nxt)["value"]) if not done else -1.0
            sc = float(r_real) + 0.95 * v
            if sc > bestv:
                bestv, best = sc, a
        row["oracle_d1"] = int(best)
        rows.append(row)
        print(pi, pr["stratum"],
              {k: (v["neural"], v["persist"]) for k, v in row["cells"].items()},
              "oracle", row["oracle_d1"], flush=True)

    agg = {}
    for key in rows[0]["cells"]:
        div = sum(r["cells"][key]["divergent"] for r in rows) / len(rows)
        agg[key] = round(div, 3)
    # neural action variability across probes per cell: is output ever
    # state-dependent at all?
    varia = {}
    for key in rows[0]["cells"]:
        acts = set(r["cells"][key]["neural"] for r in rows)
        varia[key] = sorted(acts)
    out = {"divergence_rate": agg, "neural_action_variety": varia,
           "rows": rows}
    json.dump(out, open(OUT, "w"), indent=1, default=str)
    print("divergence rates:", agg, flush=True)
    print("neural action variety per cell:", varia, flush=True)
    print("DONE scan", flush=True)


if __name__ == "__main__":
    main()
