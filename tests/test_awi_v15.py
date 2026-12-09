"""awi-mech-v15: compound step+jitter mechanisms."""
import random

from awi.pipeline import (scan_delivery_window_segments,
                          PipeLagStepJitter, PipeLagStep,
                          to_arrived_bin)
from env.warehouse import (WarehouseConfig, WarehouseEnv,
                           collect_warehouse_records, order_probe_policy)

W, S = 26, 13


def _probe(cfg, seed=30, n=16):
    return collect_warehouse_records(n, seed=seed, cfg=cfg,
                                     policy_fn=order_probe_policy(
                                         random.Random(seed)))


def test_step_jitter_env_books_both():
    cfg = WarehouseConfig(weeks=W, pipeline_delay=3, delay_jitter=0,
                          delay_step_week=S, delay_step_to=5,
                          demand_mu=0, demand_sd=0)
    env = WarehouseEnv(cfg)
    env.reset(demand_mu=0.0)
    for w in range(W):
        env.step(10.0 if w in (2, 15) else 0.0)
    traj = env.trajectory
    assert traj[5]["arrived"] == 10.0   # pre-step lag 3
    assert traj[20]["arrived"] == 10.0  # post-step lag 5


def test_segments_decompose_compound():
    recs = _probe(WarehouseConfig(weeks=W, pipeline_delay=3,
                                  delay_jitter=1, delay_step_week=S,
                                  delay_step_to=5))
    seg = scan_delivery_window_segments(recs, split_week=S)
    lo_p, lo_j, _ = seg["early"]
    hi_p, hi_j, _ = seg["late"]
    assert lo_p.decided == "promote" and lo_p.lag == 3
    assert hi_p.decided == "promote" and hi_p.lag == 5
    assert seg["drift"] is True


def test_segments_pure_jitter_no_drift():
    recs = _probe(WarehouseConfig(weeks=W, pipeline_delay=3,
                                  delay_jitter=3), seed=31)
    seg = scan_delivery_window_segments(recs, split_week=S)
    assert seg["drift"] is False


def test_sj_compose_beats_step_only_on_compound():
    cfg = WarehouseConfig(weeks=W, pipeline_delay=3, delay_jitter=1,
                          delay_step_week=S, delay_step_to=5)
    recs = _probe(cfg, seed=32, n=12)
    sj = PipeLagStepJitter.fit(recs, 3, 5, S, 1)
    st = PipeLagStep.fit(recs, 3, 5, S)
    def miss(arm):
        return sum(arm.next_bin(r, {"ord_seq": r["ord_seq"]})
                   != to_arrived_bin(r["next_arrived"])
                   for r in recs
                   if r.get("next_arrived") is not None)
    assert miss(sj) <= miss(st)
