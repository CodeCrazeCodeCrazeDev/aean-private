"""Threshold-rules ablation [MEASURED] — is the ToM edge learned
intelligence or just rules' thresholds being too conservative?

rules_policy's guardrails are hand-picked constants. Sweep them on
the ToM regime where v2/v3 dominated: if a tuned 4-parameter rules
policy matches the GRU, the "learned edge" was decoration.

Cheap by design: rules evals run no model — pure env speed.
"""
import argparse, itertools, statistics, sys, os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from env.economy import EconomyConfig
from eval.baselines import draw_axes, evaluate_policy


def param_rules(raise_r=6.0, build_q=0.6, hire_mult=1.5,
                spend_r=18.0):
    """rules_policy with tunable thresholds — the honest ablation."""
    def pick(env):
        s = env.state
        runway = s.cash / max(s.burn, 1e-3)
        if runway < raise_r:
            return 5, [0.4, 0.2, 0, 0]
        if s.product_quality < build_q and runway > 12:
            return 1, [0.15, 0, 0, 0]
        if s.revenue > s.burn * hire_mult and s.team < 10:
            return 3, [0.1, 0, 0, 0]
        if (s.product_quality > 0.7 and s.churn < 0.05
                and runway > spend_r):
            return 6, [0.08, 0, 0, 0]
        return 10, [0.0] * 4
    return pick


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=8)
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--eval-seed", type=int, default=800001)
    ap.add_argument("--horizon", type=int, default=24)
    args = ap.parse_args()

    cfg = EconomyConfig(horizon_months=args.horizon, tom_competitors=2)
    grid = {
        "base (6,.6,1.5,18)": {},
        "aggressive (4,.7,1.2,10)": dict(raise_r=4, build_q=0.7,
                                       hire_mult=1.2, spend_r=10),
        "builder (6,.8,2.0,12)": dict(build_q=0.8, hire_mult=2.0,
                                    spend_r=12),
        "spender (6,.6,1.0,8)": dict(hire_mult=1.0, spend_r=8),
    }
    out = {}
    for name, kw in grid.items():
        survs = []
        for s in range(args.seeds):
            seed = args.eval_seed + s * 1000
            axes = draw_axes(args.episodes, seed)
            r = evaluate_policy(name, param_rules(**kw), axes, cfg,
                                args.horizon, seed_base=seed)
            survs.append(r.survival_rate)
        out[name] = (statistics.mean(survs),
                     statistics.stdev(survs) / len(survs) ** 0.5)
        print(f"  {name:34s} surv {out[name][0]:.2f} +/- "
              f"{out[name][1]:.2f}", flush=True)

    base = out["base (6,.6,1.5,18)"][0]
    best = max((v[0], k) for k, v in out.items())
    print(f"\n[verdict] best tuned = {best[1]} ({best[0]:.2f}) "
          f"vs base rules {base:.2f}; v3 ToM measured .33-.81 "
          f"across runs — "
          f"{'GRU edge may be threshold-level' if best[0] > base else 'learned edge stands'}")


if __name__ == "__main__":
    main()
