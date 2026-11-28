"""Output verification for model assists (verify-out-v1).

A model draft is a *proposal*, not a fact. Before any assist output
may reach a draft artifact or a composed email it must pass two
deterministic checks:

  no_new_facts — every standalone number and every URL in the output
      must appear verbatim in the allowed evidence text, and the
      output must share a verbatim 3-word span with that evidence
      (delegated to aean.grounding.answer_supported, the same rule
      the QA probe uses — abstention passes).
  copylint — the outbound-claims lint; a draft may not invent
      traction, urgency or autonomy claims either.

``verify`` returns reasons, never raises — the caller decides to
reject, quarantine or send-back-for-retry.
"""
from __future__ import annotations

import re

from aean.grounding import answer_supported

from .copylint import lint

_NUM_RE = re.compile(r"\d+(?:\.\d+)?")
_URL_RE = re.compile(r"https?://[^\s)>\"']+")


def _num_in(n: str, allowed: str) -> bool:
    # token-boundary match: output "42" must not pass because evidence
    # contains "42000" — a substring check lets fabricated numbers hide
    # inside larger real ones
    return re.search(rf"(?<![\d.]){re.escape(n)}(?![\d.])",
                     allowed) is not None


def _url_in(u: str, allowed: str) -> bool:
    # same boundary rule for urls: a short output url must not pass as
    # the prefix of a longer evidence url
    return re.search(re.escape(u) + r"(?![^\s)>\"'])",
                     allowed) is not None


def no_new_facts(text: str, allowed_text: str) -> dict:
    allowed = allowed_text or ""
    out_nums = set(_NUM_RE.findall(text or ""))
    missing_nums = sorted(n for n in out_nums
                          if not _num_in(n, allowed))
    out_urls = _URL_RE.findall(text or "")
    missing_urls = [u for u in out_urls if not _url_in(u, allowed)]
    supported, detail = answer_supported(text or "",
                                         {"allowed": allowed})
    ok = supported and not missing_nums and not missing_urls
    reasons = []
    if not supported:
        reasons.append(f"grounding: {detail}")
    if missing_nums:
        reasons.append(f"new numbers not in evidence: {missing_nums}")
    if missing_urls:
        reasons.append(f"new urls not in evidence: {missing_urls}")
    return {"ok": ok, "grounded": supported, "detail": detail,
            "missing_numbers": missing_nums,
            "missing_urls": missing_urls, "reasons": reasons}


def verify(text: str, allowed_text: str) -> dict:
    facts = no_new_facts(text, allowed_text)
    hits = lint(text or "")
    reasons = list(facts["reasons"]) + [
        f"copylint:{h['rule']}:{h['match']}" for h in hits]
    return {"ok": facts["ok"] and not hits,
            "facts": facts, "copylint": hits, "reasons": reasons}
