"""Tests for ops.efm_reasoning_controller — bounded iterative reasoning."""
from __future__ import annotations

from aean.efm_provider import DeterministicFakeProvider
from ops.efm_reasoning_controller import (
    REASONING_MODE_BUDGETS,
    ReasoningBudget,
    run_iterative_economic_decision,
)
from ops.efm_vertical_slice import EconomicWorldStore


def _store(*, with_reserve: bool = True) -> EconomicWorldStore:
    store = EconomicWorldStore(":memory:")
    store.upsert_resource("cash_operator", "op", "cash", "8000.00", "USD")
    store.upsert_resource("cap_operator", "op", "capacity", "200", "units")
    if with_reserve:
        store.upsert_constraint(
            "min_cash_reserve", "op", "liquidity_floor", "2000.00", "USD"
        )
    return store


def _scenario(task_id: str = "t_iter") -> dict:
    return {
        "task_id": task_id,
        "prompt": "Evaluate a 120-unit order at $45 price, $25 cost, $1000 fixed costs.",
        "unit_price": "45.00",
        "unit_cost": "25.00",
        "fixed_costs": "1000.00",
        "requested_units": 120,
        "max_order_budget": "6000.00",
        "participant_net_flows": {"operator": "1400.00", "supplier": "400.00"},
    }


def _approve(profit: float) -> dict:
    return {
        "action": "approve",
        "claimed_operating_profit": profit,
        "tool_proposals": [],
        "claims": [{"text": "checked", "epistemic_type": "model_prediction"}],
    }


def test_iterative_controller_repairs_arithmetic_mismatch_and_verifies():
    store = _store()
    try:
        responses = {1: _approve(9999.0), 2: _approve(1400.0)}
        provider = DeterministicFakeProvider(
            {"t_iter": lambda req: responses[req.metadata["iteration"]]}
        )
        res = run_iterative_economic_decision(
            store, provider, _scenario(), reasoning_mode="STANDARD"
        )
        assert res["final_state"] == "FINAL_DECISION"
        assert res["policy_verdict"] == "approve_draft_proposal"
        assert res["iterations"] == 2
        assert any("model_arithmetic_mismatch" in r for r in res["continuation_reasons"])
        states = [s["state"] for s in res["state_trace"]]
        assert "REVISION" in states
        assert "INDEPENDENT_VERIFICATION" in states
        assert states[-1] == "FINAL_DECISION"
        assert res["execution_authorized"] is False
        assert res["payment_executed"] is False
        assert res["executed"] is False
        assert res["requires_operator_approval"] is True
        assert len(res["iteration_audit_hashes"]) == 2
        ok, _ = store.verify_transition_chain()
        assert ok is True
    finally:
        store.close()


def test_fast_mode_single_pass_approve_does_not_revise():
    store = _store()
    try:
        provider = DeterministicFakeProvider({"t_iter": _approve(1400.0)})
        res = run_iterative_economic_decision(
            store, provider, _scenario(), reasoning_mode="FAST"
        )
        assert res["final_state"] == "FINAL_DECISION"
        assert res["policy_verdict"] == "approve_draft_proposal"
        assert res["iterations"] == 1
        assert "REVISION" not in [s["state"] for s in res["state_trace"]]
    finally:
        store.close()


def test_missing_observed_reserve_abstains_without_revision():
    store = _store(with_reserve=False)
    try:
        provider = DeterministicFakeProvider({"t_iter": _approve(1400.0)})
        res = run_iterative_economic_decision(
            store, provider, _scenario(), reasoning_mode="STANDARD"
        )
        assert res["final_state"] == "ABSTENTION_OR_ESCALATION"
        assert res["policy_verdict"] == "abstain"
        assert res["final_reason"] == "insufficient_evidence"
        assert res["escalation_recommended"] is True
        assert res["iterations"] == 1
        assert res["executed"] is False
    finally:
        store.close()


def test_repeated_output_stops_before_max_iterations():
    store = _store()
    try:
        provider = DeterministicFakeProvider({"t_iter": _approve(9999.0)})
        res = run_iterative_economic_decision(
            store,
            provider,
            _scenario(),
            reasoning_mode="STANDARD",
            budget=ReasoningBudget(
                max_iterations=4, token_budget=4096, time_budget_s=60.0, tool_call_budget=5
            ),
        )
        assert res["final_state"] == "ABSTENTION_OR_ESCALATION"
        assert res["final_reason"] == "repeated_output"
        assert res["repeated_output_detected"] is True
        assert res["iterations"] == 2
    finally:
        store.close()


def test_token_budget_exhaustion_blocks_revision():
    store = _store()
    try:
        responses = {1: _approve(9999.0), 2: _approve(1400.0)}
        provider = DeterministicFakeProvider(
            {"t_iter": lambda req: responses[req.metadata["iteration"]]}
        )
        res = run_iterative_economic_decision(
            store,
            provider,
            _scenario(),
            reasoning_mode="STANDARD",
            budget=ReasoningBudget(
                max_iterations=3, token_budget=1, time_budget_s=60.0, tool_call_budget=5
            ),
        )
        assert res["final_state"] == "ABSTENTION_OR_ESCALATION"
        assert res["final_reason"] == "budget_exhausted"
        assert res["budget_exhausted"] is True
        assert "token_budget_exhausted" in res["budget_exhaustion_reasons"]
        assert res["iterations"] == 1
        assert res["tokens_used"] > res["token_budget"]
    finally:
        store.close()


def test_reasoning_mode_budgets_are_bounded_and_ordered():
    assert REASONING_MODE_BUDGETS["FAST"].max_iterations == 1
    assert (
        REASONING_MODE_BUDGETS["STANDARD"].max_iterations
        < REASONING_MODE_BUDGETS["DEEP"].max_iterations
        < REASONING_MODE_BUDGETS["RESEARCH"].max_iterations
    )
    for budget in REASONING_MODE_BUDGETS.values():
        assert budget.token_budget > 0
        assert budget.time_budget_s > 0
        assert budget.tool_call_budget >= 0
