"""awi-dec-v20 whale-hedging probe tests."""
import random

from env.economy import EconomyConfig, EconomyEnv
import scripts.awi_dec_v20_whale_hedging as v20


def _env(cash=1.0, burn=0.1, revenue=1.0):
    env = EconomyEnv(EconomyConfig(horizon_months=6,
                                   whale_fraction_override=0.4,
                                   seed=123))
    env.reset()
    env.state.cash = cash
    env.state.burn = burn
    env.state.revenue = revenue
    return env


def test_baseline_rejected_spend_left_for_existing_gate(monkeypatch):
    env = _env(cash=1.0, burn=0.1, revenue=1.0)
    # Baseline runway allowance is 0.7. A 0.8 spend would be rejected by
    # the existing hard gate, so the hedge must not convert it to a small
    # legal spend; that preserves exact blind/action-type semantics.
    monkeypatch.setattr(v20, "scripted_founder",
                        lambda state, rng: (6, [0.8, 0, 0, 0]))
    arm = v20.HedgeArm("null_fixed", warm_eps=1)
    a, p, meta = arm.act(env, random.Random(1))
    assert a == 6
    assert p[0] == 0.8
    assert not meta["throttled"]


def test_hedge_scales_baseline_allowable_spend(monkeypatch):
    env = _env(cash=1.0, burn=0.1, revenue=1.0)
    # Baseline allowance 0.7; null hedge reserve is 0.3 + 6*0.1*1 = 0.9,
    # so only 0.1 may be spent.
    monkeypatch.setattr(v20, "scripted_founder",
                        lambda state, rng: (6, [0.4, 0, 0, 0]))
    arm = v20.HedgeArm("null_fixed", warm_eps=1)
    a, p, meta = arm.act(env, random.Random(1))
    assert a == 6
    assert abs(p[0] - 0.1) < 1e-9
    assert meta["throttled"]


def test_zero_rho_matches_baseline_allowance(monkeypatch):
    env = _env(cash=1.0, burn=0.1, revenue=1.0)
    monkeypatch.setattr(v20, "scripted_founder",
                        lambda state, rng: (6, [0.69, 0, 0, 0]))
    arm = v20.HedgeArm("oracle_rho", warm_eps=1)
    arm.true_rho = 0.0
    _, p, meta = arm.act(env, random.Random(1))
    assert p[0] == 0.69
    assert not meta["throttled"]


def test_detected_scan_waits_for_warm_episodes():
    arm = v20.HedgeArm("detected_rho", warm_eps=2)
    arm.ep_feats = [[0.0] * 19]
    arm.finish_episode()
    assert arm.prop is None
    assert arm.scan_history[-1]["decided"] == "warming"
    arm.ep_feats = [[0.0] * 19]
    arm.finish_episode()
    assert arm.prop is not None
    assert arm.scan_history[-1]["decided"] in ("reject", "defer", "promote")
