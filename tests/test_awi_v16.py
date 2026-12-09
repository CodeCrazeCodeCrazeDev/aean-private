"""awi-mech-v16: non-separated conditional+jitter compound."""
import random

from awi.pipeline import (scan_delivery_window_conditional,
                          PipeLagConditionalJitter,
                          PipeLagConditional, to_arrived_bin)
from env.warehouse import (WarehouseConfig, collect_warehouse_records,
                           order_probe_policy)

W, THR = 26, 18.0


def _probe(cfg, seed=30, n=16):
    return collect_warehouse_records(n, seed=seed, cfg=cfg,
                                     policy_fn=order_probe_policy(
                                         random.Random(seed)))


def test_condjit_scan_recovers_triple():
    recs = _probe(WarehouseConfig(weeks=W, pipeline_delay=5,
                                  delay_jitter=1, delay_fast=2,
                                  delay_fast_min=THR))
    prop, pair, j, _ = scan_delivery_window_conditional(
        recs, thr=THR, max_jitter=3)
    assert prop.decided in ("promote", "defer")
    assert pair == (2, 5) and j == 1


def test_condjit_no_false_pair_on_uniform():
    recs = _probe(WarehouseConfig(weeks=W, pipeline_delay=2,
                                  delay_jitter=4), seed=31)
    prop, pair, j, _ = scan_delivery_window_conditional(
        recs, thr=THR, max_jitter=3)
    assert pair[0] == pair[1] or prop.decided != "promote"


def test_condjit_compose_beats_static_on_compound():
    cfg = WarehouseConfig(weeks=W, pipeline_delay=5, delay_jitter=1,
                          delay_fast=2, delay_fast_min=THR)
    recs = _probe(cfg, seed=32, n=12)
    cj = PipeLagConditionalJitter.fit(recs, 2, 5, THR, 1)
    st = PipeLagConditional.fit(recs, 2, 5, THR)
    def miss(arm):
        return sum(arm.next_bin(r, {"ord_seq": r["ord_seq"]})
                   != to_arrived_bin(r["next_arrived"])
                   for r in recs
                   if r.get("next_arrived") is not None)
    assert miss(cj) <= miss(st)
