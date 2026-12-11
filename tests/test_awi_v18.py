"""awi-mech-v18: latent lanes + jitter compound."""
import random

from awi.pipeline import (scan_delivery_lanes,
                          PipeLagLaneJitterAdaptive, to_arrived_bin)
from env.warehouse import (WarehouseConfig, collect_warehouse_records,
                           order_probe_policy)

W = 26


def _probe(cfg, seed=30, n=20):
    return collect_warehouse_records(n, seed=seed, cfg=cfg,
                                     policy_fn=order_probe_policy(
                                         random.Random(seed)))


def test_lanes_jitter_decompose():
    recs = _probe(WarehouseConfig(weeks=W, delay_jitter=1,
                                  delay_lane_options=(2, 5)))
    prop, lanes, j_mode, per_ep = scan_delivery_lanes(recs,
                                                    max_jitter=3)
    assert prop.decided == "promote"
    assert lanes == [2, 5]
    assert j_mode == 1


def test_lanes_jitter_rejects_uniform():
    recs = _probe(WarehouseConfig(weeks=W, pipeline_delay=2,
                                  delay_jitter=4), seed=31)
    prop, lanes, j_mode, _ = scan_delivery_lanes(recs, max_jitter=3)
    assert prop.decided != "promote"


def test_lanes_jitter_static_regression():
    recs = _probe(WarehouseConfig(weeks=W, delay_lane_options=(2, 5)),
                  seed=32)
    prop, lanes, j_mode, _ = scan_delivery_lanes(recs, max_jitter=3)
    assert prop.decided == "promote"
    assert lanes == [2, 5] and j_mode == 0


def test_adaptive_lane_jitter_compose():
    cfg = WarehouseConfig(weeks=W, delay_jitter=1,
                          delay_lane_options=(2, 5))
    recs = _probe(cfg, seed=33, n=12)
    arm = PipeLagLaneJitterAdaptive.fit(recs, [2, 5], max_jitter=3)
    miss = [arm.next_bin(r, {"ord_seq": r["ord_seq"],
                             "arr_seq": r["arr_seq"]})
            != to_arrived_bin(r["next_arrived"]) for r in recs
            if r.get("next_arrived") is not None]
    assert sum(miss) / len(miss) < 0.5  # j=1 stochastic floor ~0.4
