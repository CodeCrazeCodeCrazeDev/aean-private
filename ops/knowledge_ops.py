"""Knowledge & evidence mechanics: dependency maps, correction and
deletion propagation, coverage maps, stopping rules, sensitivity,
failure taxonomy, cache invalidation, historical view, cache-invalidation.

Built on the ledger's existing evidence_ids + supersede machinery —
these functions give the 'partial' items working semantics."""

import time
import re


# 22/23/24. dependency map + correction & deletion propagation -----
def dependency_map(proposals: list[dict]) -> dict:
    """conclusion_id -> [evidence_ids] so a correction knows exactly
    which conclusions it invalidates."""
    return {p["id"]: list(p.get("evidence_ids", []))
            for p in proposals}


def propagate_correction(deps: dict, corrected_evidence: str) -> list:
    """Evidence changed -> every conclusion citing it is stale."""
    invalid = {corrected_evidence}
    while True:
        more = {pid for pid, evs in deps.items() if invalid.intersection(evs)} - invalid
        if not more: break
        invalid.update(more)
    return sorted(invalid - {corrected_evidence})


def propagate_deletion(memories: list[dict], deleted_ids: list) -> dict:
    """Deleting an original must delete its derivatives: anything
    whose content_hash or source_id points at the deleted record is
    a derivative, not an independent copy."""
    deleted = set(deleted_ids)
    # Traverse to a fixed point, including chains whose root was already purged.
    while True:
        more = {m['fact_id'] for m in memories if
                m.get('source_id') in deleted or m.get('superseded_by') in deleted
                or deleted.intersection(m.get('evidence_ids', []))
                or deleted.intersection(m.get('depends_on', []))} - deleted
        if not more: break
        deleted.update(more)
    return {"purge": sorted(deleted),
            "kept": [m["fact_id"] for m in memories
                     if m["fact_id"] not in deleted]}


# 18/19. coverage map + research stopping rule ---------------------
def coverage_map(questions: list[dict],
                 evidence_counts: dict) -> dict:
    """Which questions remain unanswered (0 evidence) or thin (<2
    independent sources). Syndicated copies count once."""
    return {
        "unanswered": [q["id"] for q in questions
                       if evidence_counts.get(q["id"], 0) == 0],
        "thin": [q["id"] for q in questions
                 if 0 < evidence_counts.get(q["id"], 0) < 2],
        "covered": [q["id"] for q in questions
                    if evidence_counts.get(q["id"], 0) >= 2]}


def should_stop_research(history: list[dict], patience: int = 2) -> dict:
    """Stop when the last `patience` retrievals produced no NEW
    supporting evidence — more searching is unlikely to change the
    decision."""
    new_hits = [h.get("new_supports", 0) for h in history][-patience:]
    return {"stop": bool(history) and all(v == 0 for v in new_hits)
            and len(new_hits) == patience,
            "reason": "no new supports in last retrievals"}


# 36. sensitivity analysis ------------------------------------------
def sensitivity(recommend_fn, base_case: dict,
                uncertain_fields: list[str],
                pct: float = 0.2) -> dict:
    """Which uncertain input moves the recommendation most: vary each
    field ±pct, rank by |decision-change|. Returns the ranking, not a
    number plucked from thin air."""
    base = recommend_fn(base_case)
    ranked = []
    for f in uncertain_fields:
        v = base_case.get(f)
        if not isinstance(v, (int, float)):
            continue
        hi, lo = dict(base_case), dict(base_case)
        hi[f], lo[f] = v * (1 + pct), v * (1 - pct)
        rh, rl = recommend_fn(hi), recommend_fn(lo)
        change = (rh != base) + (rl != base)
        ranked.append({"field": f, "decision_flips": change})
    ranked.sort(key=lambda r: -r["decision_flips"])
    return {"most_sensitive": ranked[0]["field"] if ranked else None,
            "ranking": ranked}


# 79. failure categorization ---------------------------------------
FAILURE_CLASSES = ("extraction", "reasoning", "tool", "permission",
                   "measurement")

def categorize_failure(err: str) -> str:
    """Classify a failure message into its cause class — an exec path
    error is a tool failure, not a model failure; the categories stay
    separate so fixes route correctly."""
    e = err.lower()
    for cls, keys in (
            ("permission", ("denied", "consent", "unauthorized")),
            ("tool", ("timeout", "error", "unknown_tool",
                      "malformed")),
            ("extraction", ("parse", "unreadable", "unknown",
                            "missing field")),
            ("measurement", ("brier", "calibrat", "metric")),
            ("reasoning", ("contradict", "inconsistent",
                           "no hypothesis"))):
        if any(k in e for k in keys):
            return cls
    return "reasoning"


# 26. historical reconstruction ------------------------------------
def knowledge_at(events: list[dict], ts: float) -> dict:
    """What was known at decision time: all events with created_at <=
    ts. Superseded-later records still appear — they were known then."""
    known = [e for e in events if e.get("created_at", 0) <= ts]
    return {"as_of": ts, "known_events": len(known),
            "kinds": sorted({e["kind"] for e in known})}


# 94. safe cache invalidation --------------------------------------
def invalidate_cache(cache_entries: dict, predicate) -> dict:
    """Discard cached answers when evidence, ownership or permissions
    change — predicate(entry) decides validity; kept set returned."""
    kept = {k: v for k, v in cache_entries.items() if predicate(v)}
    return {"kept": kept,
            "invalidated": len(cache_entries) - len(kept)}


# 16. evidence-support verification ---------------------------------
def supports_claim(passage: str, claim: str,
                   min_overlap: float = 0.4) -> dict:
    """Conservative passage triage, NOT a general entailment verifier.

    Only an exact whole statement establishes textual attribution. Partial
    overlap is a review lead, never verified support or truth. Numbers, roles,
    qualifications and negation must not be erased by a bag-of-words score.
    """
    norm = lambda s: ' '.join(s.casefold().split()).rstrip('.!?')
    ct = set(re.findall(r"[\w']+", claim.casefold()))
    pt = set(re.findall(r"[\w']+", passage.casefold()))
    overlap = len(ct & pt) / max(len(ct), 1)
    neg_marks = {"not", "no", "never", "failed", "denied", "didn't"}
    claim_neg = bool(ct & neg_marks)
    passage_neg = bool(pt & neg_marks)
    contrad = claim_neg != passage_neg
    exact = bool(norm(claim)) and norm(claim) == norm(passage)
    return {"supports": exact,
            "overlap": round(overlap, 3),
            "negation_mismatch": contrad,
            "verification_status": "unverified",
            "scope": "source attribution only; source truth and ownership require separate checks",
            "verdict": ('attributed_statement' if exact else 'does_not_support' if contrad or overlap < min_overlap else 'needs_review')}
