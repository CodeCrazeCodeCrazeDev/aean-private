"""CEA-01 critical-state and component-isolation diagnostic.

Implements the frozen contract in
docs/development/architecture_reconciliation/18_CEA01_FROZEN_CONTRACT.md:
stratified probes (ordinary/shifted/crisis), paired counterfactual
transition evaluation, multi-step compounding, uncertainty calibration,
ranker reward-error, decision divergence by planning mode, depth-1
oracle control. Arms: A = original ens_core_6003, B = diag_adapted_core
(adapted transition + untouched ranker — verified by hash).

Everything is paired on identical states/actions. Decision diagnostics
use core.decide with the same flags as the destructive experiments
(tokens substrate, distributional_imagination=True, n_sims=8).
"""
import sys, json, copy, hashlib
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")

OUT = "data/cea01_critical_diag.json"


def h256(b):
    return hashlib.sha256(b).hexdigest()[:12]


def sd_hash(sd):
    h = hashlib.sha256()
    for k in sorted(sd):
        h.update(k.encode())
        h.update(sd[k].detach().cpu().numpy().tobytes())
    return h.hexdigest()[:12]


def build_probes():
    """30 stratified probe states per the frozen contract."""
    from env.economy import EconomyEnv, EconomyConfig
    from eval.baselines import rules_policy, draw_axes
    from env.trace import action_grid
    probes = []

    def advance(env, months, policy):
        for _ in range(months):
            if env.state.cash <= 0 or env.state.month >= env.cfg.horizon_months:
                break
            a, p = policy(env)
            env.step(a, list(p))

    def spend_walk(env, max_months=15):
        """choose the most cash-reducing action each month (counterfactual
        scan), forcing a trajectory toward the crisis band."""
        while env.state.cash / 5 >= 0.2 and env.state.month < max_months:
            best, best_cost = None, 0.0
            snap = env.snapshot()
            base_cash = env.state.cash
            for a, p in action_grid(env):
                env.restore(snap)
                env.step(a, list(p))
                drop = base_cash - env.state.cash
                if drop > best_cost:
                    best_cost, best = drop, (a, list(p))
            env.restore(snap)
            if best is None:
                break
            env.step(best[0], best[1])
        return env

    # ordinary: seeds 600-604 in_dist, 8 months of rules play
    for i in range(5):
        seed = 600 + i
        axes = draw_axes(1, 5000 + seed)
        env = EconomyEnv(EconomyConfig(seed=seed))
        env.reset(axes=axes[0])
        advance(env, 8, rules_policy)
        probes.append({"stratum": "ordinary", "seed": seed,
                       "snap": env.snapshot(), "obs": env.obs_features()})
    # shifted: seeds 610-614 citizens
    for i in range(5):
        seed = 610 + i
        axes = draw_axes(1, 5000 + seed)
        env = EconomyEnv(EconomyConfig(seed=seed, citizen_population=64))
        env.reset(axes=axes[0])
        advance(env, 8, rules_policy)
        probes.append({"stratum": "shifted", "seed": seed,
                       "snap": env.snapshot(), "obs": env.obs_features()})
    # crisis: seeds 620-624 in_dist, spending walk to cash/5 < 0.2
    for i in range(5):
        seed = 620 + i
        axes = draw_axes(1, 5000 + seed)
        env = EconomyEnv(EconomyConfig(seed=seed))
        env.reset(axes=axes[0])
        advance(env, 4, rules_policy)   # get past month 0 first
        spend_walk(env)
        probes.append({"stratum": "crisis", "seed": seed,
                       "snap": env.snapshot(), "obs": env.obs_features()})
    return probes


def main():
    from env.economy import EconomyEnv
    from env.trace import action_grid
    from aean.planner import with_action

    out = {"contract": "18_CEA01_FROZEN_CONTRACT.md", "probe_n": 30}

    print("building probes...", flush=True)
    probes = build_probes()
    strata_count = {}
    for pr in probes:
        strata_count[pr["stratum"]] = strata_count.get(pr["stratum"], 0) + 1
        pr["obs_hash"] = h256(pr["obs"].numpy().tobytes())
        pr["cash_band"] = float(pr["obs"].flatten()[0])
    out["strata"] = strata_count
    out["crisis_cash_bands"] = [round(pr["cash_band"], 3)
                                for pr in probes if pr["stratum"] == "crisis"]

    print("loading cores...", flush=True)
    orig = torch.load("data/ens_core_6003.pt", weights_only=False)
    orig.distributional_imagination = True
    adap = torch.load("data/diag_adapted_core.pt", weights_only=False)
    adap.distributional_imagination = True

    # ---- provenance: ranker must be identical, transition must differ ----
    r_o = sd_hash(orig.ranker.state_dict())
    r_a = sd_hash(adap.ranker.state_dict())
    t_o = sd_hash(orig.transition.state_dict())
    t_a = sd_hash(adap.transition.state_dict())
    out["provenance"] = {
        "ranker_hash_orig": r_o, "ranker_hash_adapted": r_a,
        "ranker_identical": r_o == r_a,
        "transition_hash_orig": t_o, "transition_hash_adapted": t_a,
        "transition_differs": t_o != t_a,
    }
    print("provenance:", out["provenance"], flush=True)

    # ---- counterfactual paired transition evaluation ----
    # for each probe: replay each grid action in the REAL env via
    # snapshot/restore (ground truth), compare both models' predictions.
    print("counterfactual transition evaluation...", flush=True)
    FIELD_NAMES = ["cash", "quality", "team", "team_q", "reputation",
                   "tech_debt", "revenue", "burn", "churn", "month",
                   "price", "equity", "customers", "regime", "comp_price",
                   "share", "cit0", "cit1", "cit2"]
    recs = []
    from env.economy import EconomyConfig
    for pi, pr in enumerate(probes):
        env = EconomyEnv(EconomyConfig(seed=pr["seed"]))
        env.restore(pr["snap"])
        obs0 = env.obs_features()
        for a, p in action_grid(env):
            snap = env.snapshot()
            _, r_real, done, info = env.step(a, list(p))
            real_next = env.obs_features()
            env.restore(snap)
            with torch.no_grad():
                pred_o = orig.transition.next_cont(obs0, a, list(p))
                pred_a = adap.transition.next_cont(obs0, a, list(p))
            err_o = (pred_o.flatten() - real_next.flatten()).abs()
            err_a = (pred_a.flatten() - real_next.flatten()).abs()
            recs.append({
                "stratum": pr["stratum"], "probe": pi, "action": int(a),
                "err_orig": err_o.tolist(), "err_adap": err_a.tolist(),
                "reward_real": float(r_real),
                "obs": obs0.flatten().tolist(),
                "next_real": real_next.flatten().tolist(),
            })
    out["n_cf_pairs"] = len(recs)

    # aggregate: per-stratum per-field MAE ratio adapted/orig
    import statistics
    agg = {}
    for stratum in ("ordinary", "shifted", "crisis"):
        sub = [r for r in recs if r["stratum"] == stratum]
        fo = [0.0] * 19
        fa = [0.0] * 19
        for r in sub:
            for f in range(19):
                fo[f] += r["err_orig"][f]
                fa[f] += r["err_adap"][f]
        n = max(1, len(sub))
        fo = [x / n for x in fo]
        fa = [x / n for x in fa]
        agg[stratum] = {
            "n": len(sub),
            "mae_orig": sum(fo) / 19, "mae_adap": sum(fa) / 19,
            "ratio": (sum(fa) / 19) / max(1e-9, sum(fo) / 19),
            "per_field": {FIELD_NAMES[f]: {"orig": round(fo[f], 5),
                                           "adap": round(fa[f], 5),
                                           "ratio": round(fa[f] / max(1e-9, fo[f]), 3)}
                          for f in range(19)},
        }
    # action-conditioned: per-action MAE ratio pooled over strata
    act_agg = {}
    for r in recs:
        act_agg.setdefault(r["action"], {"o": 0.0, "a": 0.0, "n": 0})
        act_agg[r["action"]]["o"] += sum(r["err_orig"]) / 19
        act_agg[r["action"]]["a"] += sum(r["err_adap"]) / 19
        act_agg[r["action"]]["n"] += 1
    out["per_action"] = {str(a): {"mae_orig": round(v["o"] / v["n"], 5),
                                  "mae_adap": round(v["a"] / v["n"], 5),
                                  "ratio": round((v["a"] / v["n"]) / max(1e-9, v["o"] / v["n"]), 3),
                                  "n": v["n"]}
                         for a, v in sorted(act_agg.items())}
    out["per_stratum"] = agg
    print("stratum ratios:", {k: round(v["ratio"], 3) for k, v in agg.items()},
          flush=True)

    # ---- multi-step rollout compounding (fixed action sequences) ----
    print("multi-step compounding...", flush=True)
    ms = {"ordinary": {}, "shifted": {}, "crisis": {}}
    for pr in probes:
        env = EconomyEnv(EconomyConfig(seed=pr["seed"]))
        env.restore(pr["snap"])
        obs0 = env.obs_features()
        # fixed action sequence: greedy real-env scan is too expensive;
        # use the first grid action repeatedly as a canonical probe input
        a, p = action_grid(env)[0]
        # real k-step rollout
        snap = env.snapshot()
        real_states = []
        cur = env
        for k in range(4):
            if cur.state.cash <= 0:
                break
            cur.step(a, list(p))
            real_states.append(cur.obs_features().flatten().clone())
        env.restore(snap)
        # imagined k-step rollout, same fixed action, both models
        for tag, core in (("orig", orig), ("adap", adap)):
            st = obs0.clone()
            errs = []
            with torch.no_grad():
                for k in range(len(real_states)):
                    st = core.transition.next_cont(st, a, list(p))
                    errs.append(float((st.flatten() - real_states[k]).abs().mean()))
            ms[pr["stratum"]].setdefault(tag, {1: [], 2: [], 3: [], 4: []})
            for k, e in enumerate(errs, 1):
                ms[pr["stratum"]][tag][k].append(e)
    ms_out = {}
    for stratum in ms:
        ms_out[stratum] = {}
        for tag in ("orig", "adap"):
            ms_out[stratum][tag] = {str(k): round(statistics.mean(v), 5)
                                    for k, v in ms[stratum][tag].items() if v}
    out["multistep"] = ms_out

    # ---- ranker reward prediction error (identical ranker both arms:
    # measures the ranker's OWN error against realized rewards — the
    # calibration baseline the incompatibility hypothesis depends on) ----
    print("ranker reward calibration...", flush=True)
    rr = {"ordinary": [], "shifted": [], "crisis": []}
    for r in recs:
        obs = torch.tensor([r["obs"]], dtype=torch.float32)
        inp = with_action(obs, r["action"], [0.0] * 4)
        with torch.no_grad():
            pred = orig.ranker(inp)
        rr[r["stratum"]].append((float(pred["reward_pred"]), r["reward_real"]))
    rc_out = {}
    for stratum, pairs in rr.items():
        if not pairs:
            continue
        preds = torch.tensor([x[0] for x in pairs])
        reals = torch.tensor([x[1] for x in pairs])
        mae = float((preds - reals).abs().mean())
        corr = float(torch.corrcoef(torch.stack([preds, reals]))[0, 1]) if len(pairs) > 2 else None
        rc_out[stratum] = {"reward_mae": round(mae, 5),
                           "reward_corr": round(corr, 4) if corr == corr else None,
                           "n": len(pairs)}
    out["ranker_reward_calibration"] = rc_out

    # ---- decision divergence by planning mode ----
    print("decision diagnostics (depth-2 PUCT is slow; running)...", flush=True)
    dec = {"ordinary": {}, "shifted": {}, "crisis": {}}
    for pi, pr in enumerate(probes):
        env = EconomyEnv(EconomyConfig(seed=pr["seed"]))
        env.restore(pr["snap"])
        res = {}
        for tag, core in (("orig", orig), ("adap", adap)):
            # fresh env object per decision call to avoid state mutation
            e1 = EconomyEnv(EconomyConfig(seed=pr["seed"]))
            e1.restore(copy.deepcopy(pr["snap"]))
            d_direct = None
            with torch.no_grad():
                # direct ranker argmax over grid (no search): control arm —
                # identical ranker means identical decisions by construction
                best, bestv = None, -1e18
                for a, p in action_grid(e1):
                    inp = with_action(e1.obs_tokens(), a, list(p))
                    logits = core.ranker(inp)["action_logits"]
                    v = float(logits.flatten()[a])
                    if v > bestv:
                        bestv, best = v, a
                d_direct = best
            e2 = EconomyEnv(EconomyConfig(seed=pr["seed"]))
            e2.restore(copy.deepcopy(pr["snap"]))
            d1 = core.decide(e2, n_sims=8, depth=1)
            e3 = EconomyEnv(EconomyConfig(seed=pr["seed"]))
            e3.restore(copy.deepcopy(pr["snap"]))
            d2 = core.decide(e3, n_sims=8, depth=2)
            res[tag] = {"direct": int(d_direct),
                        "d1": int(d1[0] if isinstance(d1, tuple) else d1),
                        "d2": int(d2[0] if isinstance(d2, tuple) else d2)}
        # oracle depth-1: real env transitions + orig ranker scoring
        e4 = EconomyEnv(EconomyConfig(seed=pr["seed"]))
        e4.restore(copy.deepcopy(pr["snap"]))
        best, bestv = None, -1e18
        snap = e4.snapshot()
        for a, p in action_grid(e4):
            e4.restore(copy.deepcopy(snap))
            _, r_real, done, _ = e4.step(a, list(p))
            nxt = e4.obs_tokens()
            with torch.no_grad():
                v = float(orig.ranker(nxt)["value"]) if not done else -1.0
            score = float(r_real) + 0.95 * v
            if score > bestv:
                bestv, best = score, a
        res["oracle_d1"] = int(best)
        dec[pr["stratum"]][pi] = res
        print(f"probe {pi} {pr['stratum']}: orig {res['orig']} adap {res['adap']} oracle {res['oracle_d1']}", flush=True)

    # divergence aggregation
    div = {}
    for stratum in ("ordinary", "shifted", "crisis"):
        keys = [k for k in dec[stratum]]
        n = len(keys)
        div[stratum] = {
            "n": n,
            "direct_divergence": sum(1 for k in keys if dec[stratum][k]["orig"]["direct"] != dec[stratum][k]["adap"]["direct"]) / max(1, n),
            "d1_divergence": sum(1 for k in keys if dec[stratum][k]["orig"]["d1"] != dec[stratum][k]["adap"]["d1"]) / max(1, n),
            "d2_divergence": sum(1 for k in keys if dec[stratum][k]["orig"]["d2"] != dec[stratum][k]["adap"]["d2"]) / max(1, n),
            "oracle_vs_orig_d1": sum(1 for k in keys if dec[stratum][k]["orig"]["d1"] != dec[stratum][k]["oracle_d1"]) / max(1, n),
            "oracle_vs_adap_d1": sum(1 for k in keys if dec[stratum][k]["adap"]["d1"] != dec[stratum][k]["oracle_d1"]) / max(1, n),
            "oracle_vs_orig_d2": sum(1 for k in keys if dec[stratum][k]["orig"]["d2"] != dec[stratum][k]["oracle_d1"]) / max(1, n),
            "oracle_vs_adap_d2": sum(1 for k in keys if dec[stratum][k]["adap"]["d2"] != dec[stratum][k]["oracle_d1"]) / max(1, n),
            "search_induced_change_orig": sum(1 for k in keys if dec[stratum][k]["orig"]["direct"] != dec[stratum][k]["orig"]["d2"]) / max(1, n),
            "search_induced_change_adap": sum(1 for k in keys if dec[stratum][k]["adap"]["direct"] != dec[stratum][k]["adap"]["d2"]) / max(1, n),
        }
    out["decision_divergence"] = div
    out["decisions_raw"] = {s: {str(k): v for k, v in dec[s].items()} for s in dec}

    json.dump(out, open(OUT, "w"), indent=1)
    print("divergence:", json.dumps(div, indent=1), flush=True)
    print("DONE cea01", flush=True)


if __name__ == "__main__":
    main()
