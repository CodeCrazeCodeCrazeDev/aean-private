"""Fail-closed boundaries for sandbox decision inputs and simulated futures."""
from __future__ import annotations

from unittest.mock import patch

import pytest
import torch

from aean.sandbox import adaptive_budget, sandbox_decide, stakes_estimate
from aean.worldsim import simulate_futures


class _Model:
    def __call__(self, obs):
        return {"uncertainty": torch.tensor(0.0)}


def _obs():
    return torch.zeros((1, 16), dtype=torch.long)


def _candidates():
    return [(0, [0.1] * 4), (10, [0.0] * 4)]


@pytest.mark.parametrize("candidates", [
    [],
    ["not-a-pair"],
    [(True, [0.0] * 4)],
    [(16, [0.0] * 4)],
    [(0, None)],
    [(0, [float("nan")] * 4)],
    [(0, [-0.1] * 4)],
    [(0, [1.1] * 4)],
    [(0, ["x"] * 4)],
    [(0, [0.0] * 5)],
])
def test_sandbox_rejects_malformed_candidates(candidates):
    with pytest.raises(ValueError):
        sandbox_decide(_Model(), _obs(), candidates,
                       n_futures=1, steps=1)


@pytest.mark.parametrize("kwargs", [
    {"n_futures": 0},
    {"n_futures": 1.5},
    {"steps": True},
    {"depth": -1},
    {"temperature": float("nan")},
    {"temperature": -0.1},
    {"margin_floor": float("nan")},
    {"uncertainty_ceiling": float("inf")},
    {"p_death_ceiling": float("nan")},
    {"epistemic_ceiling": float("nan")},
    {"auto_budget": 1},
    {"ood_score": 1.1},
    {"ood_score": float("nan")},
    {"ood_weight": -0.1},
    {"seed": -1},
])
def test_sandbox_rejects_malformed_controls(kwargs):
    call = {"n_futures": 1, "steps": 1}
    call.update(kwargs)
    with patch("aean.sandbox.simulate_futures") as simulate:
        with pytest.raises(ValueError):
            sandbox_decide(_Model(), _obs(), _candidates(), **call)
    assert not simulate.called


def _finite_result():
    return {"mean_value": 1.0, "std_value": 0.0,
            "p_death": 0.0, "spread": 0.0, "futures": []}


def _finite_ensemble():
    return {"epistemic": torch.zeros(1), "aleatoric": torch.zeros(1)}


def test_malformed_simulator_output_defers_instead_of_crashing():
    bad = {"mean_value": "not-a-number", "std_value": 0.0,
           "p_death": 0.0, "spread": 0.0, "futures": []}
    with patch("aean.sandbox.simulate_futures", return_value=bad), \
         patch("aean.ensemble.wm_predict_ensemble",
               return_value=_finite_ensemble()):
        cert = sandbox_decide(_Model(), _obs(), _candidates(),
                              n_futures=1, steps=1,
                              margin_floor=-1e9,
                              uncertainty_ceiling=1e9,
                              p_death_ceiling=1e9)
    assert not cert.commit
    assert "non-finite" in cert.reason or "unmeasurable" in cert.reason


def test_unmeasurable_ensemble_defers_even_without_epistemic_gate():
    ensemble = {"epistemic": torch.tensor([float("nan")]),
                "aleatoric": torch.zeros(1)}
    with patch("aean.sandbox.simulate_futures",
               return_value=_finite_result()), \
         patch("aean.ensemble.wm_predict_ensemble",
               return_value=ensemble):
        cert = sandbox_decide(_Model(), _obs(), _candidates(),
                              n_futures=1, steps=1,
                              margin_floor=-1e9,
                              uncertainty_ceiling=1e9,
                              p_death_ceiling=1e9)
    assert not cert.commit
    assert "ensemble uncertainty unmeasurable" in cert.reason


def test_unmeasurable_channel_consistency_defers():
    with patch("aean.sandbox.simulate_futures",
               return_value=_finite_result()), \
         patch("aean.ensemble.wm_predict_ensemble",
               return_value=_finite_ensemble()), \
         patch("aean.jepa.channel_consistency",
               return_value=float("nan")):
        cert = sandbox_decide(_Model(), _obs(), _candidates(),
                              n_futures=1, steps=1,
                              margin_floor=-1e9,
                              uncertainty_ceiling=1e9,
                              p_death_ceiling=1e9,
                              channel_predictor=object())
    assert not cert.commit
    assert "channel consistency unmeasurable" in cert.reason


def test_unmeasurable_stakes_defers_certificate():
    with patch("aean.sandbox.simulate_futures",
               return_value=_finite_result()), \
         patch("aean.ensemble.wm_predict_ensemble",
               return_value=_finite_ensemble()), \
         patch("aean.planner.decode_state",
               return_value={0: float("nan"), 7: 1.0}):
        cert = sandbox_decide(_Model(), _obs(), _candidates(),
                              n_futures=1, steps=1,
                              margin_floor=-1e9,
                              uncertainty_ceiling=1e9,
                              p_death_ceiling=1e9)
    assert not cert.commit
    assert "stakes estimate unmeasurable" in cert.reason


@pytest.mark.parametrize("kwargs", [
    {"n_futures": 0},
    {"steps": 0},
    {"depth": -1},
    {"temperature": float("inf")},
    {"seed": -1},
    {"multiscale": 1},
])
def test_simulate_futures_rejects_malformed_controls(kwargs):
    call = {"n_futures": 1, "steps": 1}
    call.update(kwargs)
    with pytest.raises(ValueError):
        simulate_futures(object(), _obs(), action=0,
                         params=[0.0] * 4, **call)


@pytest.mark.parametrize("action,params", [
    (-1, [0.0] * 4),
    (16, [0.0] * 4),
    (True, [0.0] * 4),
    (0, None),
    (0, [float("nan")] * 4),
    (0, [-0.1] * 4),
    (0, [1.1] * 4),
])
def test_simulate_futures_rejects_malformed_action(action, params):
    with pytest.raises(ValueError):
        simulate_futures(object(), _obs(), action=action,
                         params=params, n_futures=1, steps=1)


def test_budget_and_stakes_inputs_fail_closed():
    obs = _obs()
    with pytest.raises(ValueError):
        adaptive_budget(obs, base_futures=0)
    with pytest.raises(ValueError):
        adaptive_budget(obs, base_futures=4, max_futures=3)
    with patch("aean.planner.decode_state",
               return_value={0: float("nan"), 7: 1.0}):
        with pytest.raises(ValueError):
            stakes_estimate(obs)


def test_same_action_param_variants_are_independent_candidates():
    """Gate-0 regression: candidates keyed by action type collapsed
    same-action param variants onto one stats entry — the second
    write silently overwrote the first, the margin compared an action
    to itself, and certificate params could misattribute. Candidates
    must be scored by POSITION so (0, low-spend) and (0, high-spend)
    are independently simulated and the winning params preserved."""
    calls = []

    def _sim(model, obs, action, params, **kw):
        calls.append((action, list(params)))
        return {"mean_value": float(params[0]), "std_value": 0.0,
                "p_death": 0.0, "spread": 0.0, "futures": []}

    candidates = [(0, [0.1] * 4), (0, [0.9] * 4)]
    with patch("aean.sandbox.simulate_futures", side_effect=_sim), \
         patch("aean.ensemble.wm_predict_ensemble",
               return_value=_finite_ensemble()), \
         patch("aean.planner.decode_state",
               return_value={0: 0.0, 7: 1.0}):
        cert = sandbox_decide(_Model(), _obs(), candidates,
                              n_futures=1, steps=1,
                              margin_floor=-1e9,
                              uncertainty_ceiling=1e9,
                              p_death_ceiling=1e9)
    assert len(calls) == 2
    assert [p for _a, p in calls] == [[0.1] * 4, [0.9] * 4]
    assert cert.commit
    assert cert.action_idx == 0
    assert list(cert.params) == [0.9] * 4
    assert cert.candidate_index == 1
