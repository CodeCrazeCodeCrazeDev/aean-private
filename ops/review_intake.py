"""Draft-first typed adapter for the reply-time venture: operator-pasted
public reviews -> dated, provenance-tagged evidence records on the
VentureWorkspace hash chain.

Gate-2 discipline: this adapter NEVER fetches, never sends, never
mutates anything outside the workspace file. The operator supplies the
text (a review copied from a public page, an exported CSV row); the
adapter's job is to make it auditable -- one evidence event per review
with source_id, observed_at/known_at, basis="reported_by_source" (the
source reported it; we did not measure it) and a consent_basis tag
recording WHY this text may be stored ("public_post" here -- public
review pages; interview/consented sources use their own tag).
"""
from __future__ import annotations

import re

CONSENT_BASIS = {"public_post", "operator_interview",
                 "consented_export"}

_RESP_PAT = re.compile(r"respons|speed|quick|fast|slow|wait|answer|"
                       r"miss(ed)? call|reply", re.I)


def responsiveness_terms(text: str) -> list:
    """Lexical coding for the reply-time hypothesis: which responsiveness
    terms appear in this text. The matched terms are stored per review so
    an operator can audit every label; the boolean is a typed fact, not a
    free-text claim."""
    return sorted({m.group().lower() for m in _RESP_PAT.finditer(text)})


def ingest_reviews(ws, reviews: list, source_id: str,
                   observed_at: str, known_at: str,
                   consent_basis: str = "public_post") -> list:
    """Append one hash-chained evidence event per review.

    ws          VentureWorkspace for this venture
    reviews     [{text, rating?, date?, url?, author_ref?}, ...]
    source_id   stable identifier of the source page/export
    observed_at ISO date the source content was published/scraped
    known_at    ISO date the operator pasted it into the workspace
    consent_basis  why storing this text is permitted
    """
    if consent_basis not in CONSENT_BASIS:
        raise ValueError(f"consent_basis must be one of {CONSENT_BASIS}")
    events = []
    for i, r in enumerate(reviews):
        text = (r.get("text") or "").strip()
        if not text:
            raise ValueError(f"review {i} has no text")
        per_source = r.get("url") or source_id
        if _already_ingested(ws, per_source, text[:2000]):
            continue  # re-ingesting the same export must not duplicate
        fields = {"text": {"value": text[:2000],
                           "basis": "reported_by_source",
                           "known_at": known_at,
                           "source_id": r.get("url") or source_id},
                  "consent_basis": {"value": consent_basis,
                                    "basis": "reported_by_source",
                                    "known_at": known_at,
                                    "source_id": source_id}}
        for k in ("rating", "date", "author_ref"):
            if r.get(k) is not None:
                fields[k] = {"value": str(r[k]),
                             "basis": "reported_by_source",
                             "known_at": known_at,
                             "source_id": r.get("url") or source_id}
        terms = responsiveness_terms(text)
        fields["responsiveness_mention"] = {
            "value": bool(terms), "basis": "inferred",
            "known_at": known_at,
            "source_id": r.get("url") or source_id}
        fields["responsiveness_terms"] = {
            "value": ",".join(terms), "basis": "inferred",
            "known_at": known_at,
            "source_id": r.get("url") or source_id}
        claim = f"customer review mentioning responsiveness: " \
                f"{text[:80]}"
        ev = ws.add_evidence(claim=claim, source_id=source_id,
                             observed_at=observed_at,
                             known_at=known_at,
                             basis="reported_by_source",
                             fields=fields)
        events.append(ev)
    return events


def _already_ingested(ws, per_source: str, text_value: str) -> bool:
    """True when an evidence event already carries this review — keyed
    on the review's own source (its url, else the export id) + text,
    so an updated export appends only the genuinely new reviews."""
    for e in ws.events:
        if e.get("kind") != "evidence":
            continue
        f = (e.get("fields") or {}).get("text") or {}
        if f.get("source_id") == per_source and f.get("value") == text_value:
            return True
    return False


def coding_counts(events: list) -> dict:
    """First-pass pain coding for the reply-time hypothesis: does the
    review text mention speed/responsiveness? Lexical, operator-
    reviewable, never presented as coded sentiment truth. Prefers the
    per-review typed field written at ingest; falls back to re-matching
    the text for logs ingested before the fields existed."""
    hits = 0
    for e in events:
        f = e["fields"].get("responsiveness_mention")
        hits += (f["value"] if f is not None
                 else bool(responsiveness_terms(
                     e["fields"]["text"]["value"])))
    return {"n": len(events), "mentions_responsiveness": hits,
            "fraction": hits / len(events) if events else 0.0,
            "basis": "inferred"}


def record_coding(ws, events: list, source_id: str, known_at: str,
                  observed_at: str | None = None) -> dict:
    """Write the aggregate coding as ONE evidence event with typed
    fields, so a review question ("what is responsiveness_mention_rate?")
    can ground on the workspace's own record instead of an in-memory
    count. basis='inferred' end to end — this is our lexical label, not
    the source's report and not the preregistered outcome; if a recorded
    result for the same metric exists the reviewer correctly refuses to
    merge them. Re-coding the same set appends another record (the log is
    append-only)."""
    if not events:
        raise ValueError("no reviews to code")
    counts = coding_counts(events)
    obs = observed_at or known_at
    fields = {
        "reviews_coded": {"value": counts["n"], "basis": "inferred",
                          "known_at": known_at, "source_id": source_id},
        "responsiveness_mentions": {
            "value": counts["mentions_responsiveness"],
            "basis": "inferred", "known_at": known_at,
            "source_id": source_id},
        "responsiveness_mention_rate": {
            "value": counts["fraction"], "basis": "inferred",
            "known_at": known_at, "source_id": source_id},
        "coded_review_ids": {
            "value": " ".join(e["id"] for e in events),
            "basis": "inferred", "known_at": known_at,
            "source_id": source_id},
    }
    return ws.add_evidence(
        claim=f"lexical responsiveness coding: "
              f"{counts['mentions_responsiveness']}/{counts['n']} reviews "
              f"mention responsiveness",
        source_id=source_id, observed_at=obs, known_at=known_at,
        basis="inferred", fields=fields)
