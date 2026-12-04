"""Adaptation-promotion gate (V1.4): evaluates whether an adapted statistical
or rules-based decision mechanism may be promoted over its frozen baseline.

Modeled on ops/neural_promotion.py — fail-closed by construction. The decisive
difference from the neural gate: the evidence must be GENUINE. Synthetic,
simulated, or unlabelled outcomes are never eligible regardless of measured
improvement, because training/promoting on simulation-as-if-real is the exact
failure class the operating rules forbid. In the current world (zero genuine
authorized outcomes) every evaluation correctly returns no_evidence/reject.

Promotion requirements — ALL mandatory:
  1. frozen baseline reference declared and identifiable
  2. precommitted comparison windows (declared before outcomes observed)
  3. paired per-window results with improvement delta AND uncertainty interval
  4. every outcome record: basis=observed, non-synthetic, attributed source,
     consent reference present
  5. independent review approval — the gate never self-approves; an approval
     attestation must be supplied externally

The gate issues certificates only; it executes nothing and modifies no
operating mechanism.
"""

import hashlib
import json
import time

GATE_VERSION = "adaptation-promotion-v1"


def evaluate_adaptation(proposal: dict, comparison: dict,
                        outcome_evidence: list[dict],
                        review_attestation: dict | None = None) -> dict:
    """proposal: {'adaptation_id', 'mechanism', 'frozen_baseline_id'}
       comparison: {'precommitted_windows': [...], 'windows': {win: {
           'baseline': {'metric': float}, 'adapted': {'metric': float},
           'delta': float, 'ci_low': float, 'ci_high': float}},
           'windows_precommitted': bool}
       outcome_evidence: list of {'outcome_id', 'basis', 'synthetic',
           'source_id', 'consent_ref', 'observed_at'}
       review_attestation: {'reviewer', 'approved', 'scope'} or None
    """
    cert = {"certificate_id": "ap-" + hashlib.sha256(
        json.dumps({"p": proposal, "c": comparison},
                   sort_keys=True, default=str).encode()).hexdigest()[:12],
        "ts": time.time(), "gate": GATE_VERSION,
        "verdict": "reject", "reasons": [],
        "executes_nothing": True, "modifies_no_mechanism": True}

    if not isinstance(proposal, dict) or not proposal.get("adaptation_id"):
        cert["reasons"].append("proposal missing adaptation_id")
        return cert
    if not proposal.get("frozen_baseline_id"):
        cert["reasons"].append("no frozen baseline reference — improvement is "
                               "undefined without the precommitted comparator")
        return cert
    if proposal.get("mechanism") not in (
            "recalibrated_forecast", "updated_rule", "updated_prior",
            "recalibrated_uncertainty"):
        cert["reasons"].append("mechanism must be a declared adaptation class "
                               "(recalibrated_forecast|updated_rule|updated_prior|"
                               "recalibrated_uncertainty)")
        return cert

    # --- evidence genuineness: the fail-closed core ---
    if not outcome_evidence:
        cert["verdict"] = "no_evidence"
        cert["reasons"].append("zero outcome records supplied — no genuine "
                               "authorized outcomes exist to learn from")
        return cert
    bad = []
    for rec in outcome_evidence:
        if rec.get("synthetic") or rec.get("basis") != "observed":
            bad.append((rec.get("outcome_id"), "synthetic-or-not-observed"))
        elif not rec.get("source_id"):
            bad.append((rec.get("outcome_id"), "unattributed-source"))
        elif not rec.get("consent_ref"):
            bad.append((rec.get("outcome_id"), "no-consent-reference"))
    if bad:
        cert["verdict"] = "reject"
        cert["reasons"].append(
            f"{len(bad)} outcome records ineligible (synthetic, unobserved, "
            f"unattributed, or unconsented): {bad[:5]}")
        return cert

    # --- comparison integrity ---
    if not comparison.get("windows_precommitted"):
        cert["reasons"].append("comparison windows not precommitted — "
                               "post-hoc window selection is not evidence")
        return cert
    windows = comparison.get("windows") or {}
    pre = comparison.get("precommitted_windows") or []
    missing = [w for w in pre if w not in windows]
    if not pre:
        cert["reasons"].append("no precommitted windows declared")
        return cert
    if missing:
        cert["reasons"].append(f"precommitted windows missing results: {missing}")
        return cert
    improved_any, harmed_any = False, False
    per_window = {}
    for w in pre:
        wr = windows[w]
        delta, lo = wr.get("delta"), wr.get("ci_low")
        hi = wr.get("ci_high")
        if delta is None or lo is None or hi is None:
            cert["reasons"].append(f"window {w}: delta/uncertainty interval missing")
            return cert
        per_window[w] = {"delta": delta, "ci_low": ci_low_of(wr), "ci_high": hi,
                         "baseline_metric": (wr.get("baseline") or {}).get("metric"),
                         "adapted_metric": (wr.get("adapted") or {}).get("metric")}
        if lo > 0:
            improved_any = True
        if hi < 0:
            harmed_any = True
    cert["per_window"] = per_window
    if harmed_any:
        cert["reasons"].append("at least one precommitted window shows significant "
                               "harm — adaptation damages performance")
        return cert
    if not improved_any:
        cert["reasons"].append("no precommitted window shows statistically "
                               "significant improvement (ci_low > 0) over the "
                               "frozen baseline")
        return cert

    # --- independent review: never self-approved ---
    if not review_attestation or review_attestation.get("approved") is not True:
        cert["reasons"].append("no independent review approval attestation — "
                               "the gate never self-approves")
        return cert
    if not review_attestation.get("reviewer"):
        cert["reasons"].append("review attestation missing reviewer identity")
        return cert

    cert["verdict"] = "promote"
    cert["reasons"].append("all requirements met: genuine outcomes, precommitted "
                           "significant improvement, no harm, independent approval")
    cert["reviewer"] = review_attestation["reviewer"]
    return cert


def ci_low_of(window_result: dict) -> float:
    return window_result.get("ci_low")
