import math

import numpy as np
import pytest
import torch

from aean import AEANModel, aean_tiny
from aean.ranker import make_ranker
from aean.retrieval import EmbeddingCorpus, LocalCorpus, escalate
from aean.tokenizer import ByteBPE
from belief.forecaster import NoiseTransition, PersistTransition, RidgeTransition, featurize
from belief.shift import ResidualCusum
from env.economy import BINS_PER_FIELD, N_STATE_FIELDS, EconomyConfig, EconomyEnv, with_action
from training.ranker_pretrain import pretrain_ranker
from training.wm_pretrain import collect_pairs


def test_local_retrieval_preserves_metadata_and_exact_match():
    corpus = LocalCorpus()
    assert corpus.retrieve("cash runway") == []
    corpus.add("cash runway", {"source_id": "synthetic-finance"})
    corpus.add("customer interview", {"source_id": "synthetic-discovery"})
    result = corpus.retrieve("cash runway", k=1)
    assert len(result) == 1
    assert result[0]["meta"]["source_id"] == "synthetic-finance"
    assert result[0]["score"] == pytest.approx(1.0)
    assert all(item["score"] == 0 for item in corpus.retrieve(""))
    assert "score" not in corpus.docs[0]


def test_embedding_retrieval_exact_match_and_empty_input():
    torch.manual_seed(23)
    corpus = EmbeddingCorpus(AEANModel(aean_tiny()), ByteBPE())
    corpus.add("cash", {"source_id": "synthetic"})
    corpus.add("")
    result = corpus.retrieve("cash", k=1)
    assert result[0]["text"] == "cash"
    assert result[0]["score"] == pytest.approx(1.0, abs=1e-6)
    assert all(math.isfinite(item["score"]) for item in corpus.retrieve(""))


def test_retrieval_escalation_defers_without_configured_adapter():
    assert escalate("synthetic question", "missing evidence")["response"] is None
    calls = []
    result = escalate("synthetic question", "missing evidence",
                      frontier_fn=lambda prompt: calls.append(prompt) or "synthetic response")
    assert calls == ["synthetic question"]
    assert result["response"] == "synthetic response"


def test_persistence_and_noise_preserve_input_and_token_bounds():
    env = EconomyEnv(EconomyConfig(seed=13))
    env.reset()
    obs = env.obs_tokens()
    original = obs.clone()
    persist = PersistTransition()
    nxt = persist.next_tokens(obs, 10, [0.0] * 4)
    assert torch.equal(nxt, obs) and nxt.data_ptr() != obs.data_ptr()
    offsets = np.arange(N_STATE_FIELDS) * BINS_PER_FIELD
    np.testing.assert_array_equal(persist.next_bins(obs, 10, [0.0] * 4), obs[0].numpy() - offsets)
    left, right = NoiseTransition(seed=17), NoiseTransition(seed=17)
    for _ in range(3):
        a = left.next_tokens(obs, 10, [0.0] * 4)
        b = right.next_tokens(obs, 10, [0.0] * 4)
        assert torch.equal(a, b)
        bins = a[0].numpy() - offsets
        assert ((bins >= 0) & (bins < BINS_PER_FIELD)).all()
        assert a.dtype == obs.dtype and a.device == obs.device
    assert torch.equal(obs, original)


def test_ridge_fits_synthetic_transition_without_mutating_records():
    offsets = torch.arange(N_STATE_FIELDS).unsqueeze(0) * BINS_PER_FIELD
    obs, nxt = offsets + 2, offsets + 3
    pairs = [(obs, 10, [0.0] * 4, 0.0, False, nxt)]
    X, current, targets = featurize(pairs)
    assert X.shape == (1, N_STATE_FIELDS * BINS_PER_FIELD + 11 + 4)
    assert (current == 2).all() and (targets == 3).all()
    ridge = RidgeTransition.fit(pairs)
    predicted = ridge.next_tokens(obs, 10, [0.0] * 4)
    assert torch.equal(predicted, nxt)
    assert torch.equal(obs, offsets + 2)
    assert torch.equal(nxt, offsets + 3)


def test_residual_cusum_correct_predictions_shift_and_reset():
    obs = torch.arange(N_STATE_FIELDS).unsqueeze(0) * BINS_PER_FIELD + 2
    detector = ResidualCusum(h=2, h_pool=100)
    transition = PersistTransition()
    for _ in range(5):
        assert not detector.update(transition, obs, 10, [0.0] * 4, obs)
    changed = obs.clone()
    changed[0, 0] += 1
    assert not detector.update(transition, obs, 10, [0.0] * 4, changed)
    assert not detector.update(transition, obs, 10, [0.0] * 4, changed)
    assert detector.update(transition, obs, 10, [0.0] * 4, changed)
    assert detector.shifted and detector.hits == [(7, 0)]
    detector.reset()
    assert not detector.shifted and detector.t == 0 and detector.hits == []
    assert (detector.S == 0).all()


@pytest.mark.parametrize("kind", ["gru", "mlp", "cont"])
def test_ranker_outputs_are_finite_and_batch_shaped(kind):
    torch.manual_seed(11)
    env = EconomyEnv(EconomyConfig(seed=3))
    env.reset()
    obs = env.obs_features() if kind == "cont" else with_action(env.obs_tokens(), 10, [0.0] * 4)
    ranker = make_ranker(kind).eval()
    out = ranker(obs.repeat(2, 1))
    assert out["action_logits"].shape == (2, 11)
    assert out["belief_mean"].shape == (2, 16)
    assert out["value"].shape == out["reward_pred"].shape == (2,)
    assert (out["uncertainty"] > 0).all()
    assert (out["belief_logvar"].abs() <= 8).all()
    assert all(torch.isfinite(value).all() for value in out.values())
    assert all(torch.equal(value[0], value[1]) for value in out.values())


@pytest.mark.parametrize("kind", ["gru", "mlp"])
def test_ranker_training_updates_weights_with_finite_losses(kind):
    torch.manual_seed(19)
    ranker = make_ranker(kind)
    pairs = collect_pairs(n_episodes=1, seed=19, horizon=4)
    assert pairs
    before = {name: parameter.detach().clone() for name, parameter in ranker.named_parameters()}
    result = pretrain_ranker(ranker, pairs, epochs=1, batch=4)
    assert set(result) == {"value_loss_history", "reward_loss_history", "policy_loss_history", "unc_loss_history"}
    assert all(len(losses) == 1 and math.isfinite(losses[0]) for losses in result.values())
    assert all(torch.isfinite(parameter).all() for parameter in ranker.parameters())
    assert any(not torch.equal(before[name], parameter) for name, parameter in ranker.named_parameters())
