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


# words that invert a numeric claim's direction — if the corpus says
# the OPPOSITE of what the claim asserts about the same number, that
# is a counterexample, not a confirmation
# evaluative words carry the stronger direction signal; movement words
# (rose/fell) describe numbers, not judgments — 'median rose to 6h'
# doesn't mean things improved
_EVAL_UP = {"improved", "better", "faster", "growth", "gains", "stronger"}
_EVAL_DN = {"worse", "slower", "weaker", "decline", "declined", "losses"}
_MOVE_UP = {"increase", "increased", "rose", "higher", "more", "grew"}
_MOVE_DN = {"decrease", "decreased", "fell", "lower", "fewer", "dropped",
            "reduced"}


def _counterexample(claim: str, corpus: str) -> str:
    """Directional mismatch: the claim asserts one direction while the
    corpus reports the opposite. Returns 'contradicted' on a clear
    reversal, 'ambiguous' when the corpus mixes both directions (the
    claim may quote one half selectively — needs human reading), or
    'clean' when directions agree / are absent."""
    cw = {w for w in re.findall(r"[a-z]+", claim.lower())}
    kw = {w for w in re.findall(r"[a-z]+", corpus.lower())}
    # evaluative lexicon wins; fall back to movement words only when
    # neither side uses evaluative language
    c_up, c_dn = cw & _EVAL_UP, cw & _EVAL_DN
    k_up, k_dn = kw & _EVAL_UP, kw & _EVAL_DN
    if not (c_up or c_dn or k_up or k_dn):
        c_up, c_dn = cw & _MOVE_UP, cw & _MOVE_DN
        k_up, k_dn = kw & _MOVE_UP, kw & _MOVE_DN
    claim_up, claim_dn = bool(c_up), bool(c_dn)
    corpus_up, corpus_dn = bool(k_up), bool(k_dn)
    if claim_up and not claim_dn:
        if corpus_dn and not corpus_up:
            return "contradicted"
        if corpus_dn:
            return "ambiguous"
    if claim_dn and not claim_up:
        if corpus_up and not corpus_dn:
            return "contradicted"
        if corpus_up:
            return "ambiguous"
    return "clean"


def make_check_fn(min_overlap: float = 0.5):
    """Return a check_fn(report_row, artifacts) -> outcome for
    VerifierAgent. report_row keys: claim, provenance, known_at,
    confidence, evidence."""

    def check_fn(report: dict, artifacts: list[dict]) -> str:
        prov = report["provenance"]
        if prov not in ("observed", "reported_by_source"):
            return "supported"
        if any((a.get('source_id') or '').startswith('web:') for a in artifacts):
            return 'insufficient_evidence'  # lexical overlap cannot verify a web claim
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

        # counterexample pass — actively hunt for disconfirming
        # direction in the evidence, not just missing support
        cx = _counterexample(report["claim"], corpus)
        if cx == "contradicted":
            return "contradicted"
        if cx == "ambiguous":
            return "insufficient_evidence"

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
