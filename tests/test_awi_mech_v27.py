"""Tests for awi-mech-v27: warehouse demand mechanisms +
the funnel-schema adapter (cross-ontology transfer)."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from awi.funnel_scan import (scan_demand_break3,
                             scan_demand_season)
from awi.warehouse_scan import to_funnel_records
from env.warehouse import (WarehouseConfig, WarehouseEnv,
                           collect_warehouse_records,
                           order_probe_policy)


def _collect(cfg, episodes=8, seed=7):
    rng = random.Random(seed)
    return to_funnel_records(collect_warehouse_records(
        episodes, seed, cfg,
        policy_fn=order_probe_policy(rng, every=3),
        explore_frac=0.4))


def test_sales_threshold_regime_semantics():
    """mu -> mu_hi the week AFTER cumulative sales reach K
    (pre-action semantics, same as funnel)."""
    cfg = WarehouseConfig(weeks=10, demand_mu=10.0, demand_sd=0.0,
                          pipeline_delay=0, start_stock=10**6,
                          demand_threshold=20.0, demand_mu_hi=50.0)
    env = WarehouseEnv(cfg)
    env.reset(demand_mu=10.0)
    demands = []
    for _ in range(6):
        _, _, done, rec = env.step(5.0)     # order keeps stock full
        demands.append(rec["demand"])
        if done:
            break
    # cum sales: 10, 20 -> crossing visible at week 2
    assert demands[0] == 10.0 and demands[1] == 10.0
    assert demands[2] == 50.0


def test_order_threshold_regime():
    """Exposure-axis variant: regime on cumulative ORDERED."""
    cfg = WarehouseConfig(weeks=10, demand_mu=10.0, demand_sd=0.0,
                          pipeline_delay=0, start_stock=10**6,
                          order_threshold=15.0, demand_mu_hi=50.0)
    env = WarehouseEnv(cfg)
    env.reset(demand_mu=10.0)
    demands = []
    for _ in range(4):
        _, _, done, rec = env.step(10.0)
        demands.append(rec["demand"])
        if done:
            break
    # cum_ordered after week w: 10*(w+1) -> crosses at w=1,
    # visible from w=2
    assert demands[0] == 10.0 and demands[1] == 10.0
    assert demands[2] == 50.0


def test_season_modulates_demand():
    cfg = WarehouseConfig(weeks=16, demand_mu=10.0, demand_sd=0.0,
                          pipeline_delay=0, demand_season_period=8.0,
                          demand_season_amp=0.5,
                          demand_season_phase=0.0)
    env = WarehouseEnv(cfg)
    env.reset(demand_mu=10.0)
    demands = []
    for _ in range(8):
        _, _, done, rec = env.step(0.0)
        demands.append(rec["demand"])
        if done:
            break
    # sin(2pi*w/8): w=0 -> 10, w=2 -> 15, w=4 -> 10, w=6 -> 5
    assert abs(demands[0] - 10.0) < 1e-6
    assert abs(demands[2] - 15.0) < 1e-6
    assert abs(demands[4] - 10.0) < 1e-6
    assert abs(demands[6] - 5.0) < 1e-6


def test_adapter_maps_channels():
    recs = to_funnel_records([{
        "week": 3, "demand": 12.5, "cum_sales": 40.0,
        "cum_ordered": 55.0, "ordered": 8.0}])
    assert recs == [{"week": 3, "demand": 12.5, "customers": 40.0,
                     "exposure": 55.0, "leads": 8.0}]


def test_detectors_transfer():
    """The funnel scans classify warehouse mechanisms correctly
    through the adapter."""
    base = dict(weeks=26, demand_mu=14.0, demand_sd=2.0,
                pipeline_delay=1)
    recs = _collect(WarehouseConfig(
        **{**base, "demand_season_period": 8.0,
           "demand_season_amp": 0.4}))
    p = scan_demand_season(recs)
    assert p.decided == "promote" and p.kind == "season"
    assert p.per_episode["period_star"] == 8.0

    recs = _collect(WarehouseConfig(
        **{**base, "demand_threshold": 120.0,
           "demand_mu_hi": 28.0}))
    p = scan_demand_break3(recs)
    assert p.decided == "promote"
    assert p.kind in ("threshold", "exposure", "time_step")

    recs = _collect(WarehouseConfig(**base))
    p = scan_demand_season(recs)
    assert p.decided == "reject"
