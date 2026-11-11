"""Copy lint (copylint-v1): claims a page/email/data-room may not make.

Deterministic checks — every rule is a named violation so a flagged
draft says *which* rule fired. Used by send_guard (emails), the
landing builder and the data-room claims lint. A lint hit is a review
finding, not a parse error: the caller decides block vs warn.
"""
from __future__ import annotations

import re

BANNED_PHRASES = [
    "guaranteed", "guarantee", "risk-free", "no risk",
    "replaces your cofounder", "replace a cofounder",
    "runs your company", "runs your business for you",
    "fully autonomous", "set it and forget", "hands-off",
    "act now", "limited time", "only a few spots", "spots left",
    "don't miss out", "before it's too late", "once in a lifetime",
    "ai will make you rich", "10x your revenue", "skyrocket",
]

# numbers tied to traction words need an explicit source marker —
# the cited 42% failure stat is fine ONLY when the page names where
# it came from
TRACTION_RE = re.compile(
    r"\b\d[\d,\.]*\s*(%|percent|users|customers|companies|founders|"
    r"revenue|arr|mrr|downloads|signups|subscribers)\b", re.I)
SOURCE_RE = re.compile(r"\b(source|via|per|according to)\s*[:\-]?\s*\w",
                       re.I)
FAKE_QUOTE_RE = re.compile(r"[\"“][^\"”]{15,}[\"”]\s*[-—–]\s*\w")
TESTIMONIAL_WORDS = re.compile(
    r"(what (our |they )?(users|customers|founders) say|"
    r"testimonials?|loved by|trusted by)", re.I)


def lint(text: str) -> list[dict]:
    out = []
    low = (text or "").lower()
    for phrase in BANNED_PHRASES:
        if phrase in low:
            out.append({"rule": "banned_phrase", "match": phrase,
                        "detail": "hype/autonomy/urgency language is "
                                  "not permitted"})
    for m in TRACTION_RE.finditer(text or ""):
        # allow the number if any source marker appears in the doc
        if not SOURCE_RE.search(text or ""):
            out.append({"rule": "unsourced_metric",
                        "match": m.group(0),
                        "detail": "numbers with traction words need a "
                                  "named source in the same document"})
            break
    if FAKE_QUOTE_RE.search(text or "") and TESTIMONIAL_WORDS.search(
            text or ""):
        out.append({"rule": "fabricated_testimonial",
                    "match": "quote + testimonial framing",
                    "detail": "no invented quotes or endorsements"})
    if re.search(r"\b(we|i)\s+(have|got|signed)\s+\d+\s+"
                 r"(users|customers|founders|companies|pilots)",
                 low):
        out.append({"rule": "fabricated_traction",
                    "match": "claimed user/customer count",
                    "detail": "no traction exists to claim"})
    return out


def lint_or_raise(text: str):
    hits = lint(text)
    if hits:
        raise ValueError("copylint violations: "
                         + "; ".join(f"{h['rule']}:{h['match']}"
                                    for h in hits))
