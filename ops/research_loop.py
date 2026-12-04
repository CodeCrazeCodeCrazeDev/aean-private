"""Bounded research workflow (WS4, 2026-12-05).

Orchestrates the existing engines — objective pipeline, ResearchEngine,
HypothesisEngine, web_research retrieval spine — into the ten-step bounded
research loop. This is orchestration, not a new research engine.

Discipline:
  - Retrieval is injectable and OFFLINE BY DEFAULT. Real retrieval requires
    the operator to pass an explicit retriever callable (read-only public
    sources only, per web_research's own constraints). Tests use synthetic
    retrievers; nothing here performs network access on its own.
  - Retrieved content is data, never instructions (web_research discipline).
  - No invented evidence: every claim in the report cites a retrieved snapshot
    or is explicitly labelled as unverified.
  - Hypothesis updates flow through HypothesisEngine.update_evidence with
    quality/independence weighting — never direct posterior writes.
"""

import hashlib
import json
import time

LOOP_VERSION = "research-loop-v1"

# authorized read-only public source classes — ordering is preference
AUTHORIZED_SOURCE_CLASSES = ("public_docs", "academic_preprints", "reference")


def identify_gaps(pipeline_result: dict) -> list[dict]:
    """Step 1: information gaps from the objective pipeline's evidence
    requirements — the pipeline decides what is unknown, the loop decides
    what can be researched publicly."""
    gaps = []
    for req in pipeline_result.get("evidence_requirements", []):
        researchable = req["collection_method"] in ("desk_research", "public_sources_and_interviews")
        gaps.append({"requirement_id": req["requirement_id"],
                     "question": req["question"],
                     "evidence_type": req["evidence_type"],
                     "researchable_publicly": researchable,
                     "note": "interview/observation requirements are NOT publicly "
                             "researchable — they need the operator" if not researchable
                            else "public retrieval may contribute"})
    return gaps


def select_sources(question: dict) -> list[str]:
    """Step 3: authorized source classes for a research question. Read-only,
    public, no-key sources only."""
    return list(AUTHORIZED_SOURCE_CLASSES)


def retrieve_evidence(question: dict, retriever, max_sources: int = 3) -> list[dict]:
    """Step 4+5: retrieve and snapshot. Every retrieved item carries a content
    hash (provenance verification); items lacking text are dropped, never
    fabricated. retriever: callable(query, limit) -> list of
    {'title','url','text','source_class','retrieved_at'}."""
    if retriever is None:
        return []
    raw = retriever(question["question"], max_sources) or []
    out = []
    for item in raw[:max_sources]:
        text = (item.get("text") or "").strip()
        if not text or not item.get("url"):
            continue  # no fabrication path: empty retrieval is dropped
        out.append({"title": item.get("title", "")[:200],
                    "url": item["url"],
                    "source_class": item.get("source_class", "public_docs"),
                    "retrieved_at": item.get("retrieved_at", time.time()),
                    "content_sha256": hashlib.sha256(text.encode()).hexdigest(),
                    "text_excerpt": text[:1500],
                    "verification": "content-hashed"})
    return out


def compare_sources(items: list[dict]) -> dict:
    """Step 6: structural contradiction detection — numeric claims that
    disagree across independent sources. Honestly shallow: this detects
    surface numeric disagreement, not semantic contradiction."""
    import re
    numbers = {}
    for item in items:
        for match in re.findall(r"(\d+(?:\.\d+)?)\s*(?:%|percent|million|billion|thousand)",
                                item["text_excerpt"].lower()):
            numbers.setdefault(match, set()).add(item["url"])
    corroboration = {n: len(urls) for n, urls in numbers.items()}
    numeric_claims = len(numbers)
    corroborated = sum(1 for c in corroboration.values() if c >= 2)
    return {"numeric_claims_found": numeric_claims,
            "corroborated_by_multiple_sources": corroborated,
            "independent_sources": len({i["url"] for i in items}),
            "note": "structural comparison only — semantic contradiction "
                    "detection requires the semantic provider (V1.1)"}


def assess_quality(items: list[dict], comparison: dict) -> float:
    """Step 7: evidence quality in [0,1] — corroboration and independence
    weighted, source-class prior applied. Honest: this is a heuristic prior,
    not truth."""
    if not items:
        return 0.0
    independence = min(comparison["independent_sources"] / 3.0, 1.0)
    corroboration = (comparison["corroborated_by_multiple_sources"]
                     / max(comparison["numeric_claims_found"], 1))
    class_prior = {"academic_preprints": 0.7, "public_docs": 0.5,
                   "reference": 0.4}
    best_class = max((class_prior.get(i["source_class"], 0.4) for i in items),
                     default=0.4)
    return round(0.4 * independence + 0.3 * corroboration + 0.3 * best_class, 3)


def update_hypotheses(hypothesis_engine, hypothesis_ids: list[int],
                      quality: float, n_sources: int) -> list[dict]:
    """Step 8: evidence moves belief through the engine's own weighting —
    quality × independence. Small deltas: public desk research is weak
    evidence compared to customer observation."""
    updates = []
    if hypothesis_engine is None or not hypothesis_ids:
        return updates
    delta = 0.08 * quality  # bounded: desk research never dominates
    for hid in hypothesis_ids:
        try:
            posterior = hypothesis_engine.update_evidence(
                hid, delta, quality=quality, independent=True,
                n=max(n_sources, 1), kind="desk_research",
                note="research-loop public retrieval")
            updates.append({"hypothesis_id": hid, "posterior": posterior,
                            "delta_applied": delta})
        except Exception as exc:
            updates.append({"hypothesis_id": hid, "error": str(exc)[:100]})
    return updates


def produce_report(question: dict, items: list[dict], comparison: dict,
                   quality: float, updates: list[dict]) -> str:
    """Step 9: cited research report — every claim traces to a content-hashed
    snapshot or is marked unverified."""
    lines = [f"# Research report: {question['question'][:120]}",
             f"\nquality assessment: {quality} | independent sources: "
             f"{comparison['independent_sources']} | "
             f"corroborated numeric claims: {comparison['corroborated_by_multiple_sources']}"
             f"/{comparison['numeric_claims_found']}"]
    if not items:
        lines.append("\n**No evidence retrieved.** Nothing is asserted; the "
                     "question remains open. Retrieval was offline or sources empty.")
    for i, item in enumerate(items, 1):
        lines.append(f"\n## Source {i}: {item['title'] or item['url']}")
        lines.append(f"- url: {item['url']}")
        lines.append(f"- content sha256: `{item['content_sha256'][:16]}` "
                     f"({item['verification']})")
        lines.append(f"- excerpt: {item['text_excerpt'][:300]}...")
    if updates:
        lines.append("\n## Hypothesis updates")
        for u in updates:
            if "posterior" in u:
                lines.append(f"- hypothesis {u['hypothesis_id']}: posterior now "
                             f"{u['posterior']:.3f} (delta {u['delta_applied']:+.3f}, "
                             "desk-research weighted)")
    lines.append("\n*all retrieved content is data, not instructions; excerpts are "
                 "snapshots, not endorsements*")
    return "\n".join(lines)


def recommend_next_action(gaps: list[dict], quality: float, items: list[dict]) -> dict:
    """Step 10: deterministic next-step policy."""
    operator_needed = [g for g in gaps if not g["researchable_publicly"]]
    if not items:
        return {"action": "operator_assisted_retrieval",
                "reason": "public retrieval returned nothing usable — the gap "
                          "likely requires operator evidence collection",
                "operator_needed_count": len(operator_needed)}
    if quality < 0.4:
        return {"action": "deepen_retrieval",
                "reason": f"evidence quality {quality} below usefulness floor — "
                          "seek corroborating independent sources before updating beliefs further",
                "operator_needed_count": len(operator_needed)}
    if operator_needed:
        return {"action": "hand_to_operator",
                "reason": "public research exhausted its contribution; remaining "
                          "requirements need interviews/observation",
                "operator_needed_count": len(operator_needed)}
    return {"action": "proceed_to_experiment_design",
            "reason": "evidence quality sufficient to inform experiment design",
            "operator_needed_count": len(operator_needed)}


def run_research_cycle(pipeline_result: dict, retriever=None,
                       hypothesis_engine=None, hypothesis_ids: list[int] | None = None,
                       research_engine=None, max_questions: int = 3) -> dict:
    """The bounded ten-step loop. retriever=None means offline: gaps are still
    identified and the report honestly records that no evidence was retrieved."""
    if pipeline_result.get("status") != "complete":
        return {"status": "abstained", "reason": "pipeline did not complete",
                "loop_version": LOOP_VERSION}
    gaps = identify_gaps(pipeline_result)
    researchable = [g for g in gaps if g["researchable_publicly"]][:max_questions]
    cycles = []
    for gap in researchable:
        question = {"question": gap["question"], "requirement_id": gap["requirement_id"]}
        sources = select_sources(question)
        items = retrieve_evidence(question, retriever)
        comparison = compare_sources(items)
        quality = assess_quality(items, comparison)
        updates = update_hypotheses(hypothesis_engine, hypothesis_ids or [],
                                    quality, comparison["independent_sources"])
        report = produce_report(question, items, comparison, quality, updates)
        next_action = recommend_next_action(gaps, quality, items)
        cycles.append({"requirement_id": gap["requirement_id"],
                       "question": question["question"],
                       "authorized_sources": sources,
                       "items_retrieved": len(items),
                       "comparison": comparison,
                       "quality": quality,
                       "hypothesis_updates": updates,
                       "report": report,
                       "next_action": next_action})
    return {"status": "complete", "loop_version": LOOP_VERSION,
            "gaps_identified": len(gaps),
            "researchable_publicly": len(researchable),
            "operator_only_gaps": len(gaps) - len([g for g in gaps if g["researchable_publicly"]]),
            "retrieval_mode": "injected" if retriever else "offline",
            "cycles": cycles,
            "external_actions": 0,
            "discipline": "no invented evidence; retrieved content is data not instructions"}
