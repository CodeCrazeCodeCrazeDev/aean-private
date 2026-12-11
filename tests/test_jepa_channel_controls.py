"""Unit tests for jepa-channel-controls-v1 simple-control machinery."""
import numpy as np
import torch

from scripts.jepa_channel_controls import (
    B, F, CONDITIONS, compare_artifact, control_scorer, evaluate_at_quantile,
    evaluate_union_scores, pack_obs, score_knn, fit_knn)


def _obs(bins):
    assert len(bins) == F
    return torch.tensor([[f * B + int(b) for f, b in enumerate(bins)]],
                        dtype=torch.long)


def test_pack_obs_clips_invalid_and_marks_schema():
    valid = _obs([1] * F)
    invalid_tok = torch.tensor([[3 * B] + [f * B + 1 for f in range(1, F)]],
                               dtype=torch.long)
    toks, bins, x, invalid = pack_obs([valid, invalid_tok])
    assert toks.shape == (2, F)
    assert invalid.tolist() == [False, True]
    # field 0 raw token 3*B is outside field 0; clipped for distributional
    # controls rather than hidden or fatal.
    assert bins[1, 0] == B - 1
    assert 0.0 <= x.min() and x.max() <= 1.0


def test_simple_controls_score_extreme_as_worse_than_clean():
    rng = np.random.default_rng(0)
    train_x = rng.beta(3, 5, size=(80, F))
    train_bins = np.floor(train_x * (B - 1)).astype(int)
    clean_x = rng.beta(3, 5, size=(12, F))
    clean_bins = np.floor(clean_x * (B - 1)).astype(int)
    extreme_x = np.ones_like(clean_x)
    extreme_bins = np.full_like(clean_bins, B - 1)
    invalid = np.zeros(len(clean_x), dtype=bool)
    for name in ("marginal_nll", "pairwise_nll", "knn_dist", "pca_recon"):
        scorer = control_scorer(name, train_x, train_bins)
        clean = scorer(clean_x, clean_bins, invalid).mean()
        extreme = scorer(extreme_x, extreme_bins, invalid).mean()
        assert np.isfinite(clean) and np.isfinite(extreme)
        assert extreme > clean, name


def test_legacy_quantile_eval_uses_badness_direction():
    scores = {
        "clean": np.array([0.1, 0.2, 0.3, 0.4]),
        "bin_flip": np.array([0.4, 0.4, 0.4, 0.4]),
        "field_zero": np.array([0.4, 0.4, 0.4, 0.4]),
        "scramble3": np.array([0.4, 0.4, 0.4, 0.4]),
        "extreme": np.array([0.9, 0.9, 0.9, 0.9]),
    }
    row = evaluate_at_quantile(scores, 0.05)
    assert row["extreme"]["flag_rate"] >= row["clean"]["flag_rate"]
    assert "small_corruption_mean_flag" in row


def test_union_gate_is_exact_schema_or_knn():
    schema = {c: np.zeros(6) for c in CONDITIONS}
    knn = {c: np.array([0.0, 0.1, 0.2, 0.3, 0.4, 0.5])
           for c in CONDITIONS}
    schema["bin_flip"] = np.array([0, 0, 0, 0, 0, 1.0])
    row = evaluate_union_scores(schema, knn, 0.05)
    assert row["bin_flip"]["n"] == 6
    # At minimum the schema-invalid row is caught regardless of KNN score.
    assert row["bin_flip"]["flag_rate"] >= 1 / 6


def test_compare_artifact_verdict_schema_union():
    artifact = {"configs": {}}
    controls = {}
    for cfg in ("aggregate", "tom", "citizens"):
        artifact["configs"][cfg] = {
            "bin_flip": {"flag_rate": 0.10},
            "field_zero": {"flag_rate": 0.20},
            "scramble3": {"flag_rate": 0.20},
            "extreme": {"flag_rate": 1.0},
            "clean": {"flag_rate": 0.05},
        }
        controls[cfg] = {"schema_knn_union": {
            "small_corruption_mean_flag": 0.4,
            "clean": {"flag_rate": 0.05},
            "extreme": {"flag_rate": 1.0},
        }}
    out = compare_artifact(artifact, controls)
    assert out["verdict"] == "SIMPLE_CONTROL_SUFFICES_SCREEN"
    assert out["configs"]["aggregate"]["jepa_minus_schema_knn_union"] < 0


def test_knn_uses_training_neighbors_not_self_only():
    model = fit_knn(np.array([[0.0] * F, [1.0] * F]))
    scores = score_knn(model, np.array([[0.0] * F, [1.0] * F]), k=1)
    assert np.allclose(scores, [0.0, 0.0])
