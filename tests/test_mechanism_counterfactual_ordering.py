"""Regression tests for mechanism-counterfactual-ordering-v1 plumbing."""
import random
from collections import defaultdict

from scripts.mechanism_counterfactual_ordering import (
    ARMS, CANDIDATES, PRIMARY_NAMES, _pair_outcome, replay_candidates)
from env.economy import EconomyConfig, EconomyEnv
from env.generation import sample_axes


def test_predeclared_candidate_surface_is_stable():
    names = [c["name"] for c in CANDIDATES]
    assert names == ["WAIT", "SPEND05", "SPEND15", "SPEND30", "SPEND50",
                     "BUILD15", "BUY15", "HIRE10"]
    assert "HIRE10" not in PRIMARY_NAMES
    assert len(PRIMARY_NAMES) == 7


def test_pair_outcome_excludes_realized_ties_and_counts_predicted_ties_half():
    assert _pair_outcome(0.01, 1.0) is None
    assert _pair_outcome(1.0, 0.01) == 0.5
    assert _pair_outcome(1.0, 0.5) == 1.0
    assert _pair_outcome(1.0, -0.5) == 0.0


def test_replay_candidates_reproduces_recorded_first_step_cash():
    rng = random.Random(123)
    env = EconomyEnv(EconomyConfig(horizon_months=20,
                                   settle_delay_months=3, seed=123))
    env.reset(axes=sample_axes(rng))
    # Advance a few months so the state has a nontrivial receivables pipeline.
    for _ in range(4):
        env.step(10, [0.0] * 4)
    snap = env.snapshot()
    feat = env.obs_features()[0].tolist()
    cash_t = env.state.cash
    action, params = 6, [0.15, 0.0, 0.0, 0.0]
    env.step(action, list(params))
    rec = {"snap": snap, "feat": feat, "cash_t": cash_t, "t": env.state.month - 1,
           "action": action, "params": params, "cash_next": env.state.cash}
    rows, max_err = replay_candidates(env, [rec], k=4)
    assert len(rows) == 1
    assert max_err < 1e-9
    spend = rows[0]["candidates"]["SPEND15"]
    if spend["feasible"]:
        assert spend["steps_replayed"] >= 2


def test_score_rows_orders_perfect_predictions():
    from scripts.mechanism_counterfactual_ordering import score_rows
    row = {"rec_index": 0, "t": 3, "cash_t": 2.0, "floor": 1.0,
           "recorded_replay_cash_abs_err": 0.0,
           "candidates": {
               "SPEND15": {"feasible": True, "min_margin": 0.8, "unsafe": False,
                        "trough_rel": 1, "spend_amount": 0.3},
               "BUILD15": {"feasible": True, "min_margin": 0.5, "unsafe": False,
                           "trough_rel": 1, "spend_amount": 0.3},
           }}
    predictions = {a: defaultdict(dict) for a in ARMS}
    for arm in ARMS:
        predictions[arm][0]["SPEND15"] = {"min_margin": 0.8, "unsafe": False}
        predictions[arm][0]["BUILD15"] = {"min_margin": 0.5, "unsafe": False}
    metrics, diag = score_rows([row], predictions)
    assert metrics["constructed"]["pair_count"] == 1
    assert metrics["constructed"]["pair_accuracy"] == 1.0
    assert diag["unsafe_rate"] == 0.0
