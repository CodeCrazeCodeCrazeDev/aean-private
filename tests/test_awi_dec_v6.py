"""Tests for awi-dec-v6: funnel nurture-pipeline ontology
(Environment C)."""
import pytest

from env.funnel import FunnelConfig, FunnelEnv


def _cfg(**kw):
    return FunnelConfig(seed=0, **kw)


def test_pipeline_delays_lead_arrival():
    """A lead order at week t lands at t+D, not at once."""
    env = FunnelEnv(_cfg(pipeline_delay=3, demand_mu=100.0,
                        demand_sd=0.0))
    env.reset()
    env.step(10.0)                       # order 10 leads at week 0
    assert env.signups == 0.0            # not immediate
    env.step(0.0); env.step(0.0)
    assert env.signups == 0.0
    env.step(0.0)
    assert env.signups == 10.0           # lands at week 3


def test_demand_clip_expires_excess():
    """Arrivals above the weekly demand cap expire, not stockpile."""
    env = FunnelEnv(_cfg(pipeline_delay=1, demand_mu=5.0,
                        demand_sd=0.0, signup_value=6.0))
    env.reset()
    env.step(20.0)                       # 20 leads land at week 1
    env.step(0.0)
    assert env.signups == 5.0            # demand-capped
    c = env.customers
    env.step(0.0)
    assert env.signups == 0.0            # the 15 expired leads
    assert env.customers == c            # never arrive again


def test_conservation_identity_in_trajectory():
    """arrivals_t == leads_{t-D} for stationary delay, no drops."""
    env = FunnelEnv(_cfg(pipeline_delay=2, demand_mu=100.0,
                        demand_sd=0.0))
    env.reset()
    for _ in range(6):
        env.step(0.0)
    env.step(7.0)                        # order 7 at week 6
    env.step(0.0); env.step(0.0)
    rec = env.trajectory[-1]
    assert rec["arrivals"] == 7.0
    assert rec["week"] == 8              # landed at week 8 = 6+2


def test_drop_prob_removes_order():
    """With drop_prob=1.0 the order never lands (leaky funnel)."""
    env = FunnelEnv(_cfg(pipeline_delay=1, drop_prob=1.0,
                        demand_mu=100.0, demand_sd=0.0))
    env.reset()
    env.step(10.0)
    env.step(0.0)
    assert env.signups == 0.0
    env.step(0.0)
    assert env.signups == 0.0


def test_step_delay_moves_late_orders():
    """Orders booked before delay_step_week keep the booked week;
    orders after use delay_step_to."""
    env = FunnelEnv(_cfg(pipeline_delay=1, demand_mu=100.0,
                        demand_sd=0.0, delay_step_week=2,
                        delay_step_to=4))
    env.reset()
    env.step(5.0)                        # week 0: booked at D=1
    env.step(0.0)
    assert env.signups == 5.0            # lands week 1
    env.step(9.0)                        # week 2: booked at D=4
    env.step(0.0); env.step(0.0)
    assert env.signups == 0.0            # weeks 3-4: nothing yet
    env.step(0.0); env.step(0.0)
    assert env.signups == 9.0            # lands week 6 = 2+4


def test_cash_accounting():
    """Cash: -lead_cost*leads now, +signup_value*signups at landing."""
    env = FunnelEnv(_cfg(pipeline_delay=1, demand_mu=100.0,
                        demand_sd=0.0, start_cash=100.0,
                        lead_cost=2.0, signup_value=6.0))
    env.reset()
    env.step(10.0)
    assert env.cash == pytest.approx(100.0 - 20.0)
    env.step(0.0)
    assert env.cash == pytest.approx(80.0 + 60.0)


def test_fast_lane_bulk_order():
    """delay_fast_min+ orders take delay_fast instead of base D."""
    env = FunnelEnv(_cfg(pipeline_delay=4, delay_fast=1,
                        delay_fast_min=20.0, demand_mu=100.0,
                        demand_sd=0.0))
    env.reset()
    env.step(25.0)                       # bulk order: fast lane
    env.step(0.0)
    assert env.signups == 25.0           # landed at week 1, not 4
