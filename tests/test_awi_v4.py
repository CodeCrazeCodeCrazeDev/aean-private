"""Tests for awi-mech-v4: feedback-delay mechanism family + lifecycle."""
import numpy as np
import pytest

import random

from awi.collect import collect_records, as_pairs, build_probe_policy
from awi.constructor import (scan_feedback_lag, scan_settle_lag,
                             scan_price_latency, FeedbackLagRidge,
                             validate_promote)
from awi.harness import make_ctx
from belief.forecaster import RidgeTransition
from env.economy import EconomyConfig, EconomyEnv
from env.generation import SectorAxes


def _cfg(seed=0, horizon=16, **kw):
    return EconomyConfig(horizon_months=horizon, seed=seed, **kw)


def test_feedback_delay_defers_quality_bump():
    """BUILD spend lands in quality D months later, not at once."""
    env = EconomyEnv(_cfg(seed=9, feedback_delay_months=3))
    env.reset(axes=SectorAxes(0.5, 0.3, 0.0, 0.3))
    q0 = env.state.product_quality
    spend = env.state.cash * 0.5
    env.step(1, [0.5, 0, 0, 0])                    # BUILD 50% of cash
    assert env.state.product_quality < q0 + 0.5 * spend * 0.4  # pending
    for _ in range(3):
        env.step(10, [0.0] * 4)
    assert env.state.product_quality > q0          # landed at +3


def test_override_beats_axes_derived_delay():
    """Config override forces spec.feedback_delay over axes value."""
    env = EconomyEnv(_cfg(seed=3, feedback_delay_months=5))
    env.reset(axes=SectorAxes(0.5, 0.0, 0.0, 0.0))  # cycle_time=0 -> 1
    assert env.spec.feedback_delay == 5
    env2 = EconomyEnv(_cfg(seed=3))                 # natural
    env2.reset(axes=SectorAxes(0.5, 0.0, 0.0, 0.0))
    assert env2.spec.feedback_delay == 1


def test_feedback_scan_recovers_lag():
    """The spend->quality spike at month m+D is detectable."""
    rng = random.Random(1)
    recs = collect_records(10, seed=30, horizon=20,
                           cfg=_cfg(feedback_delay_months=3),
                           policy_fn=build_probe_policy(rng))
    prop = scan_feedback_lag(recs)
    assert prop.decided in ("promote", "defer")
    assert prop.lag == 3


def test_family_scans_do_not_cross_fire():
    """Specificity: settle + price scans must reject on feedback data;
    feedback scan on delay-1 data must not invent a large lag."""
    rng = random.Random(2)
    recs = collect_records(10, seed=31, horizon=20,
                           cfg=_cfg(feedback_delay_months=3),
                           policy_fn=build_probe_policy(rng))
    assert scan_settle_lag(recs).decided == "reject"
    assert scan_price_latency(recs).decided == "reject"
    base = collect_records(10, seed=32, horizon=20,
                           cfg=_cfg(feedback_delay_months=1),
                           policy_fn=build_probe_policy(rng))
    prop = scan_feedback_lag(base)
    assert prop.lag <= 1 or prop.decided == "reject"


def test_flag_beats_stale_on_quality():
    rng_t = random.Random(3)
    train = collect_records(10, seed=40, horizon=20,
                            cfg=_cfg(feedback_delay_months=1),
                            policy_fn=build_probe_policy(rng_t))
    stale = RidgeTransition.fit(as_pairs(train))
    rng_p = random.Random(4)
    probe = collect_records(8, seed=41, horizon=20,
                            cfg=_cfg(feedback_delay_months=4),
                            policy_fn=build_probe_policy(rng_p))
    prop = scan_feedback_lag(probe)
    lag = prop.lag if prop.decided == "promote" else 4
    fl = FeedbackLagRidge.fit(probe, as_pairs(probe), lags=(lag,))
    rng = random.Random(2)
    ev = collect_records(5, seed=42, horizon=20,
                         cfg=_cfg(feedback_delay_months=4),
                         policy_fn=build_probe_policy(rng))
    miss_s = miss_f = 0
    for r in ev:
        real = r["next"][0][1].item()              # quality bin
        miss_s += stale.next_bins(r["obs"], r["action"],
                                  r["params"])[1] != real
        miss_f += fl.next_bins(r["obs"], r["action"], r["params"],
                               make_ctx(r))[1] != real
    assert miss_f <= miss_s
