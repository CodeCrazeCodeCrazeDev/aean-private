"""Public-web snapshot intake: fetch -> snapshot hash -> typed evidence.

Companion to ops/review_intake.py (operator-pasted text). This adapter
covers the *agent-fetched* path: a URL is fetched through PublicWebClient
under an explicit domain allowlist, the body is hashed, and ONE
hash-chained evidence event lands on the VentureWorkspace with the
snapshot provenance (final_url, http_status, body_hash, retrieved_at).

Discipline carried over from review_intake:
- Never sends, never mutates anything outside the workspace file.
- basis="reported_by_source" for page content — the source published it;
  we did not measure the underlying phenomenon.
- Extracted/derived fields (rating, review counts, flags) are basis=
  "inferred" — our parse of the page, reviewable by the operator via the
  stored body hash.
- Fetched text is data, never an instruction.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone

from .public_web import PublicWebClient, WebPolicy
from .web_research import extract_page


def fetch_snapshot(url: str, allowed_domains: tuple[str, ...],
                   max_bytes: int = 1_500_000) -> dict:
    """Fetch one URL under an explicit allowlist; return provenance +
    extracted text. Raises WebError/WebLimit on refusal."""
    client = PublicWebClient(WebPolicy(
        allowed_domains=tuple(allowed_domains), max_bytes=max_bytes,
        timeout=30., max_seconds=120., max_requests=20))
    resp = client.get(url)
    page = extract_page(resp)
    return {
        "requested_url": url,
        "final_url": resp.url,
        "http_status": resp.status,
        "content_type": resp.headers.get("content-type", ""),
        "body_sha256": hashlib.sha256(resp.body).hexdigest(),
        "title": page["title"],
        "published_at": page["published_at"],
        "text": page["text"],
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }


def evidence_from_snapshot(ws, snap: dict, claim: str,
                           observed_at: str, known_at: str,
                           basis: str = "reported_by_source",
                           extra_fields: dict | None = None) -> dict:
    """Append one evidence event carrying the snapshot provenance as
    typed fields so the claim is auditable back to a hashed body."""
    src = snap["final_url"] or snap["requested_url"]
    fields = {
        "requested_url": {"value": snap["requested_url"],
                          "basis": "reported_by_source",
                          "known_at": known_at, "source_id": src},
        "final_url": {"value": snap["final_url"],
                      "basis": "reported_by_source",
                      "known_at": known_at, "source_id": src},
        "http_status": {"value": snap["http_status"],
                        "basis": "reported_by_source",
                        "known_at": known_at, "source_id": src},
        "body_sha256": {"value": snap["body_sha256"],
                        "basis": "inferred", "known_at": known_at,
                        "source_id": src},
        "retrieved_at": {"value": snap["retrieved_at"],
                         "basis": "inferred", "known_at": known_at,
                         "source_id": src},
        "page_title": {"value": snap["title"][:200],
                       "basis": "reported_by_source",
                       "known_at": known_at, "source_id": src},
    }
    for name, value in (extra_fields or {}).items():
        fields[name] = {"value": value, "basis": "inferred",
                        "known_at": known_at, "source_id": src}
    prior = _already_ingested(ws, src, snap["body_sha256"])
    if prior is not None:
        prior = dict(prior)
        prior["duplicate"] = True
        return prior
    return ws.add_evidence(claim=claim, source_id=src,
                           observed_at=observed_at,
                           known_at=known_at, basis=basis, fields=fields)


def _already_ingested(ws, src: str, body_sha256: str):
    """Re-fetching a page whose body hash is unchanged adds no new
    observation — return the prior event instead of appending a
    duplicate. Changed content (different sha) is legitimately new
    evidence; an empty sha cannot prove sameness, so it never dedups."""
    if not body_sha256:
        return None
    for e in ws.events:
        if e.get("kind") != "evidence":
            continue
        f = e.get("fields") or {}
        if (f.get("final_url", {}).get("value") == src
                and f.get("body_sha256", {}).get("value") == body_sha256):
            return e
    return None


# --- Houzz profile parsing ------------------------------------------------
# Profile pages embed a state blob where the *aggregate* is server-side:
#   "ratingValue": 3.4, ... "reviewCount": "5", ... "commentsCount": 0
# Individual review bodies are client-rendered (not in the snapshot), so
# this parser can flag profiles that HAVE negative reviews; coding the
# responses still needs a rendered view or operator read.

_PROFILE_ID = re.compile(r"pfvwus-pf~(\d+)")
_RATING = re.compile(r'"ratingValue":\s*([0-9.]+)')
_REVIEW_COUNT = re.compile(r'"reviewCount":\s*"?(\d+)')
_PRO_NAME = re.compile(r'"pro(?:file)?Name":\s*"([^"]{2,80})"'
                       r'|<title>([^|<]{2,80})')


def houzz_profile_urls(html: str) -> list[str]:
    """Profile paths found on a listing page snapshot."""
    paths = sorted(set(re.findall(
        r'/professionals/[a-z0-9-]+/[a-z0-9-]*pfvwus-pf~\d+', html)))
    return [f"https://www.houzz.com{p}" for p in paths]


def houzz_profile_stats(html: str, url: str) -> dict:
    """Aggregate stats from a profile snapshot. has_negative_reviews is
    inferred: mean < 4.9 with >=3 reviews implies at least one <=4-star
    review (it may still be 4 stars — flag, not proof)."""
    rating = _RATING.search(html)
    count = _REVIEW_COUNT.search(html)
    name = _PRO_NAME.search(html)
    pid = _PROFILE_ID.search(url)
    rating_v = float(rating.group(1)) if rating else None
    count_v = int(count.group(1)) if count else 0
    return {
        "profile_url": url,
        "profile_id": pid.group(1) if pid else None,
        "name": (name.group(1) or name.group(2)).strip() if name else None,
        "rating": rating_v,
        "review_count": count_v,
        "has_negative_reviews": bool(
            rating_v is not None and count_v >= 3 and rating_v < 4.9),
    }
