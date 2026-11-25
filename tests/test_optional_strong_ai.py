"""Offline tests for OptionalStrongAIAdapter in aean/escalation.py."""

from __future__ import annotations

import io
import json

from aean.escalation import (
    DEFAULT_STRONG_AI_MODEL,
    DEFAULT_STRONG_AI_URL,
    OptionalStrongAIAdapter,
    escalate,
)


class _FakeResponse:
    def __init__(self, chunks: list[bytes]):
        self._chunks = chunks

    def read(self) -> bytes:
        return b"".join(self._chunks)

    def __iter__(self):
        return iter(self._chunks)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_optional_strong_ai_requires_opt_in_and_key(monkeypatch):
    monkeypatch.delenv("AEAN_STRONG_AI_ENABLED", raising=False)
    monkeypatch.delenv("AEAN_STRONG_AI_API_KEY", raising=False)
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    monkeypatch.delenv("AEAN_K3_ENDPOINT", raising=False)

    adapter = OptionalStrongAIAdapter()
    assert adapter.available() is False
    r = adapter("AEAN is stuck on pricing", "high uncertainty")
    assert r["handled"] is False
    assert r["advisory_only"] is True
    assert r["authorizes_execution"] is False
    assert r["provenance"] == "inferred"

    # escalate() honestly defers when opt-in is not set
    e = escalate("AEAN is stuck", "margin too small")
    assert e["handled"] is False
    assert e["backend"] == "none"

    # Opt-in without key still refuses cleanly
    monkeypatch.setenv("AEAN_STRONG_AI_ENABLED", "1")
    assert adapter.available() is False
    r2 = adapter("AEAN is stuck", "high uncertainty")
    assert r2["handled"] is False
    assert "missing API key" in r2["note"]


def test_optional_strong_ai_non_streaming_and_multimodal_payload(monkeypatch):
    monkeypatch.setenv("AEAN_STRONG_AI_ENABLED", "1")
    monkeypatch.setenv("NVIDIA_API_KEY", "test-fake-key-123")
    monkeypatch.delenv("AEAN_STRONG_AI_API_KEY", raising=False)

    captured = {}

    def fake_urlopen(req, timeout=60.0):
        captured["url"] = req.full_url
        captured["headers"] = dict(req.header_items())
        captured["body"] = json.loads(req.data.decode("utf-8"))
        captured["timeout"] = timeout
        resp = {"choices": [{"message": {"content": "Check cash runway before ordering."}}]}
        return _FakeResponse([json.dumps(resp).encode("utf-8")])

    import aean.escalation as esc_mod
    monkeypatch.setattr(esc_mod.urllib.request, "urlopen", fake_urlopen)

    res = escalate(
        "What is in this image?",
        "unfamiliar visual invoice",
        image_urls=["https://example.com/invoice.jpg"],
    )
    assert res["handled"] is True
    assert res["backend"] == "optional_strong_ai"
    assert res["response"] == "Check cash runway before ordering."
    assert res["advisory_only"] is True
    assert res["authorizes_execution"] is False
    assert res["provenance"] == "inferred"

    assert captured["url"] == DEFAULT_STRONG_AI_URL
    assert captured["headers"]["Authorization"] == "Bearer test-fake-key-123"
    assert captured["headers"]["Accept"] == "application/json"
    body = captured["body"]
    assert body["model"] == DEFAULT_STRONG_AI_MODEL
    assert body["max_tokens"] == 16384
    assert body["seed"] == 0
    assert body["stream"] is False
    assert body["reasoning_effort"] == "low"
    user_msg = body["messages"][1]["content"]
    assert isinstance(user_msg, list)
    assert user_msg[0] == {"type": "text", "text": "What is in this image?"}
    assert user_msg[1] == {
        "type": "image_url",
        "image_url": {"url": "https://example.com/invoice.jpg"},
    }


def test_optional_strong_ai_streaming_sse_and_key_redaction(monkeypatch):
    monkeypatch.setenv("AEAN_STRONG_AI_ENABLED", "1")
    monkeypatch.setenv("NVIDIA_API_KEY", "secret-nvapi-xyz")

    sse_lines = [
        b'data: {"choices": [{"delta": {"content": "Defer "}}]}\n',
        b'\n',
        b'data: {"choices": [{"delta": {"content": "and verify."}}]}\n',
        b'data: [DONE]\n',
    ]
    seen_headers = {}

    def fake_urlopen(req, timeout=60.0):
        seen_headers.update(dict(req.header_items()))
        return _FakeResponse(sse_lines)

    import aean.escalation as esc_mod
    monkeypatch.setattr(esc_mod.urllib.request, "urlopen", fake_urlopen)

    adapter = OptionalStrongAIAdapter(stream=True)
    res = adapter("Stuck on supplier choice", "model disagreement")
    assert res["handled"] is True
    assert res["response"] == "Defer and verify."
    assert seen_headers["Accept"] == "text/event-stream"

    # Error path must never leak API key in note
    def failing_urlopen(req, timeout=60.0):
        raise RuntimeError("401 failed for secret-nvapi-xyz")

    monkeypatch.setattr(esc_mod.urllib.request, "urlopen", failing_urlopen)
    err_res = adapter("Stuck", "uncertainty")
    assert err_res["handled"] is False
    assert "secret-nvapi-xyz" not in err_res["note"]
    assert "[REDACTED]" in err_res["note"]


def test_optional_strong_ai_refuses_plaintext_http_endpoint(monkeypatch):
    monkeypatch.setenv("AEAN_STRONG_AI_ENABLED", "1")
    monkeypatch.setenv("NVIDIA_API_KEY", "secret-nvapi-xyz")
    adapter = OptionalStrongAIAdapter(invoke_url="http://example.com/v1/chat/completions")
    res = adapter("Stuck", "uncertainty")
    assert res["handled"] is False
    assert "https://" in res["note"]


def test_optional_strong_ai_rejects_empty_or_null_advice(monkeypatch):
    monkeypatch.setenv("AEAN_STRONG_AI_ENABLED", "1")
    monkeypatch.setenv("NVIDIA_API_KEY", "test-fake-key-123")
    import aean.escalation as esc_mod

    # Null content in JSON response
    monkeypatch.setattr(
        esc_mod.urllib.request,
        "urlopen",
        lambda req, timeout=60.0: _FakeResponse(
            [json.dumps({"choices": [{"message": {"content": None}}]}).encode("utf-8")]
        ),
    )
    r1 = OptionalStrongAIAdapter(stream=False)("Stuck", "uncertainty")
    assert r1["handled"] is False
    assert r1["response"] is None

    # Empty SSE stream (reasoning only, no content)
    monkeypatch.setattr(
        esc_mod.urllib.request,
        "urlopen",
        lambda req, timeout=60.0: _FakeResponse([b'data: {"choices": [{"delta": {}}]}\n', b"data: [DONE]\n"]),
    )
    r2 = OptionalStrongAIAdapter(stream=True)("Stuck", "uncertainty")
    assert r2["handled"] is False
    assert r2["response"] is None


def test_http_strong_ai_endpoint_is_unavailable_and_allows_k3_fallback(monkeypatch):
    monkeypatch.setenv("AEAN_STRONG_AI_ENABLED", "1")
    monkeypatch.setenv("NVIDIA_API_KEY", "secret-nvapi-xyz")
    monkeypatch.setenv("AEAN_STRONG_AI_ENDPOINT", "http://example.com/v1/chat/completions")
    monkeypatch.setenv("AEAN_K3_ENDPOINT", "https://k3.example.com/v1")

    assert OptionalStrongAIAdapter().available() is False
    import aean.escalation as esc_mod
    monkeypatch.setattr(
        esc_mod.K3ProviderAdapter,
        "__call__",
        lambda self, prompt, reason: esc_mod._result(True, self.name, response="k3 fallback"),
    )
    res = escalate("Stuck", "uncertainty")
    assert res["handled"] is True
    assert res["backend"] == "k3_provider"
    assert res["response"] == "k3 fallback"
