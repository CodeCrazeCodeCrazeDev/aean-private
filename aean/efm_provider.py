"""Model-independent inference interface for AEAN-EFM Hybrid v1.

Provides a single provider contract separating AEAN's economic
architecture from any specific foundation model:

- ``DeterministicFakeProvider``: reproducible offline provider for
  unit tests and Candidate A/B harness ablations.
- ``OpenAICompatibleProvider``: stdlib ``urllib.request`` client for
  local (vLLM/Ollama/llama.cpp) or remote OpenAI-compatible servers.
  API keys are read from environment variables only and never logged.
- ``LocalQwenProvider``: fail-closed wrapper over ``aean.qwen``
  (Qwen3.5-2B) using ``chat_template.jinja`` by default (per rhi-003).
  Never auto-downloads weights.

Honesty invariants:
- Models cannot self-declare ``observed`` / ``grounded`` / ``verified``
  epistemic types; any such label is demoted to ``model_prediction``.
- Unparseable JSON is counted as ``malformed``, never silently repaired.
- Tool proposals are validated against ``request.allowed_tools`` and
  returned as proposals only — this module never executes tools.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Protocol, Sequence

BUDGET_PROFILES: dict[str, dict[str, Any]] = {
    "FAST": {
        "max_tokens": 128,
        "max_tool_calls": 1,
        "timeout_s": 10.0,
        "max_retries": 0,
    },
    "STANDARD": {
        "max_tokens": 256,
        "max_tool_calls": 3,
        "timeout_s": 30.0,
        "max_retries": 1,
    },
    "DEEP": {
        "max_tokens": 512,
        "max_tool_calls": 6,
        "timeout_s": 60.0,
        "max_retries": 2,
    },
    "RESEARCH": {
        "max_tokens": 1024,
        "max_tool_calls": 10,
        "timeout_s": 120.0,
        "max_retries": 2,
    },
}

FORBIDDEN_SELF_DECLARED_EPISTEMIC = frozenset({
    "observed",
    "grounded",
    "verified",
    "confirmed",
})

ALLOWED_MODEL_EPISTEMIC = frozenset({
    "extracted",
    "statistical_estimate",
    "model_prediction",
    "causal_hypothesis",
    "simulation_assumption",
    "unverified_conjecture",
})

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.S)
_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.S)


@dataclass(frozen=True)
class ToolProposal:
    """A bounded tool-call proposal emitted by a model (never executed here)."""

    tool_name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    rationale: str = ""


@dataclass(frozen=True)
class ModelRequest:
    """Typed structured request to any AEAN-EFM ModelProvider."""

    task_id: str
    prompt: str
    system_prompt: str = ""
    schema_name: str = "generic_json"
    budget_mode: str = "STANDARD"
    max_tokens: int | None = None
    timeout_s: float | None = None
    temperature: float = 0.0
    allowed_tools: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def resolved_budget(self) -> dict[str, Any]:
        if self.budget_mode not in BUDGET_PROFILES:
            raise ValueError(
                f"unknown budget_mode {self.budget_mode!r}; expected one of "
                f"{sorted(BUDGET_PROFILES)}"
            )
        profile = dict(BUDGET_PROFILES[self.budget_mode])
        if self.max_tokens is not None:
            profile["max_tokens"] = min(int(self.max_tokens), profile["max_tokens"])
        if self.timeout_s is not None:
            profile["timeout_s"] = min(float(self.timeout_s), profile["timeout_s"])
        return profile


@dataclass
class ModelResponse:
    """Validated response + telemetry from a ModelProvider."""

    status: str  # ok | malformed | refused | timeout | error
    provider_name: str
    model_id: str
    model_revision: str = "unknown"
    raw_text: str = ""
    parsed_json: dict[str, Any] | None = None
    tool_proposals: list[ToolProposal] = field(default_factory=list)
    rejected_tool_proposals: list[dict[str, Any]] = field(default_factory=list)
    demoted_epistemic_claims: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: float = 0.0
    error: str = ""


class ModelProvider(Protocol):
    name: str
    model_id: str
    model_revision: str

    def complete(self, request: ModelRequest) -> ModelResponse: ...


def _contains_json_object(value: Any) -> bool:
    if isinstance(value, dict):
        return True
    if isinstance(value, list):
        return any(_contains_json_object(item) for item in value)
    return False


def _looks_like_json_object_start(text: str, pos: int) -> bool:
    idx = pos + 1
    while idx < len(text) and text[idx].isspace():
        idx += 1
    return idx < len(text) and text[idx] in {'"', '}'}


_UNQUOTED_JSON_OBJECT_START_RE = re.compile(r"\{\s*[A-Za-z_][A-Za-z0-9_]*\s*:")


def _looks_like_unquoted_json_object_start(text: str, pos: int) -> bool:
    return bool(_UNQUOTED_JSON_OBJECT_START_RE.match(text, pos))


def _looks_like_markdown_link(text: str, pos: int) -> bool:
    """Return True only when ``]`` closes this ``[`` as a Markdown link.

    Nested brackets and brackets inside JSON strings do not close the outer
    label, so malformed JSON arrays containing link-like text are not mistaken
    for Markdown links. Quotes only open JSON strings in JSON value position;
    prose inch marks such as ``[5" bracket]`` still parse as links.
    """
    depth = 1
    in_string = False
    escaped = False
    prev = "["
    i = pos + 1
    n = len(text)
    while i < n:
        ch = text[i]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
                prev = '"'
            i += 1
            continue
        if ch == '"' and prev in "{[,:":
            in_string = True
            escaped = False
            prev = '"'
            i += 1
            continue
        if ch == "[":
            depth += 1
        elif ch == "]":
            if depth == 1:
                return i + 1 < n and text[i + 1] == "("
            depth -= 1
        if not ch.isspace():
            prev = ch
        i += 1
    return False


def _json_object_at(text: str, pos: int, decoder: json.JSONDecoder) -> bool:
    try:
        value, _ = decoder.raw_decode(text, pos)
    except json.JSONDecodeError:
        return _looks_like_json_object_start(text, pos) or _looks_like_unquoted_json_object_start(
            text, pos
        )
    return isinstance(value, dict)


def _failed_array_contains_object(text: str, pos: int) -> bool:
    """Return True when a malformed ``[`` prefix parses as JSON array elements
    and reaches an object element or a non-numeric ``)`` terminator.

    Prose brackets (numeric intervals, link labels, citations) fail JSON value
    parsing quickly and are ignored; quoted inch marks, brace-led labels, and
    Markdown links do not start JSON objects here. Extra commas are skipped
    only while looking for an object element.
    """
    if _looks_like_markdown_link(text, pos):
        return False
    decoder = json.JSONDecoder()
    i = pos + 1
    n = len(text)
    only_numeric = True
    while True:
        while i < n and text[i].isspace():
            i += 1
        if i >= n or text[i] in '}]':
            return False
        if text[i] == ',':
            i += 1
            continue
        if text[i] == '{':
            return _json_object_at(text, i, decoder)
        try:
            value, end = decoder.raw_decode(text, i)
        except json.JSONDecodeError:
            return False
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            only_numeric = False
        i = end
        while i < n and text[i].isspace():
            i += 1
        if i < n and text[i] == '{':
            if _json_object_at(text, i, decoder):
                return True
            return False
        if i < n and text[i] == ',':
            i += 1
            continue
        if i < n and text[i] == ')':
            return not only_numeric
        return False


def _scan_json_objects(
    text: str,
) -> tuple[list[dict[str, Any]], bool, bool]:
    """Scan prose for top-level JSON objects.

    Returns ``(objects, saw_object_array, saw_truncated_object)``. Complete
    JSON values are consumed whole so braces inside their strings do not
    affect the scan; bracketed scalar citations are ignored.
    """
    decoder = json.JSONDecoder()
    objects: list[dict[str, Any]] = []
    saw_object_array = False
    saw_truncated_object = False
    idx = 0
    n = len(text)
    while idx < n:
        next_brace = text.find("{", idx)
        next_bracket = text.find("[", idx)
        candidates = [p for p in (next_brace, next_bracket) if p != -1]
        if not candidates:
            break
        pos = min(candidates)
        try:
            value, end = decoder.raw_decode(text, pos)
        except json.JSONDecodeError:
            if text[pos] == "[":
                if _failed_array_contains_object(text, pos):
                    saw_object_array = True
            elif _looks_like_json_object_start(text, pos):
                saw_truncated_object = True
            idx = pos + 1
            continue
        if text[pos] == "[":
            if isinstance(value, list) and _contains_json_object(value):
                saw_object_array = True
        elif isinstance(value, dict):
            objects.append(value)
        idx = end
    return objects, saw_object_array, saw_truncated_object


def validate_structured_response(
    raw_text: str,
    *,
    allowed_tools: Sequence[str] = (),
    max_tool_calls: int = 3,
    required_keys: Sequence[str] = (),
) -> tuple[dict[str, Any] | None, list[ToolProposal], list[dict[str, Any]], int, str]:
    """Parse JSON response, demote forbidden epistemic self-declarations,
    and filter tool proposals against ``allowed_tools``.

    Returns ``(parsed, accepted_tools, rejected_tools, demoted_count, error)``.
    """
    text = (raw_text or "").strip()
    data: Any = None
    parsed_top_level = False

    # 1. Try parsing the raw response directly first so valid JSON containing
    #    markdown code fences inside string values is never misparsed.
    try:
        data = json.loads(text)
        parsed_top_level = True
    except json.JSONDecodeError:
        pass

    # 2. If raw text is not standalone JSON, try a fenced markdown block. A
    #    valid fence is accepted only when the whole response contains no other
    #    top-level JSON object, object array, or truncated JSON object.
    if not parsed_top_level:
        fence = _FENCE_RE.search(text)
        if fence:
            candidate = fence.group(1).strip()
            try:
                data = json.loads(candidate)
            except json.JSONDecodeError:
                text = candidate
            else:
                if isinstance(data, dict):
                    objects, saw_object_array, saw_truncated = _scan_json_objects(text)
                    if saw_object_array:
                        return None, [], [], 0, "top_level_not_object"
                    if len(objects) > 1:
                        return None, [], [], 0, "multiple_json_objects"
                    if saw_truncated:
                        return None, [], [], 0, "malformed_json_unbalanced"
                    if len(objects) != 1:
                        return None, [], [], 0, "no_json_object_found"
                parsed_top_level = True

    # 3. Fallback: scan surrounding prose left-to-right. Complete JSON values
    #    are consumed whole, so quoted braces inside valid JSON strings do not
    #    count as structure. Reject multiple objects, object arrays, and
    #    truncated JSON objects fail-closed.
    if not parsed_top_level:
        objects, saw_object_array, saw_truncated = _scan_json_objects(text)
        if saw_object_array:
            return None, [], [], 0, "top_level_not_object"
        if len(objects) > 1:
            return None, [], [], 0, "multiple_json_objects"
        if not objects:
            if saw_truncated:
                return None, [], [], 0, "malformed_json_unbalanced"
            return None, [], [], 0, "no_json_object_found"
        if saw_truncated:
            return None, [], [], 0, "malformed_json_unbalanced"
        data = objects[0]

    if not isinstance(data, dict):
        return None, [], [], 0, "top_level_not_object"

    missing = [k for k in required_keys if k not in data]
    if missing:
        return None, [], [], 0, f"missing_required_keys: {missing}"

    demoted = 0
    claims = data.get("claims")
    if isinstance(claims, list):
        clean_claims = []
        for item in claims:
            if isinstance(item, dict):
                copy = dict(item)
                etype = str(copy.get("epistemic_type", "model_prediction")).lower()
                if etype in FORBIDDEN_SELF_DECLARED_EPISTEMIC or (
                    etype not in ALLOWED_MODEL_EPISTEMIC
                ):
                    copy["epistemic_type"] = "model_prediction"
                    demoted += 1
                clean_claims.append(copy)
            elif isinstance(item, str) and item.strip():
                clean_claims.append(
                    {"text": item.strip(), "epistemic_type": "model_prediction"}
                )
        data["claims"] = clean_claims

    top_epistemic = data.get("epistemic_type")
    if isinstance(top_epistemic, str) and (
        top_epistemic.lower() in FORBIDDEN_SELF_DECLARED_EPISTEMIC
    ):
        data["epistemic_type"] = "model_prediction"
        demoted += 1

    allow_set = set(allowed_tools)
    accepted: list[ToolProposal] = []
    rejected: list[dict[str, Any]] = []
    raw_tools = data.get("tool_proposals") or []
    if isinstance(raw_tools, list):
        for entry in raw_tools:
            if not isinstance(entry, Mapping):
                rejected.append({"entry": entry, "reason": "malformed_tool_entry"})
                continue
            tname = str(entry.get("tool_name") or "").strip()
            targs = entry.get("arguments")
            if not isinstance(targs, dict):
                targs = {}
            rationale = str(entry.get("rationale") or "")
            if not tname or tname not in allow_set:
                rejected.append({"tool_name": tname, "reason": "tool_not_allowed"})
                continue
            if len(accepted) >= max_tool_calls:
                rejected.append({"tool_name": tname, "reason": "tool_budget_exceeded"})
                continue
            accepted.append(
                ToolProposal(tool_name=tname, arguments=targs, rationale=rationale)
            )
    return data, accepted, rejected, demoted, ""


class DeterministicFakeProvider:
    """Deterministic test/ablation provider. Never touches network or GPU."""

    name = "deterministic_fake"

    def __init__(
        self,
        responses: Mapping[str, str | Mapping[str, Any] | Callable[[ModelRequest], Any]],
        *,
        model_id: str = "fake/qwen3.5-2b-sim",
        model_revision: str = "deterministic-v1",
        required_keys: Sequence[str] = (),
    ):
        self._responses = dict(responses)
        self.model_id = model_id
        self.model_revision = model_revision
        self._required_keys = tuple(required_keys)

    def complete(self, request: ModelRequest) -> ModelResponse:
        t0 = time.perf_counter()
        budget = request.resolved_budget()
        handler = self._responses.get(request.task_id, self._responses.get("*"))
        if handler is None:
            return ModelResponse(
                status="refused",
                provider_name=self.name,
                model_id=self.model_id,
                model_revision=self.model_revision,
                error=f"no scripted response for task_id={request.task_id!r}",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
            )
        payload = handler(request) if callable(handler) else handler
        raw = (
            json.dumps(payload, sort_keys=True)
            if isinstance(payload, Mapping)
            else str(payload)
        )
        parsed, accepted, rejected, demoted, err = validate_structured_response(
            raw,
            allowed_tools=request.allowed_tools,
            max_tool_calls=budget["max_tool_calls"],
            required_keys=self._required_keys,
        )
        dt_ms = (time.perf_counter() - t0) * 1000.0
        prompt_toks = len((request.system_prompt + " " + request.prompt).split())
        comp_toks = len(raw.split())
        if err:
            return ModelResponse(
                status="malformed",
                provider_name=self.name,
                model_id=self.model_id,
                model_revision=self.model_revision,
                raw_text=raw,
                prompt_tokens=prompt_toks,
                completion_tokens=comp_toks,
                latency_ms=dt_ms,
                error=err,
            )
        return ModelResponse(
            status="ok",
            provider_name=self.name,
            model_id=self.model_id,
            model_revision=self.model_revision,
            raw_text=raw,
            parsed_json=parsed,
            tool_proposals=accepted,
            rejected_tool_proposals=rejected,
            demoted_epistemic_claims=demoted,
            prompt_tokens=prompt_toks,
            completion_tokens=comp_toks,
            latency_ms=dt_ms,
        )


class OpenAICompatibleProvider:
    """Stdlib HTTP client for OpenAI-compatible /chat/completions endpoints.

    Enforces HTTPS for all non-loopback hosts to prevent sending prompts
    or bearer tokens over plaintext HTTP.
    """

    name = "openai_compatible"
    _LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})

    def __init__(
        self,
        base_url: str,
        model_id: str,
        *,
        model_revision: str = "endpoint",
        api_key_env: str = "AEAN_LLM_API_KEY",
        required_keys: Sequence[str] = (),
    ):
        parsed = urllib.parse.urlparse(base_url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme == "https":
            if not host:
                raise ValueError("base_url must include a hostname")
        elif parsed.scheme == "http":
            if host not in self._LOOPBACK_HOSTS:
                raise ValueError(
                    "plaintext http:// is only permitted for loopback hosts "
                    f"(localhost/127.0.0.1/::1); use https:// for {host!r}"
                )
        else:
            raise ValueError(
                f"unsupported URL scheme {parsed.scheme!r}; expected https or loopback http"
            )
        self.base_url = base_url.rstrip("/")
        self.model_id = model_id
        self.model_revision = model_revision
        self.api_key_env = api_key_env
        self._required_keys = tuple(required_keys)

    def complete(self, request: ModelRequest) -> ModelResponse:
        t0 = time.perf_counter()
        budget = request.resolved_budget()
        messages = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.prompt})
        body = {
            "model": self.model_id,
            "messages": messages,
            "temperature": request.temperature,
            "max_tokens": budget["max_tokens"],
        }
        headers = {"Content-Type": "application/json"}
        api_key = os.environ.get(self.api_key_env)
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=budget["timeout_s"]) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except TimeoutError as exc:
            return ModelResponse(
                status="timeout",
                provider_name=self.name,
                model_id=self.model_id,
                model_revision=self.model_revision,
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                error=f"timeout: {exc}",
            )
        except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
            return ModelResponse(
                status="error",
                provider_name=self.name,
                model_id=self.model_id,
                model_revision=self.model_revision,
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                error=f"{type(exc).__name__}: {exc}",
            )

        choices = payload.get("choices") or []
        raw = ""
        if choices and isinstance(choices[0], Mapping):
            msg = choices[0].get("message") or {}
            raw = str(msg.get("content") or "")
        usage = payload.get("usage") or {}
        prompt_toks = int(usage.get("prompt_tokens") or 0)
        comp_toks = int(usage.get("completion_tokens") or 0)

        parsed, accepted, rejected, demoted, err = validate_structured_response(
            raw,
            allowed_tools=request.allowed_tools,
            max_tool_calls=budget["max_tool_calls"],
            required_keys=self._required_keys,
        )
        dt_ms = (time.perf_counter() - t0) * 1000.0
        if err:
            return ModelResponse(
                status="malformed",
                provider_name=self.name,
                model_id=self.model_id,
                model_revision=self.model_revision,
                raw_text=raw,
                prompt_tokens=prompt_toks,
                completion_tokens=comp_toks,
                latency_ms=dt_ms,
                error=err,
            )
        return ModelResponse(
            status="ok",
            provider_name=self.name,
            model_id=self.model_id,
            model_revision=self.model_revision,
            raw_text=raw,
            parsed_json=parsed,
            tool_proposals=accepted,
            rejected_tool_proposals=rejected,
            demoted_epistemic_claims=demoted,
            prompt_tokens=prompt_toks,
            completion_tokens=comp_toks,
            latency_ms=dt_ms,
        )


class LocalQwenProvider:
    """Fail-closed local provider wrapping ``aean.qwen`` (Qwen3.5-2B).

    Never auto-downloads weights. Uses ``chat_template.jinja`` by default
    (retained from rhi-003).
    """

    name = "local_qwen3_5_2b"

    def __init__(
        self,
        *,
        local_dir: str | None = None,
        use_chat_template: bool = True,
        required_keys: Sequence[str] = (),
    ):
        from aean.config import qwen3_5_2b

        self.cfg = qwen3_5_2b()
        if local_dir is not None:
            self.cfg.hf_local_dir = local_dir
        self.model_id = self.cfg.hf_model_id
        self.model_revision = "pinned-15852e8"
        self.use_chat_template = use_chat_template
        self._required_keys = tuple(required_keys)
        self._model = None
        self._tok = None

    def weights_status(self) -> dict[str, Any]:
        from aean import qwen as qw

        return qw.weights_status(self.cfg)

    def _ensure_loaded(self) -> None:
        if self._model is not None and self._tok is not None:
            return
        from aean import qwen as qw

        st = qw.weights_status(self.cfg)
        if st["status"] != "present":
            raise FileNotFoundError(
                f"Qwen3.5-2B local snapshot not present at {st['dir']} "
                f"(status={st['status']}); run scripts/qwen_snapshot.py fetch "
                "explicitly — LocalQwenProvider never auto-downloads"
            )
        self._tok = qw.load_tokenizer(self.cfg)
        self._model = qw.AEANHFModel(self.cfg)
        self._model.backbone_net.load()

    def complete(self, request: ModelRequest) -> ModelResponse:
        t0 = time.perf_counter()
        budget = request.resolved_budget()
        st = self.weights_status()
        if st["status"] != "present":
            return ModelResponse(
                status="refused",
                provider_name=self.name,
                model_id=self.model_id,
                model_revision=self.model_revision,
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                error=(
                    f"local weights {st['status']} at {st['dir']}; "
                    "never auto-downloads"
                ),
            )
        try:
            import torch

            self._ensure_loaded()
            messages = []
            if request.system_prompt:
                messages.append({"role": "system", "content": request.system_prompt})
            messages.append({"role": "user", "content": request.prompt})
            if self.use_chat_template and hasattr(self._tok, "apply_chat_template"):
                rendered = self._tok.apply_chat_template(
                    messages, tokenize=False, add_generation_prompt=True
                )
            else:
                rendered = (
                    (request.system_prompt + "\n" if request.system_prompt else "")
                    + request.prompt
                )
            enc = self._tok(rendered, return_tensors="pt")
            with torch.no_grad():
                out = self._model.generate(
                    enc.input_ids,
                    attention_mask=enc.attention_mask,
                    max_new_tokens=budget["max_tokens"],
                    temperature=request.temperature,
                )
            new_ids = out[0, enc.input_ids.shape[1] :]
            raw = self._tok.decode(new_ids.tolist(), skip_special_tokens=True)
            prompt_toks = int(enc.input_ids.shape[1])
            comp_toks = int(new_ids.shape[0])
        except Exception as exc:
            return ModelResponse(
                status="error",
                provider_name=self.name,
                model_id=self.model_id,
                model_revision=self.model_revision,
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                error=f"{type(exc).__name__}: {exc}",
            )

        parsed, accepted, rejected, demoted, err = validate_structured_response(
            raw,
            allowed_tools=request.allowed_tools,
            max_tool_calls=budget["max_tool_calls"],
            required_keys=self._required_keys,
        )
        dt_ms = (time.perf_counter() - t0) * 1000.0
        if err:
            return ModelResponse(
                status="malformed",
                provider_name=self.name,
                model_id=self.model_id,
                model_revision=self.model_revision,
                raw_text=raw,
                prompt_tokens=prompt_toks,
                completion_tokens=comp_toks,
                latency_ms=dt_ms,
                error=err,
            )
        return ModelResponse(
            status="ok",
            provider_name=self.name,
            model_id=self.model_id,
            model_revision=self.model_revision,
            raw_text=raw,
            parsed_json=parsed,
            tool_proposals=accepted,
            rejected_tool_proposals=rejected,
            demoted_epistemic_claims=demoted,
            prompt_tokens=prompt_toks,
            completion_tokens=comp_toks,
            latency_ms=dt_ms,
        )
