"""Unit tests for jepa-channel-controls-v2 paired screen machinery."""
import numpy as np
import torch

from scripts.jepa_channel_paired import (
    CONDITIONS, classify_tradeoffs, corruption_observations, discordance,
    goodness_rates, paired_summary, union_rates)
from scripts.jepa_channel_controls import B, F


def test_goodness_rates_use_split_calibration_lower_tail():
    cal = np.linspace(0.8, 1.0, 40)
    test = {c: np.linspace(0.8, 1.0, 40) for c in CONDITIONS}
    test["extreme"] = np.zeros(40)
    row = goodness_rates(cal, test, 0.05)
    assert 0.0 <= row["clean"]["flag_rate"] <= 0.08
    assert row["extreme"]["flag_rate"] == 1.0
    assert row["small_corruption_mean_flag"] >= 0.0


def test_union_rates_are_schema_or_split_calibrated_knn():
    schema = {c: np.zeros(8) for c in CONDITIONS}
    knn = {c: np.zeros(8) for c in CONDITIONS}
    schema["field_zero"][3] = 1.0
    # clean calibration badness in [0, 0.7]; test rows at 2.0 are bad.
    cal_schema = np.zeros(8)
    cal_knn = np.linspace(0.0, 0.7, 8)
    knn["bin_flip"] = np.array([2.0] * 8)
    row, flags = union_rates(schema, knn, cal_schema, cal_knn, 0.05)
    assert row["field_zero"]["flag_rate"] == 0.125
    assert row["bin_flip"]["flag_rate"] == 1.0
    assert flags["field_zero"][3]
    assert flags["bin_flip"].all()


def test_discordance_counts_paired_flags():
    j = np.array([True, False, True, False])
    c = np.array([True, True, False, False])
    out = discordance(j, c)
    assert out["both"] == 1
    assert out["neither"] == 1
    assert out["jepa_only"] == 1
    assert out["control_only"] == 1
    assert out["jepa_minus_control_rate"] == 0.0


def test_paired_summary_averages_small_corruptions_only():
    j = {c: np.array([True, False]) for c in CONDITIONS}
    u = {c: np.array([False, False]) for c in CONDITIONS}
    j["extreme"] = np.array([False, False])
    out = paired_summary(j, u)
    assert out["small_corruption_mean_rate_diff"] == 0.5
    assert out["extreme"]["jepa_minus_control_rate"] == 0.0


def _tradeoff(det, fp):
    return {
        "detection_diff_jepa_minus_union": det,
        "clean_fp_reduction_union_minus_jepa": fp,
        "jepa_clean_fp": 0.05,
        "union_clean_fp": 0.05 + fp,
        "jepa_small_corruption_mean_flag": 0.5,
        "union_small_corruption_mean_flag": 0.5 - det,
    }


def test_classify_tradeoffs_support_detection_or_calibration_value():
    rows = {k: _tradeoff(0.2, 0.0) for k in ("a", "t", "c")}
    assert classify_tradeoffs(rows)["verdict"] == \
        "JEPA_RESIDUAL_VALUE_SCREEN_SUPPORTED"
    rows = {k: _tradeoff(0.0, 0.2) for k in ("a", "t", "c")}
    assert classify_tradeoffs(rows)["verdict"] == \
        "JEPA_RESIDUAL_VALUE_SCREEN_SUPPORTED"


def test_classify_tradeoffs_simple_or_inconclusive_tradeoff():
    rows = {k: _tradeoff(-0.5, 0.0) for k in ("a", "t", "c")}
    assert classify_tradeoffs(rows)["verdict"] == \
        "SIMPLE_CONTROL_SUFFICES_SCREEN"
    # Large detection loss but large calibration gain is an unresolved
    # cost tradeoff, not evidence for either side.
    rows = {k: _tradeoff(-0.5, 0.3) for k in ("a", "t", "c")}
    assert classify_tradeoffs(rows)["verdict"] == "INCONCLUSIVE_SCREEN"


def test_corruption_observations_are_deterministic_per_condition():
    obs = torch.tensor([[f * B + 1 for f in range(F)]], dtype=torch.long)
    pairs = [(obs, 0, 0.0), (obs.clone(), 0, 0.0)]
    a = corruption_observations(pairs, seed=7)
    b = corruption_observations(pairs, seed=7)
    for cond in CONDITIONS:
        assert all(torch.equal(x, y) for x, y in zip(a[cond], b[cond]))
