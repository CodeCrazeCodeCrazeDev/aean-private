"""Unit tests for input-integrity cost-surface machinery."""
import numpy as np

from scripts.input_integrity_cost_surface import (
    break_even_boundary, cost_difference_grid, detector_rates, dominance_table,
    individual_detector_flags, normalized_cost, operating_point_relation,
    schema_union_flags)


def _fixture_scores(n=20):
    conds = ["clean", "bin_flip", "field_zero", "scramble3", "extreme"]
    # Continuous values are deliberately simple; the threshold tests only need
    # monotone tail behavior, not a reproduced experiment.
    test = {c: np.linspace(0.0, 1.0, n).tolist() for c in conds}
    ctrl = {}
    for name in ["marginal_nll", "pairwise_nll", "knn_dist", "pca_recon"]:
        ctrl[name] = {
            "calibration_clean": np.linspace(0.0, 1.0, n).tolist(),
            "test": {c: list(vals) for c, vals in test.items()},
        }
    ctrl["schema_invalid"] = {
        "calibration_clean": [0.0] * n,
        "test": {c: [0.0] * n for c in conds},
    }
    ctrl["schema_invalid"]["test"]["field_zero"][0] = 1.0
    return {
        "jepa_goodness": {
            "calibration_clean": np.linspace(1.0, 2.0, n).tolist(),
            "test": {c: list(vals) for c, vals in test.items()},
        },
        "control_badness": ctrl,
    }


def test_individual_detector_thresholds_are_split_calibrated():
    scores = _fixture_scores()
    det = individual_detector_flags(scores, 0.05)
    assert det["jepa"]["threshold"] > 1.0
    assert det["knn_dist"]["threshold"] < 1.0
    assert det["schema_invalid"]["flags"]["field_zero"][0]
    assert not det["schema_invalid"]["flags"]["clean"].any()


def test_every_schema_union_is_enumerated():
    det = individual_detector_flags(_fixture_scores(), 0.05)
    unions = schema_union_flags(det)
    assert sorted(unions) == [
        "schema_jepa_union", "schema_knn_dist_union",
        "schema_marginal_nll_union", "schema_pairwise_nll_union",
        "schema_pca_recon_union"]
    assert unions["schema_knn_dist_union"]["components"] == [
        "schema_invalid", "knn_dist"]


def test_detector_rates_pool_small_corruptions_and_track_clean():
    flags = {
        "clean": np.array([False, False, True, False]),
        "bin_flip": np.array([True, False, True, False]),
        "field_zero": np.array([True, True, False, False]),
        "scramble3": np.array([False, False, False, False]),
        "extreme": np.array([True, True, True, True]),
    }
    out = detector_rates(flags)
    assert out["small_corruption_rows"] == 12
    assert out["small_corruption_detected_count"] == 4
    assert out["small_corruption_detection"] == 1 / 3
    assert out["clean_false_positive"] == 0.25
    assert out["extreme_flag_rate"] == 1.0


def test_normalized_cost_model():
    assert normalized_cost(0.1, 2.0, 0.5, 0.2) == 0.1 * 0.5 + 0.9 * 2.0 * 0.2
    assert normalized_cost(0.0, 2.0, 0.5, 0.2) == 0.4
    assert normalized_cost(1.0, 2.0, 0.5, 0.2) == 0.5


def test_operating_point_relations_and_boundary_signs():
    a = {"small_corruption_detection": 0.8, "clean_false_positive": 0.3}
    b = {"small_corruption_detection": 0.5, "clean_false_positive": 0.1}
    rel, dt, df = operating_point_relation(a, b)
    assert rel == "cost_dependent_tradeoff"
    assert round(dt, 6) == 0.3 and round(df, 6) == 0.2
    boundary = break_even_boundary(dt, df)
    assert boundary["positive_tradeoff_boundary_exists"] is True
    assert round(boundary["coefficient_detection_delta_over_fp_delta"], 6) == 1.5

    low_fp_a = {"small_corruption_detection": 0.9,
                "clean_false_positive": 0.05}
    rel, dt, df = operating_point_relation(low_fp_a, b)
    assert rel == "a_dominates_b"
    assert break_even_boundary(dt, df)[
        "positive_tradeoff_boundary_exists"] is False


def test_dominance_table_marks_strictly_dominated_points():
    rates = {
        "bad": {"small_corruption_detection": 0.2, "clean_false_positive": 0.4},
        "better": {"small_corruption_detection": 0.5, "clean_false_positive": 0.2},
        "tradeoff": {"small_corruption_detection": 0.7, "clean_false_positive": 0.5},
    }
    assert dominance_table(rates) == {"bad": ["better"]}


def test_cost_difference_grid_positive_means_b_lower_cost():
    a = {"small_corruption_detection": 0.2, "clean_false_positive": 0.1}
    b = {"small_corruption_detection": 0.8, "clean_false_positive": 0.1}
    grid = cost_difference_grid(a, b)
    first = grid["rows"][0]["cost_a_minus_b_by_fp_cost_ratio"][0]
    assert first > 0
