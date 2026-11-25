"""check_integration_compat — deterministic integration coverage.

Second procurement-domain skill procedure (skill-contract-v1). For
each product in a catalog it reports which customer-required
integrations are present and evidence-verified, which are claimed
but unverified, and which are missing outright. Marketing claims are
data, never proof.

Contract: integration-check-v1. Pure function, no I/O, grants no
authority (``authorizes_purchase`` structural False).
"""

from __future__ import annotations

from typing import Any, Mapping

CONTRACT = "integration-check-v1"


def integration_report(requirements: Mapping,
                       catalog: list[Mapping]) -> dict:
    """Per-product integration coverage vs required_integrations."""
    required = list(requirements.get("required_integrations") or [])
    rows = []
    for p in catalog:
        claimed = set(p.get("integrations") or [])
        verified = bool(p.get("integrations_verified"))
        present = [i for i in required if i in claimed]
        missing = [i for i in required if i not in claimed]
        if not required:
            verdict = "not_applicable"
        elif missing:
            verdict = "missing"
        elif not verified:
            verdict = "unverified"
        else:
            verdict = "verified"
        rows.append({
            "product_id": p.get("product_id"),
            "required": required,
            "present": present,
            "missing": missing,
            "integrations_verified": verified,
            "verdict": verdict,
        })
    return {
        "contract": CONTRACT,
        "required_integrations": required,
        "candidates": rows,
        "fully_compatible": [r["product_id"] for r in rows
                             if r["verdict"] == "verified"],
        "claim_only": [r["product_id"] for r in rows
                       if r["verdict"] == "unverified"],
        "incompatible": [r["product_id"] for r in rows
                         if r["verdict"] == "missing"],
        "authorizes_purchase": False,
    }
