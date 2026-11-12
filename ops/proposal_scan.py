"""proposal-scan-v1 — requirement-aware quote proposal scan.

Spec: docs/38_PROPOSAL_SCAN_V1.md. Composes package-search-v1 with the
proposal seam: a customer's stated requirements run through the same
hard gates and scoring as `package_search.search`, eligible packages
become `marketplace_proposal` cards (the shape scan_for_proposals
emits and tick_marketplace files), and packages already holding a
live quote for that customer are suppressed.

Pure function — it files nothing, approves nothing, quotes nothing.
The scan's output is advisory evidence for the operator/agent loop;
`propose_quote` + the approvals queue remain the only filing path.
"""
from __future__ import annotations

import time
from typing import Any, Mapping

from .package_search import search

CONTRACT = "proposal-scan-v1"
_LIVE_QUOTE_STATES = ("issued", "accepted")


def requirement_scan(packages, quotes,
                     requirements: Mapping[str, Any], *,
                     outcome_counts: dict | None = None) -> dict:
    """Scan for quote proposals gated by customer requirements.

    requirements: a package-search-v1 query (terms/metric/max_price/
    currency/excluded_vendors/required_permissions/venture_id) plus
    a mandatory `customer` alias. Returns cards in scan_for_proposals
    shape (kind/priority/title/detail/package_id/package_version/
    customer/proposed_kind) carrying the search score + components so
    downstream ranking has evidence, plus the exclusion reasons.
    """
    customer = requirements.get("customer")
    if not isinstance(customer, str) or not customer.strip():
        raise ValueError("requirements.customer is required")

    query = {k: v for k, v in requirements.items() if k != "customer"}
    rep = search(packages, query, outcome_counts=outcome_counts)

    live = set()
    if quotes is not None:
        for st in _LIVE_QUOTE_STATES:
            for q in quotes.list(st):
                live.add((q["package_id"], q["customer"]))

    cards: list[dict] = []
    skipped_live = 0
    for cand in rep["candidates"]:
        if (cand["package_id"], customer) in live:
            skipped_live += 1
            continue
        cards.append({
            "kind": "marketplace_proposal", "priority": 2,
            "title": f"quote {cand['package_id']} -> {customer}",
            "detail": (
                f"{cand['package_id']} v{cand['version']} matches "
                f"{customer}'s requirements (score {cand['score']}); "
                f"price {cand.get('price')} {cand.get('currency')}"),
            "package_id": cand["package_id"],
            "package_version": cand["version"],
            "customer": customer,
            "proposed_kind": "quote_issue",
            # evidence the cartesian scan cannot offer:
            "score": cand["score"],
            "score_components": cand["components"],
            "requirements_query": dict(query)})

    return {
        "contract": CONTRACT,
        "generated_at": time.time(),
        "customer": customer,
        "requirements": dict(query),
        "cards": cards,
        "excluded": rep["excluded"],
        "counts": {
            "listed_evaluated":
                rep["counts"]["listed_versions_evaluated"],
            "eligible": rep["counts"]["eligible"],
            "proposed": len(cards),
            "skipped_live_quote": skipped_live,
            "excluded": rep["counts"]["excluded"]},
        "top_tie": rep["top_tie"],
        "advisory_only": True,
        "files_nothing": True,
        "authorizes": False,
    }
