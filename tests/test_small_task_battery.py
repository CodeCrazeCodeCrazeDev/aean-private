"""Unit tests for scripts/small_task_battery.py helpers -- determinism,
frozen-split disjointness, and metric correctness. Fast: collection is
limited to 2 episodes."""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import numpy as np
import pytest

import small_task_battery as stb


def test_frozen_split_seed_bases_disjoint():
    tr = {stb.TRAIN_SEED_BASE + i for i in range(30)}
    te = {stb.TEST_SEED_BASE + i for i in range(15)}
    assert tr.isdisjoint(te)


def test_collect_deterministic():
    a = stb.collect(stb.TRAIN_SEED_BASE, 2)
    b = stb.collect(stb.TRAIN_SEED_BASE, 2)
    assert len(a) == len(b) and len(a) > 0
    for ra, rb in zip(a, b):
        assert ra["feat"] == rb["feat"]
        assert ra["churn_t1"] == rb["churn_t1"]
        assert ra["reg_t1"] == rb["reg_t1"]
        assert ra["dies_within_horizon"] == rb["dies_within_horizon"]


def test_collect_fields_and_labels():
    recs = stb.collect(stb.TRAIN_SEED_BASE, 2)
    r = recs[0]
    assert len(r["feat"]) == 19
    assert r["dies_within_horizon"] in (True, False)
    # post-hoc label is uniform within an episode
    ep0 = [x for x in recs if x["episode"] == 0]
    assert len({x["dies_within_horizon"] for x in ep0}) == 1


def test_subsample_nested_and_bounded():
    recs = [{"i": i} for i in range(100)]
    q, h, f = (stb._subsample(recs, x) for x in (0.25, 0.5, 1.0))
    assert len(q) <= len(h) <= len(f) == 100
    assert {r["i"] for r in q}.issubset({r["i"] for r in h})
    # deterministic
    assert [r["i"] for r in stb._subsample(recs, 0.5)] == \
           [r["i"] for r in h]


def test_bal_acc():
    assert stb._bal_acc([0, 0, 1, 1], [0, 0, 1, 1]) == 1.0
    assert stb._bal_acc([0, 0, 1, 1], [0, 0, 0, 0]) == 0.5
    assert stb._bal_acc([0, 0, 1, 1], [1, 1, 1, 1]) == 0.5


def test_ridge_deterministic_and_finite():
    rng = np.random.RandomState(0)
    X, Y = rng.rand(40, 19), rng.rand(40)
    W1 = stb._ridge_fit(X, Y)
    W2 = stb._ridge_fit(X, Y)
    assert np.array_equal(W1, W2)
    p = stb._ridge_pred(X, W1)
    assert np.isfinite(p).all()


def test_binary_task_structure():
    recs = stb.collect(stb.TRAIN_SEED_BASE, 2)
    out = stb._binary_task(recs, recs, lambda r: int(r["reg_t1"] != r["reg_t"]))
    assert set(out) == {"full", "0.25", "0.50"}
    row = out["full"]
    assert 0.0 <= row["ridge"]["bal_acc"] <= 1.0
    assert 0.0 <= row["ridge"]["brier"] <= 1.0
    assert row["n_train"] == len(recs)
