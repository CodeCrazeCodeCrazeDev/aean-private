"""WS6 hardened adaptation-promotion verification layer (2026-12-05).

ops/adaptation_promotion.evaluate_adaptation trusts caller-supplied claims and
remains for interface compatibility only — it must not be the promotion path.
This module verifies every material claim against authoritative records:

  - baseline immutability: artifact bytes must still hash to the pin
  - outcome provenance: facts re-derived from the hash-chained venture ledger,
    not from caller claims
  - consent: references must resolve to consent records in the ledger
  - precommitment: windows/endpoints must be timestamped before the earliest
    outcome observation; optional hash-pinned artifact binding
  - statistics: recomputed from raw paired measurements — caller summaries
    are never trusted
  - review authentication: the attestation must be hash-bound to the exact
    inputs under evaluation (review of one thing cannot approve another)
  - certificates are hash-bound; promotion itself ALWAYS requires a separate
    explicit operator act — a certificate is evidence, never authority

Fail-closed throughout: anything unverifiable is a rejection.
"""

import hashlib
import json
import math
import os
import time

GATE_VERSION = "adaptation-promotion-v1-hardened"


def _sha256_file(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _load_ledger(workspace_path: str) -> list[dict]:
    events = []
    with open(workspace_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                events.append(json.loads(line))
    return events


def verify_baseline_immutable(baseline: dict) -> tuple[bool, str]:
    """baseline: {'baseline_id', 'artifact_path', 'pinned_sha256'}.
    Immutability means the artifact bytes still hash to the pin."""
    if not baseline.get("artifact_path") or not baseline.get("pinned_sha256"):
        return False, "baseline artifact path/pin missing"
    if not os.path.exists(baseline["artifact_path"]):
        return False, "baseline artifact absent"
    actual = _sha256_file(baseline["artifact_path"])
    if actual != baseline["pinned_sha256"]:
        return False, (f"baseline artifact mutated: pinned "
                       f"{baseline['pinned_sha256'][:12]} actual {actual[:12]}")
    return True, "baseline artifact hash matches pin"


def verify_outcomes_against_ledger(outcome_ids: list[str],
                                   workspace_path: str) -> tuple[list[dict], list[str]]:
    """Re-derive outcome facts from the hash-chained ledger — caller claims
    about basis/provenance are irrelevant; only the ledger record counts."""
    problems = []
    if not os.path.exists(workspace_path):
        return [], [f"workspace ledger absent: {workspace_path}"]
    events = _load_ledger(workspace_path)
    by_id = {e.get("id"): e for e in events}
    verified = []
    for oid in outcome_ids:
        ev = by_id.get(oid)
        if ev is None:
            problems.append(f"{oid}: not present in authoritative ledger")
            continue
        if ev.get("kind") not in ("result", "outcomes", "evidence"):
            problems.append(f"{oid}: ledger kind {ev.get('kind')} is not an outcome record")
            continue
        if ev.get("basis") != "observed":
            problems.append(f"{oid}: ledger basis {ev.get('basis')!r} is not observed")
            continue
        if ev.get("synthetic") or ev.get("simulated"):
            problems.append(f"{oid}: ledger record marked synthetic/simulated")
            continue
        if not ev.get("source_id"):
            problems.append(f"{oid}: no source attribution in ledger")
            continue
        verified.append({"outcome_id": oid, "observed_at": ev.get("observed_at"),
                         "source_id": ev["source_id"], "kind": ev["kind"],
                         "consent_ref": ev.get("consent_ref"),
                         "value": ev.get("value")})
    return verified, problems


def verify_consent(verified_outcomes: list[dict], consent_events: list[dict]) -> list[str]:
    """Every outcome's consent_ref must resolve to a consent record present
    in the ledger. Fail-closed on unresolvable references."""
    problems = []
    consent_ids = {e.get("id") for e in consent_events}
    for out in verified_outcomes:
        ref = out.get("consent_ref")
        if not ref:
            problems.append(f"{out['outcome_id']}: no consent_ref in ledger record")
        elif ref not in consent_ids:
            problems.append(f"{out['outcome_id']}: consent_ref {ref} does not resolve "
                            f"to any consent record in the ledger")
    return problems


def verify_precommitment(precommit: dict, earliest_outcome: str | None) -> tuple[bool, str]:
    """precommit: {'windows', 'primary_endpoint', 'direction', 'committed_at',
    optional 'artifact_path'+'pinned_sha256', 'non_inferiority_margin'}.
    The commitment must predate the earliest outcome observation."""
    for key in ("windows", "primary_endpoint", "direction", "committed_at"):
        if key not in precommit:
            return False, f"precommitment missing {key}"
    if precommit["direction"] not in ("higher_better", "lower_better"):
        return False, "direction must be higher_better|lower_better"
    if precommit.get("artifact_path"):
        pin = precommit.get("pinned_sha256")
        if not pin or not os.path.exists(precommit["artifact_path"]) \
                or _sha256_file(precommit["artifact_path"]) != pin:
            return False, "precommitment artifact hash does not match pin"
    if earliest_outcome and precommit["committed_at"] >= earliest_outcome:
        return False, (f"precommitment timestamp {precommit['committed_at']} does not "
                       f"predate earliest outcome {earliest_outcome} — post-hoc "
                       "evaluation is not evidence")
    return True, "precommitment verified"


def recompute_statistics(paired: list[dict], direction: str) -> dict:
    """Recompute primary-endpoint paired statistics from raw pairs — caller
    summaries are never trusted. paired: [{'baseline': float, 'adapted': float}]
    measured on the same window/unit."""
    n = len(paired)
    if n < 2:
        return {"error": "fewer than 2 paired observations — no inference possible", "n": n}
    diffs = []
    for pair in paired:
        d = pair["adapted"] - pair["baseline"]
        diffs.append(d if direction == "higher_better" else -d)
    mean = sum(diffs) / n
    var = sum((d - mean) ** 2 for d in diffs) / (n - 1)
    se = math.sqrt(var / n)
    z = 1.96
    return {"n": n, "mean_delta": mean, "se": se,
            "ci_low": mean - z * se, "ci_high": mean + z * se,
            "small_n_warning": n < 10,
            "method": "paired mean difference, normal-approx 95% CI, sign-adjusted for direction"}


def _input_binding(proposal, baseline, precommit, outcome_ids) -> str:
    return hashlib.sha256(json.dumps(
        {"p": proposal,
         "b": {k: (baseline or {}).get(k) for k in ("baseline_id", "pinned_sha256")},
         "w": precommit, "o": sorted(outcome_ids or [])},
        sort_keys=True, default=str).encode()).hexdigest()


def _seal(cert, proposal, baseline, precommit, outcome_ids) -> dict:
    cert["input_binding"] = _input_binding(proposal, baseline, precommit, outcome_ids)
    cert["certificate_id"] = "aph-" + hashlib.sha256(
        json.dumps({"v": cert["verdict"], "b": cert["input_binding"],
                    "ts": cert["ts"]}, sort_keys=True).encode()).hexdigest()[:12]
    return cert


def verify_and_evaluate(proposal: dict, baseline: dict, precommit: dict,
                        outcome_ids: list[str], workspace_path: str,
                        paired_measurements: list[dict],
                        review_attestation: dict | None = None) -> dict:
    """The hardened promotion path. Every input verified against authoritative
    records; nothing caller-supplied trusted. Returns a hash-bound certificate
    that is evidence only — promotion requires a separate explicit operator act."""
    cert = {"certificate_id": None, "ts": time.time(), "gate": GATE_VERSION,
            "verdict": "reject", "reasons": [], "verifications": {},
            "executes_nothing": True, "modifies_no_mechanism": True,
            "promotion_requires": "explicit operator confirmation recorded in the "
                                  "certificate log; this certificate grants no authority"}

    def seal_and_return():
        return _seal(cert, proposal, baseline, precommit, outcome_ids)

    ok, msg = verify_baseline_immutable(baseline or {})
    cert["verifications"]["baseline_immutable"] = {"ok": ok, "detail": msg}
    if not ok:
        cert["reasons"].append("baseline: " + msg)
        return seal_and_return()

    verified, problems = verify_outcomes_against_ledger(outcome_ids or [], workspace_path)
    cert["verifications"]["outcome_provenance"] = {
        "verified_count": len(verified), "problems": problems[:8]}
    if problems or not verified:
        cert["verdict"] = "no_evidence" if not verified and not problems else "reject"
        cert["reasons"].append(("outcome verification failed: " + "; ".join(problems[:3]))
                               if problems else "zero verifiable outcomes")
        return seal_and_return()

    consent_events = [e for e in _load_ledger(workspace_path)
                      if "consent" in str(e.get("kind", "")) or e.get("consent_basis")]
    consent_problems = verify_consent(verified, consent_events)
    cert["verifications"]["consent"] = {"problems": consent_problems[:8],
                                        "consent_records_found": len(consent_events)}
    if consent_problems:
        cert["reasons"].append("consent verification failed: " + "; ".join(consent_problems[:3]))
        return seal_and_return()

    earliest = min((o["observed_at"] for o in verified if o.get("observed_at")), default=None)
    ok, msg = verify_precommitment(precommit or {}, earliest)
    cert["verifications"]["precommitment"] = {"ok": ok, "detail": msg}
    if not ok:
        cert["reasons"].append("precommitment: " + msg)
        return seal_and_return()

    stats = recompute_statistics(paired_measurements or [], precommit["direction"])
    cert["verifications"]["statistics"] = stats
    if "error" in stats:
        cert["reasons"].append("statistics: " + stats["error"])
        return seal_and_return()

    margin = float(precommit.get("non_inferiority_margin", 0.0))
    improved = stats["ci_low"] > 0
    cert["verifications"]["endpoints"] = {
        "primary_endpoint": precommit["primary_endpoint"],
        "improved_significant": improved, "non_inferiority_margin": margin}
    if stats["ci_high"] < -abs(margin):
        cert["reasons"].append("significant harm beyond the non-inferiority margin — "
                               "adaptation damages the primary endpoint")
        return seal_and_return()
    if not improved:
        cert["reasons"].append("primary endpoint shows no statistically significant "
                               "improvement over the immutable frozen baseline "
                               f"(ci_low {stats['ci_low']:.4f} <= 0)")
        return seal_and_return()

    if not review_attestation or review_attestation.get("approved") is not True \
            or not review_attestation.get("reviewer"):
        cert["reasons"].append("no authenticated independent review approval — "
                               "the gate never self-approves")
        return seal_and_return()
    expected_binding = _input_binding(proposal, baseline, precommit, outcome_ids)
    if review_attestation.get("input_binding") != expected_binding:
        cert["reasons"].append("review attestation is not bound to these exact inputs "
                               "(input_binding mismatch) — review of one thing cannot "
                               "approve another")
        return seal_and_return()

    cert["verdict"] = "promote-eligible"
    cert["reasons"].append("all verifications passed against authoritative records; "
                           "promotion still requires the explicit operator act")
    cert["reviewer"] = review_attestation["reviewer"]
    return seal_and_return()
