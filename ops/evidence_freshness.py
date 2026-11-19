"""assess_evidence_freshness — deterministic evidence staleness audit.

Third procurement-domain skill procedure (skill-contract-v1). Where
validate_saas_vendor emits product-level verdicts, this reports
per-field evidence health: for every product field carrying an
``evidence`` block (``verified``, ``known_at``, ``source``), the audit
classifies it as fresh/stale/unverified/undated and computes its age
in days against a caller-supplied or requirements-supplied ``as_of``.

Contract: evidence-freshness-v1. Pure function, no I/O, grants no
authority (``authorizes_purchase`` structural False).
"""

from __future__ import annotations

import datetime as _dt
from typing import Any, Mapping

from .vendor_validate import STALE_DAYS

CONTRACT = "evidence-freshness-v1"


def _field_status(item: Any, today: _dt.date,
                  max_age: int) -> dict:
    if not isinstance(item, Mapping):
        return {"status": "no_evidence_block"}
    ev = item.get("evidence")
    if not isinstance(ev, Mapping) or not ev:
        return {"status": "no_evidence_block"}
    verified = bool(ev.get("verified"))
    ka = ev.get("known_at")
    row = {"status": None, "verified": verified,
           "known_at": ka if isinstance(ka, str) else None,
           "source": ev.get("source")}
    if not verified:
        row["status"] = "unverified"
        return row
    if not isinstance(ka, str):
        row["status"] = "verified_undated"
        return row
    try:
        d = _dt.date.fromisoformat(ka[:10])
    except ValueError:
        row["status"] = "verified_undated"
        return row
    age = (today - d).days
    row["age_days"] = age
    row["status"] = ("verified_stale" if age > max_age
                     else "verified_fresh")
    return row


def freshness_report(requirements: Mapping, catalog: list[Mapping],
                     *, as_of: str | None = None) -> dict:
    """Per-product, per-field evidence freshness audit.

    requirements may carry ``as_of`` (ISO date) and
    ``max_evidence_age_days`` (default vendor_validate.STALE_DAYS);
    the explicit ``as_of`` kwarg wins when both are set.
    """
    ref = as_of or requirements.get("as_of")
    today = (_dt.date.fromisoformat(ref[:10]) if isinstance(ref, str)
             else _dt.date.today())
    max_age = int(requirements.get("max_evidence_age_days")
                  or STALE_DAYS)
    products = []
    totals = {"verified_fresh": 0, "verified_stale": 0,
              "unverified": 0, "verified_undated": 0,
              "no_evidence_block": 0}
    for p in catalog:
        fields = {}
        for name, item in (p.items() if isinstance(p, Mapping)
                           else []):
            if name == "product_id" or not isinstance(item, Mapping):
                continue
            s = _field_status(item, today, max_age)
            fields[name] = s
            totals[s["status"]] = totals.get(s["status"], 0) + 1
        stale = [n for n, f in fields.items()
                 if f["status"] in ("verified_stale",
                                    "verified_undated")]
        unver = [n for n, f in fields.items()
                 if f["status"] in ("unverified",
                                    "no_evidence_block")]
        products.append({
            "product_id": p.get("product_id"),
            "fields": fields,
            "stale_fields": stale,
            "unverified_fields": unver,
            "verdict": ("healthy" if not stale and not unver else
                        "decaying" if stale and not unver else
                        "unsupported"),
        })
    return {
        "contract": CONTRACT,
        "as_of": today.isoformat(),
        "max_evidence_age_days": max_age,
        "field_totals": totals,
        "candidates": products,
        "fully_supported": [c["product_id"] for c in products
                            if c["verdict"] == "healthy"],
        "authorizes_purchase": False,
    }
