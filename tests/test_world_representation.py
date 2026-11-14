"""Executable checks for world-rep-v1 representation adapters + runner."""
import time

from ops.world_representation import (EventLogRepresentation,
                                      LatentWorldModelRepresentation,
                                      SnapshotRepresentation,
                                      StatisticalStateRepresentation,
                                      TemporalGraphRepresentation,
                                      sanitize_history, sanitize_state,
                                      shift_level)
from scripts.world_rep_task import decide, run_episode


def _stable_history(n=8):
    return [{"month": i, "cash": 1.0, "revenue": 0.05, "burn": 0.05,
             "share": 0.1, "customers": [0.1, 0.1], "reward": 0.01,
             "action": 10} for i in range(n)]


def _shifted_history(n=8):
    h = _stable_history(n)
    for r in h[-3:]:
        r["revenue"] = 0.30
        r["customers"] = [0.4, 0.4]
        r["reward"] = 0.10
    return h


def _state():
    return sanitize_state({"cash": 0.8, "revenue": 0.2, "burn": 0.05,
                           "churn": 0.05, "price": 1.0, "eff_price": 1.0,
                           "product_quality": 0.3, "team": 3.0,
                           "team_quality": 0.5, "reputation": 0.1,
                           "tech_debt": 0.0, "equity": 1.0, "month": 6})


def test_snapshot_cannot_detect_shift_by_construction():
    rep = SnapshotRepresentation()
    rep.update(_state(), _shifted_history())
    assert rep.shift_score() is None
    assert shift_level(rep.shift_score()) == "unknown"


def test_history_arms_detect_and_stay_quiet():
    for rep in (EventLogRepresentation(), TemporalGraphRepresentation()):
        rep.update(_state(), _stable_history())
        calm = rep.shift_score()
        rep.update(_state(), _shifted_history())
        hot = rep.shift_score()
        assert hot is not None and hot >= 0.67, (rep.name, hot)
        assert calm is None or calm < hot


def test_statistical_state_fires_on_residual_breach():
    rep = StatisticalStateRepresentation()
    rep.update(_state(), _stable_history())
    calm = rep.shift_score()
    # the detector is one-step-ahead: it fires when the FIRST post-shift
    # observation breaches, then the EWMA adapts (correct semantics —
    # latency measures the first detection, not persistence)
    hot_hist = _stable_history() + [_shifted_history()[-1]]
    rep.update(_state(), hot_hist)
    hot = rep.shift_score()
    assert hot is not None and hot >= 0.34
    assert calm is None or calm < hot


def test_latent_wm_never_fakes_a_score():
    rep = LatentWorldModelRepresentation()
    rep.update(_state(), _shifted_history())
    assert rep.shift_score() is None


def test_sanitization_strips_privileged_fields():
    traj = [{"month": 1, "obs": {"cash": 1.0, "revenue": 0.1,
             "burn": 0.05, "customers": [0.1], "share": 0.2},
             "action": 10, "reward": 0.01, "regime": 2,
             "hidden": {"market_size": 1}, "axes": {"x": 1}}]
    h = sanitize_history(traj)
    assert "regime" not in h[0] and "hidden" not in h[0]
    assert "axes" not in h[0]
    assert h[0]["revenue"] == 0.1


def test_fixed_policy_table():
    assert decide("none", 1.0, 0.01) == 10       # maintain
    assert decide("weak", 1.0, 0.01) == 0        # PRICE
    assert decide("strong", 1.0, 0.01) == 8      # PIVOT
    assert decide("none", 0.1, 0.05) == 5        # cash-critical RAISE
    assert decide("unknown", 1.0, 0.01) == 10    # default maintain


def test_run_episode_deterministic_and_bounded():
    a = run_episode("event_log", 11001, horizon=12)
    b = run_episode("event_log", 11001, horizon=12)
    assert a["utility"] == b["utility"]
    assert a["steps"] <= 12
    assert a["arm"] == "event_log"
    assert a["feature_cost_ms_total"] >= 0.0
