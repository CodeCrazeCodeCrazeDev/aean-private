"""Escalation adapters: where the planner's 'escalate' flag actually goes.

Three backends, one interface:

  MockAdapter           -- tests/offline; returns the prompt + a marker
  SiblingAdapter        -- escalate to a bigger AEAN checkpoint (Scale
                           tier) -- the designed path: small model decides
                           fast, defers hard calls to the family
  HTTPEndpointAdapter   -- OpenAI-compatible /chat/completions endpoint;
                           works for frontier APIs and local servers
                           (vLLM/Ollama) with no dependencies beyond urllib

Credentials come from the environment, never the config file or the
conversation.
"""

import json
import os
import urllib.request

_MAX_RESPONSE = 16 * 1024 * 1024


class EscalationResult(dict):
    """{"handled": bool, "backend": str, "response": str|None,
        "note": str|None}"""


def _result(handled, backend, response=None, note=None):
    return EscalationResult(handled=handled, backend=backend,
                            response=response, note=note)


class MockAdapter:
    name = "mock"

    def __call__(self, prompt: str, reason: str) -> EscalationResult:
        return _result(True, self.name,
                       response=f"[mock escalation: {reason}] {prompt[:80]}")


class SiblingAdapter:
    """Escalate to a larger AEAN checkpoint (the Scale sibling). Loads
    lazily; plan() output maps to the sibling's own planner."""

    name = "sibling"

    def __init__(self, ckpt_path: str, device: str = "cpu"):
        self.ckpt_path = ckpt_path
        self.device = device
        self._model = None

    def _load(self):
        if self._model is None:
            from training.pipeline import load_ckpt
            self._model, _ = load_ckpt(self.ckpt_path)
            self._model.to(self.device).eval()
        return self._model

    def __call__(self, prompt: str, reason: str,
                 env=None, horizon: int = 12) -> EscalationResult:
        if env is None:
            return _result(False, self.name,
                           note="needs env to run sibling planner")
        from aean.planner import mcts_plan, advisor_report
        model = self._load()
        pr = mcts_plan(model, env=env, substrate="env", horizon=horizon,
                       iterations=24)
        return _result(True, self.name, response=advisor_report(pr, env),
                       note=f"escalated: {reason}")


class HTTPEndpointAdapter:
    """OpenAI-compatible chat-completions escalation (frontier API or a
    local vLLM/Ollama server). API key from ESCALATION_API_KEY env var;
    never stored or logged."""

    name = "http"

    def __init__(self, base_url: str, model: str,
                 api_key_env: str = "ESCALATION_API_KEY",
                 timeout: float = 30.0):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key_env = api_key_env
        self.timeout = timeout

    def __call__(self, prompt: str, reason: str) -> EscalationResult:
        key = os.environ.get(self.api_key_env)
        body = {"model": self.model,
                "messages": [
                    {"role": "system",
                     "content": "You are a senior venture advisor. The "
                                "smaller specialist model escalated this "
                                f"decision to you ({reason}). Respond with "
                                "a decision, confidence, and what evidence "
                                "would change the recommendation."},
                    {"role": "user", "content": prompt}]}
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json",
                     **({"Authorization": f"Bearer {key}"} if key else {})})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                data = r.read(_MAX_RESPONSE + 1)
            if len(data) > _MAX_RESPONSE:
                raise ValueError("endpoint response exceeds the size bound")
            d = json.loads(data)
            return _result(True, self.name,
                           response=d["choices"][0]["message"]["content"])
        except Exception as e:
            return _result(False, self.name,
                           note=f"endpoint error: {type(e).__name__}: {e}")


class K3ProviderAdapter:
    """Escalation over aean.weights.ExternalK3Provider. Enabled by
    operator env vars only: AEAN_K3_ENDPOINT (+ AEAN_K3_KEY,
    AEAN_K3_MODEL, e.g. 'kimi-k3.1-pro')."""

    name = "k3_provider"

    def __call__(self, prompt: str, reason: str) -> EscalationResult:
        from aean.weights import ExternalK3Provider
        p = ExternalK3Provider()
        if not p.available():
            return _result(False, self.name,
                           note="AEAN_K3_ENDPOINT not set")
        try:
            r = p.generate(
                f"[escalated: {reason}] " + prompt, max_tokens=512)
            return _result(True, self.name,
                           response=json.dumps(r)[:4000])
        except Exception as e:
            return _result(False, self.name,
                           note=f"provider error: {type(e).__name__}: {e}")


def escalate(prompt: str, reason: str, adapter=None, **kw) -> EscalationResult:
    """Single entry point. No adapter configured -> honest deferral,
    not a fabricated answer."""
    if adapter is None:
        if os.environ.get("AEAN_K3_ENDPOINT"):
            adapter = K3ProviderAdapter()
        else:
            return _result(False, "none", note="no escalation backend "
                                               "configured -- decision deferred")
    try:
        return adapter(prompt, reason, **kw)
    except TypeError:
        return adapter(prompt, reason)
