"""Tests for awi-mech-v3: price-latency mechanism + confidence gate."""
import numpy as np
import pytest

import random

from awi.collect import collect_records, as_pairs, price_probe_policy
from awi.constructor import (scan_price_latency, scan_settle_lag,
                             PriceLagRidge, ConstructedTransition)
from awi.harness import make_ctx
from belief.forecaster import RidgeTransition
from env.economy import EconomyConfig, EconomyEnv
from env.generation import SectorAxes


def _cfg(seed=0, horizon=16, **kw):
    return EconomyConfig(horizon_months=horizon, seed=seed, **kw)


def test_price_latency_lags_effective_price():
    """Commanded price changes at t only move the market at t+L."""
    env = EconomyEnv(_cfg(seed=9, price_latency_months=3))
    env.reset(axes=SectorAxes(0.5, 0.3, 0.0, 0.3))
    env.step(0, [0.9, 0, 0, 0])                    # PRICE up sharply
    assert env.state.price != env.state.eff_price  # commanded != effective
    for _ in range(3):
        env.step(10, [0.0] * 4)
    assert env.state.eff_price == env.state.price  # caught up
    # obs schema unchanged (commanded price is what's observable)
    assert env.obs_features().shape == (1, 19)


def test_settle_scan_unfired_by_latency_mechanism():
    """Specificity: the settle identity does NOT fire on the latency
    signature (cash still settles instantly) — families separable."""
    rng = random.Random(1)
    recs = collect_records(8, seed=30, horizon=16,
                           cfg=_cfg(price_latency_months=3),
                           policy_fn=price_probe_policy(rng))
    ps = scan_settle_lag(recs)
    assert ps.decided == "reject" or ps.lag == 0


def test_price_scan_evidence_floor_documented():
    """DOCUMENTED BOUNDARY (2026-11-08): the signed-response statistic
    cannot separate signal (L=3) from clean-env noise at probe
    budgets <=16 eps — family-2 detection is a NEGATIVE result at
    CPU-class budget, consistent with shift-stat-v1. This test pins
    that the scan still executes and reports scores for all lags."""
    rng = random.Random(1)
    recs = collect_records(8, seed=30, horizon=16,
                           cfg=_cfg(price_latency_months=3),
                           policy_fn=price_probe_policy(rng))
    pp = scan_price_latency(recs)
    assert pp.decided in ("promote", "defer", "reject")
    assert set(pp.scores) == set(range(7))
    assert all(abs(v) < 0.5 for v in pp.scores.values())  # weak signal


def test_settle_tie_defers_not_promotes():
    """v2 boundary: tiny probes tie lags at err≈0 -> defer, not a wrong
    promote. probe=4 under D=3 is the documented tie case."""
    recs = collect_records(4, seed=12 * 1000 + 6000, horizon=20,
                           cfg=_cfg(settle_delay_months=3))
    prop = scan_settle_lag(recs)
    assert prop.decided in ("defer", "promote", "reject")
    if prop.err < 1e-8 and prop.runner_up_err < 1e-8:
        assert prop.decided == "defer"


def test_plag_beats_stale_on_revenue():
    rng_t = random.Random(3)
    train = collect_records(10, seed=40, horizon=16, cfg=_cfg(),
                            policy_fn=price_probe_policy(rng_t))
    stale = RidgeTransition.fit(as_pairs(train))
    rng_p = random.Random(4)
    probe = collect_records(6, seed=41, horizon=16,
                            cfg=_cfg(price_latency_months=3),
                            policy_fn=price_probe_policy(rng_p))
    prop = scan_price_latency(probe)
    lag = prop.lag if prop.decided == "promote" else 3
    pl = PriceLagRidge.fit(probe, as_pairs(probe), lags=(lag,))
    rng = random.Random(2)
    ev = collect_records(5, seed=42, horizon=16,
                         cfg=_cfg(price_latency_months=3),
                         policy_fn=price_probe_policy(rng))
    miss_s = miss_p = 0
    for r in ev:
        real = r["next"][0][6].item()
        miss_s += stale.next_bins(r["obs"], r["action"],
                                  r["params"])[6] != real
        miss_p += pl.next_bins(r["obs"], r["action"], r["params"],
                               make_ctx(r))[6] != real
    assert miss_p <= miss_s
