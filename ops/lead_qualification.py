"""lead-qualification-v1 — BANT + MEDDIC scoring over recorded signals.

Adapted from the public methodology of
zubair-trabzada/ai-sales-team-claude (MIT) — the *framework*, not the
code. Every input must be a recorded signal with a source reference
and confidence label; this module performs NO retrieval and asserts
NO facts. Unverifiable dimensions score zero, not guesses — matching
AEAN's rule that an absent signal is missing evidence, not a weak
one.

Signal shape::

    {"dimension": "budget", "strength": "strong|moderate|weak",
     "confidence": "high|medium|low|inferred",
     "source_id": "<evidence/source ref>", "note": "..."}

BANT = Budget + Authority + Need + Timeline (0-100).
MEDDIC = Metrics, Economic Buyer, Decision Criteria, Decision
Process, Identify Pain, Champion — each 0-4 (0 absent, 4 strong).
Confidence weights: high=1.0, medium=0.7, low=0.4, inferred=0.2 —
a low-confidence signal can inform but never carry a dimension.
"""
from __future__ import annotations

PROTOCOL = "lead-qualification-v1"

DIMS_BANT = ("budget", "authority", "need", "timeline")
DIMS_MEDDIC = ("metrics", "economic_buyer", "decision_criteria",
               "decision_process", "identify_pain", "champion")
STRENGTH = {"strong": 25, "moderate": 15, "weak": 5, "absent": 0}
MEDDIC_STRENGTH = {"strong": 4, "moderate": 2, "weak": 1, "absent": 0}
CONFIDENCE_W = {"high": 1.0, "medium": 0.7, "low": 0.4, "inferred": 0.2}


def score(signals: list[dict]) -> dict:
    """Score recorded qualification signals. Pure function."""
    valid_dims = set(DIMS_BANT) | set(DIMS_MEDDIC)
    errors = []
    per_dim: dict[str, list[dict]] = {d: [] for d in valid_dims}
    for i, sig in enumerate(signals):
        dim = sig.get("dimension")
        if dim not in valid_dims:
            errors.append(f"signal {i}: unknown dimension {dim!r}")
            continue
        if sig.get("strength") not in STRENGTH:
            errors.append(f"signal {i}: bad strength {sig.get('strength')!r}")
            continue
        if sig.get("confidence") not in CONFIDENCE_W:
            errors.append(
                f"signal {i}: bad confidence {sig.get('confidence')!r}")
            continue
        if not sig.get("source_id"):
            errors.append(f"signal {i}: missing source_id — "
                          "unsourced signals are not evidence")
            continue
        per_dim[dim].append(sig)

    bant = {}
    for d in DIMS_BANT:
        # strongest weighted signal wins the dimension — corroborating
        # signals add a small bonus capped at the rubric max
        scored = sorted(
            (STRENGTH[s["strength"]] * CONFIDENCE_W[s["confidence"]],
             s) for s in per_dim[d])
        base = scored[-1][0] if scored else 0.0
        bonus = min(5.0, sum(v for v, _ in scored[:-1])) \
            if len(scored) > 1 else 0.0
        bant[d] = {"score": round(min(25.0, base + bonus), 1),
                   "signals": len(per_dim[d]),
                   "best_confidence": scored[-1][1]["confidence"]
                   if scored else None}
    bant_total = round(sum(v["score"] for v in bant.values()), 1)

    meddic = {}
    for d in DIMS_MEDDIC:
        scored = sorted(
            (MEDDIC_STRENGTH[s["strength"]] * CONFIDENCE_W[s["confidence"]],
             s) for s in per_dim[d])
        val = scored[-1][0] if scored else 0.0
        meddic[d] = {"score": round(val, 1), "signals": len(per_dim[d])}
    meddic_total = round(sum(v["score"] for v in meddic.values()), 1)

    grade = ("A" if bant_total >= 75 else "B" if bant_total >= 50
             else "C" if bant_total >= 25 else "D")
    return {
        "protocol_id": PROTOCOL,
        "bant": bant,
        "bant_total": bant_total,
        "bant_grade": grade,
        "meddic": meddic,
        "meddic_total": meddic_total,
        "unsourced_or_invalid_signals": errors,
        "dimensions_covered": sum(
            1 for d in valid_dims if per_dim[d]),
        "mutates": False,
        "basis": "recorded signals only — no retrieval, no invention",
    }
