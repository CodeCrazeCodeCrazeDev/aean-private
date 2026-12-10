"""Tests for awi-dec-v12: exposure threshold env semantics +
scan_demand_break3 three-axis attribution."""
import random

import pytest

from awi.funnel_scan import scan_demand_break3
from env.funnel import FunnelConfig, FunnelEnv

BASE = dict(demand_mu=12.0, demand_sd=2.0, pipeline_delay=2,
            lead_cost=2.0, signup_value=6.0, start_cash=400.0,
            weeks=30)
RATES = [4.0, 6.0, 9.0, 14.0, 20.0]


def _collect(seed=20, episodes=8, **over):
    recs = []
    cfg = FunnelConfig(seed=seed, **{**BASE, **over})
    for e in range(episodes):
        env = FunnelEnv(FunnelConfig(
            **{**cfg.__dict__, "seed": cfg.seed + e}))
        rate = random.Random(seed * 100 + e).choice(RATES)
        env.reset()
        while True:
            _, _, done, rec = env.step(rate)
            recs.append(dict(rec, episode=e))
            if done:
                break
    return recs


def test_exposure_threshold_env_semantics():
    """Demand regime flips the week AFTER cumulative leads cross K;
    crossing week is spend-controlled (policy endogenous)."""
    env = FunnelEnv(FunnelConfig(
        seed=0, demand_mu=10.0, demand_sd=0.0,
        exposure_threshold=20.0, exposure_mu_hi=50.0,
        pipeline_delay=0, lead_cost=1.0, signup_value=5.0,
        start_cash=1e6, weeks=10))
    env.reset()
    env.step(8.0)                    # exposure 8
    assert env.demand == 10.0
    env.step(8.0)                    # exposure 16
    assert env.demand == 10.0
    env.step(8.0)                    # exposure 24 >= 20 at NEXT step
    assert env.demand == 10.0
    env.step(0.0)                    # regime now hi
    assert env.demand == 50.0


def test_exposure_in_obs_and_trajectory():
    env = FunnelEnv(FunnelConfig(seed=0, weeks=4))
    env.reset()
    env.step(5.0)
    assert env.obs()["exposure"] == 5.0
    env.step(5.0)
    assert env.trajectory[-1]["exposure"] == 10.0


def test_scan3_flat_rejects():
    p = scan_demand_break3(_collect())
    assert p.decided == "reject"
    assert p.kind == "flat"


def test_scan3_exposure_axis_is_tightest():
    """Exposure threshold: the exposure axis is always the
    tightest dispersion axis (argmax), even where the promote
    margin defers — attribution under probe rates is borderline
    (measured: disp 0.02-0.08 vs 0.06-0.15 across seeds)."""
    for s in (7, 20, 30):
        p = scan_demand_break3(_collect(
            seed=s, exposure_threshold=150.0,
            exposure_mu_hi=30.0))
        assert p.axis == "exposure"
        assert p.gain >= 0.5          # break existence
        assert p.kind in ("exposure", "ambiguous")
        assert not (p.decided == "promote"
                    and p.kind != "exposure")


def test_scan3_customers_axis_promotes():
    p = scan_demand_break3(_collect(demand_threshold=40.0,
                                    demand_mu_hi=30.0))
    assert p.decided == "promote"
    assert p.kind == "threshold"


def test_scan3_week_step_prefers_time_axis():
    p = scan_demand_break3(_collect(demand_step_week=10,
                                    demand_step_mu=30.0))
    assert p.axis == "week"
    if p.decided == "promote":
        assert p.kind == "time_step"
        assert p.break_at == 10
    # must never promote a state-axis kind
    assert not (p.decided == "promote"
                and p.kind in ("threshold", "exposure"))


def test_decayed_adstock_reverts():
    """Decaying stock: regime enters at K and reverts once spend
    stops — the reversible mechanism of awi-dec-v13. (decay 0.5,
    order 12/wk -> A*=24 > K=20; crossing after 3 orders.)"""
    env = FunnelEnv(FunnelConfig(
        seed=0, demand_mu=10.0, demand_sd=0.0,
        exposure_decay=0.5, exposure_threshold=20.0,
        exposure_mu_hi=50.0, pipeline_delay=0,
        lead_cost=1.0, signup_value=5.0,
        start_cash=1e6, weeks=30))
    env.reset()
    env.step(12.0)                   # A: 0 -> lo; order -> A=12
    assert env.demand == 10.0
    env.step(12.0)                   # A=12 -> lo; -> A=18
    assert env.demand == 10.0
    env.step(12.0)                   # A=18 -> lo; -> A=21
    assert env.demand == 10.0
    env.step(0.0)                    # A=21 >= 20 -> hi
    assert env.demand == 50.0
    env.step(0.0)                    # A=10.5 < 20 -> reverted
    assert env.demand == 10.0
