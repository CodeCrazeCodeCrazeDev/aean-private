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
import urllib.parse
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




DEFAULT_STRONG_AI_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
DEFAULT_STRONG_AI_MODEL = "moonshotai/kimi-k3.1-pro"


def _parse_sse_stream(lines) -> str:
    """Assemble assistant text from OpenAI-compatible SSE chunks."""
    parts: list[str] = []
    for raw in lines:
        line = raw.decode("utf-8", errors="replace").strip() if isinstance(raw, bytes) else str(raw).strip()
        if not line or not line.startswith("data:"):
            continue
        data = line[len("data:"):].strip()
        if data == "[DONE]":
            break
        try:
            chunk = json.loads(data)
        except json.JSONDecodeError:
            continue
        choices = chunk.get("choices") or []
        if not choices:
            continue
        delta = choices[0].get("delta") or {}
        content = delta.get("content")
        if content:
            parts.append(content)
    return "".join(parts)


class OptionalStrongAIAdapter:
    """Optional Strong AI fallback when AEAN gets stuck/defers.

    Defaults to NVIDIA's OpenAI-compatible endpoint with
    `moonshotai/kimi-k3.1-pro`, supporting text + optional image URLs,
    `reasoning_effort`, `seed`, and optional SSE streaming.

    Strictly opt-in and advisory-only:
      - Credentials come only from env vars (`AEAN_STRONG_AI_API_KEY` or
        `NVIDIA_API_KEY`), never hardcoded or logged.
      - Automatic selection requires `AEAN_STRONG_AI_ENABLED=1`.
      - Every result carries `advisory_only=True`, `authorizes_execution=False`,
        and `provenance="inferred"`.
    """

    name = "optional_strong_ai"

    def __init__(
        self,
        invoke_url: str | None = None,
        model: str | None = None,
        api_key_envs: tuple[str, ...] = ("AEAN_STRONG_AI_API_KEY", "NVIDIA_API_KEY"),
        max_tokens: int = 16384,
        seed: int = 0,
        reasoning_effort: str = "low",
        stream: bool = False,
        timeout: float = 60.0,
        require_opt_in: bool = True,
    ):
        self.invoke_url = (
            invoke_url
            or os.environ.get("AEAN_STRONG_AI_ENDPOINT")
            or DEFAULT_STRONG_AI_URL
        )
        self.model = (
            model
            or os.environ.get("AEAN_STRONG_AI_MODEL")
            or DEFAULT_STRONG_AI_MODEL
        )
        self.api_key_envs = tuple(api_key_envs)
        self.max_tokens = int(max_tokens)
        self.seed = int(seed)
        self.reasoning_effort = reasoning_effort
        self.stream = bool(stream)
        self.timeout = float(timeout)
        self.require_opt_in = bool(require_opt_in)

    def _get_api_key(self) -> str:
        for env_name in self.api_key_envs:
            val = os.environ.get(env_name, "").strip()
            if val:
                return val
        return ""

    def _has_https_endpoint(self) -> bool:
        parsed = urllib.parse.urlparse(self.invoke_url)
        return parsed.scheme.lower() == "https" and bool(parsed.netloc)

    def available(self) -> bool:
        if self.require_opt_in and os.environ.get("AEAN_STRONG_AI_ENABLED") != "1":
            return False
        return bool(self._get_api_key()) and self._has_https_endpoint()

    def build_payload(
        self,
        prompt: str,
        reason: str,
        image_urls: list[str] | None = None,
        stream: bool | None = None,
    ) -> dict:
        use_stream = self.stream if stream is None else bool(stream)
        if image_urls:
            user_content: object = [{"type": "text", "text": prompt}] + [
                {"type": "image_url", "image_url": {"url": u}}
                for u in image_urls
            ]
        else:
            user_content = prompt
        return {
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are an optional advisory AI assisting AEAN when "
                        f"AEAN is stuck or defers ({reason}). Provide concise, "
                        "falsifiable analysis, options, risks, and what evidence "
                        "would resolve the uncertainty. Do not assume execution "
                        "authority."
                    ),
                },
                {"role": "user", "content": user_content},
            ],
            "model": self.model,
            "max_tokens": self.max_tokens,
            "seed": self.seed,
            "stream": use_stream,
            "reasoning_effort": self.reasoning_effort,
        }

    def __call__(
        self,
        prompt: str,
        reason: str,
        image_urls: list[str] | None = None,
        stream: bool | None = None,
    ) -> EscalationResult:
        meta = {
            "advisory_only": True,
            "authorizes_execution": False,
            "provenance": "inferred",
            "model": self.model,
        }
        if self.require_opt_in and os.environ.get("AEAN_STRONG_AI_ENABLED") != "1":
            res = _result(
                False,
                self.name,
                note="AEAN_STRONG_AI_ENABLED is not 1 -- optional Strong AI is opt-in",
            )
            res.update(meta)
            return res

        key = self._get_api_key()
        if not key:
            res = _result(
                False,
                self.name,
                note="missing API key (set AEAN_STRONG_AI_API_KEY or NVIDIA_API_KEY)",
            )
            res.update(meta)
            return res

        if not self._has_https_endpoint():
            res = _result(
                False,
                self.name,
                note="strong_ai endpoint must use https://",
            )
            res.update(meta)
            return res

        use_stream = self.stream if stream is None else bool(stream)
        payload = self.build_payload(
            prompt, reason, image_urls=image_urls, stream=use_stream
        )
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
            "Accept": "text/event-stream" if use_stream else "application/json",
        }
        req = urllib.request.Request(
            self.invoke_url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                if use_stream:
                    text = _parse_sse_stream(resp)
                else:
                    body = json.loads(resp.read().decode("utf-8"))
                    text = body["choices"][0]["message"]["content"]
            if not isinstance(text, str) or not text.strip():
                res = _result(
                    False,
                    self.name,
                    note="strong_ai returned empty response (no advice)",
                )
                res.update(meta)
                return res
            res = _result(True, self.name, response=text, note=f"escalated: {reason}")
            res.update(meta)
            return res
        except Exception as e:
            err_msg = str(e).replace(key, "[REDACTED]")
            res = _result(
                False,
                self.name,
                note=f"strong_ai endpoint error: {type(e).__name__}: {err_msg}",
            )
            res.update(meta)
            return res


def escalate(prompt: str, reason: str, adapter=None, **kw) -> EscalationResult:
    """Single entry point. No adapter configured -> honest deferral,
    not a fabricated answer."""
    if adapter is None:
        strong = OptionalStrongAIAdapter()
        if strong.available():
            adapter = strong
        elif os.environ.get("AEAN_K3_ENDPOINT"):
            adapter = K3ProviderAdapter()
        else:
            return _result(False, "none", note="no escalation backend "
                                               "configured -- decision deferred")
    try:
        return adapter(prompt, reason, **kw)
    except TypeError:
        return adapter(prompt, reason)
