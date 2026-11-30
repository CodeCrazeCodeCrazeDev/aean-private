"""Unit tests for belief.forecast_scoring — proper-score and coverage
math that feeds the calibration artifact."""
import numpy as np
import pytest

from belief.forecast_scoring import (brier_multiclass, log_score,
                                     bin_bias, mass_set_coverage,
                                     summarize_provider,
                                     summarize_fields)


def test_brier_perfect_is_zero():
    probs = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    actual = np.array([0, 1])
    assert brier_multiclass(probs, actual) == pytest.approx(0.0)


def test_brier_uniform_baseline():
    probs = np.full((4, 3), 1 / 3)
    actual = np.array([0, 1, 2, 0])
    # each row: (1/3-1)^2 + 2*(1/3)^2 = 4/9 + 2/9 = 6/9 = 2/3
    assert brier_multiclass(probs, actual) == pytest.approx(2 / 3)


def test_log_score_confident_wrongness_explodes():
    probs = np.array([[0.99, 0.005, 0.005]])
    assert log_score(probs, np.array([0])) == pytest.approx(
        -np.log(0.99), rel=1e-6)
    assert log_score(probs, np.array([1])) > 5.0


def test_log_score_floor_clips_zero():
    probs = np.array([[1.0, 0.0, 0.0]])
    val = log_score(probs, np.array([1]))
    assert np.isfinite(val) and val > 20.0


def test_bin_bias_signed():
    assert bin_bias(np.array([3, 5, 1]), np.array([2, 5, 3])) == \
        pytest.approx((1 + 0 - 2) / 3)


def test_mass_set_coverage_uniform():
    # uniform over 4 bins: need ceil(0.9*4)=4 bins for 0.9, 2 for 0.5
    probs = np.full((8, 4), 0.25)
    actual = np.array([0, 1, 2, 3, 0, 1, 2, 3])
    assert mass_set_coverage(probs, actual, 0.9) == pytest.approx(1.0)
    assert mass_set_coverage(probs, actual, 0.5) == pytest.approx(0.5)


def test_mass_set_coverage_concentrated():
    probs = np.array([[0.9, 0.05, 0.05]] * 4)
    actual = np.array([0, 0, 1, 0])
    # top-1 bin alone holds 0.9 of mass -> covers 3 of 4
    assert mass_set_coverage(probs, actual, 0.9) == pytest.approx(0.75)
    assert mass_set_coverage(probs, actual, 0.5) == pytest.approx(0.75)


def test_mass_set_coverage_onehot():
    probs = np.array([[1.0, 0.0, 0.0]])
    assert mass_set_coverage(probs, np.array([0]), 0.9) == 1.0
    assert mass_set_coverage(probs, np.array([1]), 0.9) == 0.0


def test_summarize_provider_keys():
    rng = np.random.default_rng(0)
    probs = rng.random((50, 5))
    probs /= probs.sum(1, keepdims=True)
    pred = probs.argmax(1)
    actual = rng.integers(0, 5, 50)
    s = summarize_provider(probs, pred, actual)
    assert set(s) >= {"n", "miss_rate", "bias", "brier", "log_score",
                      "cover_0.5", "cover_0.9"}
    assert s["n"] == 50


def test_summarize_fields_structure():
    rng = np.random.default_rng(1)
    n, nf, k = 20, 3, 4
    field_probs = {"p": rng.random((n, nf, k))}
    field_probs["p"] /= field_probs["p"].sum(-1, keepdims=True)
    field_pred = {"p": field_probs["p"].argmax(-1)}
    actual = rng.integers(0, k, (n, nf))
    out = summarize_fields(field_probs, field_pred, actual,
                           ["a", "b", "c"])
    assert set(out["p"]["fields"]) == {"a", "b", "c"}
    assert "miss_rate" in out["p"]["mean"]
