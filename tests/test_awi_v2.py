"""Tests for awi-mech-v2 additions: GRU arm, seq ctx, lag sweep."""
import numpy as np
import pytest
import torch

from awi.collect import collect_records, as_pairs
from awi.constructor import scan_settle_lag, ConstructedTransition
from awi.decide import headroom_policy, run_episode
from awi.gru import GRUTransition
from awi.harness import make_ctx, predict_arm, eval_prediction
from belief.forecaster import RidgeTransition
from env.economy import EconomyConfig, EconomyEnv
from env.generation import SectorAxes


def _cfg(delay=0, seed=0, horizon=16, **kw):
    return EconomyConfig(horizon_months=horizon,
                         settle_delay_months=delay, seed=seed, **kw)


def test_records_carry_sequences():
    recs = collect_records(2, seed=1, horizon=8, cfg=_cfg())
    for r in recs:
        assert len(r["feat_seq"]) == r["t"] + 1
        assert len(r["act_seq"]) == r["t"] + 1
        assert len(r["rev_seq"]) == r["t"] + 1


def test_ctx_invariant_for_gru():
    recs = collect_records(2, seed=2, horizon=8, cfg=_cfg())
    ctx = make_ctx(recs[3])
    assert len(ctx["act_seq"]) == len(ctx["feat_seq"]) - 1


def test_gru_fits_and_predicts_deterministically():
    recs = collect_records(6, seed=3, horizon=12, cfg=_cfg(delay=3))
    g1 = GRUTransition.fit(recs, steps=30, seed=0)
    g2 = GRUTransition.fit(recs, steps=30, seed=0)
    r = recs[5]
    c1, c2 = make_ctx(r), make_ctx(r)
    assert np.array_equal(g1.next_bins(r["obs"], 1, [0.2, 0, 0, 0], c1),
                          g2.next_bins(r["obs"], 1, [0.2, 0, 0, 0], c2))
    assert g1.n_params() < 100_000          # compact, CPU-class baseline


def test_gru_ctx_extends_without_polluting():
    recs = collect_records(3, seed=4, horizon=10, cfg=_cfg(delay=3))
    g = GRUTransition.fit(recs, steps=20, seed=0)
    r = recs[4]
    ctx = make_ctx(r)
    n0 = len(ctx["feat_seq"])
    g.next_bins(r["obs"], 10, [0.0] * 4, ctx)
    assert len(ctx["feat_seq"]) == n0 + 1    # chained rollout extension
    assert len(recs[4]["feat_seq"]) == n0    # record itself untouched


def test_detection_at_other_lags():
    """Recover identifiable D=2; defer the short D=5 probe's 5/6 ambiguity.

    This old probe demanded promotion although both candidate residuals were
    rounding-sized. Reporting lag=5 is not evidence distinguishing it from 6.
    """
    for d in (2, 5):
        recs = collect_records(6, seed=10 + d, horizon=16,
                               cfg=_cfg(delay=d))
        prop = scan_settle_lag(recs)
        assert prop.lag == d, f"D={d}"
        if d==2:
            assert prop.decided=='promote'
        else:
            assert prop.scores[5]<1e-14 and prop.scores[6]<1e-14
            assert prop.decided=='defer' and prop.reason=='ambiguous_delay'


def test_detection_under_citizens():
    recs = collect_records(6, seed=20, horizon=16,
                           cfg=_cfg(delay=3, citizen_population=64))
    prop = scan_settle_lag(recs)
    assert prop.lag == 3


def test_headroom_policy_with_gru_runs():
    """A sequence arm must survive the chained decision path."""
    train = collect_records(6, seed=30, horizon=12, cfg=_cfg())
    probe = collect_records(4, seed=31, horizon=12, cfg=_cfg(delay=3))
    g = GRUTransition.fit(probe, steps=20, seed=0)
    arms = {"gru_probe": g}
    nb = lambda o, a, p, c: g.next_bins(o, a, p, c)
    pol = headroom_policy(g, next_bins=nb)
    ax = SectorAxes(0.5, 0.5, 0.2, 0.3)
    r = run_episode(EconomyEnv(_cfg(delay=3, seed=32)), ax, 12, pol)
    assert r["months"] > 0
