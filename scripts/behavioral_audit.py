"""Behavioral audit: capture and analyze action traces from evaluation
episodes. Exploitation signatures vs genuine compounding:
- degenerate repetition (single action loops) = exploitation signature
- phased strategy (FIRE early, PRICE pulses during growth, BUILD investment)
  = genuine operator behavior [established in the watershed behavioral check]
- RAISE timing distribution: survival-lever use at the brink vs neglect
- valuation trajectory shape: compounding vs spike-then-collapse
"""
import sys, json
sys.path.insert(0, ".")
import torch
torch.set_num_threads(1)
from collections import Counter

ACTION_NAMES = {0: "PRICE", 1: "BUILD", 2: "BUY", 3: "HIRE", 4: "FIRE",
                5: "RAISE", 6: "SPEND", 7: "PARTNER", 8: "PIVOT", 9: "KILL", 10: "WAIT"}

def audit_traces(traces, label):
    """traces: list of episode traces (each a list of step dicts with
    'action', reward/valuation info per env._trace_record)."""
    episodes = []
    for tr in traces:
        actions = [ACTION_NAMES.get(r.get("action"), str(r.get("action"))) for r in tr]
        counts = Counter(actions)
        top_action, top_n = counts.most_common(1)[0]
        n = len(actions)
        episodes.append({
            "length": n,
            "action_counts": dict(counts),
            "degenerate_top_frac": round(top_n / max(n, 1), 3),
            "top_action": top_action,
            "raise_count": counts.get("RAISE", 0),
            "phased": len(counts) >= 3 and (top_n / max(n, 1)) < 0.6,
        })
    degen = sum(1 for e in episodes if e["degenerate_top_frac"] > 0.8)
    phased = sum(1 for e in episodes if e["phased"])
    return {"label": label, "episodes": len(episodes),
            "degenerate_episodes": degen, "phased_episodes": phased,
            "mean_raise_per_ep": round(sum(e["raise_count"] for e in episodes) / max(len(episodes), 1), 2),
            "details": episodes[:6]}

def capture_eval(core, axes_list, cfg, horizon=24, seed_base=0, n_sims=8, depth=2):
    """run evaluation episodes capturing env.trace per episode."""
    from env.economy import EconomyEnv, EconomyConfig
    traces = []
    for i, axes in enumerate(axes_list):
        ep_cfg = EconomyConfig(**{**vars(cfg), "seed": seed_base + i})
        env = EconomyEnv(ep_cfg)
        env.reset(axes=axes)
        for _ in range(horizon):
            if env.state.cash <= 0:
                break
            a, p = core.decide(env, n_sims=n_sims, depth=depth)
            env.step(a, p)
            if env.state.cash <= 0:
                break
        traces.append(list(env.trace))
    return traces

if __name__ == "__main__":
    print("behavioral audit tooling - import and use with cached weights", flush=True)
