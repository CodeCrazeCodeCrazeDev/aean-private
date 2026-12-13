import math

from eval.bandit import ConservativeLinearBandit
from env.economy import EconomyConfig, EconomyEnv
from env.generation import SectorAxes
from eval.track import ObservableEnv
from scripts.model_free_bandit_control import exact_signflip_p, run_online_episode


def test_exact_signflip_all_positive():
    p, n = exact_signflip_p([0.2, 0.4, 0.1])
    assert n == 3
    assert math.isclose(p, 0.25)


def test_exact_signflip_zero_ties_excluded():
    p, n = exact_signflip_p([0.0, 0.0])
    assert n == 0
    assert math.isnan(p)


def test_bandit_runs_observable_episode_and_updates():
    env = EconomyEnv(EconomyConfig(seed=123, horizon_months=4))
    pol = ConservativeLinearBandit(seed=1, citizen_gate=True)
    out = run_online_episode(env, SectorAxes(0.4, 0.4, 0.2, 0.3), pol, 4)
    assert 1 <= out["months"] <= 4
    assert pol.reward_baseline != 0.0 or any(abs(x).sum() for x in pol.w)
    assert sum(pol.action_counts.values()) >= out["months"]


def test_bandit_cannot_access_hidden_env_fields():
    env = EconomyEnv(EconomyConfig(seed=1))
    env.reset(axes=SectorAxes())
    proxy = ObservableEnv(env)
    pol = ConservativeLinearBandit(seed=1)
    pol(proxy)
    try:
        proxy.spec
        raise AssertionError("hidden spec exposed")
    except AttributeError:
        pass
