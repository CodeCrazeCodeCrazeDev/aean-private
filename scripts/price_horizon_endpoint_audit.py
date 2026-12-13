"""price-horizon-endpoint-audit-v1.

Does the synthetic advantage of repeated compounding PRICE hikes reverse at
longer horizons, or does the simulator endpoint structurally reward myopic
price exploitation? Fixed-policy synthetic diagnostic only; no training,
external evidence, production authority or qualification claim.
"""
import argparse
import json
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import draw_axes, run_episode, rules_policy

EVAL_SEEDS = [710001, 711001, 712001, 713001,
              910001, 911001, 912001, 913001]
EPISODES_PER_SEED = 4
HORIZONS = [12, 24, 48, 72]
TABLES = {"in_distribution": {}, "shifted_tom": {"tom_competitors": 2}}
MIN_SURVIVAL_DROP = 0.15
END_SHARE_COLLAPSE_RATIO = 0.5


def price_policy(p0):
    def pick(env):
        return 0, [p0, 0, 0, 0]
    return pick


def wait_policy(env):
    return 10, [0.0, 0.0, 0.0, 0.0]


POLICIES = {
    "wait_hold": wait_policy,
    "price_cut_p02": price_policy(0.2),
    "price_mod_p06": price_policy(0.6),
    "price_max_p10": price_policy(1.0),
    "rules": rules_policy,
}


def run_cell(policy, axes_list, cfg, horizon, seed_base):
    eps = []
    for i, axes in enumerate(axes_list):
        ep_cfg = EconomyConfig(**{**vars(cfg), "horizon_months": horizon,
                                  "seed": seed_base + i})
        env = EconomyEnv(ep_cfg)
        out = run_episode(env, axes, policy, horizon)
        obs = env.obs_features()[0].tolist()
        eps.append({
            "died": out.died, "death": out.death, "ret": out.total_reward,
            "months": out.months, "final_valuation": out.final_valuation,
            "end_cash": env.state.cash, "end_price": env.state.price,
            "end_revenue": env.state.revenue, "end_burn": env.state.burn,
            "end_customers": sum(env.customers), "end_share": obs[15],
        })
    n = len(eps)
    return {"episodes": eps,
            "survival": sum(not e["died"] for e in eps) / n,
            "mean_return": sum(e["ret"] for e in eps) / n,
            "mean_end_cash": sum(e["end_cash"] for e in eps) / n,
            "mean_end_price": sum(e["end_price"] for e in eps) / n,
            "mean_end_revenue": sum(e["end_revenue"] for e in eps) / n,
            "mean_end_customers": sum(e["end_customers"] for e in eps) / n,
            "mean_end_share": sum(e["end_share"] for e in eps) / n,
            "death_rate": sum(e["died"] for e in eps) / n}


def mean_metric(cells, seeds, key):
    return statistics.mean(cells[str(e)][key] for e in seeds)


def classify(results):
    """Predeclared interpretation, evaluated only after the matrix."""
    myopic_signals, exploit_signals = [], []
    for table in TABLES:
        for pol in ("price_mod_p06", "price_max_p10"):
            r24 = results[table]["24"][pol]
            r72 = results[table]["72"][pol]
            w24 = results[table]["24"]["wait_hold"]
            w72 = results[table]["72"]["wait_hold"]
            ret_gain24 = r24["mean_return"] - w24["mean_return"]
            ret_gain72 = r72["mean_return"] - w72["mean_return"]
            surv_drop72 = w72["survival"] - r72["survival"]
            share_ratio72 = (r72["mean_end_share"] /
                             max(w72["mean_end_share"], 1e-9))
            reversal = (ret_gain72 <= 0 or surv_drop72 >= MIN_SURVIVAL_DROP
                        or share_ratio72 <= END_SHARE_COLLAPSE_RATIO)
            persistent = (ret_gain72 > 0 and surv_drop72 < MIN_SURVIVAL_DROP
                          and share_ratio72 > END_SHARE_COLLAPSE_RATIO)
            if ret_gain24 > 0 and reversal:
                myopic_signals.append((table, pol))
            if persistent:
                exploit_signals.append((table, pol))
    if len(exploit_signals) == 4:
        return "PRICE_ENDPOINT_STRUCTURALLY_EXPLOITABLE"
    if len(myopic_signals) >= 2 and not exploit_signals:
        return "SHORT_HORIZON_PRICE_MYOPIA_SUPPORTED"
    return "MIXED_OR_INCONCLUSIVE_PRICE_ENDPOINT"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/price_horizon_endpoint_audit.json")
    ap.add_argument("--eval-seeds", default=",".join(map(str, EVAL_SEEDS)))
    ap.add_argument("--episodes-per-seed", type=int, default=EPISODES_PER_SEED)
    ap.add_argument("--horizons", default=",".join(map(str, HORIZONS)))
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()
    seeds = [int(s) for s in args.eval_seeds.split(",")]
    horizons = [int(h) for h in args.horizons.split(",")]
    if args.smoke:
        seeds, horizons, args.episodes_per_seed = seeds[:1], [12, 24], 1
        if args.out == "data/price_horizon_endpoint_audit.json":
            args.out = "data/price_horizon_endpoint_audit_smoke.json"

    protocol = {
        "id": "price-horizon-endpoint-audit-v1",
        "eval_seeds": seeds, "episodes_per_seed": args.episodes_per_seed,
        "horizons": horizons, "tables": TABLES,
        "policies": sorted(POLICIES),
        "price_semantics": "p0=0.2/0.6/1.0 multiply price by 0.7/1.1/1.5 each month",
        "primary_question": "does compounding price-hike advantage reverse at longer horizons or persist as a structural endpoint exploit",
        "thresholds": {"survival_drop": MIN_SURVIVAL_DROP,
                       "end_share_collapse_ratio": END_SHARE_COLLAPSE_RATIO},
        "scope": "fixed-policy synthetic diagnostic only; not architecture qualification",
        "smoke": args.smoke,
    }
    print(json.dumps({"protocol": protocol}, indent=1))
    t0 = time.time()
    results = {}
    raw = {}
    for table, kw in TABLES.items():
        results[table] = {}
        cfg0 = EconomyConfig(**kw)
        for horizon in horizons:
            hkey = str(horizon)
            results[table][hkey] = {}
            for pname, policy in POLICIES.items():
                per = {}
                for seed in seeds:
                    axes = draw_axes(args.episodes_per_seed, seed)
                    per[str(seed)] = run_cell(
                        policy, axes, cfg0, horizon, seed_base=seed)
                agg = {}
                for key in ("survival", "mean_return", "mean_end_cash",
                            "mean_end_price", "mean_end_revenue",
                            "mean_end_customers", "mean_end_share",
                            "death_rate"):
                    agg[key] = mean_metric(per, seeds, key)
                agg["per_seed"] = per
                results[table][hkey][pname] = agg
                print(f"  {table}/h{horizon}/{pname}: surv {agg['survival']:.2f} "
                      f"ret {agg['mean_return']:+.2f} share {agg['mean_end_share']:.3f}",
                      flush=True)
            raw[table] = results[table]
    verdict = (classify(results) if {"12", "24", "48", "72"}.issubset(next(iter(results.values())))
               else "SMOKE_PLUMBING_ONLY")
    out = {"protocol": protocol, "results": results, "verdict": verdict,
           "wall_seconds": time.time() - t0,
           "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    with open(args.out, "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps({"verdict": verdict, "out": args.out,
                      "wall_seconds": out["wall_seconds"]}, indent=1))


if __name__ == "__main__":
    main()
