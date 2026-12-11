"""Tests for awi-dec-v12: exposure threshold env semantics +
scan_demand_break3 three-axis attribution."""
import random

import pytest

from awi.funnel_scan import (scan_adstock_threshold,
                             scan_demand_break3)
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


def test_hysteresis_band_persists():
    """Hysteresis (exposure_band): regime enters at A>=K and holds
    while A >= K-band — the v14 mechanism. Band region means
    demand depends on history, not level."""
    env = FunnelEnv(FunnelConfig(
        seed=0, demand_mu=10.0, demand_sd=0.0,
        exposure_decay=0.5, exposure_threshold=20.0,
        exposure_band=15.0, exposure_mu_hi=50.0,
        pipeline_delay=0, lead_cost=1.0, signup_value=5.0,
        start_cash=1e6, weeks=30))
    env.reset()
    for _ in range(3):
        env.step(12.0)               # A: 12 -> 18 -> 21
    assert env.demand == 10.0        # A=21 enters at step 4
    env.step(0.0)
    assert env.demand == 50.0        # entered (A=21>=20)
    env.step(0.0)                    # A=10.5: in band [5,20), held
    assert env.demand == 50.0
    env.step(0.0)                    # A=5.25 still >= 5: held
    assert env.demand == 50.0
    env.step(0.0)                    # A=2.62 < 5: reverted
    assert env.demand == 10.0


def test_band_estimator_finds_exit_levels():
    """scan_adstock_threshold's entry/exit analysis: a trajectory
    with a deliberate lapse yields k_up_hat ~ K, k_dn_hat ~ K-band
    (median levels); no exits -> band_hat 0."""
    records = []
    # per-episode spend diversity: identical trajectories would let
    # the week axis explain the break equally well (the same
    # collinearity lesson the real protocols measured)
    for i, base in enumerate([15.0, 22.0, 30.0, 40.0, 55.0, 70.0]):
        a = 0.0
        in_hi = False
        for w in range(30):
            # env semantics: regime decided on PRE-order stock
            if a >= 20.0:
                in_hi = True
            elif a < 5.0:
                in_hi = False
            demand = 30.0 if in_hi else 10.0
            order = base if w < 20 else 0.0
            a = 0.5 * a + order
            records.append({"week": w, "leads": order,
                            "demand": demand, "customers": 0.0,
                            "exposure": 0.0})
    det = scan_adstock_threshold(records, decays=[0.5])
    ex = det.per_episode
    assert det.kind == "adstock"
    assert ex["n_entries"] > 0 and ex["n_exits"] > 0
    # entry levels overshoot K_up by the week's order; exits land
    # just below K_dn — bounds are loose on purpose
    assert 15.0 <= ex["k_up_hat"] <= 40.0
    assert ex["k_dn_hat"] <= 15.0
    assert ex["band_hat"] > 0.0
