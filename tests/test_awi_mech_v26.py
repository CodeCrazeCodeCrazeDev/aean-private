"""Tests for awi-mech-v26 / awi-dec-v15: seasonal demand env
semantics + scan_demand_season attribution."""
import math

from awi.funnel_scan import scan_demand_season
from env.funnel import FunnelConfig, FunnelEnv

BASE = dict(demand_mu=20.0, demand_sd=0.0, pipeline_delay=0,
            lead_cost=1.0, signup_value=5.0, start_cash=1e6,
            weeks=30)


def _records(cfg, rate=14.0, episodes=6, seed=0):
    env = FunnelEnv(cfg)
    env.rng.seed(seed)
    recs = []
    for ep in range(episodes):
        env.reset()
        for w in range(cfg.weeks):
            _, r, done, rec = env.step(rate)
            recs.append({"week": rec["week"], "leads": rec["leads"],
                         "demand": rec["demand"],
                         "customers": rec["customers"],
                         "exposure": rec["exposure"]})
            if done:
                break
    return recs


def test_seasonal_demand_oscillates():
    env = FunnelEnv(FunnelConfig(
        seed=0, demand_season_amp=0.5, demand_season_period=8.0,
        **BASE))
    env.reset()
    ds = [env.step(10.0)[3]["demand"] for _ in range(8)]
    # amp 0.5, mu 20, P=8: demand = 20*(1+0.5*sin(pi*t/4))
    assert ds[0] == 20.0
    assert abs(ds[2] - 30.0) < 1e-9     # peak at t=2
    assert abs(ds[6] - 10.0) < 1e-9     # trough at t=6


def test_scan_recovers_period_and_amp():
    det = scan_demand_season(_records(FunnelConfig(
        seed=0, demand_season_amp=0.4,
        demand_season_period=8.0, **{**BASE, "demand_sd": 1.5})))
    ex = det.per_episode
    assert det.kind == "season" and det.decided == "promote"
    assert ex["period_star"] == 8.0
    assert abs(ex["amp_hat"] - 0.4) < 0.1
    assert abs(ex["mu_hat"] - 20.0) < 1.5


def test_scan_rejects_step_confound():
    det = scan_demand_season(_records(FunnelConfig(
        seed=0, demand_step_week=10,
        demand_step_mu=30.0, **{**BASE, "demand_sd": 1.5})))
    assert det.kind != "season"


def test_scan_rejects_flat():
    det = scan_demand_season(_records(FunnelConfig(
        seed=0, **{**BASE, "demand_sd": 1.5})))
    assert det.kind == "flat"
