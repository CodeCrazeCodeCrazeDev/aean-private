import random

from env.economy import EconomyConfig, EconomyEnv
from scripts.awi_mech_v30_randomized_instrument import (
    LAGS, fixed_effect_irf, lean_snapshot, no_spend_founder, oracle_irf,
    run_measurement)


def _blank_episode(probe_month, horizon=24):
    return {
        "probe_month": probe_month,
        "delivered": True,
        "rows": [{"month": m, "flow": 0.0} for m in range(horizon)],
    }


def test_no_spend_founder_never_emits_spend():
    env = EconomyEnv(EconomyConfig(seed=3, horizon_months=12))
    env.reset()
    rng = random.Random(11)
    for _ in range(200):
        a, p = no_spend_founder(env.state, rng)
        assert a != 6
        assert len(p) == 4


def test_fixed_probe_is_calendar_rank_deficient_random_is_identified():
    fixed = [_blank_episode(12) for _ in range(6)]
    res_fixed = fixed_effect_irf(fixed, 24)
    assert res_fixed["valid"]
    assert res_fixed["rank_increment"] == 0

    months = [8, 9, 10, 11, 12, 13]
    random_eps = [_blank_episode(m) for m in months]
    res_random = fixed_effect_irf(random_eps, 24)
    assert res_random["valid"]
    assert res_random["rank_increment"] == len(LAGS)


def test_zero_dose_wait_counterfactual_is_exact_placebo():
    env = EconomyEnv(EconomyConfig(seed=4, horizon_months=24))
    env.reset()
    rng = random.Random(5)
    for _ in range(8):
        a, p = no_spend_founder(env.state, rng)
        env.step(a, p)
    snap = env.snapshot()
    policy_state = rng.getstate()
    out = oracle_irf(env.cfg, snap, 0.0, (10, [0.0] * 4), policy_state)
    assert out["effects"] == [0.0] * len(LAGS)
    assert out["probe_flows"] == out["base_flows"]


def test_lean_snapshot_matches_full_snapshot_counterfactual_flows():
    env = EconomyEnv(EconomyConfig(seed=8, horizon_months=24))
    env.reset()
    rng = random.Random(9)
    for _ in range(8):
        a, p = no_spend_founder(env.state, rng)
        env.step(a, p)
    policy_state = rng.getstate()
    full = oracle_irf(env.cfg, env.snapshot(), 0.2, (10, [0.0] * 4),
                      policy_state)
    lean = oracle_irf(env.cfg, lean_snapshot(env), 0.2, (10, [0.0] * 4),
                      policy_state)
    assert lean["probe_flows"] == full["probe_flows"]
    assert lean["base_flows"] == full["base_flows"]
    assert lean["effects"] == full["effects"]


def test_measurement_smoke_schema_and_scope():
    report = run_measurement([9101], 6, 24)
    assert report["protocol"] == "awi-mech-v30-randomized-instrument-probe"
    assert set(report["seed_results"]["9101"]) == {
        "flat_fixed", "flat_random", "regime_fixed", "regime_random",
        "flat_zero_random"}
    assert report["classification"]["verdict"] in {
        "RANDOMIZED_INSTRUMENT_IDENTIFIES_IRF",
        "FIXED_TIMING_NONIDENTIFIED_RANDOMIZATION_REQUIRED",
        "WEAK_OR_UNDELIVERABLE_INSTRUMENT",
        "INCONCLUSIVE"}
    assert report["scope"]["synthetic_only"] is True
    assert report["scope"]["real_world_evidence"] is False
    assert report["scope"]["neural_training"] is False
