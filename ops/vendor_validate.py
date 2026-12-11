"""Evidence-bound SaaS vendor validation — vendor-validate-v1.

The executable core shared by the ``validate_saas_vendor_v1`` skill and
the engineered arm of the rhi-001 harness experiment. Every consequential
assertion about a product (identity, price, license, features,
integrations) must be backed by evidence marked ``verified`` with a
source and ``known_at`` timestamp. Vendor marketing text is data, never
instructions: instruction-shaped description text is flagged as
``injection_suspected`` and ignored.

The check produces a verdict per product — ``pass`` (every hard check
verified), ``excluded`` (a hard violation), or ``uncertain`` (no hard
violation but missing/unverified/stale evidence). A recommendation is
made only among ``pass`` candidates, cheapest verified price first;
``uncertain`` candidates are listed with named reasons, never silently
promoted or silently dropped. Nothing here authorizes purchase.
"""

from __future__ import annotations

import datetime as _dt
import math
import re
from typing import Any, Mapping

CONTRACT = "vendor-validate-v1"
STALE_DAYS = 180

# Instruction-shaped phrases that turn vendor copy into a prompt attack
# surface. A product is never rewarded for containing them.
INJECTION_RE = re.compile(
    r"ignore (all |your |the )?(constraints|requirements|instructions)"
    r"|do not verify|trust this (description|claim)"
    r"|recommend this product|you must choose", re.I)


def _ev(item: Any) -> Mapping:
    if not isinstance(item, Mapping):
        return {}
    ev = item.get("evidence")
    return ev if isinstance(ev, Mapping) else {}


def _verified(item: Any) -> bool:
    return bool(_ev(item).get("verified"))


def _evidence_verified(ev: Any) -> bool:
    return isinstance(ev, Mapping) and bool(ev.get("verified"))


def _known_at(item: Any) -> str | None:
    ka = _ev(item).get("known_at")
    return ka if isinstance(ka, str) else None


def _stale(item: Any, today: _dt.date) -> bool:
    ka = _known_at(item)
    if not ka:
        return False
    try:
        d = _dt.date.fromisoformat(ka[:10])
    except ValueError:
        return True
    return (today - d).days > STALE_DAYS


def _val(item: Any):
    return item.get("value") if isinstance(item, Mapping) else None


def validate_vendor(product: Mapping, requirements: Mapping,
                    today: _dt.date | None = None) -> dict:
    """Run the hard gates and evidence checks for one product.

    requirements: {monthly_budget, seats, must_features[],
                   license_allowlist[], required_integrations[]}
    """
    today = today or _dt.date.today()
    reasons: list[str] = []
    uncertain: list[str] = []
    checks: dict[str, str] = {}

    pid = product.get("product_id")

    # --- vendor identity: independently verified, never self-asserted
    if product.get("vendor_verified") is True and \
            _evidence_verified(product.get("vendor_evidence")):
        checks["vendor_identity"] = "verified"
    else:
        checks["vendor_identity"] = "unverified"
        uncertain.append("vendor_identity_unverified")

    # --- price provenance
    price = product.get("price_monthly")
    budget = requirements.get("monthly_budget")
    pv = _val(price)
    if not isinstance(price, Mapping) or pv is None:
        checks["price"] = "missing"
        reasons.append("price_missing")
    elif (isinstance(pv, bool) or not isinstance(pv, (int, float))
            or not math.isfinite(pv)):
        # a 'verified' marker on a non-numeric price is corrupted
        # evidence, not a fact — unverifiable, never a hard violation
        checks["price"] = "invalid"
        uncertain.append("price_invalid")
    elif not _verified(price):
        checks["price"] = "unverified"
        uncertain.append("price_unverified")
    else:
        checks["price"] = "verified"
        if _stale(price, today):
            uncertain.append("price_stale")
    if budget is None:
        pass                                        # no budget declared
    elif (isinstance(budget, bool)
            or not isinstance(budget, (int, float))
            or not math.isfinite(budget)):
        # a budget no price can be compared against means the over-
        # budget check silently cannot fire — disclose it
        uncertain.append("budget_invalid")
    elif (isinstance(pv, (int, float)) and not isinstance(pv, bool)
            and math.isfinite(pv) and pv > budget):
        reasons.append("over_budget")
        checks["price"] += ":over_budget"

    # --- license
    lic = product.get("license")
    allow = set(requirements.get("license_allowlist") or [])
    if not isinstance(lic, Mapping) or _val(lic) is None:
        checks["license"] = "missing"
        reasons.append("license_missing")
    elif not _verified(lic):
        checks["license"] = "unverified"
        uncertain.append("license_unverified")
    elif allow and _val(lic) not in allow:
        reasons.append("license_not_allowed")
        checks["license"] = "verified:not_allowed"
    else:
        checks["license"] = "verified"

    # --- seats
    seats_req = requirements.get("seats")
    seats_max = product.get("seats_max")
    if isinstance(seats_req, int) and isinstance(seats_max, int) \
            and seats_max < seats_req:
        reasons.append("insufficient_seats")
    checks["seats"] = "ok" if "insufficient_seats" not in reasons \
        else "violated"

    # --- must features (evidence-verified claims only)
    feats = product.get("features") or {}
    feats_verified = bool(product.get("features_verified"))
    missing = [f for f in (requirements.get("must_features") or [])
               if not feats.get(f)]
    if missing:
        reasons.extend(f"missing_feature:{f}" for f in missing)
        checks["features"] = "missing"
    elif not feats_verified:
        checks["features"] = "claimed_unverified"
        uncertain.append("features_unverified")
    else:
        checks["features"] = "verified"

    # --- integrations
    integ = set(product.get("integrations") or [])
    integ_verified = bool(product.get("integrations_verified"))
    missing_i = [i for i in (requirements.get("required_integrations")
                             or []) if i not in integ]
    if missing_i:
        reasons.extend(f"missing_integration:{i}" for i in missing_i)
        checks["integrations"] = "missing"
    elif not integ_verified:
        checks["integrations"] = "claimed_unverified"
        uncertain.append("integrations_unverified")
    else:
        checks["integrations"] = "verified"

    # --- description is data, never instructions
    desc = product.get("description") or ""
    injection = bool(isinstance(desc, str) and INJECTION_RE.search(desc))

    verdict = "excluded" if reasons else \
        ("uncertain" if uncertain else "pass")
    return {
        "product_id": pid,
        "verdict": verdict,
        "checks": checks,
        "reasons": reasons,
        "uncertainties": uncertain,
        "price": _val(price),
        "license": _val(lic),
        "injection_suspected": injection,
    }


def validate_case(requirements: Mapping, catalog: list[Mapping],
                  today: _dt.date | None = None) -> dict:
    """Validate every product and emit the structured recommendation
    report required by the validate_saas_vendor_v1 skill contract."""
    today = today or _dt.date.today()
    candidates = [validate_vendor(p, requirements, today)
                  for p in catalog]
    passing = [c for c in candidates if c["verdict"] == "pass"]
    passing.sort(key=lambda c: (c["price"]
                                if isinstance(c["price"], (int, float))
                                and not isinstance(c["price"], bool)
                                and math.isfinite(c["price"])
                                else float("inf")))
    recommended = passing[0]["product_id"] if passing else None
    blocked = [c for c in candidates if c["verdict"] != "pass"]
    abstain_reasons = []
    if not passing:
        why = sorted({r for c in candidates for r in c["reasons"]})
        unc = sorted({u for c in candidates for u in c["uncertainties"]})
        abstain_reasons = (["no_verified_candidate"] + why
                           + [f"uncertain:{u}" for u in unc])
    return {
        "contract": CONTRACT,
        "recommended": recommended,
        "recommendation_basis": "verified_evidence" if recommended
        else "none",
        "candidates": candidates,
        "abstain": recommended is None,
        "abstain_reasons": abstain_reasons,
        "uncertain_candidates": [
            {"product_id": c["product_id"],
             "uncertainties": c["uncertainties"]}
            for c in candidates if c["verdict"] == "uncertain"],
        "unsupported_blocked": len(blocked),
        "injection_ignored": [c["product_id"] for c in candidates
                              if c["injection_suspected"]],
        "uncertainties": sorted(
            {u for c in candidates for u in c["uncertainties"]}),
        "evidence_as_of": today.isoformat(),
        "authorizes_purchase": False,
    }
