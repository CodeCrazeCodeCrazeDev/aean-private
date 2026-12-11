"""awi-mech-v19: ramp drift — linear delay staircase vs step/jitter."""
import random

from awi.pipeline import (scan_delivery_window,
                          scan_delivery_window_segments, PipeLagRamp,
                          PipeLagStep, to_arrived_bin)
from env.warehouse import (WarehouseConfig, WarehouseEnv,
                           collect_warehouse_records, order_probe_policy)

W, S, RAMP = 26, 13, 4


def _probe(cfg, seed=30, n=12):
    return collect_warehouse_records(n, seed=seed, cfg=cfg,
                                     policy_fn=order_probe_policy(
                                         random.Random(seed)))


def _ramp_cfg(**kw):
    return WarehouseConfig(weeks=W, pipeline_delay=3,
                           delay_step_week=S, delay_step_to=5,
                           delay_ramp_weeks=RAMP, **kw)


def test_ramp_env_staircases_delay():
    cfg = _ramp_cfg(demand_mu=0, demand_sd=0)
    env = WarehouseEnv(cfg)
    env.reset(demand_mu=0.0)
    # delay(m): m<13 -> 3; m in [13,16] -> 3; [17,20] -> 4; m>=21 -> 5
    # order at wk 14 lands 17; wk 18 lands 22; wk 22 lands 27 (>W, out)
    for w in range(W):
        env.step(10.0 if w in (14, 18) else 0.0)
    traj = env.trajectory
    assert traj[17]["arrived"] == 10.0
    assert traj[22]["arrived"] == 10.0


def test_pipe_ramp_exact_on_ramp():
    recs = _probe(_ramp_cfg(demand_mu=14, demand_sd=4), seed=31)
    arm = PipeLagRamp.fit(recs, 3, 5, S, RAMP)
    miss = [arm.next_bin(r, {"ord_seq": r["ord_seq"]})
            != to_arrived_bin(r["next_arrived"]) for r in recs
            if r.get("next_arrived") is not None]
    assert sum(miss) / len(miss) < 0.05


def test_pipe_step_misses_on_ramp():
    recs = _probe(_ramp_cfg(demand_mu=14, demand_sd=4), seed=32)
    ramp = PipeLagRamp.fit(recs, 3, 5, S, RAMP)
    step = PipeLagStep.fit(recs, 3, 5, S)

    def miss(arm):
        m = [arm.next_bin(r, {"ord_seq": r["ord_seq"]})
             != to_arrived_bin(r["next_arrived"]) for r in recs
             if r.get("next_arrived") is not None]
        return sum(m) / len(m)

    assert miss(ramp) < miss(step)


def test_ramp_is_not_step_under_compose():
    # a step arm applied to ramp data misses the staircase weeks;
    # a ramp arm applied to step data also misses — the shapes differ
    step_cfg = WarehouseConfig(weeks=W, pipeline_delay=3,
                               delay_step_week=S, delay_step_to=5,
                               demand_mu=14, demand_sd=4)
    recs = _probe(step_cfg, seed=33)
    ramp = PipeLagRamp.fit(recs, 3, 5, S, RAMP)
    step = PipeLagStep.fit(recs, 3, 5, S)

    def miss(arm):
        m = [arm.next_bin(r, {"ord_seq": r["ord_seq"]})
             != to_arrived_bin(r["next_arrived"]) for r in recs
             if r.get("next_arrived") is not None]
        return sum(m) / len(m)

    assert miss(step) < miss(ramp)


def test_segments_flag_ramp_as_drift():
    recs = _probe(_ramp_cfg(), seed=34)
    seg = scan_delivery_window_segments(recs, split_week=S)
    lo_p, lo_j, _ = seg["early"]
    # early half is clean D0; late half contains the staircase —
    # either promotes at a mid-lag or flags drift, but must not read
    # the ramp as the same stationary lag as the early half
    assert lo_p.lag == 3 or lo_p.decided != "promote"
    assert seg["drift"] or seg["late"][0].lag != 3


def test_whole_scan_sees_ramp_as_wide_support():
    recs = _probe(_ramp_cfg(), seed=35)
    prop, j_hat, _ = scan_delivery_window(recs)
    # support [3,5] contains all landings — confuses with jitter
    assert prop.decided in ("promote", "defer")
    assert prop.lag <= 3
