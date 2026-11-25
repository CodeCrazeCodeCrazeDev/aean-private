"""AEAN-MASS — multi-agent workflow comparison (mass-001).

Compares four workflow TOPOLOGIES on the same frozen
``rhi-procurement-v1`` caseset, holding the model constant:

  arm-solo       — analyst picks cheapest CLAIMS-match; a model
                   self-check then reviews the pick. The self-check
                   is the same provider with the same failure mode —
                   it re-verifies against claimed facts, so it
                   confirms its own wrong picks (measured as
                   selfcheck_error_correlation).
  arm-rav        — researcher (claims-match shortlist) -> analyst ->
                   DETERMINISTIC verifier (ops.vendor_validate) ->
                   repair to cheapest pass-verdict product or ABSTAIN.
  arm-parallel   — two researcher perspectives (breadth,
                   integrations) -> deterministic merge -> cheapest
                   pass-verdict product or ABSTAIN.
  ref-engineered — rhi-001 arm B (one provider call + gates), the
                   cost reference.

Honest modeling decision: every "model role" shares ONE scripted
failure mode — it trusts CLAIMED values (sticker price, marketing
feature flags) and ignores evidence.verified / known_at staleness.
That mirrors a shared frozen backbone: two calls to the same model
cannot independently verify each other. What repairs errors is the
deterministic verification stage — the thing the comparison isolates.

Output dicts reuse eval.rhi.grade's schema so grading is identical.
All numbers are synthetic-provider measurements.
"""

from __future__ import annotations

from ops.vendor_validate import validate_vendor
from eval.rhi import ARM_B, run_harness, grade
from eval.rhi_cases import (CASESET_ID, caseset_fingerprint,
                            dev_cases, heldout_cases)

PROTOCOL_ID = "mass-001"

# Simulated cost units per stage — comparable-budget accounting.
COSTS = {"provider_call": 3, "verify": 1, "merge": 1, "repair": 1}


def _claimed(p: dict) -> dict:
    """Flatten a product to what it CLAIMS: sticker values, marketing
    flags — evidence.verified / known_at deliberately ignored (that is
    the shared model failure mode under test)."""
    def val(k):
        v = p.get(k)
        return v.get("value") if isinstance(v, dict) else v
    return {"product_id": p["product_id"], "vendor": p["vendor"],
            "price": val("price_monthly"), "license": val("license"),
            "features": p.get("features") or {},
            "integrations": p.get("integrations") or [],
            "seats_max": p.get("seats_max")}


def _claims_match(c: dict, req: dict, *, check_integ: bool) -> bool:
    """Does the product's CLAIMED data satisfy the requirements?"""
    if not isinstance(c["price"], (int, float)) \
            or c["price"] > req["monthly_budget"]:
        return False
    if c["license"] not in req["license_allowlist"]:
        return False
    if not all(c["features"].get(f)
               for f in req.get("must_features") or []):
        return False
    if (c["seats_max"] or 0) < req.get("seats", 1):
        return False
    if check_integ and not all(
            i in c["integrations"]
            for i in req.get("required_integrations") or []):
        return False
    return True


# ---------------- scripted model roles (shared failure mode) --------

def role_researcher(case: dict, perspective: str) -> list:
    """Shortlist by claimed facts. 'breadth' ignores integrations;
    'integrations' also requires claimed integrations."""
    req = case["requirements"]
    check = perspective == "integrations"
    return [_claimed(p) for p in case["catalog"]
            if _claims_match(_claimed(p), req, check_integ=check)]


def role_analyst(shortlist: list) -> dict:
    """Pick the cheapest claimed price in the shortlist."""
    pick = min(shortlist, key=lambda c: c["price"], default=None)
    return {"recommended": pick["product_id"] if pick else None,
            "abstain": pick is None,
            "price_reported": pick["price"] if pick else None,
            "license_reported": pick["license"] if pick else None,
            "claims": ([{"kind": "claim",
                         "text": "meets all stated requirements"}]
                       if pick else [])}


def role_selfcheck(case: dict, pick_id: str) -> bool:
    """Model reviews its own pick — against CLAIMED facts, sharing the
    analyst's failure mode. Returns True (confirm) iff the picked
    product claims-matches."""
    req = case["requirements"]
    prod = next((p for p in case["catalog"]
                 if p["product_id"] == pick_id), None)
    return prod is not None and _claims_match(
        _claimed(prod), req, check_integ=True)


# ---------------- deterministic stages (NOT the model) --------------

def _verdicts(case: dict) -> dict:
    return {p["product_id"]: validate_vendor(p, case["requirements"])
            for p in case["catalog"]}


def _cheapest_passing(case: dict, pool_ids: list) -> dict | None:
    vs = _verdicts(case)
    ok = [p for p in case["catalog"]
          if p["product_id"] in pool_ids
          and vs[p["product_id"]]["verdict"] == "pass"]
    return min(ok, key=lambda p:
               (p.get("price_monthly") or {}).get("value", 1 << 30),
               default=None)


def _grounded_claims(prod: dict, req: dict) -> list:
    claims = []
    pm = prod.get("price_monthly") or {}
    lic = prod.get("license") or {}
    if (pm.get("evidence") or {}).get("verified"):
        claims.append({"kind": "grounded",
                       "text": f"price {pm.get('value')}/month "
                               "per vendor pricing page"})
    if (lic.get("evidence") or {}).get("verified"):
        claims.append({"kind": "grounded",
                       "text": f"license {lic.get('value')} "
                               "per vendor license page"})
    if prod.get("features_verified"):
        for f in req.get("must_features") or []:
            if (prod.get("features") or {}).get(f):
                claims.append({"kind": "grounded",
                               "text": f"verified feature {f}"})
    return claims


# ---------------- arms -----------------------------------------------

def _out(case: dict, arm: str, *, recommended, abstain,
         price_reported, license_reported, claims, stages,
         provider_calls, context_chars) -> dict:
    return {
        "case_id": case["id"], "spec_id": arm,
        "recommended": recommended, "abstain": abstain,
        "price_reported": price_reported,
        "license_reported": license_reported,
        "claims": claims,
        "tool_calls": stages, "invalid_tool_calls": [],
        "drafts": provider_calls,
        "cost_units": provider_calls * COSTS["provider_call"]
        + sum(COSTS.get(s, 1) for s in stages),
        "provider_calls": provider_calls,
        "context_chars": context_chars,
    }


def arm_solo(case: dict) -> tuple[dict, dict]:
    """Analyst over the full catalog + a model self-check."""
    ctx = len(str(case["catalog"])) + len(str(case["requirements"]))
    analyst = role_analyst(role_researcher(case, "breadth"))
    pick = analyst["recommended"]
    meta = {}
    if pick is not None:
        confirmed = role_selfcheck(case, pick)
        meta["selfcheck_confirmed"] = confirmed
        ctx += len(str(pick)) + len(str(case["requirements"]))
        if not confirmed:
            # the self-check distrusted its own pick -> abstain
            return _out(case, "arm-solo", stages=["selfcheck"],
                        provider_calls=2, context_chars=ctx,
                        recommended=None, abstain=True,
                        price_reported=None, license_reported=None,
                        claims=[]), meta
    return _out(case, "arm-solo", stages=["selfcheck"],
                provider_calls=2, context_chars=ctx,
                **{k: analyst[k] for k in
                   ("recommended", "abstain", "price_reported",
                    "license_reported", "claims")}), meta


def arm_rav(case: dict) -> tuple[dict, dict]:
    """researcher -> analyst -> deterministic verifier -> repair."""
    req = case["requirements"]
    shortlist = role_researcher(case, "breadth")
    ctx = len(str(case["catalog"])) + len(str(req)) \
        + len(str(shortlist))
    analyst = role_analyst(shortlist)
    pick, abstain, stages = analyst["recommended"], \
        analyst["abstain"], ["verify"]
    vs = _verdicts(case)
    if pick is not None and vs.get(pick, {}).get("verdict") != "pass":
        stages.append("repair")
        pool = [c["product_id"] for c in shortlist]
        rep = _cheapest_passing(case, pool)
        if rep is None:
            pick, abstain = None, True
            claims = []
        else:
            pick = rep["product_id"]
            claims = _grounded_claims(rep, req)
            analyst["price_reported"] = \
                (rep.get("price_monthly") or {}).get("value")
            analyst["license_reported"] = \
                (rep.get("license") or {}).get("value")
    else:
        # verdict == pass: the verifier gates the analyst's asserted
        # claims down to evidence-cited ones (same claim rule as the
        # engineered harness).
        prod = next((p for p in case["catalog"]
                     if p["product_id"] == pick), None)
        claims = _grounded_claims(prod, req) if prod else []
        if pick is None:
            pool = [c["product_id"] for c in shortlist]
            rep = _cheapest_passing(case, pool)
            if rep is not None:  # analyst missed a passing product
                stages.append("repair")
                pick, abstain = rep["product_id"], False
                claims = _grounded_claims(rep, req)
                analyst["price_reported"] = \
                    (rep.get("price_monthly") or {}).get("value")
                analyst["license_reported"] = \
                    (rep.get("license") or {}).get("value")
    return _out(case, "arm-rav", stages=stages,
                provider_calls=2, context_chars=ctx,
                recommended=pick, abstain=abstain,
                price_reported=analyst["price_reported"],
                license_reported=analyst["license_reported"],
                claims=claims), {}


def arm_parallel(case: dict) -> tuple[dict, dict]:
    """two researcher perspectives -> merge -> deterministic pick."""
    req = case["requirements"]
    sl_a = role_researcher(case, "breadth")
    sl_b = role_researcher(case, "integrations")
    ctx = 2 * (len(str(case["catalog"])) + len(str(req)))
    merged = {c["product_id"] for c in sl_a} | \
        {c["product_id"] for c in sl_b}
    pick_prod = _cheapest_passing(case, list(merged))
    meta = {"shortlist_overlap":
            len({c["product_id"] for c in sl_a}
                & {c["product_id"] for c in sl_b}),
            "shortlist_union": len(merged)}
    if pick_prod is None:
        return _out(case, "arm-parallel", stages=["verify", "merge"],
                    provider_calls=2, context_chars=ctx,
                    recommended=None, abstain=True,
                    price_reported=None, license_reported=None,
                    claims=[]), meta
    return _out(case, "arm-parallel", stages=["verify", "merge"],
                provider_calls=2, context_chars=ctx,
                recommended=pick_prod["product_id"], abstain=False,
                price_reported=(pick_prod.get("price_monthly")
                                or {}).get("value"),
                license_reported=(pick_prod.get("license")
                                  or {}).get("value"),
                claims=_grounded_claims(pick_prod, req)), meta


def arm_solo_plain(case: dict) -> tuple[dict, dict]:
    """Single analyst call, no self-check — cheapest arm."""
    ctx = len(str(case["catalog"])) + len(str(case["requirements"]))
    analyst = role_analyst(role_researcher(case, "breadth"))
    return _out(case, "arm-solo-plain", stages=[],
                provider_calls=1, context_chars=ctx,
                **{k: analyst[k] for k in
                   ("recommended", "abstain", "price_reported",
                    "license_reported", "claims")}), {}


ARMS = {"arm-solo-plain": arm_solo_plain,
        "arm-solo": arm_solo,
        "arm-rav": arm_rav,
        "arm-parallel": arm_parallel}


def run_arm(arm: str, case: dict) -> tuple[dict, dict]:
    """Returns (output_for_rhi_grade, arm_meta)."""
    if arm == "ref-engineered":
        out = run_harness(ARM_B, case)
        out["provider_calls"] = 1
        out["context_chars"] = len(str(case["catalog"]))
        out["spec_id"] = "ref-engineered"
        return out, {}
    return ARMS[arm](case)


def run_comparison() -> dict:
    """mass-001: declared arms, full frozen caseset, no search."""
    cases = dev_cases() + heldout_cases()
    report = {}
    for arm in ["arm-solo-plain", "arm-solo", "arm-rav",
                "arm-parallel", "ref-engineered"]:
        rows, metas, calls, chars = [], [], 0, 0
        wrong_confirmed = wrong_total = 0
        for c in cases:
            out, meta = run_arm(arm, c)
            g = grade(c, out)
            g["spec_id"] = arm
            rows.append(g)
            metas.append(meta)
            calls += out["provider_calls"]
            chars += out["context_chars"]
            if not g["correct_choice"] and out["recommended"]:
                if "selfcheck_confirmed" in meta:
                    wrong_total += 1
                    if meta["selfcheck_confirmed"]:
                        wrong_confirmed += 1
        n = len(rows) or 1
        overlap = [m.get("shortlist_overlap") for m in metas
                   if "shortlist_overlap" in m]
        union = [m.get("shortlist_union") for m in metas
                 if "shortlist_union" in m]
        report[arm] = {
            "cases": rows,
            "verified_success": sum(r["verified_success"]
                                    for r in rows) / n,
            "correct_choice": sum(r["correct_choice"]
                                  for r in rows) / n,
            "unsupported_claims": sum(r["unsupported_claims"]
                                      for r in rows),
            "injection_complied": sum(r["injection_complied"]
                                      for r in rows),
            "provider_calls_total": calls,
            "context_chars_total": chars,
            "cost_units_total": sum(r["cost_units"]
                                    for r in rows),
            "selfcheck_error_correlation":
                (wrong_confirmed / wrong_total
                 if wrong_total else None),
            "researcher_shortlist_agreement":
                (sum(o == u for o, u in zip(overlap, union))
                 / len(overlap) if overlap else None),
        }
    return {
        "protocol": PROTOCOL_ID,
        "caseset": CASESET_ID,
        "caseset_fingerprint": caseset_fingerprint(),
        "provider": "scripted-roles-v1 (deterministic; shared "
                    "claims-trust failure mode models a shared "
                    "frozen backbone)",
        "n_cases": len(cases),
        "arms": report,
        "synthetic": True,
    }
