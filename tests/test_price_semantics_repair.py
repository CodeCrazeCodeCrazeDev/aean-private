"""Regression tests for protocol-gated price-semantics repairs.

Defaults must remain the frozen legacy dynamics; repaired behavior is
synthetic evaluation infrastructure, not economic truth.
"""

from env.agent_model import RecursiveCompetitor
from env.economy import EconomyConfig, EconomyEnv
from env.generation import sample_axes
from env.trace import action_grid
import random


class AlwaysPriceCompetitor:
    def act(self, obs):
        return 0, [0.85]


def _env(**kw):
    cfg = EconomyConfig(seed=17, horizon_months=12, tom_competitors=1, **kw)
    env = EconomyEnv(cfg)
    env.reset(sample_axes(random.Random(17)))
    return env


def test_default_competitor_price_semantics_remain_legacy_hike():
    env = _env()
    env.competitors[0]["agent"] = AlwaysPriceCompetitor()
    before = env.competitors[0]["firm"].price
    env.step(10, [0.0] * 4)
    after = env.competitors[0]["firm"].price
    assert abs(after - before * 1.45) < 1e-9
    assert env.competitor_price_moves["up"] >= 1
    assert env.competitor_price_moves["down"] == 0


def test_ratio_mode_lets_recursive_competitor_cut_price():
    env = _env(competitor_price_param_mode="ratio")
    env.competitors[0]["agent"] = AlwaysPriceCompetitor()
    before = env.competitors[0]["firm"].price
    env.step(10, [0.0] * 4)
    after = env.competitors[0]["firm"].price
    assert abs(after - before * 0.85) < 1e-9
    assert env.competitor_price_moves["down"] >= 1


def test_tom_min_observations_prevents_cold_start_price_response():
    env = _env(tom_min_observations=3, competitor_price_param_mode="ratio")
    before = env.competitors[0]["firm"].price
    env.step(0, [0.2, 0, 0, 0])
    env.step(0, [0.2, 0, 0, 0])
    assert env.competitors[0]["firm"].price == before
    env.step(0, [0.2, 0, 0, 0])
    assert env.competitors[0]["firm"].price < before


def test_windowed_tom_counts_forget_old_founder_actions():
    repaired = RecursiveCompetitor(random.Random(1), counts_windowed=True)
    legacy = RecursiveCompetitor(random.Random(1))
    for _ in range(12):
        repaired.observe_founder(0)
        legacy.observe_founder(0)
    for _ in range(12):
        repaired.observe_founder(10)
        legacy.observe_founder(10)
    assert repaired.predict_founder() == 10
    assert legacy.predict_founder() == 0


def test_price_sensitive_aggregate_churn_increases_effective_price_churn():
    axes = sample_axes(random.Random(23))
    base = EconomyEnv(EconomyConfig(seed=23, horizon_months=12))
    sens = EconomyEnv(EconomyConfig(seed=23, horizon_months=12,
                                    churn_price_sensitivity=0.05))
    base.reset(axes)
    sens.reset(axes)
    for env in (base, sens):
        env.customers = [10.0 for _ in env.customers]
        env.state.price = 2.0
        env.state.eff_price = 2.0
    base._clear_market()
    sens._clear_market()
    assert all(s.churn_obs > b.churn_obs
               for b, s in zip(base.segments, sens.segments))


def test_action_grid_extra_cells_are_protocol_opt_in():
    default_env = EconomyEnv(EconomyConfig(seed=1))
    extra_env = EconomyEnv(EconomyConfig(
        seed=1, action_grid_extra_cells=((0, [0.3, 0, 0, 0]),)))
    canonical = action_grid(default_env)
    assert action_grid(extra_env)[:len(canonical)] == canonical
    assert action_grid(extra_env)[-1] == (0, [0.3, 0, 0, 0])
    assert len(action_grid(None)) == len(canonical)
    assert (0, [0.3, 0, 0, 0]) not in canonical

class FounderPriceCheckpoint:
    def act(self, tokens):
        return {"action_idx": 0, "params": [0.1, 0.0, 0.0, 0.0]}


def test_ratio_mode_converts_checkpoint_founder_price_param():
    from env.agents import CheckpointAgent
    env = _env(competitor_price_param_mode="ratio")
    env.competitors[0]["agent"] = CheckpointAgent(
        FounderPriceCheckpoint(), lambda obs: None)
    before = env.competitors[0]["firm"].price
    env.step(10, [0.0] * 4)
    after = env.competitors[0]["firm"].price
    assert abs(after - before * 0.6) < 1e-9
    assert env.competitor_price_moves["down"] >= 1
