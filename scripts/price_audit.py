"""Price audit CLI [MEASURED target] -- is the hike-only PRICE grid the
harm mechanism the decision audit names?

The dump (data/trt_w06_steps.jsonl) attributes ~65% of harmful
divergences to PRICE(p0=0.6): a +10%/month hike that is the MILDER of
the only two price cells action_grid offers -- both are increases
(p0=0.6 -> x1.1, p0=1.0 -> x1.5); holding price requires WAIT and
cutting is unreachable. The myopia claim: +10% is positive in the
1-step rewards the pairwise loss trains on, while compounding
demand/share loss arrives months later.

price-audit-v1 answers three preregistered questions on FRESH held-out
seeds (never the audit/canonical seed ranges):

  1. price response curve: on states where the ranker actually chooses
     PRICE, what do paired counterfactual branches return across a
     param sweep {0.2..1.0} (x0.7 cut .. x1.5 hike), under shared noise
     and rules follow-on? Records immediate reward AND delayed demand
     (customers/share at +1/+3/+6 months), not just the 1-step number.
  2. decision-level arms: at the same states, compare the ranker's
     chosen params against (a) hold p0=0.5, (b) the rules_policy
     choice, (c) the ranker's choice on a grid with the named harmful
     cell (0,0.6) removed.
  3. episode-level arms (paired same seeds+axes): 'asis' (phase-1's
     realized trajectory, deterministic), 'hold' (any PRICE choice is
     played as p0=0.5), 'mask' (puct on grid minus the (0,0.6) cell).
     Does masking the named cell reduce harm without collapsing the
     learned edge?

All numbers are SIMULATED paired estimates inside our own economy --
diagnosis, not a promotion gate.

    PYTHONPATH=. python scripts/price_audit.py \
        --ckpt data/ranker_ordering_trt_s5101.pt
    PYTHONPATH=. python scripts/price_audit.py --smoke
"""
import argparse
import copy
import json
import os
import sys
import time
from functools import partial

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import torch

from aean.ranker import make_ranker
from aean.planner import persist_step, puct_plan
from belief import PersistTransition
from env.economy import EconomyEnv, EconomyConfig
from env.trace import action_grid
from eval.baselines import draw_axes, rules_policy
from eval.decision_audit import ObsSeq, GAMMA, runway_bucket, NAMES

torch.set_num_threads(1)

TABLES = {
    "in_distribution": {},
    "shifted_tom": {"tom_competitors": 2},
    "shifted_citizens": {"citizen_population": 64},
    "shifted_both": {"tom_competitors": 2, "citizen_population": 64},
}

PRICE = 0
P0_GRID = [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
WATCH = (1, 3, 6)          # months into the rules follow-on to record


def _metrics(env):
    s = env.state
    return {"customers": sum(env.customers), "share": env._share(),
            "price": s.price, "revenue": s.revenue, "cash": s.cash}


def branch_traj(env, snap, a, p, cf_depth, rng_key, rep,
                gamma=GAMMA):
    """Paired branch with trajectory instrumentation: restore snapshot,
    shared rng stream, take (a,p), rules follow-on. Records immediate
    reward, discounted cf return, death, min cash, and demand metrics at
    WATCH months -- the delayed demand loss the 1-step label can't see."""
    env.restore(copy.deepcopy(snap))
    env.rng.seed(rng_key * 1_000_003 + rep)
    trlen = len(env.trace)
    _, r0, done, info = env.step(a, list(p))
    rec = {"r0": r0, "ret": r0, "min_cash": env.state.cash,
           "death": info["death"], "watch": {}}
    if 1 in WATCH:
        rec["watch"][1] = _metrics(env)
    disc = gamma
    for m in range(1, cf_depth):
        if done:
            break
        na, np_ = rules_policy(env)
        _, r, done, info = env.step(na, list(np_))
        rec["ret"] += disc * r
        disc *= gamma
        rec["min_cash"] = min(rec["min_cash"], env.state.cash)
        if m + 1 in WATCH:
            rec["watch"][m + 1] = _metrics(env)
    rec["died"] = env.state.cash <= 0 or info["death"] is not None
    del env.trace[trlen:]
    return rec


def price_probe_episode(env, axes, ranker, obsseq, step_fn, n_sims,
                        depth, horizon, cf_depth, reps, rng_key_base,
                        control_frac=0.25, control_every=4):
    """Ranker-PUCT plays an episode; at each step, if the ranker picks
    PRICE (or on the control subsample), paired-branch a p0 sweep plus
    the arm candidates from the same snapshot."""
    env.reset(axes=axes)
    obsseq.reset()
    mask_grid = lambda e: [c for c in action_grid(e)
                           if not (c[0] == PRICE
                                   and abs(c[1][0] - 0.6) < 1e-9)]
    probes, traj = [], []
    total, died, death = 0.0, False, None
    for _ in range(horizon):
        snap = env.snapshot()
        trlen = len(env.trace)
        s = env.state
        runway = s.cash / max(s.burn, 1e-3)
        seq = obsseq.seq(env)
        pr = puct_plan(ranker, seq, action_grid(env), n_sims=n_sims,
                       depth=depth, step_fn=step_fn)
        a_rk, p_rk = pr.action_idx, list(pr.params)
        a_ru, p_ru = rules_policy(env)
        month = s.month
        rec = {"month": month, "runway": runway, "a_rk": a_rk,
               "p_rk": p_rk, "a_ru": a_ru, "p_ru": p_ru}
        key = rng_key_base * 1_000_033 + month * 97
        if a_rk == PRICE:
            # candidates: param sweep + rules + masked-grid ranker choice
            cand = {"sweep": {}}
            for p0 in P0_GRID:
                cand["sweep"][p0] = _mean_branch(
                    env, snap, PRICE, [p0, 0, 0, 0], cf_depth, key,
                    reps)
            cand["rules"] = _mean_branch(env, snap, a_ru, p_ru,
                                         cf_depth, key, reps)
            pr_m = puct_plan(ranker, seq, mask_grid(env),
                             n_sims=n_sims, depth=depth,
                             step_fn=step_fn)
            rec["a_mk"], rec["p_mk"] = pr_m.action_idx, list(pr_m.params)
            cand["masked"] = _mean_branch(env, snap, pr_m.action_idx,
                                          rec["p_mk"], cf_depth, key,
                                          reps)
            rec["candidates"] = cand
            probes.append(rec)
        elif month % control_every == 0 and control_frac > 0:
            rec["control"] = True
            rec["sweep"] = {p0: _mean_branch(
                env, snap, PRICE, [p0, 0, 0, 0], cf_depth, key, reps)
                for p0 in P0_GRID}
            probes.append(rec)

        env.restore(copy.deepcopy(snap))
        del env.trace[trlen:]
        _, r, done, info = env.step(a_rk, p_rk)
        total += r
        traj.append({"month": month, **_metrics(env)})
        if done:
            died = env.state.cash <= 0 or info["death"] is not None
            death = info["death"]
            break
    return {"probes": probes, "traj": traj, "died": died,
            "death": death, "ret": total}


def _mean_branch(env, snap, a, p, cf_depth, key, reps):
    """Mean paired branch over `reps` shared noise draws."""
    acc = {"r0": 0.0, "ret": 0.0, "min_cash": 1e18, "died": 0.0,
           "watch": {}}
    for rep in range(reps):
        b = branch_traj(env, snap, a, p, cf_depth, key, rep)
        acc["r0"] += b["r0"]
        acc["ret"] += b["ret"]
        acc["min_cash"] = min(acc["min_cash"], b["min_cash"])
        acc["died"] += b["died"]
        for m, mt in b["watch"].items():
            w = acc["watch"].setdefault(
                m, {"customers": 0.0, "share": 0.0, "price": 0.0})
            w["customers"] += mt["customers"]
            w["share"] += mt["share"]
            w["price"] += mt["price"]
    out = {"r0": acc["r0"] / reps, "ret": acc["ret"] / reps,
           "min_cash": acc["min_cash"], "died": acc["died"] / reps,
           "watch": {m: {k: v / reps for k, v in mt.items()}
                     for m, mt in acc["watch"].items()}}
    return out


# ---------------- phase 2: episode-level arms ----------------

def play_arm(env, axes, ranker, obsseq, step_fn, n_sims, depth,
             horizon, grid_fn, post_fn):
    """One arm over a full episode: puct on grid_fn(env), post_fn may
    rewrite the chosen (a, p). Deterministic given the same env seed +
    axes, so 'asis' needs no replay -- phase 1 records it."""
    env.reset(axes=axes)
    obsseq.reset()
    traj, total, died, death = [], 0.0, False, None
    n_price, chosen_p0 = 0, []
    for _ in range(horizon):
        seq = obsseq.seq(env)
        pr = puct_plan(ranker, seq, grid_fn(env), n_sims=n_sims,
                       depth=depth, step_fn=step_fn)
        a, p = post_fn(pr.action_idx, list(pr.params))
        if a == PRICE:
            n_price += 1
            chosen_p0.append(p[0])
        _, r, done, info = env.step(a, p)
        total += r
        traj.append({"month": env.state.month, **_metrics(env)})
        if done:
            died = env.state.cash <= 0 or info["death"] is not None
            death = info["death"]
            break
    return {"died": died, "death": death, "ret": total,
            "n_price": n_price, "mean_p0": (sum(chosen_p0)
                                            / len(chosen_p0)
                                            if chosen_p0 else None),
            "traj": traj}


# ---------------- aggregation ----------------

def agg_probe(rows):
    """Pool phase-1 probe records across states."""
    price = [r for r in rows if r.get("a_rk") == PRICE]
    ctrl = [r for r in rows if r.get("control")]
    out = {"n_states": len(rows), "n_price_chosen": len(price),
           "n_control": len(ctrl)}
    if not price:
        return out

    # response curve: mean paired cf-return per p0 (delayed) and r0
    sweeps = [r["candidates"]["sweep"] for r in price]
    out["curve_ret"] = {p0: sum(s[p0]["ret"] for s in sweeps)
                        / len(sweeps) for p0 in P0_GRID}
    out["curve_r0"] = {p0: sum(s[p0]["r0"] for s in sweeps)
                       / len(sweeps) for p0 in P0_GRID}
    # per-state argmax (delayed): where SHOULD the price have gone?
    argmax_delayed = []
    argmax_immediate = []
    for s in sweeps:
        argmax_delayed.append(max(P0_GRID,
                                  key=lambda p0: s[p0]["ret"]))
        argmax_immediate.append(max(P0_GRID,
                                    key=lambda p0: s[p0]["r0"]))
    out["argmax_delayed_hist"] = {p0: argmax_delayed.count(p0)
                                  / len(sweeps) for p0 in P0_GRID}
    out["argmax_immediate_hist"] = {p0: argmax_immediate.count(p0)
                                    / len(sweeps) for p0 in P0_GRID}
    # arm deltas at decision level (mean paired ret diff)
    out["delta_hold_vs_chosen"] = sum(
        s[0.5]["ret"] - s[r_["p_rk"][0]]["ret"]
        for s, r_ in zip(sweeps, price)) / len(price)
    out["delta_rules_vs_chosen"] = sum(
        r_["candidates"]["rules"]["ret"]
        - r_["candidates"]["sweep"][r_["p_rk"][0]]["ret"]
        for r_ in price) / len(price)
    out["delta_masked_vs_chosen"] = sum(
        r_["candidates"]["masked"]["ret"]
        - r_["candidates"]["sweep"][r_["p_rk"][0]]["ret"]
        for r_ in price) / len(price)
    out["mask_action_hist"] = {}
    for r_ in price:
        k = NAMES[r_["a_mk"]]
        out["mask_action_hist"][k] = \
            out["mask_action_hist"].get(k, 0) + 1
    out["mask_action_hist"] = {k: v / len(price)
                               for k, v in
                               out["mask_action_hist"].items()}
    # delayed demand loss: mean watch metrics per p0 at +3/+6 months
    for m in WATCH:
        out[f"demand_at_+{m}"] = {
            p0: {"customers": sum(
                s[p0]["watch"].get(m, {}).get("customers", 0.0)
                for s in sweeps) / len(sweeps),
                 "share": sum(
                     s[p0]["watch"].get(m, {}).get("share", 0.0)
                     for s in sweeps) / len(sweeps)}
            for p0 in P0_GRID}
    # runway bucketing for the response curve
    for rb in ("low(<6)", "mid(<12)", "high"):
        sel = [r for r in price if runway_bucket(r["runway"]) == rb]
        if sel:
            ss = [r["candidates"]["sweep"] for r in sel]
            out[f"curve_ret_{rb}"] = {
                p0: sum(s[p0]["ret"] for s in ss) / len(ss)
                for p0 in P0_GRID}
    # control-group curve (states where it did NOT pick price)
    if ctrl:
        cs = [r["sweep"] for r in ctrl]
        out["control_curve_ret"] = {
            p0: sum(s[p0]["ret"] for s in cs) / len(cs)
            for p0 in P0_GRID}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--eval-seeds", default="750001,750002,750003,750004")
    ap.add_argument("--episodes", type=int, default=4)
    ap.add_argument("--tables", default="in_distribution,shifted_tom")
    ap.add_argument("--horizon", type=int, default=24)
    ap.add_argument("--sims", type=int, default=16)
    ap.add_argument("--depth", type=int, default=2)
    ap.add_argument("--cf-depth", type=int, default=12)
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--control-frac", type=float, default=0.25)
    ap.add_argument("--no-phase2", action="store_true")
    ap.add_argument("--out", default=None)
    ap.add_argument("--smoke", action="store_true",
                    help="1 seed, 2 episodes, 1 table -- plumbing probe")
    args = ap.parse_args()
    if args.smoke:
        args.eval_seeds = "750001"
        args.episodes = 2
        args.tables = "in_distribution"
        args.reps = 2
        args.cf_depth = 6

    ck = torch.load(args.ckpt, map_location="cpu", weights_only=True)
    rk = make_ranker(ck.get("kind", "gru"))
    rk.load_state_dict(ck["ranker_state"])
    rk.eval()
    kind = ck.get("kind", "gru")

    eval_seeds = [int(s) for s in args.eval_seeds.split(",")]
    table_names = [t for t in TABLES if t in args.tables.split(",")]
    persist = PersistTransition()
    step_fn = partial(persist_step, transition=persist)
    obsseq = ObsSeq(kind=kind)
    out_path = args.out or os.path.join(
        "data", f"price_audit_{os.path.basename(args.ckpt)[:20]}.json")

    protocol = {"id": "price-audit-v1", "ckpt": args.ckpt,
                "kind": kind, "eval_seeds": eval_seeds,
                "episodes_per_table": args.episodes,
                "horizon": args.horizon, "sims": args.sims,
                "depth": args.depth, "cf_depth": args.cf_depth,
                "reps": args.reps, "p0_grid": P0_GRID,
                "watch_months": WATCH, "follow_on": "rules",
                "arms": ["asis", "hold_p0=0.5", "mask(0,0.6)"],
                "smoke": args.smoke,
                "note": "SIMULATED paired estimates under rules "
                        "follow-on -- diagnosis, not a promotion gate"}
    print(json.dumps({"protocol": protocol}, indent=1), flush=True)

    mask_grid = lambda e: [c for c in action_grid(e)
                           if not (c[0] == PRICE
                                   and abs(c[1][0] - 0.6) < 1e-9)]
    hold_fn = lambda a, p: (a, [0.5, 0, 0, 0] if a == PRICE else p)

    result = {"protocol": protocol, "tables": {}}
    # incremental persistence: per-episode probes stream to a JSONL
    # sidecar and each completed table writes its own JSON -- a killed
    # run loses nothing already computed.
    probes_path = out_path.replace(".json", "_probes.jsonl")
    probe_f = open(probes_path, "w")
    t0 = time.time()
    for tname in table_names:
        cfg = EconomyConfig(horizon_months=args.horizon, **TABLES[tname])
        all_probes, eps = [], {"asis": [], "hold": [], "mask": []}
        for e in eval_seeds:
            axes_list = draw_axes(args.episodes, e)
            for i, ax in enumerate(axes_list):
                env = EconomyEnv(
                    EconomyConfig(**{**vars(cfg), "seed": e + i}))
                res = price_probe_episode(
                    env, ax, rk, obsseq, step_fn, args.sims,
                    args.depth, args.horizon, args.cf_depth,
                    args.reps, rng_key_base=e * 1_000_033 + i * 977,
                    control_frac=args.control_frac)
                for p_ in res["probes"]:
                    p_["ep_seed"] = e + i
                all_probes.extend(res["probes"])
                probe_f.write(json.dumps(
                    {"table": tname, "ep_seed": e + i,
                     "died": res["died"], "ret": res["ret"],
                     "probes": res["probes"]}) + "\n")
                probe_f.flush()
                eps["asis"].append(
                    {"died": res["died"], "ret": res["ret"],
                     "traj": res["traj"]})
                n_pr = sum(r.get("a_rk") == PRICE
                           for r in res["probes"])
                print(f"  [{tname}] e{e+i} {res['died']} ret "
                      f"{res['ret']:+.2f} probes {len(res['probes'])}"
                      f" ({n_pr} price)", flush=True)
                if not args.no_phase2:
                    for arm, gfn, pfn in (
                            ("hold", action_grid, hold_fn),
                            ("mask", mask_grid, (lambda a, p: (a, p)))):
                        env2 = EconomyEnv(
                            EconomyConfig(**{**vars(cfg),
                                             "seed": e + i}))
                        eps[arm].append(play_arm(
                            env2, ax, rk, obsseq, step_fn, args.sims,
                            args.depth, args.horizon, gfn, pfn))
        table_res = {"phase1": agg_probe(all_probes), "phase2": {}}
        for arm, rows in eps.items():
            if not rows:
                continue
            n = len(rows)
            table_res["phase2"][arm] = {
                "n_episodes": n,
                "frac_died": sum(r["died"] for r in rows) / n,
                "mean_ret": sum(r["ret"] for r in rows) / n,
                "deaths": [r.get("death") for r in rows],
            }
            if arm != "asis":
                table_res["phase2"][arm]["n_price_mean"] = sum(
                    r.get("n_price", 0) for r in rows) / n
                p0s = [r["mean_p0"] for r in rows
                       if r.get("mean_p0") is not None]
                table_res["phase2"][arm]["mean_chosen_p0"] = (
                    sum(p0s) / len(p0s) if p0s else None)
            # end-state demand: mean customers/share at last month
            lasts = [r["traj"][-1] for r in rows if r["traj"]]
            table_res["phase2"][arm]["end_customers"] = sum(
                l["customers"] for l in lasts) / len(lasts)
            table_res["phase2"][arm]["end_share"] = sum(
                l["share"] for l in lasts) / len(lasts)
        table_res["probes"] = all_probes
        result["tables"][tname] = table_res
        tpath = out_path.replace(".json", f"_{tname}.json")
        with open(tpath, "w") as f:
            json.dump({"protocol": protocol, "table": tname,
                       **table_res}, f, indent=1, default=str)
        p1 = table_res["phase1"]
        print(f"[{tname}] probes={p1['n_states']} "
              f"price={p1['n_price_chosen']} ctrl={p1['n_control']}",
              flush=True)

    probe_f.close()
    result["wall_seconds"] = time.time() - t0
    os.makedirs("data", exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(result, f, indent=1, default=str)
    print(f"\n[saved] {out_path}")

    print("\n==== PRICE AUDIT ====")
    for tname in table_names:
        p1 = result["tables"][tname]["phase1"]
        print(f"\n[{tname}] {p1['n_price_chosen']} PRICE decisions "
              f"+ {p1['n_control']} control")
        if p1["n_price_chosen"]:
            curve = p1["curve_ret"]
            best = max(curve, key=curve.get)
            print(f"  delayed ret by p0: best={best} | "
                  + " ".join(f"{p0}:{v:+.3f}" for p0, v in
                             sorted(curve.items())))
            print(f"  delta hold={p1['delta_hold_vs_chosen']:+.3f} "
                  f"rules={p1['delta_rules_vs_chosen']:+.3f} "
                  f"masked={p1['delta_masked_vs_chosen']:+.3f}")
            print(f"  masked-grid picks: {p1['mask_action_hist']}")
        for arm in ("asis", "hold", "mask"):
            a = result["tables"][tname]["phase2"].get(arm)
            if a:
                print(f"  {arm:5s} died {a['frac_died']:.2f} "
                      f"ret {a['mean_ret']:+.2f} "
                      f"end_share {a['end_share']:.3f}")


if __name__ == "__main__":
    main()
