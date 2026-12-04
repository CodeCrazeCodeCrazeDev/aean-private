"""Brain client (brain-v1): the model assist behind every gate.

``BrainClient.complete(purpose, prompt) -> BrainResult`` with three
backends:

  scripted — deterministic replies from a dict; tests and the demo
      replay use it. No model loads.
  local    — RETIRED pending AEAN model v1 (the Qwen backbone
      program was removed by operator decision, 2026-11-26). The
      seam stays: set AEAN_BRAIN_LOCAL_MODEL to a configured local
      checkpoint when the own model ships; until then every local
      call refuses.
  remote   — OpenAI-compatible POST; REFUSES unless AEAN_REMOTE_LLM=1
      + endpoint + key + the model has a price in
      ``data/llm_prices.yaml`` + monthly llm_calls spend <
      AEAN_LLM_BUDGET_USD (default 25). Prompts are always redacted
      first — response text stays aliased by design.

Every call — including refusals — is logged to the ``llm_calls``
table inside ``Operator._tx``, so the call record joins the kernel
event chain.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, field

import httpx

from .redact import Redactor

SCHEMA = """
CREATE TABLE IF NOT EXISTS llm_calls(
  id INTEGER PRIMARY KEY,
  venture_id INTEGER,
  purpose TEXT NOT NULL, backend TEXT NOT NULL, model TEXT,
  prompt_sha TEXT NOT NULL, redacted_n INTEGER NOT NULL DEFAULT 0,
  in_tokens INTEGER, out_tokens INTEGER, latency_ms REAL,
  cost_usd REAL NOT NULL DEFAULT 0, status TEXT NOT NULL,
  detail TEXT, created_at REAL NOT NULL);
"""

# The local-model slot is EMPTY: the Qwen program (3.5-2B backbone,
# 2.5-0.5B assist) was retired by operator decision — the pending
# occupant is AEAN model v1. Point AEAN_BRAIN_LOCAL_MODEL at a local
# checkpoint only when it exists; None means every local call refuses.
LOCAL_MODEL = os.environ.get("AEAN_BRAIN_LOCAL_MODEL") or None
LOCAL_MIN_FREE_GB = 1.5
DEFAULT_BUDGET_USD = 25.0
REMOTE_TIMEOUT = 30.0


@dataclass
class BrainResult:
    status: str                       # completed | refused | error
    backend: str = ""
    model: str = ""
    text: str = ""
    in_tokens: int = 0
    out_tokens: int = 0
    latency_ms: float = 0.0
    cost_usd: float = 0.0
    redacted_n: int = 0
    purpose: str = ""
    detail: str = ""
    restore_map: dict = field(default_factory=dict, repr=False)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _prices(path: str = "data/llm_prices.yaml") -> dict:
    try:
        import yaml
        with open(path, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except (OSError, ImportError):
        return {}


class BrainClient:
    def __init__(self, op=None, contact_book=None,
                 scripts: dict | None = None,
                 prices_path: str = "data/llm_prices.yaml",
                 local_model: str = LOCAL_MODEL):
        """op: Operator for llm_calls logging (None -> no log, only
        for pure utils). scripts: {purpose: text | fn(prompt)}."""
        self.op = op
        self.book = contact_book
        self.scripts = scripts or {}
        self.prices_path = prices_path
        self.local_model = local_model
        self._local = None
        if op is not None:
            op.db.executescript(SCHEMA)
            op.db.commit()

    # ---------- logging ----------
    def _log(self, r: BrainResult, venture_id: int | None,
             prompt_sha: str):
        if self.op is None:
            return
        with self.op._tx("llm_call", "llm_call", None, "brain",
                         purpose=r.purpose, backend=r.backend,
                         status=r.status, cost_usd=r.cost_usd):
            self.op.db.execute(
                "INSERT INTO llm_calls(venture_id,purpose,backend,"
                "model,prompt_sha,redacted_n,in_tokens,out_tokens,"
                "latency_ms,cost_usd,status,detail,created_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (venture_id, r.purpose, r.backend, r.model,
                 prompt_sha, r.redacted_n, r.in_tokens, r.out_tokens,
                 r.latency_ms, r.cost_usd, r.status, r.detail,
                 time.time()))

    def spend_this_month(self) -> float:
        if self.op is None:
            return 0.0
        import calendar
        month = time.strftime("%Y-%m", time.gmtime())
        row = self.op.db.execute(
            "SELECT COALESCE(SUM(cost_usd),0) s FROM llm_calls "
            "WHERE created_at >= ?",
            (calendar.timegm(time.strptime(month, "%Y-%m")),),
        ).fetchone()
        return row["s"] or 0.0

    # ---------- entry ----------
    def complete(self, purpose: str, prompt: str,
                 backend: str | None = None,
                 venture_id: int | None = None,
                 max_new_tokens: int = 200) -> BrainResult:
        backend = (backend or os.environ.get("AEAN_BRAIN_BACKEND")
                   or "local")
        started = time.time()
        if backend == "scripted":
            r = self._scripted(purpose, prompt)
        elif backend == "local":
            r = self._local_call(purpose, prompt, max_new_tokens)
        elif backend == "remote":
            r = self._remote(purpose, prompt, max_new_tokens)
        else:
            r = BrainResult(status="refused", backend=backend,
                            purpose=purpose,
                            detail=f"unknown backend {backend!r}")
        r.latency_ms = (time.time() - started) * 1000
        r.purpose = purpose
        # log the sha of the SCRUBBED prompt, not the raw one: a sha256
        # of unredacted text in the permanent llm_calls log is a
        # guess-the-PII oracle (brute-forceable on templated prompts).
        # The hash still dedups/audits the call; it just can't be
        # verified against candidate private strings.
        clean_for_log, _ = Redactor(self.book).scrub(prompt or "")
        self._log(r, venture_id, _sha(clean_for_log))
        return r

    # ---------- backends ----------
    def _scripted(self, purpose: str, prompt: str) -> BrainResult:
        fn = self.scripts.get(purpose, self.scripts.get("*"))
        text = fn(prompt) if callable(fn) else (fn or "")
        return BrainResult(status="completed", backend="scripted",
                           model="scripted", text=text,
                           in_tokens=len(prompt.split()),
                           out_tokens=len(text.split()))

    def _local_call(self, purpose: str, prompt: str,
                    max_new_tokens: int) -> BrainResult:
        try:
            import psutil
            free_gb = psutil.virtual_memory().available / 1e9
            if free_gb < LOCAL_MIN_FREE_GB:
                return BrainResult(
                    status="refused", backend="local",
                    model=self.local_model,
                    detail=f"only {free_gb:.1f} GB RAM free "
                           f"(need {LOCAL_MIN_FREE_GB})")
        except ImportError:
            pass
        if not self.local_model:
            return BrainResult(
                status="refused", backend="local",
                detail="no local model configured — Qwen route "
                       "retired; AEAN model v1 pending "
                       "(AEAN_BRAIN_LOCAL_MODEL unset)")
        try:
            if self._local is None:
                import torch
                torch.set_num_threads(1)
                from transformers import (AutoModelForCausalLM,
                                          AutoTokenizer)
                tok = AutoTokenizer.from_pretrained(self.local_model)
                model = AutoModelForCausalLM.from_pretrained(
                    self.local_model).eval()
                self._local = (tok, model)
            tok, model = self._local
            import torch
            ids = tok(prompt, return_tensors="pt").input_ids
            with torch.no_grad():
                out = model.generate(
                    ids, max_new_tokens=max_new_tokens,
                    do_sample=False,
                    pad_token_id=tok.eos_token_id)
            text = tok.decode(out[0][ids.shape[1]:],
                              skip_special_tokens=True)
            return BrainResult(
                status="completed", backend="local",
                model=self.local_model, text=text.strip(),
                in_tokens=int(ids.shape[1]),
                out_tokens=int(out.shape[1] - ids.shape[1]))
        except Exception as e:
            return BrainResult(status="error", backend="local",
                               model=self.local_model,
                               detail=f"{type(e).__name__}: {e}")

    def _remote(self, purpose: str, prompt: str,
                max_new_tokens: int) -> BrainResult:
        if os.environ.get("AEAN_REMOTE_LLM") != "1":
            return BrainResult(status="refused", backend="remote",
                               detail="AEAN_REMOTE_LLM is not 1 — "
                                      "remote calls are opt-in")
        if os.environ.get("AEAN_LLM_DATA_APPROVED") != "1":
            return BrainResult(status="refused", backend="remote",
                               detail="AEAN_LLM_DATA_APPROVED is not 1 — "
                                      "data-classification approval is a "
                                      "separate explicit operator decision")
        endpoint = os.environ.get("AEAN_LLM_ENDPOINT", "").rstrip("/")
        key = os.environ.get("AEAN_LLM_KEY", "")
        model = os.environ.get("AEAN_LLM_MODEL", "")
        if not (endpoint and key and model):
            return BrainResult(status="refused", backend="remote",
                               detail="need AEAN_LLM_ENDPOINT, "
                                      "AEAN_LLM_KEY, AEAN_LLM_MODEL")
        price = _prices(self.prices_path).get(model)
        if price is None:
            return BrainResult(status="refused", backend="remote",
                               model=model,
                               detail=f"no price for {model!r} in "
                               f"{self.prices_path} — unbudgeted "
                               "spend refused")
        budget = float(os.environ.get("AEAN_LLM_BUDGET_USD",
                                      DEFAULT_BUDGET_USD))
        spent = self.spend_this_month()
        if spent >= budget:
            return BrainResult(status="refused", backend="remote",
                               model=model,
                               detail=f"monthly spend ${spent:.2f} "
                               f">= budget ${budget:.2f}")
        # input token cap: the request side is bounded too, not just output
        est_in_tokens = max(1, len(prompt) // 4)
        max_in = int(os.environ.get("AEAN_LLM_MAX_INPUT_TOKENS", "4000"))
        if est_in_tokens > max_in:
            return BrainResult(status="refused", backend="remote",
                               model=model,
                               detail=f"estimated input tokens {est_in_tokens} "
                               f"> cap {max_in} — request-side token limit")
        # per-call worst-case cost reservation: the call may only proceed
        # if even its most expensive possible outcome fits the remaining budget
        worst_cost = (est_in_tokens * price["in_per_1k"]
                      + max_new_tokens * price["out_per_1k"]) / 1000.0
        if spent + worst_cost > budget:
            return BrainResult(status="refused", backend="remote",
                               model=model,
                               detail=f"worst-case cost ${worst_cost:.4f} would breach "
                               f"budget (spent ${spent:.2f} of ${budget:.2f}) — "
                               "per-call reservation refused")
        # the ONLY exit for text leaving the machine: redact first
        red = Redactor(self.book)
        clean, restore_map = red.scrub(prompt)
        try:
            resp = httpx.post(
                endpoint if endpoint.endswith("/chat/completions")
                else endpoint + "/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json={"model": model, "max_tokens": max_new_tokens,
                      "messages": [{"role": "user",
                                    "content": clean}]},
                timeout=REMOTE_TIMEOUT)
            resp.raise_for_status()
            data = resp.json()
            text = data["choices"][0]["message"]["content"]
            usage = data.get("usage") or {}
            it, ot = (usage.get("prompt_tokens",
                                len(clean.split())),
                      usage.get("completion_tokens",
                                len(text.split())))
            cost = (it * price["in_per_1k"]
                    + ot * price["out_per_1k"]) / 1000
            return BrainResult(
                status="completed", backend="remote", model=model,
                text=text, in_tokens=it, out_tokens=ot,
                cost_usd=round(cost, 6),
                redacted_n=len(restore_map),
                restore_map=restore_map)
        except Exception as e:
            return BrainResult(status="error", backend="remote",
                               model=model,
                               detail=f"{type(e).__name__}: {e}",
                               redacted_n=len(restore_map),
                               restore_map=restore_map)
