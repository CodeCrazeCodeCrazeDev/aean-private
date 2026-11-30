"""Trajectory corpus: load/save episodes in the trace JSONL schema, plus a
synthetic-history generator.

Real-data calibration needs actual historical company trajectories; until a
corpus is sourced, `generate_history` replays the env under a scripted
'founder' policy to produce schema-identical records. The loader and
counterfactual-consistency machinery are the same either way -- real data
drops in without code changes.
"""

import json
import random
from dataclasses import dataclass

import torch

from .economy import EconomyEnv, EconomyConfig
from .generation import sample_axes
from .history import validate_episode


def load_trajectories(path: str) -> list:
    out = []
    with open(path, encoding="utf-8") as f:
        for ln, line in enumerate(f):
            line = line.strip()
            if not line:
                continue
            try:
                ep = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"line {ln}: invalid JSON") from exc
            errs = validate_episode(ep)
            if errs:
                raise ValueError(f"line {ln}: invalid episode: "
                                 f"{errs[:3]}")
            if ep.get("meta", {}).get("source") == "sec-edgar" and (
                    ep.get("outcome", {}).get("died") is not None or
                    any(not s.get("known_at") or not s.get("facts")
                        or "action_basis" not in s
                        for s in ep.get("steps", []))):
                raise ValueError("legacy SEC corpus lacks as-of and provenance; re-ingest safely")
            out.append(ep)
    return out


def scripted_founder(state, rng: random.Random) -> tuple:
    """A mediocre-but-not-random founder policy for generating 'historical'
    trajectories: raises when cash is low, builds quality, prices near 1,
    never kills. Deliberately suboptimal -- the corpus should contain
    failure, not genius."""
    s = state
    runway = s.cash / max(s.burn, 1e-3)
    if runway < 6 and rng.random() < 0.7:
        return 5, [0.4, 0.2, 0, 0]                       # RAISE
    if s.product_quality < 0.6 and rng.random() < 0.4:
        return 1, [0.15, 0, 0, 0]                        # BUILD
    if rng.random() < 0.2:
        return 6, [0.08, 0, 0, 0]                        # SPEND
    if s.revenue > s.burn * 1.5 and rng.random() < 0.3:
        return 3, [0.1, 0, 0, 0]                         # HIRE
    return 10, [0.0, 0, 0, 0]                            # WAIT


def generate_history(path: str, n_episodes: int, seed: int = 0,
                     horizon: int = 36) -> int:
    """Write n_episodes of schema-identical 'historical' trajectories."""
    rng = random.Random(seed)
    env = EconomyEnv(EconomyConfig(horizon_months=horizon, seed=seed))
    written = 0
    with open(path, "w", encoding="utf-8") as f:
        for _ in range(n_episodes):
            env.reset(axes=sample_axes(rng))
            steps = []
            for _ in range(horizon):
                a, p = scripted_founder(env.state, rng)
                env.step(a, p)
                rec = copy_record(env.trace[-1])
                steps.append(rec)
                if env.state.cash <= 0 or env.state.month >= horizon:
                    break
            ep = {"meta": {"source": "synthetic_history"},
                  "axes": vars(env.spec.axes),
                  "hidden": {"market_size": env.spec.market_size,
                             "price_sensitivity": env.spec.price_sensitivity,
                             "competitor_strength": env.spec.competitor_strength,
                             "base_growth": env.spec.base_growth},
                  "steps": steps,
                  "outcome": {"months": env.state.month,
                              "final_cash": env.state.cash,
                              "valuation": env.trajectory[-1]["val"],
                              "died": env.state.cash <= 0}}
            f.write(json.dumps(ep) + "\n")
            written += 1
    return written


def copy_record(rec: dict) -> dict:
    return json.loads(json.dumps(rec))


def consistency_pairs(episodes: list):
    """Yield (context_tokens_fn, target_tokens_fn)-style supervision pairs:
    each consecutive (obs_t, obs_{t+1}) is a world-model training target;
    the taken action anchors the counterfactual-consistency loss."""
    for ep in episodes:
        steps = ep["steps"]
        for t in range(len(steps) - 1):
            yield {
                "obs_t": steps[t]["obs"],
                "obs_t1": steps[t + 1]["obs"],
                "action": steps[t]["action"],
                "params": steps[t]["params"],
                "axes": ep["axes"],
            }
