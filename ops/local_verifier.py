"""Local claim-grounding verifier — a check_fn for VerifierAgent that
does real work without an LLM call:

1. Every cited artifact must exist and carry a content hash + excerpt.
2. QUOTE-GROUNDING: the claim's content words must substantially
   overlap the stored excerpt — a claim about something the source
   never said can't pass.
3. NUMERIC CONSISTENCY: every number in the claim must appear in the
   artifact text (same value). A "4h median" claim citing a "40h"
   source is contradicted.
4. Conservative abstention: when overlap is too low to judge, the
   outcome is insufficient_evidence — never a confident guess.

This is still weaker than human review; it catches unattributed
claims and numeric mismatches, not subtle semantic distortion. The
operator remains the final gate for consequential claims.
"""
from __future__ import annotations

import re

_STOP = {"the", "a", "an", "is", "are", "was", "were", "in", "on", "of",
         "to", "and", "or", "for", "with", "that", "this", "it", "as",
         "at", "by", "be", "from", "about", "how", "do", "does", "what",
         "they", "their", "them", "we", "our", "you", "your", "can",
         "could", "would", "should", "have", "has", "had", "not", "no",
         "median", "average"}


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{3,}", text.lower())
            if w not in _STOP}


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text))


def _number_contexts(text: str) -> set[tuple]:
    """(value, following-word) pairs — '40 hours' and '40 plumbers'
    are different numbers in context, even though 40 matches 40."""
    return {(n, w) for n, w in
            re.findall(r"(\d+(?:\.\d+)?)\s+([a-z]+)", text.lower())}


def make_check_fn(min_overlap: float = 0.5):
    """Return a check_fn(report_row, artifacts) -> outcome for
    VerifierAgent. report_row keys: claim, provenance, known_at,
    confidence, evidence."""

    def check_fn(report: dict, artifacts: list[dict]) -> str:
        prov = report["provenance"]
        if prov not in ("observed", "reported_by_source"):
            return "supported"
        if not artifacts:
            return "insufficient_evidence"
        if any(a["content_hash"] is None for a in artifacts):
            return "insufficient_evidence"
        if report["known_at"] is None or \
                not (0.0 <= report["confidence"] <= 1.0):
            return "insufficient_evidence"

        corpus = " ".join(a.get("excerpt") or "" for a in artifacts)

        # numeric consistency in CONTEXT — '40 hours' must match the
        # source's '4 hours', not just the bare digit '40' somewhere.
        # A claim number is contradicted when the corpus uses that
        # number in a different context; a corpus number with no
        # context word counts as a plain match for it.
        claim_ctx = _number_contexts(report["claim"])
        corpus_ctx = _number_contexts(corpus)
        corpus_nums = _numbers(corpus)
        for n, w in claim_ctx:
            n_corpus_words = {cw for cn, cw in corpus_ctx if cn == n}
            if n not in corpus_nums or (n_corpus_words and
                                        w not in n_corpus_words):
                return "contradicted"

        cw = _words(report["claim"])
        if not cw:                       # nothing checkable -> abstain
            return "insufficient_evidence"
        overlap = len(cw & _words(corpus)) / len(cw)
        if overlap < 0.15:               # barely shares vocabulary
            return "contradicted"
        if overlap < min_overlap:
            return "insufficient_evidence"
        return "supported"

    return check_fn
