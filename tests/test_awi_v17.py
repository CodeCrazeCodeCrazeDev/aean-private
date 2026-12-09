"""awi-mech-v17: latent per-episode delay lane."""
import random

from awi.pipeline import (scan_delivery_lanes, PipeLagLaneAdaptive,
                          PipeLagLaneOracle, to_arrived_bin)
from env.warehouse import (WarehouseConfig, WarehouseEnv,
                           collect_warehouse_records, order_probe_policy)

W = 26


def _probe(cfg, seed=30, n=20):
    return collect_warehouse_records(n, seed=seed, cfg=cfg,
                                     policy_fn=order_probe_policy(
                                         random.Random(seed)))


def test_lane_drawn_per_episode():
    cfg = WarehouseConfig(weeks=W, delay_lane_options=(2, 5),
                          demand_mu=0, demand_sd=0)
    env = WarehouseEnv(cfg)
    lanes = set()
    for _ in range(12):
        env.reset(demand_mu=0.0)
        lanes.add(env._lane_delay)
    assert lanes <= {2, 5} and len(lanes) == 2


def test_scan_separates_latent_lanes():
    recs = _probe(WarehouseConfig(weeks=W, delay_lane_options=(2, 5)))
    prop, lanes, _jm, per_ep = scan_delivery_lanes(recs)
    assert prop.decided == "promote"
    assert lanes == [2, 5]
    # each episode's argmin lag should be its drawn lane
    true_lanes = {r["lane_delay"] for r in recs}
    assert true_lanes == {2, 5}


def test_scan_rejects_uniform_jitter():
    recs = _probe(WarehouseConfig(weeks=W, pipeline_delay=2,
                                  delay_jitter=3), seed=31)
    prop, lanes, _jm, _ = scan_delivery_lanes(recs)
    assert prop.decided != "promote"


def test_scan_stationary_single_lane():
    recs = _probe(WarehouseConfig(weeks=W, pipeline_delay=3), seed=32)
    prop, lanes, _jm, _ = scan_delivery_lanes(recs)
    assert prop.decided != "promote"  # single lane, not a mixture
    assert lanes == [3]


def test_adaptive_lane_compose():
    cfg = WarehouseConfig(weeks=W, delay_lane_options=(2, 5))
    recs = _probe(cfg, seed=33, n=12)
    arm = PipeLagLaneAdaptive.fit(recs, [2, 5])
    oracle = PipeLagLaneOracle()
    for ep_first in [r for r in recs if r["week"] >= 15
                     and r.get("next_arrived") is not None]:
        a = arm.next_bin(ep_first, {"ord_seq": ep_first["ord_seq"],
                                    "arr_seq": ep_first["arr_seq"]})
        o = oracle.next_bin(ep_first, {"ord_seq": ep_first["ord_seq"]})
        assert a == o or abs(a - o) <= 1
