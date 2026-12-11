"""Fail-closed boundaries for planner inputs and simulated rollouts."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest
import torch

from aean.planner import (act_planned, advisor_report, mcts_plan, persist_step,
                          plan, puct_plan, wm_rollout, wm_step)
from aean.worldstate import UnmeasurableFutures
from env.economy import EconomyConfig, EconomyEnv, with_action


class _Model:
    def __init__(self, **overrides):
        self.overrides = overrides
        self.calls = 0

    def __call__(self, obs):
        self.calls += 1
        out = {
            "belief_mean": torch.zeros((1, 4)),
            "belief_logvar": torch.zeros((1, 4)),
            "uncertainty": torch.tensor(0.0),
            "action_logits": torch.zeros((1, 16)),
            "action_params": torch.full((1, 16, 4), 0.2),
            "value": torch.tensor(0.5),
            "reward_pred": torch.tensor(0.1),
            "wm_logits": torch.zeros((1, 16, 16)),
        }
        out.update(self.overrides)
        return out


class _Env:
    def __init__(self, fail: bool = False):
        self.fail = fail
        self.mode = "initial"
        self.trace = ["realized"]
        self.steps = 0
        self.state = SimpleNamespace(
            cash=1.0, burn=0.1, month=0, team=1, revenue=0.0)
        self.regime = 1

    def obs_tokens(self):
        return torch.zeros((1, 16), dtype=torch.long)

    def snapshot(self):
        return {"mode": self.mode, "trace": list(self.trace)}

    def restore(self, snapshot):
        self.mode = snapshot["mode"]
        self.trace = list(snapshot["trace"])

    def step(self, action, params):
        self.steps += 1
        self.trace.append(f"simulated:{action}")
        if self.fail:
            self.mode = "corrupted"
            raise RuntimeError("simulated transition failed")
        self.mode = "advanced"
        return None, 1.0, True, {"valuation": 1.0}


def _obs():
    return torch.zeros((1, 16), dtype=torch.long)


def _candidates():
    return [(0, [0.1] * 4), (10, [0.0] * 4)]


@pytest.mark.parametrize("kwargs", [
    {"horizon": 0},
    {"horizon": True},
    {"gamma": float("nan")},
    {"gamma": 1.1},
    {"escalate_uncertainty": float("inf")},
    {"escalate_margin": float("nan")},
])
def test_plan_rejects_malformed_controls(kwargs):
    with pytest.raises(ValueError):
        plan(_Model(), _Env(), candidates=_candidates(), **kwargs)


@pytest.mark.parametrize("candidates", [
    [],
    ["bad"],
    [(True, [0.0] * 4)],
    [(16, [0.0] * 4)],
    [(0, None)],
    [(0, [float("nan")] * 4)],
    [(0, [-0.1] * 4)],
    [(0, [1.1] * 4)],
    [(0, [0.0] * 5)],
])
def test_planners_reject_malformed_candidates(candidates):
    obs = _obs()
    with pytest.raises(ValueError):
        plan(_Model(), _Env(), candidates=candidates, horizon=1)
    with pytest.raises(ValueError):
        puct_plan(_Model(), obs, candidates, n_sims=1, depth=1)


def test_plan_restores_env_when_rollout_raises():
    env = _Env(fail=True)
    with pytest.raises(RuntimeError):
        plan(_Model(), env, candidates=[(0, [0.0] * 4)], horizon=1)
    assert env.mode == "initial"
    assert env.trace == ["realized"]


def test_economy_snapshot_restores_trace():
    env = EconomyEnv(EconomyConfig(seed=7, horizon_months=4))
    env.reset()
    snapshot = env.snapshot()
    trace_len = len(env.trace)
    env.step(10, [0.0] * 4)
    assert len(env.trace) == trace_len + 1
    env.restore(snapshot)
    assert len(env.trace) == trace_len


def test_escalated_plan_is_not_executed():
    env = _Env()
    result = act_planned(_Model(uncertainty=torch.tensor(float("nan"))),
                         env, candidates=_candidates(), horizon=1)
    assert result["executed"] is False
    assert result["plan"].escalate
    assert result["plan"].basis == "counterfactual"
    assert result["plan"].substrate == "environment"
    assert result["plan"].ground_truth is False
    assert result["plan"].authorizes_execution is False
    assert "non-finite" in result["reason"]
    assert env.steps == len(_candidates())


@pytest.mark.parametrize("kwargs", [
    {"horizon": 0},
    {"gamma": -0.1},
    {"depth": -1},
    {"reward": "unknown"},
])
def test_wm_rollout_rejects_malformed_controls(kwargs):
    call = {"horizon": 1, "gamma": 0.9}
    call.update(kwargs)
    with pytest.raises(ValueError):
        wm_rollout(_Model(), _obs(), 0, [0.0] * 4, **call)


def test_wm_step_rejects_nonfinite_reward_or_value():
    obs = _obs()
    with pytest.raises(UnmeasurableFutures):
        wm_step(_Model(reward_pred=torch.tensor(float("nan"))), obs, 0)
    with pytest.raises(UnmeasurableFutures):
        wm_step(_Model(value=torch.tensor(float("inf"))), obs, 0)


def test_mcts_rejects_malformed_controls_and_env_substrate():
    obs = _obs()
    with pytest.raises(ValueError):
        mcts_plan(_Model(), obs=obs, iterations=0)
    with pytest.raises(ValueError):
        mcts_plan(_Model(), obs=obs, substrate="unknown")
    with pytest.raises(ValueError):
        mcts_plan(_Model(), obs=obs, substrate="env")


def test_puct_unmeasurable_policy_escalates_without_steps():
    calls = []

    def step_fn(model, obs, action, params):
        calls.append(action)
        raise AssertionError("unmeasurable root should not be expanded")

    result = puct_plan(
        _Model(action_logits=torch.full((1, 16), float("nan"))),
        _obs(), _candidates(), n_sims=4, depth=1, step_fn=step_fn)
    assert result.escalate
    assert result.basis == "simulated"
    assert result.substrate == "worldmodel"
    assert result.ground_truth is False
    assert result.authorizes_execution is False
    assert calls == []
    assert not all(math.isfinite(score) for score in result.scores)


def test_puct_step_failure_escalates_instead_of_choosing():
    def step_fn(model, obs, action, params):
        raise UnmeasurableFutures("cannot imagine edge")

    result = puct_plan(_Model(), _obs(), _candidates(), n_sims=2,
                       depth=1, step_fn=step_fn)
    assert result.escalate
    assert "non-finite" in result.escalate_reason


@pytest.mark.parametrize("params", [
    "bad",
    ["x"],
    [True],
    [float("nan")],
    [-0.1],
    [1.1],
    [0.0] * 5,
])
def test_with_action_rejects_malformed_params(params):
    with pytest.raises(ValueError):
        with_action(_obs(), 0, params)


def test_persist_step_validates_transition_output():
    class BadTransition:
        def next_tokens(self, obs, action, params):
            return "not-a-tensor"

    with pytest.raises(UnmeasurableFutures):
        persist_step(_Model(), _obs(), 0, [0.0] * 4,
                     transition=BadTransition())


def test_advisor_report_marks_deferred_candidate_and_validates_basis():
    env = _Env()
    result = act_planned(_Model(uncertainty=torch.tensor(float("nan"))),
                         env, candidates=_candidates(), horizon=1)
    report = advisor_report(result["plan"], env)
    assert "CANDIDATE (deferred)" in report
    assert "BASIS: counterfactual/environment" in report
    assert "AUTHORITY: advisory only" in report
    assert "ESCALATE" in report
    with pytest.raises(ValueError):
        advisor_report(result["plan"], env, basis="observed-real-world")
    with pytest.raises(ValueError):
        advisor_report(result["plan"], env, basis="simulated")
    result["plan"].authorizes_execution = True
    with pytest.raises(ValueError):
        advisor_report(result["plan"], env)


def test_advisor_report_labels_counterfactual_recommendation():
    env = _Env()
    result = plan(_Model(), env, candidates=_candidates(), horizon=1,
                  escalate_uncertainty=1e9, escalate_margin=-1e9)
    report = advisor_report(result, env)
    assert result.basis == "counterfactual"
    assert "RECOMMENDATION:" in report
    assert "DECISION:" not in report
    assert "not observed outcomes" in report
