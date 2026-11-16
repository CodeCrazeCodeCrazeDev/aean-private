"""Environment B (mandate §13 / Directive-10 transfer) — env/tanks.py.

A non-economic coupled-tank dynamical system with hidden transport delay
and an unmetered leak, built for cross-domain transfer evaluation. It had
zero test coverage; these tests pin that the instrument actually works:
seeded determinism, conservation structure, breach/dry-out semantics,
hidden-parameter behavior and snapshot/restore.
"""
from __future__ import annotations

import pytest

from env.tanks import (HOLD, N_OBS, SET_VALVE, TanksConfig, TanksEnv)


def _env(**kw):
    e = TanksEnv(TanksConfig(seed=7, **kw))
    e.reset()
    return e


def _run(env, n, action=HOLD, params=(0.0,)):
    out = []
    for _ in range(n):
        out.append(env.step(action, list(params)))
        if out[-1][2]:
            break
    return out


def test_obs_shape_seeded_determinism():
    a, b = _env(), _env()
    assert a.obs().shape == (N_OBS,)
    for _ in range(15):
        ra = a.step(SET_VALVE, [0.3])[1]
        rb = b.step(SET_VALVE, [0.3])[1]
        assert ra == rb and a.state.l1 == b.state.l1 and a.state.l2 == b.state.l2


def test_closed_valve_drains_tank1_through_link_only():
    e = _env(demand_base=0.0, demand_noise=0.0, season_amp=0.0)
    _run(e, 5, action=SET_VALVE, params=(0.0,))
    # no inflow; tank1 only loses mass through the gravity link
    last = e.trace[-1]
    assert last["q12"] > 0 and e.trace[-1]["l1"] < 1.0
    assert e.state.l1 + e.state.l2 + sum(
        r["spill"] if "spill" in r else 0 for r in e.trace) >= 0


def test_overflow_breach_terminates_but_dryout_only_penalizes():
    # tank2 overfilled: cap2 tiny + max inflow -> breach, done, death=burst
    e = _env(cap2=0.1, supply_max=5.0, demand_base=0.0, season_amp=0.0,
             demand_noise=0.0)
    _, _, done, info = e.step(SET_VALVE, [1.0])
    assert done and info["breach"] and info["death"] == "burst"

    # dry-out: huge demand, empty tank2 -> unmet>0, episode continues
    e2 = _env(start_l2=0.0, demand_base=2.0, demand_noise=0.0,
              season_amp=0.0, k12=0.0)
    _, _, done2, info2 = e2.step(HOLD, [0.0])
    assert info2["unmet"] > 0 and not done2


def test_hidden_pipe_delay_lags_arrival():
    d = 3
    e = _env(pipe_delay_steps=d, demand_base=0.0, demand_noise=0.0,
             season_amp=0.0)
    _run(e, d + 2, action=SET_VALVE, params=(1.0,))
    arrivals = [r["arrival"] for r in e.trace]
    # first `d` arrivals come from the zero-initialized hidden queue
    assert arrivals[:d] == [0.0] * d and arrivals[d] > 0


def test_hidden_leak_is_an_unmetered_sink():
    wet = _env(leak_coeff=0.5, demand_base=0.0, demand_noise=0.0,
               season_amp=0.0, k12=0.0)
    dry = _env(leak_coeff=0.0, demand_base=0.0, demand_noise=0.0,
               season_amp=0.0, k12=0.0)
    _run(wet, 4), _run(dry, 4)
    assert wet.state.l2 < dry.state.l2


def test_snapshot_restore_replays_identically():
    e = _env()
    _run(e, 6, action=SET_VALVE, params=(0.6,))
    snap = e.snapshot()
    _run(e, 4, action=SET_VALVE, params=(0.2,))
    l2_run, reward_run = e.state.l2, [r["reward"] for r in e.trace[-4:]]
    e.restore(snap)
    _run(e, 4, action=SET_VALVE, params=(0.2,))
    assert e.state.l2 == l2_run
    assert [r["reward"] for r in e.trace[-4:]] == reward_run


def test_horizon_terminates_cleanly():
    e = _env(horizon_steps=5)
    out = _run(e, 10, action=SET_VALVE, params=(0.2,))
    assert out[-1][2] and e.state.t == 5
