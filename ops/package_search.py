"""package-search-v1 — deterministic, explainable Outcome Package search.

Spec: docs/30_PACKAGE_SEARCH_V1.md. Read-only advisory ranking over
listed, evidence-fresh packages against an explicit customer query.
Per docs/21 §5.1 ranking never uses payment or popularity as a proxy
for truth: score components are context match, metric match and
verified-outcome evidence only, and every gate decision is reported.

It never quotes, purchases, contacts or provisions — output feeds
operator review and the approval-gated proposal path only.
"""
from __future__ import annotations

import math
import re
import time
from typing import Any, Mapping

CONTRACT = "package-search-v1"

_CONTEXT_WEIGHT = 0.5
_METRIC_WEIGHT = 0.3
_OUTCOME_WEIGHT = 0.2
# verified_observed outcomes needed for the outcome component to
# saturate at 1.0 and to count at all — a declared constant, not a
# learned scale; below it the component is low_volume and scores 0.
_VERIFIED_OUTCOME_SATURATION = 3

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_SLUG_RE = re.compile(r"[^a-z0-9]+")

_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
    "in", "is", "it", "of", "on", "or", "that", "the", "to", "we",
    "with", "our", "your", "their", "this", "these", "those",
})

_QUERY_KEYS = {"terms", "metric", "max_price", "currency",
               "granted_permissions", "exclude_package_ids",
               "exclude_expert_ids"}

_TEXT_FIELDS = ("title", "promised_outcome", "metric", "baseline",
                "target", "procedure", "stop_rule", "refund_rule",
                "data_policy")


def _tokens(text: Any) -> frozenset[str]:
    if not isinstance(text, str):
        return frozenset()
    return frozenset(t for t in _TOKEN_RE.findall(text.lower())
                     if t not in _STOPWORDS)


def _norm_id_list(value: Any, name: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(
            isinstance(v, str) and v.strip() for v in value):
        raise ValueError(f"{name} must be a list of nonempty strings")
    return [v.strip() for v in value]


def validate_query(query: Mapping[str, Any]) -> dict:
    """Normalize and validate a search query. Unknown keys and bad
    types fail closed — a malformed query never silently matches."""
    if not isinstance(query, Mapping):
        raise ValueError("query must be a mapping")
    unknown = set(query) - _QUERY_KEYS
    if unknown:
        raise ValueError(f"unknown query keys: {sorted(unknown)}")

    out: dict[str, Any] = {}
    terms = query.get("terms")
    if terms is not None:
        if not isinstance(terms, list) or not all(
                isinstance(t, str) and t.strip() for t in terms):
            raise ValueError("terms must be a list of nonempty strings")
        out["terms"] = [t.strip() for t in terms]
    metric = query.get("metric")
    if metric is not None:
        if not isinstance(metric, str) or not metric.strip():
            raise ValueError("metric must be a nonempty string")
        out["metric"] = metric.strip()
    max_price = query.get("max_price")
    if max_price is not None:
        if not isinstance(max_price, (int, float)) \
                or isinstance(max_price, bool) \
                or not math.isfinite(max_price) or max_price < 0:
            raise ValueError("max_price must be a nonnegative "
                             "finite number")
        currency = query.get("currency")
        if not isinstance(currency, str) \
                or not _CURRENCY_RE.fullmatch(currency):
            raise ValueError(
                "max_price requires an ISO-4217 currency — a budget "
                "without a currency cannot gate anything")
        out["max_price"] = max_price
        out["currency"] = currency
    elif query.get("currency") is not None:
        currency = query["currency"]
        if not isinstance(currency, str) \
                or not _CURRENCY_RE.fullmatch(currency):
            raise ValueError("currency must be an ISO-4217 code")
        out["currency"] = currency
    for key in ("granted_permissions", "exclude_package_ids",
                "exclude_expert_ids"):
        vals = _norm_id_list(query.get(key), key)
        if vals or key in query:
            out[key] = vals
    return out


def _package_tokens(package: Mapping[str, Any]) -> frozenset[str]:
    toks = set()
    for field in _TEXT_FIELDS:
        toks |= _tokens(package.get(field))
    toks |= _tokens(_SLUG_RE.sub(" ", str(package.get("package_id"))))
    return frozenset(toks)


def _metric_tokens(metric: Any) -> frozenset[str]:
    return _tokens(_SLUG_RE.sub(" ", str(metric or "")))


def _score(components: dict[str, float | None]) -> float:
    """Weighted mean over applicable components only — an absent
    signal neither helps nor hurts, and weights are renormalized so
    sparse queries still produce a comparable 0..1 score."""
    weights = {"context_match": _CONTEXT_WEIGHT,
               "metric_match": _METRIC_WEIGHT,
               "verified_outcome_evidence": _OUTCOME_WEIGHT}
    num = den = 0.0
    for name, w in weights.items():
        c = components.get(name)
        if c is not None:
            num += w * c
            den += w
    return round(num / den, 6) if den else 0.0


def search(packages, query: Mapping[str, Any], *,
           outcome_counts: Mapping[str, int] | None = None
           ) -> dict[str, Any]:
    """Rank listed, evidence-fresh packages against a validated query.

    packages: a PackageRegistry (claims bound or not — unbound
    freshness is reported as 'unverified', never assumed fresh).
    outcome_counts: OPTIONAL complete map package_id -> number of
    'verified_observed' outcome records. Pass None when the outcome
    store is unavailable: the component reports 'unmeasured', which
    is not the same as zero verified outcomes.
    """
    q = validate_query(query)
    counts_provided = outcome_counts is not None
    outcome_counts = outcome_counts or {}

    # Highest listed version per package — same default selection as
    # PackageRegistry.purchasable(); older listed versions are not
    # separately surfaced.
    best: dict[str, dict] = {}
    catalog_size = 0
    for entry in packages.list("listed"):
        catalog_size += 1
        pid = entry["package_id"]
        if pid not in best or entry["version"] > best[pid]["version"]:
            best[pid] = entry

    candidates, excluded = [], []
    for pid in sorted(best):
        entry = best[pid]
        # list()/get() return package fields flattened with state and
        # history — there is no nested "package" key.
        pkg = entry
        reasons: list[str] = []
        detail: dict[str, Any] = {}

        if pid in set(q.get("exclude_package_ids", [])):
            reasons.append("excluded_package")
        if pkg.get("expert_id") in set(q.get("exclude_expert_ids", [])):
            reasons.append("excluded_expert")

        stale = packages.staleness(pid, entry["version"])
        if stale["bound"] and stale["stale"]:
            reasons.append("stale_evidence")
            detail["stale_claims"] = [c["claim_id"]
                                      for c in stale["stale"]]
        freshness = ("unverified_no_claim_store" if not stale["bound"]
                     else "fresh")

        missing_perms: list[str] = []
        granted = q.get("granted_permissions")
        required = pkg.get("required_permissions") or []
        if granted is not None:
            missing_perms = sorted(set(required) - set(granted))
            if missing_perms:
                reasons.append("missing_permissions")
                detail["missing_permissions"] = missing_perms
            perm_status = ("unsatisfied" if missing_perms
                           else "satisfied")
        else:
            perm_status = "unverified"

        if "max_price" in q:
            price = pkg.get("price")
            if not isinstance(price, (int, float)) \
                    or isinstance(price, bool) \
                    or not math.isfinite(price):
                reasons.append("price_unavailable")
            elif q["currency"] != pkg.get("currency"):
                reasons.append("currency_mismatch")
                detail["package_currency"] = pkg.get("currency")
            elif price > q["max_price"]:
                reasons.append("over_budget")

        if reasons:
            excluded.append({"package_id": pid,
                             "version": entry["version"],
                             "reasons": sorted(set(reasons)),
                             **detail})
            continue

        # --- scoring: only after every gate passes ---
        ptoks = _package_tokens(pkg)
        terms = q.get("terms") or []
        if terms:
            matched = sum(
                1 for t in terms
                if _tokens(t) and _tokens(t) <= ptoks)
            context = matched / len(terms)
        else:
            context = None

        if "metric" in q:
            metric_match = (1.0 if _metric_tokens(q["metric"])
                            == _metric_tokens(pkg.get("metric"))
                            else 0.0)
        else:
            metric_match = None

        if counts_provided:
            n = int(outcome_counts.get(pid, 0))
            outcomes_field: Any = n
            if n >= _VERIFIED_OUTCOME_SATURATION:
                outcome_ev = min(1.0, n / _VERIFIED_OUTCOME_SATURATION)
                outcome_volume = "sufficient"
            else:
                outcome_ev = 0.0
                outcome_volume = "low_volume" if n else "none"
        else:
            outcome_ev = None
            outcomes_field = "unmeasured"
            outcome_volume = "unmeasured"

        components = {"context_match": context,
                      "metric_match": metric_match,
                      "verified_outcome_evidence": outcome_ev}
        candidates.append({
            "package_id": pid,
            "version": entry["version"],
            "title": pkg.get("title"),
            "expert_id": pkg.get("expert_id"),
            "promised_outcome": pkg.get("promised_outcome"),
            "metric": pkg.get("metric"),
            "price": pkg.get("price"),
            "authorized_budget": pkg.get("authorized_budget"),
            "currency": pkg.get("currency"),
            "deadline": pkg.get("deadline"),
            "required_permissions": list(required),
            "permission_status": perm_status,
            "evidence_freshness": freshness,
            "verified_observed_outcomes": outcomes_field,
            "verified_outcome_volume": outcome_volume,
            "score": _score(components),
            "components": components,
            "exclusion_reasons": [],
        })

    candidates.sort(key=lambda c: (-c["score"], c["package_id"],
                                   c["version"]))
    top_tie = (len(candidates) >= 2
               and candidates[0]["score"] == candidates[1]["score"])
    if top_tie:
        for c in candidates:
            if c["score"] == candidates[0]["score"]:
                c["top_tie"] = True

    return {
        "contract": CONTRACT,
        "generated_at": time.time(),
        "query": q,
        "candidates": candidates,
        "excluded": excluded,
        "counts": {"listed_versions_evaluated": catalog_size,
                   "eligible": len(candidates),
                   "excluded": len(excluded)},
        "top_tie": top_tie,
        "advisory_only": True,
        "purchase_authorized": False,
        "purchase_or_provisioning_executed": False,
    }
