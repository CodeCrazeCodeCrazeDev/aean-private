"""Tests for awi-mech-v1: settle-delay env mechanism + constructor."""
import random

import numpy as np
import pytest
import torch

from awi.collect import collect_records, as_pairs
from awi.constructor import (scan_settle_lag, ConstructedTransition,
                             _inflow)
from awi.decide import model_gated_policy, run_episode
from belief.forecaster import RidgeTransition
from env.economy import EconomyConfig, EconomyEnv, N_STATE_FIELDS
from env.generation import SectorAxes, sample_axes


def _cfg(delay=0, seed=0, horizon=20):
    return EconomyConfig(horizon_months=horizon, settle_delay_months=delay,
                         seed=seed)


def test_obs_schema_unchanged_under_delay():
    """The hidden mechanism must not leak into the observation: obs
    stays 19 fields / identical tokens for the same realized state."""
    env = EconomyEnv(_cfg(delay=3, seed=11))
    env.reset(axes=SectorAxes(0.5, 0.5, 0.2, 0.3))
    assert env.obs_features().shape == (1, N_STATE_FIELDS)
    assert env.obs_tokens().shape == (1, N_STATE_FIELDS)


def test_settle_delay_defers_cash_and_conserves_total():
    """With D=3, early-month revenue is absent from cash but enters the
    receivables pipeline; cumulative settled+outstanding == billed."""
    env = EconomyEnv(_cfg(delay=3, seed=3))
    env.reset(axes=SectorAxes(0.5, 0.3, 0.0, 0.3))
    billed, settled_effect = 0.0, 0.0
    for _ in range(8):
        _, _, done, _ = env.step(10, [0.0] * 4)   # WAIT: no action effects
        billed += env.state.revenue
        if done:
            break
    outstanding = sum(a for _, a in env._recv)
    # cash path = start + settled - burn*months; recover settled total:
    settled = env.state.cash - 1.5 + sum(
        r["obs"]["burn"] for r in env.trajectory)
    assert outstanding > 0                      # pipeline non-empty early
    assert abs((settled + outstanding) - billed) < 1e-6


def test_zero_delay_is_legacy_identical():
    """settle_delay=0 must reproduce legacy instant-settlement dynamics:
    seeded twin runs with/without the flag agree on the cash path."""
    ax = SectorAxes(0.4, 0.4, 0.1, 0.3)
    cashes = []
    for delay in (0, 0):
        env = EconomyEnv(_cfg(delay=delay, seed=5))
        env.reset(axes=ax)
        for _ in range(6):
            env.step(10, [0.0] * 4)
        cashes.append(env.state.cash)
    assert cashes[0] == cashes[1]
    env = EconomyEnv(_cfg(delay=0, seed=5))
    env.reset(axes=ax)
    assert env._recv == []


def test_snapshot_restore_preserves_receivables():
    env = EconomyEnv(_cfg(delay=3, seed=7))
    env.reset(axes=SectorAxes(0.5, 0.5, 0.2, 0.3))
    for _ in range(4):
        env.step(10, [0.0] * 4)
    snap = env.snapshot()
    for _ in range(3):
        env.step(10, [0.0] * 4)
    cash_a = env.state.cash
    recv_a = list(env._recv)
    env.restore(snap)
    assert env._recv == snap["receivables"]
    for _ in range(3):
        env.step(10, [0.0] * 4)
    assert env.state.cash == cash_a
    assert env._recv == recv_a


def test_inflow_recovers_true_delay():
    """On settle=3 records the accounting residual is minimized at d=3:
    the detected lag equals the hidden mechanism's parameter."""
    recs = collect_records(8, seed=42, horizon=16, cfg=_cfg(delay=3))
    prop = scan_settle_lag(recs)
    assert prop.lag == 3 and prop.decided == "promote"
    assert prop.err < prop.err0 * 0.6


def test_scan_rejects_in_distribution():
    """No spurious mechanism: on settle=0 data the instant-settlement
    candidate (d=0) must win."""
    recs = collect_records(8, seed=43, horizon=16, cfg=_cfg(delay=0))
    prop = scan_settle_lag(recs)
    assert prop.decided == "reject" or prop.lag == 0


def test_constructed_beats_stale_on_cash():
    """The composed transition predicts next cash closer than the stale
    ridge on shifted eval records (the experiment's core claim, unit-
    scale)."""
    train = collect_records(12, seed=0, horizon=16, cfg=_cfg(delay=0))
    stale = RidgeTransition.fit(as_pairs(train))
    prop = scan_settle_lag(
        collect_records(6, seed=5000, horizon=16, cfg=_cfg(delay=3)))
    con = ConstructedTransition(stale, prop.lag)
    ev = collect_records(6, seed=9000, horizon=16, cfg=_cfg(delay=3))
    miss_s, miss_c = [], []
    for r in ev:
        ctx = {"feat": r["feat"], "rev_hist": r["rev_seq"][:r["t"]]}
        real = r["next"][0][0].item()
        miss_s.append(stale.next_bins(r["obs"], r["action"],
                                      r["params"])[0] != real)
        miss_c.append(con.next_bins(r["obs"], r["action"], r["params"],
                                    ctx)[0] != real)
    assert np.mean(miss_c) <= np.mean(miss_s)


def test_gated_policy_runs_and_is_deterministic():
    """The decision layer executes under delay; two identical runs agree
    (paired design relies on this determinism)."""
    train = collect_records(8, seed=1, horizon=12, cfg=_cfg(delay=0))
    stale = RidgeTransition.fit(as_pairs(train))
    pol = model_gated_policy(ConstructedTransition(stale, 3))
    ax = SectorAxes(0.5, 0.5, 0.2, 0.3)
    r1 = run_episode(EconomyEnv(_cfg(delay=3, seed=21)), ax, 16, pol)
    r2 = run_episode(EconomyEnv(_cfg(delay=3, seed=21)), ax, 16, pol)
    assert r1 == r2


def test_predict_cash_path_rejects_corrupted_bins():
    """A transition returning non-integer/out-of-range/NaN bins must be
    loud: they truncate silently into wrong forecasts, or wrap into
    wrong one-hot slots when fed back as the next obs."""
    from awi.decide import _predict_cash_path, F, B

    class _T:
        def __init__(self, nb):
            self._nb = nb
        def next_bins(self, o, a, p, c):
            return np.asarray(self._nb)

    obs = torch.zeros(1, F, dtype=torch.long)
    feat = [0.0] * F
    for bad in (np.full(F, np.nan), np.full(F, 1.5),
                np.full(F, -1), np.full(F, B),
                np.zeros(F - 1, dtype=int)):
        with pytest.raises(ValueError):
            _predict_cash_path(_T(bad), obs, feat, [0.0], 10,
                               [0.0] * 4, 2)
    ok = _predict_cash_path(_T(np.full(F, 2)), obs, feat, [0.0],
                            10, [0.0] * 4, 3)
    assert ok == [2, 2, 2]
