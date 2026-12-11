"""Tests for awi-mech-v25: threshold/regime fingerprint in the
funnel ontology — scan_demand_break axis attribution."""
import random

import pytest

from awi.funnel_scan import scan_demand_break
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


def test_flat_demand_rejects():
    """Falsifier: no regime switch must not promote a break."""
    p = scan_demand_break(_collect())
    assert p.decided == "reject"
    assert p.kind == "flat"


def test_customers_threshold_promotes_threshold():
    """Reputation cliff: customers-axis break promoted near K."""
    p = scan_demand_break(_collect(demand_threshold=40.0,
                                   demand_mu_hi=30.0))
    assert p.decided == "promote"
    assert p.kind == "threshold"
    # break lands at the customers value AT the first hi-demand
    # week (regime applies the week after crossing K=40)
    assert 40.0 <= p.break_at <= 60.0


def test_week_step_not_misattributed():
    """Calendar confound must never promote 'threshold'."""
    p = scan_demand_break(_collect(demand_step_week=10,
                                   demand_step_mu=30.0))
    assert not (p.decided == "promote" and p.kind == "threshold")


def test_week_step_prefers_time_axis():
    """The step's break is tight on the week axis."""
    p = scan_demand_break(_collect(demand_step_week=10,
                                   demand_step_mu=30.0))
    assert p.axis == "week"
    if p.decided == "promote":
        assert p.kind == "time_step"
        assert p.break_at == 10


def test_weak_jump_still_detectable():
    """A +50% capacity jump is near the floor but promotes."""
    p = scan_demand_break(_collect(demand_threshold=40.0,
                                   demand_mu_hi=18.0))
    assert p.kind == "threshold"
    assert p.decided == "promote"


def test_threshold_env_semantics():
    """Demand level switches the week AFTER customers cross K."""
    env = FunnelEnv(FunnelConfig(
        seed=0, demand_mu=10.0, demand_sd=0.0,
        demand_threshold=20.0, demand_mu_hi=50.0,
        pipeline_delay=0, lead_cost=1.0, signup_value=5.0,
        start_cash=1e6, weeks=10))
    env.reset()
    crossed = False
    for _ in range(6):
        _, _, done, rec = env.step(8.0)
        if not crossed and env.customers >= 20.0:
            crossed = True
            continue                 # crossing week: still mu_lo
        if crossed:
            assert env.demand == pytest.approx(50.0)
            return
        assert env.demand == pytest.approx(10.0)
