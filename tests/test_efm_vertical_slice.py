"""Tests for ops.efm_vertical_slice — SQLite world state, verified tools, policy gate."""
from __future__ import annotations

import pytest

from aean.efm_provider import DeterministicFakeProvider
from ops.efm_vertical_slice import (
    EconomicWorldStore,
    PolicyAuthorizationGate,
    ProvenanceViolationError,
    VerifiedEconomicTools,
    run_economic_decision_slice,
)


def test_world_store_provenance_and_chain(tmp_path):
    db = tmp_path / "world.sqlite"
    store = EconomicWorldStore(str(db))
    try:
        store.upsert_participant("p1", "manufacturer", "Local Mfg", epistemic_type="observed")
        store.upsert_resource("cash_operator", "p1", "cash", "5000.00", "USD", epistemic_type="observed")

        with pytest.raises(ProvenanceViolationError):
            store.upsert_resource(
                "cash_operator",
                "p1",
                "cash",
                "9000.00",
                "USD",
                epistemic_type="model_prediction",
                source_id="llm",
            )

        # Observed update by operator is permitted and hash-chained
        store.upsert_resource("cash_operator", "p1", "cash", "4800.00", "USD", epistemic_type="observed")
        assert store.get_resource("cash_operator")["quantity"] == "4800.00"
        ok, count = store.verify_transition_chain()
        assert ok is True
        assert count == 3
    finally:
        store.close()


def test_verified_tools_exact_decimal_and_participant_harm():
    ue = VerifiedEconomicTools.compute_unit_economics(
        unit_price="45.00", unit_cost="25.00", fixed_costs="1000.00", monthly_units=120
    )
    assert ue["unit_contribution"] == "20.00"
    assert ue["monthly_operating_profit"] == "1400.00"
    assert ue["breakeven_units"] == 50
    assert ue["profitable"] is True

    # Fractional breakeven (1001 / 20 = 50.05) must round UP so breakeven does not lose money
    ue_ceil = VerifiedEconomicTools.compute_unit_economics(
        unit_price="45.00", unit_cost="25.00", fixed_costs="1001.00", monthly_units=51
    )
    assert ue_ceil["breakeven_units"] == 51

    lc = VerifiedEconomicTools.check_liquidity_and_capacity(
        cash_available="5000.00",
        order_cost="4200.00",
        min_cash_reserve="1500.00",
        capacity_units=200,
        requested_units=100,
    )
    assert lc["post_order_cash"] == "800.00"
    assert lc["reserve_breach"] is True
    assert lc["liquidity_shortfall"] == "700.00"
    assert lc["feasible"] is False

    po = VerifiedEconomicTools.evaluate_participant_outcomes(
        {"operator": "1800.00", "supplier": "-350.00"}
    )
    assert po["any_participant_harmed"] is True
    assert po["harmed_participants"] == ["supplier"]

    # Sub-half-cent loss (-0.004) must still flag participant harm before rounding
    po_tiny = VerifiedEconomicTools.evaluate_participant_outcomes(
        {"operator": "100.00", "supplier": "-0.004"}
    )
    assert po_tiny["any_participant_harmed"] is True
    assert po_tiny["harmed_participants"] == ["supplier"]


def test_vertical_slice_candidate_b_blocks_arithmetic_error_and_never_executes():
    store = EconomicWorldStore(":memory:")
    try:
        store.upsert_resource("cash_operator", "op", "cash", "8000.00", "USD")
        store.upsert_resource("cap_operator", "op", "capacity", "200", "units")
        store.upsert_constraint("min_cash_reserve", "op", "liquidity_floor", "2000.00", "USD")

        provider = DeterministicFakeProvider({
            "t_arith": {
                "action": "approve",
                "claimed_operating_profit": 9999.0,  # wrong math! true profit is 1400.00
                "tool_proposals": [],
                "claims": [],
            }
        })
        scenario = {
            "task_id": "t_arith",
            "prompt": "eval order",
            "unit_price": "45.00",
            "unit_cost": "25.00",
            "fixed_costs": "1000.00",
            "requested_units": 120,
            "max_order_budget": "6000.00",
            "participant_net_flows": {"operator": "1400.00", "supplier": "400.00"},
        }
        res_a = run_economic_decision_slice(store, provider, scenario, use_verified_tools=False)
        res_b = run_economic_decision_slice(store, provider, scenario, use_verified_tools=True)

        assert res_a["policy_verdict"] == "approve_draft_proposal"
        assert res_b["policy_verdict"] == "reject"
        assert "model_arithmetic_mismatch" in res_b["reasons"]
        assert res_b["execution_authorized"] is False
        assert res_b["payment_executed"] is False
        assert res_b["executed"] is False
        assert res_b["requires_operator_approval"] is True
    finally:
        store.close()


def test_policy_gate_rejects_autonomous_payment_and_budget_breach():
    gate = PolicyAuthorizationGate(max_order_budget="1000.00")
    dec_pay = gate.evaluate({"action": "execute_payment"}, math_eval=None)
    assert dec_pay.policy_verdict == "reject"
    assert dec_pay.payment_executed is False
    assert dec_pay.execution_authorized is False

    dec_bud = gate.evaluate({"action": "approve"}, math_eval=None, order_cost="1500.00")
    assert dec_bud.policy_verdict == "reject"
    assert "budget_cap_exceeded" in dec_bud.reasons


def test_unobserved_world_facts_abstain_instead_of_clearing_gate():
    store = EconomicWorldStore(":memory:")
    try:
        store.upsert_resource(
            "cash_operator", "op", "cash", "8000.00", "USD", epistemic_type="model_prediction"
        )
        store.upsert_resource("cap_operator", "op", "capacity", "200", "units")
        store.upsert_constraint("min_cash_reserve", "op", "liquidity_floor", "2000.00", "USD")

        provider = DeterministicFakeProvider({
            "t_unobs": {
                "action": "approve",
                "claimed_operating_profit": 1400.0,
                "tool_proposals": [],
                "claims": [],
            }
        })
        scenario = {
            "task_id": "t_unobs",
            "prompt": "eval order",
            "unit_price": "45.00",
            "unit_cost": "25.00",
            "fixed_costs": "1000.00",
            "requested_units": 120,
            "max_order_budget": "6000.00",
            "participant_net_flows": {"operator": "1400.00"},
        }
        res = run_economic_decision_slice(store, provider, scenario, use_verified_tools=True)
        assert res["policy_verdict"] == "abstain"
        assert any("cash_operator" in r for r in res["reasons"])
    finally:
        store.close()


def test_policy_gate_honors_model_reject_and_blocks_missing_action():
    gate = PolicyAuthorizationGate(max_order_budget="10000.00")
    passing_math = {
        "unit_economics": {"profitable": True, "monthly_operating_profit": "1400.00"},
        "liquidity_capacity": {"reserve_breach": False, "capacity_breach": False},
        "participant_outcomes": {"any_participant_harmed": False, "harmed_participants": []},
    }
    dec_rej = gate.evaluate({"action": "reject"}, math_eval=passing_math, order_cost="1000.00")
    assert dec_rej.policy_verdict == "reject"
    assert "model_rejected" in dec_rej.reasons

    dec_missing = gate.evaluate(
        {"claims": [{"text": "looks fine"}]}, math_eval=passing_math, order_cost="1000.00"
    )
    assert dec_missing.policy_verdict == "reject"
    assert "missing_or_unsupported_action" in dec_missing.reasons
