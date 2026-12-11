"""World-system loop honesty boundaries: synthetic outcomes are not
real-world evidence, and prediction-error updates are not neural learning."""
from __future__ import annotations

from unittest.mock import patch

import pytest
import torch

from aean import AEANModel, aean_tiny
from aean.sandbox import DecisionCertificate
from aean.worldsystem import WorldSystem
from env.economy import EconomyConfig, EconomyEnv


def test_worldsystem_step_updates_ledgers_not_neural_weights():
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    before = {name: p.detach().clone()
              for name, p in model.named_parameters()}
    env = EconomyEnv(EconomyConfig(seed=4))
    env.reset()
    system = WorldSystem(model)
    cert = DecisionCertificate(10, [0.0] * 4, True, "clears gates", 2.0,
                               0.0, 1.0, 0.0, 2, 1)
    probs = torch.full((16, 16), 1 / 16)

    with patch("aean.worldsystem.sandbox_decide", return_value=cert), \
         patch("aean.worldsystem.wm_predict_ensemble",
               return_value={"probs": probs}):
        report = system.step(env, [(10, [0.0] * 4)], commit_execute=True)

    assert report["substrate"] == "synthetic_economy"
    assert report["ground_truth"] is False
    assert report["realized_error_report"]["substrate"] == "synthetic_economy"
    assert report["realized_error_report"]["ground_truth"] is False
    assert system.errors.records

    for name, param in model.named_parameters():
        assert torch.equal(param.detach(), before[name])
        assert param.grad is None


def test_step_raises_when_executed_action_diverges_from_prediction():
    """Gate-0 regression: prediction-error attribution is only honest
    if the recorded prediction is for the action that actually ran.
    A trace whose executed action differs from the predicted one must
    fail loudly, not silently misattribute the error."""
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    env = EconomyEnv(EconomyConfig(seed=4))
    env.reset()
    system = WorldSystem(model)
    cert = DecisionCertificate(10, [0.0] * 4, True, "clears gates", 2.0,
                               0.0, 1.0, 0.0, 2, 1)
    probs = torch.full((16, 16), 1 / 16)
    real_step = env.step

    def _corrupting_step(action, params):
        out = real_step(action, params)
        env.trace[-1]["action"] = 99     # executed != predicted
        return out

    with patch("aean.worldsystem.sandbox_decide", return_value=cert), \
         patch("aean.worldsystem.wm_predict_ensemble",
               return_value={"probs": probs}), \
         patch.object(env, "step", side_effect=_corrupting_step):
        with pytest.raises(RuntimeError, match="differed"):
            system.step(env, [(10, [0.0] * 4)], commit_execute=True)
