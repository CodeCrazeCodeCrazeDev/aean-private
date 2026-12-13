"""Model-free contextual-bandit control challenge for the synthetic ToM edge.

Predeclared diagnostic only. The bandit learns online inside each simulated
cell from environment reward; it uses no transition model, planner, sequence
model, external evidence or neural training. Rules controls are freshly
paired on the same worlds. Frozen ranker results are loaded only as a
same-protocol reference, not rerun.
"""
import argparse
import hashlib
import json
import math
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
sys.path.insert(0, os.path.dirname(__file__))

import canonical_verdict as cv
from env.economy import EconomyEnv, EconomyConfig
from eval.bandit import ConservativeLinearBandit, random_safe_policy
from eval.baselines import draw_axes, run_episode, rules_policy
from eval.track import ObservableEnv

DEFAULT_EVAL_SEEDS = list(cv.EVAL_SEEDS) + [910001, 911001, 912001, 913001]
MIN_DELTA = cv.MIN_DELTA


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def exact_signflip_p(values):
    """Exact two-sided paired sign-flip p using absolute mean statistic."""
    vals = [v for v in values if abs(v) > 1e-12]
    n = len(vals)
    if n == 0:
        return float("nan"), 0
    obs = abs(sum(vals) / n)
    total = 2 ** n
    extreme = 0
    for mask in range(total):
        ss = 0.0
        for i, v in enumerate(vals):
            ss += v if (mask >> i) & 1 else -v
        if abs(ss / n) >= obs - 1e-12:
            extreme += 1
    return min(1.0, extreme / total), n


def run_online_episode(env, axes, policy, horizon):
    """run_episode semantics plus reward feedback for online bandits."""
    env.reset(axes=axes)
    proxy = ObservableEnv(env)
    if hasattr(policy, "start_episode"):
        policy.start_episode()
    total, decide_t, steps = 0.0, 0.0, 0
    died, death = False, None
    action_trace = []
    for _ in range(horizon):
        t0 = time.perf_counter()
        a, p = policy(proxy)
        decide_t += time.perf_counter() - t0
        steps += 1
        action_trace.append({"a": a, "p": list(p)})
        _, r, done, info = env.step(a, list(p))
        if hasattr(policy, "observe"):
            policy.observe(r, done=done, info=info)
        total += r
        if done:
            died = env.state.cash <= 0 or info["death"] is not None
            death = info["death"]
            break
    return {"died": died, "death": death, "ret": total,
            "months": env.state.month, "actions": action_trace,
            "val": env.trajectory[-1]["val"] if env.trajectory else 0.0,
            "dec_ms": decide_t / max(steps, 1) * 1000}


def run_cell_online(policy, axes_list, cfg, horizon, seed_base):
    t0 = time.time()
    eps = []
    for i, axes in enumerate(axes_list):
        ep_cfg = EconomyConfig(**{**vars(cfg), "seed": seed_base + i})
        env = EconomyEnv(ep_cfg)
        ep = run_online_episode(env, axes, policy, horizon)
        cash = [r["obs"]["cash"] for r in env.trace]
        ep["min_cash"] = min(cash) if cash else ep_cfg.starting_cash
        ep["neg_cash"] = bool(cash and min(cash) <= 0)
        eps.append(ep)
    n = len(eps)
    counts = dict(getattr(policy, "counts", {}))
    action_counts = dict(getattr(policy, "action_counts", {}))
    return {"episodes": eps,
            "survival": sum(not e["died"] for e in eps) / n,
            "p_cash_neg": sum(e["neg_cash"] for e in eps) / n,
            "mean_min_cash": sum(e["min_cash"] for e in eps) / n,
            "mean_return": sum(e["ret"] for e in eps) / n,
            "mean_months": sum(e["months"] for e in eps) / n,
            "mean_dec_ms": sum(e["dec_ms"] for e in eps) / n,
            "policy_counts": counts, "action_counts": action_counts,
            "cell_seconds": time.time() - t0}


def summarize_cells(cells):
    return {"survival_mean": statistics.mean(c["survival"] for c in cells),
            "p_cash_neg_mean": statistics.mean(c["p_cash_neg"] for c in cells),
            "mean_return": statistics.mean(c["mean_return"] for c in cells),
            "mean_dec_ms": statistics.mean(c["mean_dec_ms"] for c in cells)}


def make_arm(name, seed):
    if name == "bandit_guarded":
        return ConservativeLinearBandit(seed=seed, citizen_gate=True)
    if name == "bandit_ungated":
        return ConservativeLinearBandit(seed=seed, citizen_gate=False)
    if name == "random_safe":
        return random_safe_policy(seed=seed)
    if name == "rules":
        return rules_policy
    raise ValueError(name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes-per-table", type=int, default=cv.EPISODES_PER_TABLE)
    ap.add_argument("--eval-seeds", default=",".join(map(str, DEFAULT_EVAL_SEEDS)))
    ap.add_argument("--horizon", type=int, default=cv.HORIZON)
    ap.add_argument("--arms", default="bandit_guarded,bandit_ungated,random_safe")
    ap.add_argument("--out", default="data/model_free_bandit_control.json")
    ap.add_argument("--ranker-reference", default="data/ranker_ordering_eval_defer.json")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    eval_seeds = [int(s) for s in args.eval_seeds.split(",")]
    if args.smoke:
        eval_seeds = eval_seeds[:1]
        args.episodes_per_table = 1
        if args.out == "data/model_free_bandit_control.json":
            args.out = "data/model_free_bandit_control_smoke.json"

    ref_sha = (sha256(args.ranker_reference)
               if os.path.exists(args.ranker_reference) else None)
    protocol = {
        "id": "model-free-bandit-control-v1",
        "eval_seeds": eval_seeds,
        "canonical_reference_eval_seeds": list(cv.EVAL_SEEDS),
        "episodes_per_table": args.episodes_per_table,
        "horizon": args.horizon,
        "tables": cv.TABLES,
        "arms": ["rules"] + args.arms.split(","),
        "bandit_hyperparameters": {"lr": 0.10, "baseline_lr": 0.20,
                                   "rules_bias": 2.0, "advantage_clip": 1.0,
                                   "weight_decay": 1e-4},
        "online_scope": "fresh bandit per table/eval-seed cell; adaptation may persist across episodes inside that cell only",
        "ranker_reference": args.ranker_reference,
        "ranker_reference_sha256": ref_sha,
        "note": "synthetic model-free control only; no real evidence or qualification",
        "smoke": args.smoke,
    }
    print(json.dumps({"protocol": protocol}, indent=1))

    tables = {t: EconomyConfig(horizon_months=args.horizon, **kw)
              for t, kw in cv.TABLES.items()}
    arms = args.arms.split(",")
    t0 = time.time()
    rules_cells, arm_cells = {}, {a: {} for a in arms}
    for tname, cfg in tables.items():
        for e in eval_seeds:
            axes = draw_axes(args.episodes_per_table, e)
            rc = run_cell_online(rules_policy, axes, cfg, args.horizon, e)
            rules_cells[(tname, e)] = rc
            print(f"  [rules] {tname}/e{e}: surv {rc['survival']:.2f}", flush=True)
            for arm in arms:
                policy = make_arm(arm, seed=e + len(arm) * 1009)
                cell = run_cell_online(policy, axes, cfg, args.horizon, e)
                arm_cells[arm][(tname, e)] = cell
                print(f"  [{arm}] {tname}/e{e}: surv {cell['survival']:.2f} "
                      f"pneg {cell['p_cash_neg']:.2f} ret {cell['mean_return']:+.2f}",
                      flush=True)

    results, flat = {}, []
    for arm in arms:
        results[arm] = {}
        for tname in tables:
            deltas, pneg, mincash, rets, exact_vals = [], [], [], [], []
            for e in eval_seeds:
                c, r = arm_cells[arm][(tname, e)], rules_cells[(tname, e)]
                deltas.append(c["survival"] - r["survival"])
                pneg.append(c["p_cash_neg"] - r["p_cash_neg"])
                mincash.append(c["mean_min_cash"] - r["mean_min_cash"])
                rets.append(c["mean_return"] - r["mean_return"])
                exact_vals.append(c["survival"] - r["survival"])
            md = statistics.mean(deltas)
            se = (statistics.stdev(deltas) / math.sqrt(len(deltas))
                  if len(deltas) > 1 else float("nan"))
            p_exact, n_nonzero = exact_signflip_p(exact_vals)
            results[arm][tname] = {
                "delta_mean": md, "delta_se": se, "ci95": cv.ci95(md, se),
                "p_exact_signflip": p_exact, "n_nonzero_cells": n_nonzero,
                "n_paired_eval_cells": len(deltas), "per_cell_deltas": deltas,
                "p_cash_neg_gap_mean": statistics.mean(pneg),
                "mean_min_cash_gap_mean": statistics.mean(mincash),
                "mean_return_gap_mean": statistics.mean(rets),
                "arm_cell_summary": summarize_cells(
                    [arm_cells[arm][(tname, e)] for e in eval_seeds]),
                "rules_cell_summary": summarize_cells(
                    [rules_cells[(tname, e)] for e in eval_seeds]),
            }
            flat.append((arm, tname))
    adj = cv.holm_adjust([results[a][t]["p_exact_signflip"] for a, t in flat])
    for (a, t), padj in zip(flat, adj):
        d = results[a][t]
        d["p_holm_exact"] = padj
        d["significant_win"] = d["delta_mean"] >= MIN_DELTA and padj < 0.05
        d["significant_loss"] = d["delta_mean"] < 0 and padj < 0.05

    g = results.get("bandit_guarded", {})
    citizen_ok = False
    if g:
        citizen_ok = all(
            g[t]["delta_mean"] >= -0.05 and g[t]["p_cash_neg_gap_mean"] <= 0.05
            for t in ("shifted_citizens", "shifted_both") if t in g)
    tom_win = bool(g.get("shifted_tom", {}).get("significant_win"))
    any_loss = any(d.get("significant_loss") for d in g.values())
    if tom_win and citizen_ok and not any_loss:
        verdict = "MODEL_FREE_COMPETITIVE"
    else:
        verdict = "MODEL_FREE_INSUFFICIENT"

    ranker_reference = None
    if os.path.exists(args.ranker_reference):
        ref = json.load(open(args.ranker_reference))
        ranker_reference = ref.get("deltas", {}).get("trt_w06_defer")

    out = {"protocol": protocol, "results": results,
           "verdict": {"text": verdict,
                       "bandit_guarded_tom_win": tom_win,
                       "bandit_guarded_citizen_ok": citizen_ok,
                       "bandit_guarded_any_significant_loss": any_loss},
           "ranker_reference_trt_w06_defer": ranker_reference,
           "rules_cells": {";".join(map(str, k)): v for k, v in rules_cells.items()},
           "arm_cells": {a: {";".join(map(str, k)): v
                             for k, v in arm_cells[a].items()} for a in arms},
           "wall_seconds": time.time() - t0,
           "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    with open(args.out, "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps({"verdict": verdict, "out": args.out,
                      "wall_seconds": out["wall_seconds"]}, indent=1))


if __name__ == "__main__":
    main()
