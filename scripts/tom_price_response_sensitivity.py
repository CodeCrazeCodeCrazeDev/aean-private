"""tom-price-response-sensitivity-v1.

Measures whether the persistent shifted-ToM compounding-price advantage
depends on the legacy RecursiveCompetitor response to founder PRICE
actions. Synthetic mechanism sensitivity only; legacy environment behavior
is not changed and no result is real-world evidence.
"""
import argparse
import json
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from env.agent_model import RecursiveCompetitor
from env.agents import C_PRICE, C_WAIT
from env.economy import EconomyConfig, EconomyEnv
from eval.baselines import draw_axes, run_episode, rules_policy

EVAL_SEEDS = [710001, 711001, 712001, 713001,
              910001, 911001, 912001, 913001]
EPISODES_PER_SEED = 4
HORIZONS = [24, 48, 72]
RESPONSE_MODES = ["legacy", "no_price_response", "price_aware_undercut"]
ARTIFACT_RATIO = 0.2
ROBUST_RATIO = 0.8


def price_mod_policy(env):
    return 0, [0.6, 0.0, 0.0, 0.0]


class NoPriceResponseCompetitor(RecursiveCompetitor):
    """Control: founder PRICE predictions produce no special response."""

    def act(self, obs: dict) -> tuple:
        pred = self.predict_founder()
        if pred == 0:
            return C_WAIT, [0.0]
        return super().act(obs)


class PriceAwareUndercutCompetitor(RecursiveCompetitor):
    """Control: respond to price moves by targeting 5% below leader price."""

    def act(self, obs: dict) -> tuple:
        pred = self.predict_founder()
        if pred == 0:
            leader = max(float(obs.get("leader_price", 1.0)), 0.1)
            own = max(float(obs.get("price", 1.0)), 0.1)
            ratio = max(0.6, min(1.4, 0.95 * leader / own))
            return C_PRICE, [ratio - 0.6]
        if pred == 6:
            from env.agents import C_SPEND
            return C_SPEND, [0.15]
        if pred in (1, 5):
            from env.agents import C_BUILD
            return C_BUILD, [0.1]
        if obs["share"] < 0.15 and obs["price"] > obs["leader_price"]:
            return C_PRICE, [0.9]
        return C_WAIT, [0.0]


def install_response_mode(env, mode):
    if mode == "legacy":
        return
    cls = {"no_price_response": NoPriceResponseCompetitor,
           "price_aware_undercut": PriceAwareUndercutCompetitor}[mode]
    for i in range(min(env.cfg.tom_competitors, len(env.competitors))):
        env.competitors[i]["agent"] = cls(env.rng)


def controlled_policy(base_policy, mode):
    def pick(env):
        if not getattr(env, "_tom_response_installed", False):
            install_response_mode(env, mode)
            env._tom_response_installed = True
        return base_policy(env)
    return pick


def run_cell(policy, axes_list, cfg, horizon, seed_base):
    eps = []
    for i, axes in enumerate(axes_list):
        ep_cfg = EconomyConfig(**{**vars(cfg), "horizon_months": horizon,
                                  "seed": seed_base + i})
        env = EconomyEnv(ep_cfg)
        out = run_episode(env, axes, policy, horizon)
        obs = env.obs_features()[0].tolist()
        comp_price = sum(c["firm"].price for c in env.competitors) / max(1, len(env.competitors))
        eps.append({"died": out.died, "death": out.death,
                    "ret": out.total_reward, "end_cash": env.state.cash,
                    "end_price": env.state.price, "end_revenue": env.state.revenue,
                    "end_customers": sum(env.customers), "end_share": obs[15],
                    "mean_competitor_price": comp_price})
    n = len(eps)
    return {"episodes": eps,
            "survival": sum(not e["died"] for e in eps) / n,
            "mean_return": sum(e["ret"] for e in eps) / n,
            "mean_end_cash": sum(e["end_cash"] for e in eps) / n,
            "mean_end_price": sum(e["end_price"] for e in eps) / n,
            "mean_end_revenue": sum(e["end_revenue"] for e in eps) / n,
            "mean_end_customers": sum(e["end_customers"] for e in eps) / n,
            "mean_end_share": sum(e["end_share"] for e in eps) / n,
            "mean_competitor_price": sum(e["mean_competitor_price"] for e in eps) / n,
            "death_rate": sum(e["died"] for e in eps) / n}


def aggregate(cell):
    keys = ("survival", "mean_return", "mean_end_cash", "mean_end_price",
            "mean_end_revenue", "mean_end_customers", "mean_end_share",
            "mean_competitor_price", "death_rate")
    return {k: statistics.mean(seed[k] for seed in cell.values()) for k in keys}


def paired_stats(results):
    """Within-mode 72-month moderate-hike minus rules statistics."""
    out = {}
    for mode in RESPONSE_MODES:
        mod = results[mode]["72"]["price_mod_p06"]["aggregate"]
        rul = results[mode]["72"]["rules"]["aggregate"]
        out[mode] = {"return_excess": mod["mean_return"] - rul["mean_return"],
                     "survival_diff": mod["survival"] - rul["survival"],
                     "share_diff": mod["mean_end_share"] - rul["mean_end_share"]}
    return out


def classify(stats):
    legacy_excess = stats["legacy"]["return_excess"]
    controls = ["no_price_response", "price_aware_undercut"]
    artifact = []
    robust = []
    for mode in controls:
        s = stats[mode]
        reduced = (s["return_excess"] <= 0.0
                   or (legacy_excess > 0
                       and s["return_excess"] <= ARTIFACT_RATIO * legacy_excess))
        persists = (s["return_excess"] > 0 and s["survival_diff"] >= 0
                    and legacy_excess > 0
                    and s["return_excess"] >= ROBUST_RATIO * legacy_excess)
        if reduced and s["survival_diff"] <= 0:
            artifact.append(mode)
        if persists:
            robust.append(mode)
    if len(artifact) == len(controls):
        return "TOM_PRICE_ADVANTAGE_RESPONSE_ARTIFACT"
    if len(robust) == len(controls):
        return "TOM_PRICE_ADVANTAGE_ROBUST_TO_RESPONSE"
    return "MIXED_RESPONSE_SENSITIVITY"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/tom_price_response_sensitivity.json")
    ap.add_argument("--eval-seeds", default=",".join(map(str, EVAL_SEEDS)))
    ap.add_argument("--episodes-per-seed", type=int, default=EPISODES_PER_SEED)
    ap.add_argument("--horizons", default=",".join(map(str, HORIZONS)))
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()
    seeds = [int(s) for s in args.eval_seeds.split(",")]
    horizons = [int(h) for h in args.horizons.split(",")]
    if args.smoke:
        seeds, horizons, args.episodes_per_seed = seeds[:1], [24], 1
        if args.out == "data/tom_price_response_sensitivity.json":
            args.out = "data/tom_price_response_sensitivity_smoke.json"

    protocol = {
        "id": "tom-price-response-sensitivity-v1",
        "eval_seeds": seeds, "episodes_per_seed": args.episodes_per_seed,
        "horizons": horizons, "table": {"tom_competitors": 2},
        "response_modes": RESPONSE_MODES,
        "policies": ["price_mod_p06", "rules"],
        "control_semantics": {
            "legacy": "exact RecursiveCompetitor behavior retained",
            "no_price_response": "predicted founder PRICE causes WAIT instead of legacy C_PRICE[0.85]",
            "price_aware_undercut": "predicted founder PRICE targets 95% of observed leader price, clipped to multiplier [0.6,1.4]",
        },
        "primary_question": "does the persistent shifted-ToM moderate-price advantage depend on the legacy competitor PRICE response",
        "verdict_thresholds": {"artifact_ratio": ARTIFACT_RATIO,
                               "robust_ratio": ROBUST_RATIO},
        "scope": "synthetic mechanism sensitivity diagnostic; not architecture qualification",
        "smoke": args.smoke,
    }
    print(json.dumps({"protocol": protocol}, indent=1))
    t0 = time.time()
    cfg0 = EconomyConfig(tom_competitors=2)
    policies = {"price_mod_p06": price_mod_policy, "rules": rules_policy}
    results = {}
    for mode in RESPONSE_MODES:
        results[mode] = {}
        for horizon in horizons:
            hkey = str(horizon)
            results[mode][hkey] = {}
            for pname, base in policies.items():
                per = {}
                pol = controlled_policy(base, mode)
                for seed in seeds:
                    axes = draw_axes(args.episodes_per_seed, seed)
                    per[str(seed)] = run_cell(pol, axes, cfg0, horizon, seed)
                results[mode][hkey][pname] = {
                    "aggregate": aggregate(per), "per_seed": per}
                a = results[mode][hkey][pname]["aggregate"]
                print(f"  {mode}/h{horizon}/{pname}: surv {a['survival']:.2f} "
                      f"ret {a['mean_return']:+.2f} share {a['mean_end_share']:.3f} "
                      f"compP {a['mean_competitor_price']:.2f}", flush=True)
    stats = paired_stats(results) if "72" in results["legacy"] else {}
    verdict = classify(stats) if stats else "SMOKE_PLUMBING_ONLY"
    out = {"protocol": protocol, "results": results, "paired_stats": stats,
           "verdict": verdict, "wall_seconds": time.time() - t0,
           "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    with open(args.out, "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps({"paired_stats": stats, "verdict": verdict,
                      "wall_seconds": out["wall_seconds"]}, indent=1))


if __name__ == "__main__":
    main()
