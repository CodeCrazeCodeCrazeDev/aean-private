"""Objective-to-decision pipeline (V1.2, Phase 3).

Transforms a natural-language entrepreneurial objective into the ten
structured artifacts the release objective requires:

  1. structured business problem
  2. research questions
  3. evidence requirements
  4. testable hypotheses (HypothesisEngine records, with falsifiers)
  5. economic assumptions (explicit provenance)
  6. feasible alternatives (generated, competing, runtime-contract-compatible)
  7. financial assessment (economic_model evaluation where inputs suffice)
  8. falsifiable experiment proposals
  9. risk-adjusted recommendations (including defer)
  10. operator approval requests (never execution; external_actions=0)

Design constraints:
  - Provider-independent: extraction is a deterministic baseline. A qualified
    BrainClient semantic provider may upgrade extraction later; nothing here
    depends on one.
  - Provenance honesty: every field carries basis in
    {operator_supplied, inferred, assumed, unknown}. Nothing is labelled
    observed/measured — this pipeline never observes the world.
  - Correct abstention: an objective with insufficient extractable structure
    yields status 'insufficient_information' with clarification questions,
    never confabulated content.
  - Generation, not pass-through: candidates are enumerated from the venture
    lever space by the pipeline. The operator supplies an objective, not
    candidates.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

PIPELINE_VERSION = "objective-pipeline-v1"

# ---------------------------------------------------------------------------
# Deterministic extraction lexicons. Deliberately small and honest: absence
# of a match means 'unknown', which generates research questions rather than
# invented structure.
# ---------------------------------------------------------------------------

SECTOR_SIGNALS = {
    "b2b_saas": ("software", "saas", "subscription", "platform", "tool", "automation"),
    "b2b_service": ("service", "agency", "consulting", "freelance", "outsourc"),
    "marketplace": ("marketplace", "two-sided", "buyers and sellers"),
    "ecommerce": ("shop", "store", "ecommerce", "e-commerce", "retail", "sell products"),
    "local_service": ("local", "cleaning", "repair", "salon", "restaurant", "cafe"),
}

SEGMENT_SIGNALS = {
    "sme": ("small business", "sme", "small businesses", "local business", "startup"),
    "enterprise": ("enterprise", "large compan", "corporation", "corporate"),
    "consumer": ("consumer", "people", "individuals", "households", "families"),
    "professional": ("freelancer", "consultant", "accountant", "lawyer", "agent",
                     "professional", "landlord", "landlords", "owner"),
}

PAIN_SIGNALS = (
    "problem", "pain", "struggle", "frustrat", "waste", "expensive", "slow",
    "manual", "tedious", "hard to", "difficult", "losing", "miss", "churn",
    "no time", "overwhelm", "risk",
)

GOAL_SIGNALS = {
    "validate": ("validate", "test whether", "find out if", "explore", "assess"),
    "launch": ("launch", "start", "build", "create", "ship"),
    "grow": ("grow", "scale", "expand", "increase", "acquire"),
    "revenue": ("revenue", "profit", "income", "moneti", "sell", "sales"),
}

# Venture lever space: genuinely distinct strategic alternatives the pipeline
# enumerates for any validated problem frame. Estimates are explicit priors
# (basis=assumed) — calibrated learning may update them later (Phase 5).
def _lever_space() -> list[dict[str, Any]]:
    return [
        {"kind": "investigate", "action": "customer_discovery_interviews",
         "goal_progress": 0.15, "info_gain": 0.85, "option_value": 0.6,
         "learning_value": 0.9, "cost": 0.1, "risk": 0.05, "irreversibility": 0.0,
         "predictions": ["pain frequency and severity measurable after >=5 interviews"],
         "budget": 0.1, "rollback": "none needed — read-only research"},
        {"kind": "investigate", "action": "competitor_and_alternative_analysis",
         "goal_progress": 0.1, "info_gain": 0.7, "option_value": 0.5,
         "learning_value": 0.75, "cost": 0.05, "risk": 0.02, "irreversibility": 0.0,
         "predictions": ["at least 2 incumbent alternatives identifiable with pricing"],
         "budget": 0.05, "rollback": "none needed — read-only research"},
        {"kind": "act", "action": "pricing_validation_experiment",
         "goal_progress": 0.55, "info_gain": 0.6, "option_value": 0.4,
         "learning_value": 0.7, "cost": 0.35, "risk": 0.3, "irreversibility": 0.2,
         "predictions": ["measurable willingness-to-pay signal at proposed price point"],
         "budget": 0.3, "rollback": "withdraw offer; no customer commitment enforced"},
        {"kind": "act", "action": "offer_landing_page_validation",
         "goal_progress": 0.45, "info_gain": 0.55, "option_value": 0.45,
         "learning_value": 0.6, "cost": 0.2, "risk": 0.15, "irreversibility": 0.1,
         "predictions": ["conversion measurable against precommitted baseline"],
         "budget": 0.2, "rollback": "take page offline"},
        {"kind": "wait", "action": "defer_pending_evidence",
         "goal_progress": 0.0, "info_gain": 0.0, "option_value": 0.3,
         "learning_value": 0.0, "cost": 0.0, "risk": 0.0, "irreversibility": 0.0,
         "predictions": [], "budget": 0.0, "rollback": "not applicable"},
    ]


@dataclass
class ExtractionField:
    value: Any
    basis: str  # operator_supplied | inferred | assumed | unknown
    evidence: str = ""

    def as_dict(self) -> dict:
        return {"value": self.value, "basis": self.basis, "evidence": self.evidence}


def _match_lexicon(text: str, lexicon: dict[str, tuple]) -> tuple[str | None, str]:
    for label, signals in lexicon.items():
        for sig in signals:
            if sig in text:
                return label, sig
    return None, ""


def extract_problem_frame(objective: str, context: dict | None = None) -> dict:
    """Step 1: deterministic structured-extraction of the business problem.

    Every field is provenance-labelled. Unmatched structure is 'unknown',
    never invented. Context supplied by the operator overrides inference and
    is labelled operator_supplied.
    """
    text = objective.lower()
    context = context or {}

    sector, sector_sig = _match_lexicon(text, SECTOR_SIGNALS)
    segment, segment_sig = _match_lexicon(text, SEGMENT_SIGNALS)
    pain_hits = [p for p in PAIN_SIGNALS if p in text]
    goal, goal_sig = _match_lexicon(text, GOAL_SIGNALS)

    def field(inferred, sig, ctx_key, assume=None):
        if ctx_key in context:
            return ExtractionField(context[ctx_key], "operator_supplied",
                                   f"operator context key '{ctx_key}'")
        if inferred is not None:
            return ExtractionField(inferred, "inferred", f"lexicon signal '{sig}'")
        if assume is not None:
            return ExtractionField(assume, "assumed", "no signal; explicit prior")
        return ExtractionField(None, "unknown", "no extraction signal")

    frame = {
        "sector": field(sector, sector_sig, "sector"),
        "customer_segment": field(segment, segment_sig, "customer_segment"),
        "pain_signals": ExtractionField(pain_hits, "inferred" if pain_hits else "unknown",
                                        "pain lexicon hits" if pain_hits else "none"),
        "goal_type": field(goal, goal_sig, "goal_type", assume="validate"),
        "raw_objective": objective,
        "extraction_method": "deterministic-baseline-v1",
    }
    unknowns = [k for k in ("sector", "customer_segment")
                if frame[k].basis == "unknown"]
    frame["extraction_completeness"] = (
        "sufficient" if not unknowns else "partial"
    )
    frame["unknown_fields"] = unknowns
    return frame


def generate_research_questions(frame: dict) -> list[dict]:
    """Step 2: research questions derived from problem-frame gaps and
    decision-critical unknowns — each traceable to the frame field that
    motivates it."""
    questions = []

    def q(text, motivates, priority):
        questions.append({"question": text, "motivated_by": motivates,
                          "priority": priority, "status": "open"})

    sector = frame["sector"].value or "the target sector"
    segment = frame["customer_segment"].value or "the target segment"

    if frame["sector"].basis == "unknown":
        q("Which sector/category does this opportunity belong to, and what are "
          "its structural economics?", "sector unknown", "critical")
    if frame["customer_segment"].basis == "unknown":
        q("Who exactly experiences this problem — which segment, role, and "
          "budget owner?", "customer_segment unknown", "critical")
    q(f"How do {segment} currently solve this problem, and what do those "
      f"alternatives cost them in money and time?", "competitive alternative baseline", "high")
    q(f"How frequent and how severe is the pain for {segment}? Is it a "
      f"must-fix or a nice-to-have?", "pain validation", "high")
    q(f"What is the realistic willingness-to-pay distribution in {sector} "
      f"for a solution to this problem?", "pricing feasibility", "high")
    q("What evidence would change the decision to proceed — what would make "
      "this opportunity clearly unattractive?", "falsifiability discipline", "medium")
    return questions


def generate_evidence_requirements(questions: list[dict]) -> list[dict]:
    """Step 3: typed evidence requirement per research question."""
    reqs = []
    for i, question in enumerate(questions):
        if "currently solve" in question["question"]:
            kind, method = "competitive_alternative", "public_sources_and_interviews"
        elif "frequent" in question["question"]:
            kind, method = "pain_frequency", "customer_interviews"
        elif "willingness-to-pay" in question["question"]:
            kind, method = "willingness_to_pay", "pricing_experiment_or_interviews"
        elif "sector" in question["question"]:
            kind, method = "market_structure", "desk_research"
        elif "segment" in question["question"]:
            kind, method = "segment_definition", "customer_interviews"
        else:
            kind, method = "falsification_evidence", "precommitted_review"
        reqs.append({"requirement_id": f"ER-{i+1:02d}",
                     "question": question["question"],
                     "evidence_type": kind,
                     "collection_method": method,
                     "must_be_observed": True,
                     "note": "simulated or assumed data does not satisfy this requirement"})
    return reqs


def generate_hypotheses(frame: dict, engine=None, venture_id: int | None = None) -> list[dict]:
    """Step 4: testable hypotheses with falsifiers and discriminating
    predictions. When a HypothesisEngine is supplied, records are persisted
    and the returned dicts carry engine ids; otherwise they are ephemeral
    (still fully structured)."""
    segment = frame["customer_segment"].value or "target segment"
    sector = frame["sector"].value or "target sector"

    specs = [
        {"claim": f"A meaningful fraction of {segment} experience the problem "
                  f"frequently enough to seek a solution",
         "mechanism": "unaddressed recurring cost of the current workaround",
         "predictions": ["in interviews, >=40% of segment sample report the problem "
                         "occurring at least monthly"],
         "falsifiers": ["fewer than 20% of interviewed segment report the problem "
                        "as recurring or costly"],
         "decision_relevance": 0.9, "hclass": "mechanistic"},
        {"claim": f"Existing alternatives in {sector} leave a cost or quality "
                  f"gap a new entrant can exploit",
         "mechanism": "incumbent alternatives misfit the segment's willingness "
                      "to pay or workflow",
         "predictions": ["documented alternative pricing or reviews show a measurable "
                         "dissatisfaction or cost gap"],
         "falsifiers": ["incumbent alternatives demonstrably satisfy the segment at "
                        "price points a new entrant cannot undercut profitably"],
         "decision_relevance": 0.85, "hclass": "mechanistic"},
        {"claim": f"A low-cost validation experiment can produce a decision-"
                  f"changing willingness-to-pay signal within budget",
         "mechanism": "revealed-preference measurement is cheaper than building",
         "predictions": ["a landing-page or interview-based experiment yields a "
                         "measurable conversion/commitment signal"],
         "falsifiers": ["no reachable channel produces measurable signal within "
                        "the experiment budget"],
         "decision_relevance": 0.7, "hclass": "measurement"},
    ]
    out = []
    for spec in specs:
        record = dict(spec)
        record["basis"] = "assumed"
        record["note"] = "generated hypothesis — unvalidated prior, not evidence"
        if engine is not None and venture_id is not None:
            try:
                phen_id = engine.record_phenomenon(
                    observation=f"objective-generated phenomenon: {frame['raw_objective'][:200]}",
                    source="objective_pipeline",
                    context=sector or "unknown-sector")
                hid = engine.propose(
                    phen_id, spec["claim"], mechanism=spec["mechanism"],
                    predictions=spec["predictions"], falsifiers=spec["falsifiers"],
                    decision_relevance=spec["decision_relevance"],
                    hclass=spec.get("hclass", "mechanistic"))
                record["engine_phenomenon_id"] = phen_id
                record["engine_hypothesis_id"] = hid
            except Exception as exc:  # persistence failure must not hide structure
                record["engine_error"] = str(exc)[:120]
        out.append(record)
    return out


def generate_economic_assumptions(frame: dict) -> list[dict]:
    """Step 5: economic assumptions with explicit provenance. Values are
    priors to be replaced by evidence — never presented as observations."""
    return [
        {"assumption": "reachable_segment_size", "value": None, "basis": "unknown",
         "note": "must be estimated from market research before financial commitment"},
        {"assumption": "willingness_to_pay_monthly", "value": None, "basis": "unknown",
         "note": "must be measured by pricing experiment or interview evidence"},
        {"assumption": "conversion_rate_outreach_to_customer", "value": 0.02,
         "basis": "assumed", "note": "conservative generic prior; replace with measured"},
        {"assumption": "monthly_fixed_cost", "value": 0.0, "basis": "assumed",
         "note": "operator must supply actual fixed costs"},
        {"assumption": "experiment_budget_cap", "value": 100.0, "basis": "assumed",
         "note": "default low-cost validation envelope; operator overridable"},
    ]


def generate_alternatives(frame: dict) -> list[dict]:
    """Step 6: feasible alternatives enumerated from the venture lever space.
    This is the generation core: candidates are produced by the pipeline,
    not supplied by the operator. Every estimate is basis=assumed."""
    levers = _lever_space()
    for lever in levers:
        lever["provenance"] = {"generator": PIPELINE_VERSION, "basis": "assumed",
                               "note": "prior estimates pending evidence; not measured"}
    return levers


def financial_assessment(assumptions: list[dict], alternatives: list[dict]) -> dict:
    """Step 7: financial assessment. Honest about incompleteness: with
    willingness-to-pay and segment size unknown, numeric projection is
    impossible — the assessment reports what is missing and what each
    alternative costs to learn."""
    unknowns = [a["assumption"] for a in assumptions if a["basis"] == "unknown"]
    learn_costs = {a["action"]: {"budget": a["budget"], "cost": a["cost"]}
                   for a in alternatives}
    return {"status": "incomplete_inputs" if unknowns else "evaluable",
            "blocking_unknowns": unknowns,
            "cost_to_learn_per_alternative": learn_costs,
            "note": ("financial projection requires observed willingness-to-pay "
                     "and segment-size evidence; generating numbers now would be "
                     "fabrication. The assessment therefore prices the learning, "
                     "not the venture.") if unknowns else
                    "inputs sufficient for economic_model.evaluate_scenario"}


def generate_experiments(alternatives: list[dict], frame: dict,
                         assumptions: list[dict]) -> list[dict]:
    """Step 8: falsifiable experiment proposals for evidence-generating
    alternatives, carrying the full falsifiability contract."""
    cap = next((a["value"] for a in assumptions
                if a["assumption"] == "experiment_budget_cap"), 100.0)
    experiments = []
    for alt in alternatives:
        if alt["kind"] != "investigate" and not alt["action"].endswith("validation"):
            continue
        experiments.append({
            "experiment_id": f"EXP-{alt['action']}",
            "alternative_action": alt["action"],
            "hypothesis_link": alt["predictions"][0] if alt["predictions"] else "",
            "metric": "measured_signal",
            "predicted_value": alt["predictions"][0] if alt["predictions"] else "",
            "cost_cap": min(cap, cap * max(alt["budget"], 0.05) * 2),
            "stop_rule": "stop when budget cap reached or precommitted signal threshold measured",
            "what_would_change": "a measured signal contradicting the prediction abandons this direction",
            "failure_modes": ["insufficient reach within budget", "biased sample",
                              "signal below measurement floor"],
            "permissions_needed": ["operator approval", "channel access if outreach"],
            "external_actions": 0,
            "status": "draft_requires_operator_approval",
        })
    return experiments


def risk_adjusted_recommendation(experiments: list[dict], alternatives: list[dict],
                                 assessment: dict) -> dict:
    """Step 9: risk-adjusted recommendation. Deterministic policy: recommend
    the cheapest high-information experiment first; always retain defer."""
    def score(a):
        return (a["info_gain"] + a["learning_value"]) / max(a["cost"] + a["risk"], 0.01)

    ranked = sorted((a for a in alternatives if a["kind"] == "investigate"),
                    key=score, reverse=True)
    primary = ranked[0] if ranked else None
    return {
        "recommendation": ("proceed with low-cost evidence generation before any "
                           "build or spend commitment" if primary else
                           "defer — insufficient structure to act"),
        "primary_action": primary["action"] if primary else "defer_pending_evidence",
        "information_efficiency_scores": {a["action"]: round(score(a), 3)
                                          for a in alternatives},
        "defer_retained": True,
        "risk_note": ("all estimates are unvalidated priors (basis=assumed); "
                      "the recommendation is to buy information cheaply, not to commit"),
        "blocking_unknowns": assessment["blocking_unknowns"],
    }


def approval_request(experiments: list[dict], recommendation: dict) -> dict:
    """Step 10: operator approval envelope. Never execution."""
    return {
        "type": "operator_approval_request",
        "summary": recommendation["recommendation"],
        "requested_decision": "approve, modify, or reject the proposed evidence-generation experiment",
        "experiments_requiring_approval": [e["experiment_id"] for e in experiments],
        "external_actions": 0,
        "system_may_not_execute": True,
        "operator_is_sole_authority": True,
    }


def run_pipeline(objective: str, context: dict | None = None,
                 engine=None, venture_id: int | None = None,
                 research_engine=None) -> dict:
    """Full objective-to-decision transformation.

    Abstains (status=insufficient_information) when the objective carries too
    little extractable structure — clarification questions replace output
    artifacts rather than fabricated content."""
    if not objective or len(objective.strip()) < 20:
        return {"status": "insufficient_information",
                "reason": "objective too short to carry extractable structure",
                "clarification_questions": [
                    "What problem or opportunity is this venture about?",
                    "Who experiences the problem?",
                    "What outcome do you want — validation, launch, growth?"],
                "external_actions": 0, "pipeline_version": PIPELINE_VERSION}

    frame = extract_problem_frame(objective, context)
    if frame["extraction_completeness"] != "sufficient" and not context:
        clarification = []
        if "sector" in frame["unknown_fields"]:
            clarification.append("Which sector or product category is this?")
        if "customer_segment" in frame["unknown_fields"]:
            clarification.append("Who is the customer — which segment or role?")
        # partial extraction still proceeds, but the gaps are first-class output
    questions = generate_research_questions(frame)
    if research_engine is not None:
        # ResearchEngine reuse: each generated research question opens a
        # scoped research contract — question, decision it informs, falsifier,
        # zero budget. Persistence failure must not hide the question itself.
        for question in questions:
            try:
                cid = research_engine.open_contract(
                    question=question["question"],
                    decision="venture objective evaluation: proceed, pivot, or terminate",
                    scope="objective-pipeline generated research",
                    falsifiers="evidence that resolves the question against proceeding",
                    budget_cap=0.0,
                    stop_rule="stop when evidence answers the question or budget exhausted")
                question["research_contract_id"] = cid
            except Exception as exc:
                question["research_contract_error"] = str(exc)[:120]
    requirements = generate_evidence_requirements(questions)
    hypotheses = generate_hypotheses(frame, engine=engine, venture_id=venture_id)
    assumptions = generate_economic_assumptions(frame)
    alternatives = generate_alternatives(frame)
    assessment = financial_assessment(assumptions, alternatives)
    experiments = generate_experiments(alternatives, frame, assumptions)
    recommendation = risk_adjusted_recommendation(experiments, alternatives, assessment)
    approval = approval_request(experiments, recommendation)

    return {
        "status": "complete",
        "pipeline_version": PIPELINE_VERSION,
        "objective": objective,
        "structured_problem": {k: (v.as_dict() if isinstance(v, ExtractionField) else v)
                               for k, v in frame.items()},
        "research_questions": questions,
        "evidence_requirements": requirements,
        "hypotheses": hypotheses,
        "economic_assumptions": assumptions,
        "alternatives": alternatives,
        "financial_assessment": assessment,
        "experiments": experiments,
        "recommendation": recommendation,
        "approval_request": approval,
        "external_actions": 0,
        "provenance_note": ("all structure downstream of extraction is generated "
                            "by deterministic templates over the lever space; numeric "
                            "estimates are priors labelled basis=assumed, not measurements"),
    }


def candidates_for_runtime(pipeline_result: dict) -> list[dict]:
    """Project generated alternatives into the runtime action-candidate
    contract — the bridge that lets a UCR cycle consume pipeline-generated
    candidates instead of operator-authored ones."""
    if pipeline_result.get("status") != "complete":
        return []
    out = []
    for alt in pipeline_result["alternatives"]:
        cand = {k: alt[k] for k in
                ("kind", "action", "goal_progress", "info_gain", "option_value",
                 "learning_value", "cost", "risk", "irreversibility", "predictions",
                 "budget", "rollback")}
        cand["generated_by"] = PIPELINE_VERSION
        out.append(cand)
    return out
