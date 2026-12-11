"""awi-mech-v13: non-stationary delay — step vs matched jitter."""
import random

from awi.pipeline import (scan_delivery_window,
                          scan_delivery_window_segments, PipeLagStep,
                          to_arrived_bin)
from env.warehouse import (WarehouseConfig, WarehouseEnv,
                           collect_warehouse_records, order_probe_policy)

W, S = 26, 13


def _probe(cfg, seed=30, n=12):
    return collect_warehouse_records(n, seed=seed, cfg=cfg,
                                     policy_fn=order_probe_policy(
                                         random.Random(seed)))


def test_step_env_books_delayed_arrivals():
    cfg = WarehouseConfig(weeks=W, pipeline_delay=3, delay_step_week=S,
                          delay_step_to=5, demand_mu=0, demand_sd=0)
    env = WarehouseEnv(cfg)
    env.reset(demand_mu=0.0)
    # order at week 2 (pre-step) lands week 5; order at week 15 lands 20
    for w in range(W):
        env.step(10.0 if w in (2, 15) else 0.0)
    traj = env.trajectory
    assert traj[5]["arrived"] == 10.0
    assert traj[20]["arrived"] == 10.0


def test_segments_recover_step():
    recs = _probe(WarehouseConfig(weeks=W, pipeline_delay=3,
                                  delay_step_week=S, delay_step_to=5))
    seg = scan_delivery_window_segments(recs, split_week=S)
    lo_p, lo_j, _ = seg["early"]
    hi_p, hi_j, _ = seg["late"]
    assert lo_p.decided == "promote" and lo_p.lag == 3
    assert hi_p.decided == "promote" and hi_p.lag == 5
    assert seg["drift"] is True


def test_segments_stationary_no_drift():
    recs = _probe(WarehouseConfig(weeks=W, pipeline_delay=3,
                                  delay_jitter=2), seed=31)
    seg = scan_delivery_window_segments(recs, split_week=S)
    assert seg["drift"] is False


def test_pipe_step_predicts_across_step():
    cfg = WarehouseConfig(weeks=W, pipeline_delay=3, delay_step_week=S,
                          delay_step_to=5, demand_mu=14, demand_sd=4)
    recs = _probe(cfg, seed=32)
    arm = PipeLagStep.fit(recs, 3, 5, S)
    miss = [arm.next_bin(r, {"ord_seq": r["ord_seq"]})
            != to_arrived_bin(r["next_arrived"]) for r in recs
            if r.get("next_arrived") is not None]
    assert sum(miss) / len(miss) < 0.05


def test_whole_scan_ambiguous_on_step():
    recs = _probe(WarehouseConfig(weeks=W, pipeline_delay=3,
                                  delay_step_week=S, delay_step_to=5),
                  seed=33)
    prop, j_hat, _ = scan_delivery_window(recs)
    # support [3,5] contains all landings -> should promote with j>=0
    assert prop.decided in ("promote", "defer")
    assert prop.lag <= 3 <= prop.lag + j_hat or prop.lag == 3
