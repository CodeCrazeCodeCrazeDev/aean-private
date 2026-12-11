"""Warehouse -> detector-schema adapter (awi-mech-v27).

The funnel detector families consume records with field names
from the funnel ontology: `week`, `demand`, `customers`
(installed base), `exposure` (cumulative spend), `leads`
(weekly spend). Warehouse records carry the same causal
channels under different names — the adapter is the claim
under test: whether cross-ontology transfer is a field
rename (channel-quality-gated, per v23/v24) or fails at the
schema boundary.

    customers <- cum_sales    (installed-base analog)
    exposure  <- cum_ordered  (agent-controlled exposure analog)
    leads     <- ordered      (weekly spend analog)
    week / demand pass through unchanged
"""
from __future__ import annotations


def to_funnel_records(records: list[dict]) -> list[dict]:
    out = []
    for r in records:
        out.append({
            "week": r["week"],
            "demand": r["demand"],
            "customers": r.get("cum_sales", 0.0),
            "exposure": r.get("cum_ordered", 0.0),
            "leads": r.get("ordered", 0.0),
        })
    return out
