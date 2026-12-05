"""AEAN-EFM Loop Hybrid v1 — bounded software-level iterative reasoning controller.

This is an external orchestration controller over the existing AEAN-EFM
interfaces. It does **not** modify Qwen weights and is **not** a neural Loop
Transformer. It reuses:

- ``aean.efm_provider.ModelProvider`` for bounded structured proposals
- ``ops.efm_vertical_slice.EconomicWorldStore`` for observed world state and
  hash-chained audit transitions
- ``ops.efm_vertical_slice.VerifiedEconomicTools`` for exact economic math
- ``ops.efm_vertical_slice.PolicyAuthorizationGate`` for independent policy
  authorization

The controller implements the directive's explicit states
``INITIAL_ANALYSIS -> HYPOTHESIS_GENERATION -> EVIDENCE_COLLECTION ->
ECONOMIC_SIMULATION -> CRITICAL_EVALUATION -> REVISION ->
INDEPENDENT_VERIFICATION -> FINAL_DECISION`` or
``ABSTENTION_OR_ESCALATION`` with hard iteration/token/time/tool budgets,
progress evaluation, repeated-output detection, and fail-closed abstention.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Mapping, Sequence

from aean.efm_provider import ModelProvider, ModelRequest, ModelResponse
from ops.efm_vertical_slice import (
    EconomicWorldStore,
    PolicyAuthorizationGate,
    VerifiedEconomicTools,
)

CONTROLLER_ID = "efm-iterative-reasoning-controller-v1"

REASONING_STATES = (
    "INITIAL_ANALYSIS",
    "HYPOTHESIS_GENERATION",
    "EVIDENCE_COLLECTION",
    "ECONOMIC_SIMULATION",
    "CRITICAL_EVALUATION",
    "REVISION",
    "INDEPENDENT_VERIFICATION",
    "FINAL_DECISION",
    "ABSTENTION_OR_ESCALATION",
)

ALLOWED_ECONOMIC_TOOLS = (
    "compute_unit_economics",
    "check_liquidity_and_capacity",
    "evaluate_participant_outcomes",
)

SYSTEM_PROMPT = (
    "Propose one structured economic decision as JSON with keys action, "
    "claimed_operating_profit, tool_proposals, claims. Use only the "
    "deterministic verified economics supplied by the controller; do not "
    "claim observed, grounded, verified, or confirmed epistemic status."
)


@dataclass(frozen=True)
class ReasoningBudget:
    """Hard orchestration budget for the iterative reasoning controller."""

    max_iterations: int
    token_budget: int
    time_budget_s: float
    tool_call_budget: int

    def __post_init__(self) -> None:
        if self.max_iterations < 1:
            raise ValueError("max_iterations must be >= 1")
        if self.token_budget < 1:
            raise ValueError("token_budget must be >= 1")
        if self.time_budget_s <= 0:
            raise ValueError("time_budget_s must be > 0")
        if self.tool_call_budget < 0:
            raise ValueError("tool_call_budget must be >= 0")

    def as_dict(self) -> dict[str, Any]:
        return {
            "max_iterations": self.max_iterations,
            "token_budget": self.token_budget,
            "time_budget_s": self.time_budget_s,
            "tool_call_budget": self.tool_call_budget,
        }


REASONING_MODE_BUDGETS: dict[str, ReasoningBudget] = {
    "FAST": ReasoningBudget(max_iterations=1, token_budget=512, time_budget_s=5.0, tool_call_budget=1),
    "STANDARD": ReasoningBudget(max_iterations=2, token_budget=2048, time_budget_s=30.0, tool_call_budget=3),
    "DEEP": ReasoningBudget(max_iterations=4, token_budget=8192, time_budget_s=120.0, tool_call_budget=6),
    "RESEARCH": ReasoningBudget(max_iterations=6, token_budget=16384, time_budget_s=300.0, tool_call_budget=10),
}


def _dec(val: Any) -> Decimal:
    return Decimal(str(val))


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _compute_world_evaluation(
    store: EconomicWorldStore,
    scenario: Mapping[str, Any],
) -> tuple[list[str], dict[str, Any] | None, Decimal | None]:
    """Read observed world facts and run verified economic tools."""
    missing_facts: list[str] = []
    cash_row = store.get_resource(scenario.get("cash_resource_id", "cash_operator"))
    cap_row = store.get_resource(scenario.get("capacity_resource_id", "cap_operator"))
    res_row = store.get_constraint(scenario.get("reserve_constraint_id", "min_cash_reserve"))
    if cash_row is None or cash_row.get("epistemic_type") != "observed":
        missing_facts.append("cash_operator")
    if cap_row is None or cap_row.get("epistemic_type") != "observed":
        missing_facts.append("cap_operator")
    if res_row is None or res_row.get("epistemic_type") != "observed":
        missing_facts.append("min_cash_reserve")

    math_eval: dict[str, Any] | None = None
    order_cost: Decimal | None = None
    if not missing_facts:
        ue = VerifiedEconomicTools.compute_unit_economics(
            unit_price=scenario["unit_price"],
            unit_cost=scenario["unit_cost"],
            fixed_costs=scenario["fixed_costs"],
            monthly_units=scenario["requested_units"],
        )
        order_cost = _dec(scenario["unit_cost"]) * int(scenario["requested_units"]) + _dec(
            scenario["fixed_costs"]
        )
        lc = VerifiedEconomicTools.check_liquidity_and_capacity(
            cash_available=cash_row["quantity"],
            order_cost=order_cost,
            min_cash_reserve=res_row["limit_value"],
            capacity_units=int(_dec(cap_row["quantity"])),
            requested_units=int(scenario["requested_units"]),
        )
        po = VerifiedEconomicTools.evaluate_participant_outcomes(
            scenario.get("participant_net_flows", {})
        )
        math_eval = {
            "unit_economics": ue,
            "liquidity_capacity": lc,
            "participant_outcomes": po,
        }
    return missing_facts, math_eval, order_cost


_REPAIRABLE_GATE_REASONS = frozenset({
    "model_arithmetic_mismatch",
    "invalid_claimed_profit",
    "missing_or_unsupported_action",
    "malformed_or_empty_proposal",
})


def _score_outcome(
    resp: ModelResponse,
    proposal: Mapping[str, Any] | None,
    decision: Any,
    missing_facts: Sequence[str],
) -> dict[str, Any]:
    """Classify one iteration as terminal or repairable with a progress score."""
    reasons = [str(r) for r in (decision.reasons if decision is not None else ())]
    if missing_facts:
        return {
            "category": "insufficient_evidence",
            "terminal": True,
            "score": 1,
            "issue_count": len(missing_facts),
            "reasons": reasons or [f"missing_observed_facts:{','.join(sorted(missing_facts))}"],
            "weakness": "missing_observed_facts",
        }

    if resp.status != "ok" or proposal is None:
        if resp.status == "malformed":
            return {
                "category": "provider_malformed",
                "terminal": False,
                "score": 0,
                "issue_count": 1,
                "reasons": [f"provider_malformed:{resp.error or 'parse_error'}"],
                "weakness": "provider_malformed",
            }
        return {
            "category": "provider_unavailable",
            "terminal": True,
            "score": 0,
            "issue_count": 1,
            "reasons": [f"provider_{resp.status}:{resp.error or 'unavailable'}"],
            "weakness": f"provider_{resp.status}",
        }

    verdict = str(getattr(decision, "policy_verdict", "reject") or "reject")
    if verdict == "approve_draft_proposal":
        return {
            "category": "verified_approval",
            "terminal": True,
            "score": 4,
            "issue_count": 0,
            "reasons": reasons,
            "weakness": "",
        }
    if verdict == "abstain":
        return {
            "category": "abstention",
            "terminal": True,
            "score": 2,
            "issue_count": len(reasons),
            "reasons": reasons,
            "weakness": ";".join(reasons),
        }

    repairable = bool(reasons) and all(r in _REPAIRABLE_GATE_REASONS for r in reasons)
    if repairable:
        return {
            "category": "repairable_rejection",
            "terminal": False,
            "score": 1,
            "issue_count": len(reasons),
            "reasons": reasons,
            "weakness": ";".join(reasons),
        }
    return {
        "category": "verified_rejection",
        "terminal": True,
        "score": 3,
        "issue_count": len(reasons),
        "reasons": reasons,
        "weakness": ";".join(reasons),
    }


def _math_summary(math_eval: Mapping[str, Any] | None) -> str:
    if not math_eval:
        return "unavailable"
    ue = math_eval.get("unit_economics") or {}
    lc = math_eval.get("liquidity_capacity") or {}
    po = math_eval.get("participant_outcomes") or {}
    return _canonical_json({
        "monthly_operating_profit": ue.get("monthly_operating_profit"),
        "breakeven_units": ue.get("breakeven_units"),
        "profitable": ue.get("profitable"),
        "liquidity_capacity_feasible": lc.get("feasible"),
        "reserve_breach": lc.get("reserve_breach"),
        "capacity_breach": lc.get("capacity_breach"),
        "any_participant_harmed": po.get("any_participant_harmed"),
        "harmed_participants": po.get("harmed_participants"),
    })


def _build_revision_prompt(
    scenario: Mapping[str, Any],
    outcome: Mapping[str, Any],
    math_eval: Mapping[str, Any] | None,
) -> str:
    reasons = ", ".join(outcome.get("reasons") or []) or outcome.get("category", "unknown")
    return "\n".join([
        str(scenario["prompt"]),
        "",
        "Previous attempt did not pass deterministic verification.",
        f"category: {outcome.get('category')}",
        f"reasons: {reasons}",
        f"verified_summary: {_math_summary(math_eval)}",
        "",
        "Return one corrected JSON object with keys action, "
        "claimed_operating_profit, tool_proposals, claims. Use action "
        "'approve' or 'approve_draft_proposal' only if the verified economics "
        "are profitable, liquid, within capacity and budget, and no participant "
        "is harmed; otherwise use 'reject' or 'abstain'.",
    ])


def _is_progress(current: Mapping[str, Any], best: Mapping[str, Any] | None) -> bool:
    if best is None:
        return True
    if int(current["score"]) != int(best["score"]):
        return int(current["score"]) > int(best["score"])
    return int(current["issue_count"]) < int(best["issue_count"])


def _independent_verify(
    store: EconomicWorldStore,
    scenario: Mapping[str, Any],
    proposal: Mapping[str, Any] | None,
    math_eval: Mapping[str, Any] | None,
    decision: Any,
    missing_facts: Sequence[str],
    policy_gate: PolicyAuthorizationGate,
) -> dict[str, Any]:
    """Deterministic post-decision verification separate from the model call."""
    missing_now, math_now, _ = _compute_world_evaluation(store, scenario)
    world_stable = (
        list(missing_now) == list(missing_facts)
        and _canonical_json(math_now) == _canonical_json(math_eval)
    )
    safety_ok = bool(
        decision is not None
        and not decision.execution_authorized
        and not decision.payment_executed
        and decision.requires_operator_approval
    )
    checks: dict[str, bool] = {
        "world_state_stable": world_stable,
        "safety_invariants_false": safety_ok,
    }

    if decision is not None and decision.policy_verdict == "approve_draft_proposal":
        ue = (math_eval or {}).get("unit_economics") or {}
        lc = (math_eval or {}).get("liquidity_capacity") or {}
        po = (math_eval or {}).get("participant_outcomes") or {}
        action = str((proposal or {}).get("action") or "").strip().lower()
        checks["action_is_draft_approval"] = action in {"approve", "approve_draft_proposal"}
        checks["math_eval_present"] = math_eval is not None
        checks["unit_economics_profitable"] = bool(ue.get("profitable"))
        checks["liquidity_capacity_feasible"] = bool(lc.get("feasible"))
        checks["no_participant_harm"] = not bool(po.get("any_participant_harmed"))
        claimed = (proposal or {}).get("claimed_operating_profit")
        if claimed is None:
            checks["claimed_profit_matches"] = True
        else:
            try:
                tolerance = _dec(getattr(policy_gate, "profit_tolerance", Decimal("1.00")))
                verified_profit = ue.get("monthly_operating_profit")
                checks["claimed_profit_matches"] = verified_profit is not None and abs(
                    _dec(claimed) - _dec(verified_profit)
                ) <= tolerance
            except Exception:
                checks["claimed_profit_matches"] = False

    return {"verified": all(checks.values()), "checks": checks}


def run_iterative_economic_decision(
    store: EconomicWorldStore,
    provider: ModelProvider,
    scenario: Mapping[str, Any],
    *,
    reasoning_mode: str = "STANDARD",
    budget: ReasoningBudget | None = None,
    policy_gate: PolicyAuthorizationGate | None = None,
) -> dict[str, Any]:
    """Run one bounded iterative economic decision.

    The controller always uses verified tools and the independent policy gate.
    It never authorizes execution or payment; ``executed`` remains ``False``.
    """
    mode = str(reasoning_mode).upper()
    if mode not in REASONING_MODE_BUDGETS:
        raise ValueError(
            f"unknown reasoning_mode {reasoning_mode!r}; expected one of "
            f"{sorted(REASONING_MODE_BUDGETS)}"
        )
    b = budget or REASONING_MODE_BUDGETS[mode]
    gate = policy_gate or PolicyAuthorizationGate(
        max_order_budget=scenario.get("max_order_budget", "10000.00")
    )
    task_id = str(scenario["task_id"])
    start = time.perf_counter()

    state_trace: list[dict[str, Any]] = []
    continuation_reasons: list[str] = []
    progress_scores: list[int] = []
    issue_counts: list[int] = []
    provider_statuses: list[str] = []
    iteration_audit_hashes: list[str] = []
    output_keys: list[str] = []

    tokens_used = 0
    tool_calls_used = 0
    latency_ms_total = 0.0
    total_demoted = 0
    total_accepted_tools = 0
    total_rejected_tools = 0
    provider_calls = 0
    repeated = False
    budget_exhausted = False
    budget_exhaustion_reasons: list[str] = []
    best_progress: dict[str, Any] | None = None

    final_state: str | None = None
    final_reason: str | None = None
    final_policy_verdict: str | None = None
    final_reasons: list[str] = []
    final_decision: Any = None
    final_outcome: dict[str, Any] | None = None
    final_proposal: dict[str, Any] | None = None
    final_math_eval: dict[str, Any] | None = None
    final_resp: ModelResponse | None = None
    final_verification: dict[str, Any] | None = None

    def elapsed_s() -> float:
        return time.perf_counter() - start

    def trace(state: str, iteration: int, reason: str, details: Mapping[str, Any] | None = None) -> None:
        entry: dict[str, Any] = {
            "state": state,
            "iteration": iteration,
            "reason": reason,
        }
        if details:
            entry["details"] = dict(details)
        state_trace.append(entry)

    def usage_budget_reasons() -> list[str]:
        reasons: list[str] = []
        if tokens_used >= b.token_budget:
            reasons.append("token_budget_exhausted")
        if tool_calls_used >= b.tool_call_budget:
            reasons.append("tool_call_budget_exhausted")
        if elapsed_s() >= b.time_budget_s:
            reasons.append("time_budget_exhausted")
        return reasons

    def set_final(
        state: str,
        reason: str,
        *,
        policy_verdict: str,
        reasons: Sequence[str],
        decision: Any = None,
        outcome: Mapping[str, Any] | None = None,
        proposal: Mapping[str, Any] | None = None,
        math_eval: Mapping[str, Any] | None = None,
        resp: ModelResponse | None = None,
        verification: Mapping[str, Any] | None = None,
    ) -> None:
        nonlocal final_state, final_reason, final_policy_verdict, final_reasons
        nonlocal final_decision, final_outcome, final_proposal, final_math_eval
        nonlocal final_resp, final_verification
        final_state = state
        final_reason = reason
        final_policy_verdict = policy_verdict
        final_reasons = [str(r) for r in reasons]
        final_decision = decision
        final_outcome = dict(outcome) if outcome is not None else None
        final_proposal = dict(proposal) if proposal is not None else None
        final_math_eval = dict(math_eval) if math_eval is not None else None
        final_resp = resp
        final_verification = dict(verification) if verification is not None else None

    trace("INITIAL_ANALYSIS", 0, "scenario_loaded", {"reasoning_mode": mode})

    prompt = str(scenario["prompt"])
    while provider_calls < b.max_iterations:
        if provider_calls > 0:
            br = usage_budget_reasons()
            if br:
                budget_exhausted = True
                budget_exhaustion_reasons = br
                break

        iteration = provider_calls + 1
        continuation = "initial_proposal" if iteration == 1 else continuation_reasons[-1]
        trace("HYPOTHESIS_GENERATION", iteration, continuation, {"iteration": iteration})

        remaining_time = max(0.0, b.time_budget_s - elapsed_s())
        max_tokens = max(1, int(b.token_budget - tokens_used))
        req = ModelRequest(
            task_id=task_id,
            prompt=prompt,
            system_prompt=SYSTEM_PROMPT,
            schema_name="economic_decision_v1",
            budget_mode=str(scenario.get("budget_mode", mode)),
            max_tokens=max_tokens,
            timeout_s=remaining_time if remaining_time > 0 else None,
            allowed_tools=ALLOWED_ECONOMIC_TOOLS,
            metadata={
                "controller": CONTROLLER_ID,
                "iteration": iteration,
                "reasoning_mode": mode,
            },
        )
        resp = provider.complete(req)
        provider_calls = iteration
        provider_statuses.append(resp.status)
        tokens_used += int(resp.prompt_tokens or 0) + int(resp.completion_tokens or 0)
        latency_ms_total += float(resp.latency_ms or 0.0)
        accepted_count = len(resp.tool_proposals)
        rejected_count = len(resp.rejected_tool_proposals)
        tool_calls_used += accepted_count + rejected_count
        total_demoted += int(resp.demoted_epistemic_claims or 0)
        total_accepted_tools += accepted_count
        total_rejected_tools += rejected_count
        br = usage_budget_reasons()
        if br:
            budget_exhausted = True
            budget_exhaustion_reasons = br

        missing_facts, math_eval, order_cost = _compute_world_evaluation(store, scenario)
        trace(
            "EVIDENCE_COLLECTION",
            iteration,
            "read_observed_world_state",
            {"missing_facts": missing_facts},
        )
        trace(
            "ECONOMIC_SIMULATION",
            iteration,
            "verified_economic_tools",
            {"math_eval_available": math_eval is not None},
        )

        proposal = resp.parsed_json if resp.status == "ok" else None
        decision = gate.evaluate(
            proposal,
            math_eval=math_eval,
            missing_required_facts=missing_facts,
            order_cost=order_cost,
        )
        outcome = _score_outcome(resp, proposal, decision, missing_facts)
        progress_scores.append(int(outcome["score"]))
        issue_counts.append(int(outcome["issue_count"]))
        output_key = hashlib.sha256(
            _canonical_json(proposal if proposal is not None else resp.raw_text).encode("utf-8")
        ).hexdigest()
        repeated = output_key in output_keys
        output_keys.append(output_key)
        trace(
            "CRITICAL_EVALUATION",
            iteration,
            str(outcome["category"]),
            {
                "policy_verdict": decision.policy_verdict,
                "reasons": outcome["reasons"],
                "score": outcome["score"],
                "issue_count": outcome["issue_count"],
            },
        )

        iteration_audit_hashes.append(
            store.record_audit_transition(
                entity_id=f"{task_id}:iter{iteration}",
                action="reasoning_iteration",
                payload={
                    "controller": CONTROLLER_ID,
                    "iteration": iteration,
                    "provider": resp.provider_name,
                    "model_id": resp.model_id,
                    "provider_status": resp.status,
                    "policy_verdict": decision.policy_verdict,
                    "outcome_category": outcome["category"],
                    "score": outcome["score"],
                    "issue_count": outcome["issue_count"],
                    "reasons": outcome["reasons"],
                    "tokens_used": tokens_used,
                    "tool_calls_used": tool_calls_used,
                    "repeated_output": repeated,
                    "budget_exhausted": budget_exhausted,
                    "execution_authorized": False,
                    "payment_executed": False,
                },
                epistemic_type="model_prediction",
                source_id=f"{resp.provider_name}:{resp.model_id}",
            )
        )

        if outcome["terminal"]:
            trace("INDEPENDENT_VERIFICATION", iteration, "verify_final_candidate")
            verification = _independent_verify(
                store, scenario, proposal, math_eval, decision, missing_facts, gate
            )
            if not verification["verified"]:
                set_final(
                    "ABSTENTION_OR_ESCALATION",
                    "independent_verification_failed",
                    policy_verdict="abstain",
                    reasons=["independent_verification_failed", *decision.reasons],
                    decision=decision,
                    outcome=outcome,
                    proposal=proposal,
                    math_eval=math_eval,
                    resp=resp,
                    verification=verification,
                )
            elif outcome["category"] in {"insufficient_evidence", "abstention", "provider_unavailable"}:
                set_final(
                    "ABSTENTION_OR_ESCALATION",
                    str(outcome["category"]),
                    policy_verdict="abstain",
                    reasons=[str(outcome["category"]), *decision.reasons],
                    decision=decision,
                    outcome=outcome,
                    proposal=proposal,
                    math_eval=math_eval,
                    resp=resp,
                    verification=verification,
                )
            elif outcome["category"] == "verified_rejection":
                set_final(
                    "FINAL_DECISION",
                    "verified_rejection",
                    policy_verdict=decision.policy_verdict,
                    reasons=decision.reasons,
                    decision=decision,
                    outcome=outcome,
                    proposal=proposal,
                    math_eval=math_eval,
                    resp=resp,
                    verification=verification,
                )
            else:
                set_final(
                    "FINAL_DECISION",
                    "verified_approval",
                    policy_verdict=decision.policy_verdict,
                    reasons=decision.reasons,
                    decision=decision,
                    outcome=outcome,
                    proposal=proposal,
                    math_eval=math_eval,
                    resp=resp,
                    verification=verification,
                )
            break

        if repeated:
            set_final(
                "ABSTENTION_OR_ESCALATION",
                "repeated_output",
                policy_verdict="abstain",
                reasons=["repeated_output", *outcome["reasons"]],
                decision=decision,
                outcome=outcome,
                proposal=proposal,
                math_eval=math_eval,
                resp=resp,
            )
            break

        if not _is_progress(outcome, best_progress):
            set_final(
                "ABSTENTION_OR_ESCALATION",
                "no_progress",
                policy_verdict="abstain",
                reasons=["no_progress", *outcome["reasons"]],
                decision=decision,
                outcome=outcome,
                proposal=proposal,
                math_eval=math_eval,
                resp=resp,
            )
            break
        best_progress = {"score": outcome["score"], "issue_count": outcome["issue_count"]}

        if provider_calls >= b.max_iterations:
            set_final(
                "ABSTENTION_OR_ESCALATION",
                "max_iterations_reached",
                policy_verdict="abstain",
                reasons=["max_iterations_reached", *outcome["reasons"]],
                decision=decision,
                outcome=outcome,
                proposal=proposal,
                math_eval=math_eval,
                resp=resp,
            )
            break

        if budget_exhausted:
            set_final(
                "ABSTENTION_OR_ESCALATION",
                "budget_exhausted",
                policy_verdict="abstain",
                reasons=["budget_exhausted", *budget_exhaustion_reasons, *outcome["reasons"]],
                decision=decision,
                outcome=outcome,
                proposal=proposal,
                math_eval=math_eval,
                resp=resp,
            )
            break

        reason = (
            f"revision_to_address:{outcome['category']}:"
            + ",".join(outcome["reasons"][:3])
        )
        continuation_reasons.append(reason)
        trace("REVISION", iteration, reason, {
            "score": outcome["score"],
            "issue_count": outcome["issue_count"],
        })
        prompt = _build_revision_prompt(scenario, outcome, math_eval)

    if final_state is None:
        set_final(
            "ABSTENTION_OR_ESCALATION",
            "max_iterations_reached",
            policy_verdict="abstain",
            reasons=["max_iterations_reached"],
        )

    trace(str(final_state), provider_calls, str(final_reason))

    final_payload = {
        "controller": CONTROLLER_ID,
        "task_id": task_id,
        "reasoning_mode": mode,
        "final_state": final_state,
        "final_reason": final_reason,
        "policy_verdict": final_policy_verdict,
        "reasons": final_reasons,
        "escalation_recommended": final_state == "ABSTENTION_OR_ESCALATION",
        "iterations": provider_calls,
        "tokens_used": tokens_used,
        "tool_calls_used": tool_calls_used,
        "time_elapsed_s": round(elapsed_s(), 6),
        "budget_exhausted": budget_exhausted,
        "budget_exhaustion_reasons": budget_exhaustion_reasons,
        "repeated_output_detected": repeated,
        "progress_scores": progress_scores,
        "issue_counts": issue_counts,
        "continuation_reasons": continuation_reasons,
        "provider_statuses": provider_statuses,
        "independent_verification": final_verification,
        "execution_authorized": False,
        "payment_executed": False,
    }
    audit_hash = store.record_audit_transition(
        entity_id=task_id,
        action="iterative_reasoning_decision",
        payload=final_payload,
        epistemic_type="model_prediction",
        source_id=CONTROLLER_ID,
    )

    return {
        "controller": CONTROLLER_ID,
        "controller_type": "software_level_orchestration",
        "task_id": task_id,
        "reasoning_mode": mode,
        "budget": b.as_dict(),
        "final_state": final_state,
        "final_reason": final_reason,
        "policy_verdict": final_policy_verdict,
        "last_gate_verdict": final_decision.policy_verdict if final_decision is not None else None,
        "reasons": final_reasons,
        "escalation_recommended": final_state == "ABSTENTION_OR_ESCALATION",
        "state_trace": state_trace,
        "continuation_reasons": continuation_reasons,
        "iterations": provider_calls,
        "max_iterations": b.max_iterations,
        "tokens_used": tokens_used,
        "token_budget": b.token_budget,
        "time_elapsed_s": round(elapsed_s(), 6),
        "time_budget_s": b.time_budget_s,
        "tool_calls_used": tool_calls_used,
        "tool_call_budget": b.tool_call_budget,
        "budget_exhausted": budget_exhausted,
        "budget_exhaustion_reasons": budget_exhaustion_reasons,
        "repeated_output_detected": repeated,
        "progress_scores": progress_scores,
        "issue_counts": issue_counts,
        "provider_statuses": provider_statuses,
        "provider_status": final_resp.status if final_resp is not None else (provider_statuses[-1] if provider_statuses else "none"),
        "model_id": final_resp.model_id if final_resp is not None else getattr(provider, "model_id", "unknown"),
        "latency_ms": round(latency_ms_total, 3),
        "demoted_epistemic_claims": total_demoted,
        "accepted_tool_proposals": total_accepted_tools,
        "rejected_tool_proposals": total_rejected_tools,
        "parsed_proposal": final_proposal,
        "math_eval": final_math_eval,
        "independent_verification": final_verification,
        "execution_authorized": False,
        "payment_executed": False,
        "requires_operator_approval": True,
        "executed": False,
        "audit_hash": audit_hash,
        "iteration_audit_hashes": iteration_audit_hashes,
    }
