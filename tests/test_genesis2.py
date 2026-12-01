import pytest
from ops.state_separation import StateLedger
from ops.learning_levels import select_learning_level
from belief.residual_model import (apply_residual, promotion_check,
                                   enforce_constraints)


def test_reasoning_passes_never_advance_time():
    L = StateLedger()
    L.observe("obs-1")
    rs = L.begin_reasoning({"cash": 1.0})
    for i in range(4):  # four passes over the SAME observation
        rs = L.reasoning_pass(rs, f"pass-{i}")
    assert L.temporal_t == 1 and rs.k == 4  # time did not move


def test_stale_frame_rejected():
    L = StateLedger()
    L.observe("obs-1")
    rs = L.begin_reasoning({})
    L.observe("obs-2")   # world moved on
    with pytest.raises(ValueError, match="stale"):
        L.reasoning_pass(rs, "x")


def test_cheapest_learning_level():
    assert select_learning_level("wrong_fact")["level"] == "L0_evidence"
    assert select_learning_level("regime_shift_error")["level"] == "L3_statistical"
    assert select_learning_level("residual_pattern")["level"] == "L4_neural_head"
    # escalation only with evidence
    assert select_learning_level("miscalibrated_forecast",
        cheaper_level_failed=True)["level"] == "L4_neural_head"


def test_residual_constraints_and_promotion():
    out = apply_residual({"cash": 0.5}, {"cash": -2.0}, {"cash": (0.0, 8.0)})
    assert out["cash"] == 0.0   # impossible negative clamped
    nan = enforce_constraints({"cash": float("nan")}, {"cash": (0.0, 8.0)})
    assert nan["cash"] == 0.0
    assert promotion_check(0.4, 0.3)["promote"] is True
    assert promotion_check(0.4, 0.39)["promote"] is False  # below margin

