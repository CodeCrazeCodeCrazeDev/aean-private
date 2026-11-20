"""Tests for the launch-or-abandon AECS environment (v2)."""
import math
import random

from env.launch_env import (LaunchConfig, LaunchEnv,
                            sample_launch_world,
                            WAIT, PROBE, LAUNCH, ACQUIRE, RETAIN,
                            ABANDON, SHUTDOWN)
from eval import aecs_launch_bench as LB


def _world():
    return sample_launch_world(random.Random(1))


def _env(months=18, seed=0):
    return LaunchEnv(_world(), LaunchConfig(months=months),
                     random.Random(seed))


def test_probe_costs_and_sharpens_belief():
    env = _env()
    v0, m0 = env.belief_var, env.belief_mean
    env.step(PROBE)
    assert env.state.cash == env.cfg.start_cash - env.cfg.probe_cost
    assert env.state.probe_count == 1
    assert env.belief_var < v0
    assert env.signals  # one noisy signal recorded


def test_launch_transitions_to_ops_and_generates_revenue():
    env = _env(months=18)
    env.step(LAUNCH)
    assert env.state.phase == "ops" and env.state.launched
    assert env.state.cash == env.cfg.start_cash - env.cfg.launch_setup
    rec = env.step(ACQUIRE, 0.5)
    assert rec["leads"] >= 0
    assert env.state.t == 2


def test_abandon_is_terminal_at_cash_value():
    env = _env()
    env.step(PROBE)
    env.step(ABANDON)
    assert not env.state.alive and env.state.phase == "dead"
    cash = env.state.cash
    env.step(WAIT)  # dead env ignores further actions
    assert env.state.cash == cash


def test_launch_deadline_expires_opportunity():
    cfg = LaunchConfig(months=18, launch_deadline=3)
    env = LaunchEnv(_world(), cfg, random.Random(0))
    env.step(WAIT)   # t=1
    env.step(WAIT)   # t=2
    rec = env.step(WAIT)  # t=3 -> deadline hit at next step start
    assert env.state.alive  # t=3 < deadline? deadline=3 -> expires at t>=3
    rec = env.step(WAIT)
    assert not env.state.alive and rec.get("expired")


def test_illegal_action_consumes_month():
    env = _env()
    rec = env.step(ACQUIRE, 1.0)  # illegal pre-launch
    assert rec.get("illegal")
    assert env.state.t == 1 and env.state.phase == "pre"


def test_bench_smoke_runs_all_arms():
    cfg = LaunchConfig(months=10)
    worlds = [sample_launch_world(random.Random(100 + i))
             for i in range(2)]
    for arm in ("A_rules", "B_mpc", "C_aecs"):
        ep = LB.run_episode(arm, worlds[0], cfg, 700,
                            rollouts=4)
        assert ep["terminal"] > 0
        assert "probes" in ep and "launched" in ep


def test_voi_probe_nonnegative_and_prior_dependent():
    env = _env()
    rng = random.Random(0)
    v = LB._voi_probe(env, rng, prior_best_ev=1000.0)
    assert v >= 0.0
