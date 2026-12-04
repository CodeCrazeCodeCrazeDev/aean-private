"""WS2: remote-inference control hardening — the goal's precondition list."""
import os
import pytest
from ops.brain import BrainClient


@pytest.fixture
def brain(tmp_path, monkeypatch):
    monkeypatch.setenv("AEAN_REMOTE_LLM", "1")
    monkeypatch.setenv("AEAN_LLM_DATA_APPROVED", "1")
    monkeypatch.setenv("AEAN_LLM_ENDPOINT", "http://localhost:1/unreachable")
    monkeypatch.setenv("AEAN_LLM_KEY", "test-key")
    monkeypatch.setenv("AEAN_LLM_MODEL", "gpt-4o-mini")
    monkeypatch.setenv("AEAN_LLM_BUDGET_USD", "5.0")
    return BrainClient()


def test_data_classification_gate_independent(monkeypatch, brain):
    monkeypatch.setenv("AEAN_LLM_DATA_APPROVED", "0")
    r = brain.complete("test", "hello", backend="remote")
    assert r.status == "refused"
    assert "data-classification" in r.detail


def test_input_token_cap(brain, monkeypatch):
    monkeypatch.setenv("AEAN_LLM_MAX_INPUT_TOKENS", "10")
    r = brain.complete("test", "x" * 400, backend="remote")  # ~100 est tokens
    assert r.status == "refused"
    assert "token limit" in r.detail


def test_worst_case_cost_reservation(brain, monkeypatch):
    # budget $5 but a huge max_new_tokens makes worst-case cost exceed it
    monkeypatch.setenv("AEAN_LLM_BUDGET_USD", "0.001")
    r = brain.complete("test", "hi", backend="remote", max_new_tokens=2000)
    assert r.status == "refused"
    assert "reservation" in r.detail or "budget" in r.detail


def test_unpriced_model_still_refused(brain, monkeypatch):
    monkeypatch.setenv("AEAN_LLM_MODEL", "unpriced-model-x")
    r = brain.complete("test", "hi", backend="remote")
    assert r.status == "refused"
    assert "unbudgeted" in r.detail


def test_no_env_flag_no_remote(monkeypatch):
    for var in ("AEAN_REMOTE_LLM", "AEAN_LLM_DATA_APPROVED"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("AEAN_LLM_ENDPOINT", "http://x")
    monkeypatch.setenv("AEAN_LLM_KEY", "k")
    monkeypatch.setenv("AEAN_LLM_MODEL", "gpt-4o-mini")
    r = BrainClient().complete("test", "hi", backend="remote")
    assert r.status == "refused"
