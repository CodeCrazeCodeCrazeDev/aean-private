"""Episode instrumentation and counterfactual replay.

TraceLogger writes full decision traces (obs, action, params, reward,
valuation, hidden truths, sector axes) as JSONL -- the raw material for
belief-calibration training and real-data calibration.

counterfactual_replay clones the env at a decision point and rolls out an
alternative action: the machinery behind counterfactual-consistency
training on real trajectories, and later the MCTS planner.
"""

import copy
import json
from dataclasses import dataclass


class TraceLogger:
    def __init__(self, path: str | None = None):
        self.path = path
        self.episodes = []

    def log_episode(self, env, meta: dict | None = None):
        ep = {
            "meta": meta or {},
            "axes": vars(env.spec.axes),
            "hidden": {
                "market_size": env.spec.market_size,
                "price_sensitivity": env.spec.price_sensitivity,
                "competitor_strength": env.spec.competitor_strength,
                "base_growth": env.spec.base_growth,
                "raise_difficulty": env.spec.raise_difficulty,
            },
            "steps": list(env.trace),   # copy: env.trace keeps growing
            "outcome": {
                "months": env.state.month,
                "final_cash": env.state.cash,
                "valuation": env.trajectory[-1]["val"] if env.trajectory else 0.0,
                "died": env.state.cash <= 0,
            },
        }
        self.episodes.append(ep)
        if self.path:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(ep) + "\n")
        return ep


@dataclass
class BranchResult:
    action: int
    params: list
    horizon: int
    end_value: float
    died: bool
    death: str | None
    mean_reward: float


def counterfactual_replay(env, branch_snapshot: dict, action: int,
                          params: list, horizon: int,
                          policy=None) -> BranchResult:
    """Restore env to `branch_snapshot`, apply an alternative action, roll
    out `horizon` months under `policy` (or WAIT afterwards if None), and
    report the outcome. Used for counterfactual-consistency training: real
    history anchors the taken branch; the world model's predictions on
    untaken branches must stay consistent with what followed."""
    env.restore(copy.deepcopy(branch_snapshot))
    rewards, died, death = [], False, None
    s, r, done, info = env.step(action, list(params))
    rewards.append(r)
    if done:
        died, death = info["death"] is not None, info["death"]
    for _ in range(horizon - 1):
        if done:
            break
        if policy is not None:
            a, p = policy(env)
        else:
            a, p = 10, [0.0] * 4          # WAIT
        s, r, done, info = env.step(a, list(p))
        rewards.append(r)
        if done and info["death"]:
            died, death = True, info["death"]
    return BranchResult(
        action=action, params=list(params), horizon=len(rewards),
        end_value=info["valuation"], died=died, death=death,
        mean_reward=sum(rewards) / len(rewards))


def action_grid(env) -> list:
    """The candidate set a planner or replay harness searches over:
    one representative parameterization per action type.

    Deliberate exclusions: BUY(2) and KILL(9) are not in the grid --
    search and replay never consider acquisitions or shutdowns. That
    is a coverage bound on every planner result produced over this
    grid, not an oversight; widening it changes the frozen canonical
    comparison and goes through a declared protocol change."""
    grid = [(a, p) for a, p in [
        (0, [1.0, 0, 0, 0]), (0, [0.6, 0, 0, 0]),
        (1, [0.1, 0, 0, 0]), (1, [0.25, 0, 0, 0]),
        (3, [0.1, 0, 0, 0]), (4, [0.15, 0, 0, 0]),
        (5, [0.3, 0.2, 0, 0]), (6, [0.1, 0, 0, 0]),
        (7, [0.5, 0, 0, 0]), (8, [0.5, 0, 0, 0]),
        (10, [0.0, 0, 0, 0]),
    ]]
    extra = getattr(getattr(env, "cfg", None), "action_grid_extra_cells", ())
    for a, p in extra:
        grid.append((a, list(p)))
    return grid
