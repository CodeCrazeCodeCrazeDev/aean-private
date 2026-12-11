"""Unit tests for the frozen hidden-lag dynamics screen machinery."""
import math

from scripts.ssm_dynamics_hidden_lag import PRIMARY_GRU, PRIMARY_SSM, \
    classify, cluster_bootstrap_mean


def _eval(cash_miss, n=20):
    misses = [1] * int(round(cash_miss * n)) + [0] * (n - int(round(cash_miss * n)))
    return {
        "lag3": {
            "cash_miss": cash_miss,
            "all_field_miss": cash_miss,
            "cash_misses": misses,
            "episode_ids": [f"e{i // 5}" for i in range(n)],
        }
    }


def _row(seed, scale, arm, cash_miss, cpu=1.0, params=100):
    return {
        "seed": seed, "scale": scale, "arm": arm,
        "train_cpu_seconds": cpu, "train_wall_seconds": cpu,
        "params": params, "eval": _eval(cash_miss),
    }


def _records(ssm_cash, gru_cash=0.20, ridge_cash=0.30):
    rows = [_row(0, 8, "persistence", 0.28, cpu=0.0, params=0)]
    rows[0].pop("seed")
    for seed in [1, 2, 3]:
        rows.append(_row(seed, 8, "ridge_current", ridge_cash))
        rows.append(_row(seed, 8, PRIMARY_GRU, gru_cash, cpu=2.0, params=100))
        rows.append(_row(seed, 8, PRIMARY_SSM, ssm_cash, cpu=1.0, params=88))
    return rows


def test_cluster_bootstrap_mean_bounds_ordered():
    lo, hi = cluster_bootstrap_mean([0, 1, 0, 1], ["a", "a", "b", "b"],
                                    resamples=20)
    assert 0.0 <= lo <= hi <= 1.0
    assert all(math.isfinite(x) for x in (lo, hi))


def test_classify_ssm_advantage():
    out = classify(_records(ssm_cash=0.15), [1, 2, 3],
                   scale_cells=[8], primary_scale=8)
    assert out["verdict"] == "SSM_DYNAMICS_ADVANTAGE_SCREEN"


def test_classify_ssm_resource_competitive():
    out = classify(_records(ssm_cash=0.20), [1, 2, 3],
                   scale_cells=[8], primary_scale=8)
    assert out["verdict"] == "SSM_DYNAMICS_RESOURCE_COMPETITIVE_SCREEN"


def test_classify_sequence_memory_not_supported_when_close_to_ridge():
    out = classify(_records(ssm_cash=0.29, gru_cash=0.29),
                   [1, 2, 3], scale_cells=[8], primary_scale=8)
    assert out["verdict"] == "SEQUENCE_MEMORY_NOT_SUPPORTED_SCREEN"
