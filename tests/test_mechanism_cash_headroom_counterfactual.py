"""Regression tests for mechanism-cash-headroom-counterfactual plumbing."""
import random

from scripts.mechanism_cash_headroom_counterfactual import (
    GRID, _grid_key, eval_headroom_cell, predicted_spend_path,
    replay_spend_grid)
from belief.forecaster import PersistTransition
from env.economy import EconomyConfig, EconomyEnv
from env.generation import sample_axes


def _record_with_snapshot(delay=3):
    rng = random.Random(123)
    env = EconomyEnv(EconomyConfig(horizon_months=20,
                                   settle_delay_months=delay, seed=123))
    env.reset(axes=sample_axes(rng))
    for _ in range(4):
        env.step(10, [0.0] * 4)
    snap = env.snapshot()
    feat = env.obs_features()[0].tolist()
    cash_t = env.state.cash
    action, params = 10, [0.0] * 4
    env.step(action, list(params))
    return {"snap": snap, "feat": feat, "cash_t": cash_t,
            "t": env.state.month - 1, "action": action, "params": params,
            "cash_next": env.state.cash, "obs": env.obs_tokens(),
            "rev_seq": [0.0] * 20, "feat_seq": [feat],
            "act_seq": [action]}


def test_grid_is_uniform_and_includes_wait():
    assert GRID[0] == 0.0
    assert GRID[-1] == 0.5
    assert len(GRID) == 11
    assert all(round(GRID[i + 1] - GRID[i], 8) == 0.05
               for i in range(len(GRID) - 1))


def test_replay_spend_grid_marks_wait_admissible_and_full_surface():
    scratch = EconomyEnv(EconomyConfig(horizon_months=200,
                                       settle_delay_months=3))
    rec = _record_with_snapshot(delay=3)
    rows = replay_spend_grid(scratch, [rec], k=5)
    assert len(rows) == 1
    row = rows[0]
    assert len(row["outcomes"]) == len(GRID)
    wait = row["outcomes"][_grid_key(0.0)]
    assert wait["admissible"] is True
    assert wait["steps_replayed"] >= 2
    assert row["gate_boundary"] in GRID


def test_predicted_spend_path_shape_for_wait_and_spend():
    rec = _record_with_snapshot(delay=3)
    trans = PersistTransition()
    arms = {"persist": trans}
    wait_path = predicted_spend_path(arms, "persist", rec, 0.0, 5)
    spend_path = predicted_spend_path(arms, "persist", rec, 0.15, 5)
    assert len(wait_path) == len(spend_path) == 5
    assert all(isinstance(x, int) for x in wait_path + spend_path)


class _CtxPersist:
    def __init__(self):
        self.base = PersistTransition()

    def next_bins(self, obs, a, p, ctx=None):
        return self.base.next_bins(obs, a, p)


def test_eval_headroom_cell_returns_arm_metrics():
    scratch_rec = _record_with_snapshot(delay=3)
    arms = {name: _CtxPersist() for name in (
        "persist", "stale", "retrain_plain", "pooled", "constructed",
        "constructed_feat", "oracle", "gru_pooled")}
    res = eval_headroom_cell([scratch_rec], 5, arms, 3)
    assert res["n_snapshots"] == 1
    assert "frontier_mae" in res["arms"]["persist"]
    assert "gate_saturation_rate" in res["diagnostics"]
