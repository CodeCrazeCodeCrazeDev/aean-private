"""Tests for eco-supply-v1 supply-network simulator, harness, and verifier."""

from __future__ import annotations

from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path

import pytest

from env.supply_network import (
    ALL_SCENARIO_FAMILIES,
    DEV_SCENARIO_FAMILIES,
    HELDOUT_SCENARIO_FAMILIES,
    PARTICIPANT_IDS,
    PERIODS,
    SIMULATED_PROVENANCE,
    UNCHANGED_INTERVENTION,
    FirmState,
    Intervention,
    _apply_cash_and_solvency,
    simulate_network,
)
from eval.eco_supply import (
    BudgetExceededError,
    BudgetedSimulator,
    HeldoutLeakageError,
    run_experiment,
)
from scripts.eco_supply_experiment import RESULTS_REL, ROOT, verify_results


def _load_results() -> dict:
    return json.loads((ROOT / RESULTS_REL).read_text(encoding="utf-8"))


def test_simulator_deterministic_and_exact_decimal():
    r1 = simulate_network(UNCHANGED_INTERVENTION, "baseline_demand", 101)
    r2 = simulate_network(UNCHANGED_INTERVENTION, "baseline_demand", 101)
    assert r1 == r2
    assert r1["provenance"] == SIMULATED_PROVENANCE
    assert r1["periods"] == PERIODS
    assert r1["constraint_violations"] == 0
    for key in ("total_firm_profit", "consumer_surplus", "total_surplus", "coordination_cost"):
        d = Decimal(r1[key])
        assert d == d.quantize(Decimal("0.01"))
    for fid in PARTICIPANT_IDS:
        assert fid in r1["participant_profits"]
        st = r1["final_states"][fid]
        for req in ("inventory", "capacity", "cash", "credit_line", "open_contracts", "backlog"):
            assert req in st


def test_all_scenario_families_run_cleanly():
    assert set(DEV_SCENARIO_FAMILIES).isdisjoint(set(HELDOUT_SCENARIO_FAMILIES))
    assert len(HELDOUT_SCENARIO_FAMILIES) == 3
    for fam in ALL_SCENARIO_FAMILIES:
        r = simulate_network(UNCHANGED_INTERVENTION, fam, 101)
        assert r["total_demand"] > 0
        assert 0.0 <= r["unmet_demand_fraction"] <= 1.0
        assert abs((r["fill_rate"] + r["unmet_demand_fraction"]) - 1.0) < 1e-9


def test_out_of_bounds_intervention_records_hard_constraint_violation():
    bad = Intervention(shared_demand_forecast=1.5, supplier_capacity_reservation=0.9)
    assert len(bad.constraint_violations()) == 2
    r = simulate_network(bad, "baseline_demand", 101)
    assert r["constraint_violations"] >= 2


def test_solvency_floor_triggers_insolvency_when_credit_exhausted():
    f = FirmState(
        firm_id="test_firm",
        role="supplier",
        inventory=10,
        capacity=50,
        cash=Decimal("-500.00"),
        credit_line=Decimal("200.00"),
        unit_cost=Decimal("5.00"),
        sell_price=Decimal("10.00"),
        fixed_cost=Decimal("100.00"),
        holding_cost=Decimal("0.10"),
    )
    violations = _apply_cash_and_solvency(f, credit_cap=Decimal("200.00"), interest_rate=Decimal("0.01"))
    assert violations == 0
    assert f.credit_drawn == Decimal("200.00")
    assert f.cash == Decimal("-300.00")
    assert f.insolvent is True
    assert f.insolvency_weeks == 1


def test_budgeted_simulator_enforces_budget_and_blocks_heldout():
    sim = BudgetedSimulator(allowed_families=DEV_SCENARIO_FAMILIES, budget=2)
    sim.run(UNCHANGED_INTERVENTION, "baseline_demand", 101)
    sim.run(UNCHANGED_INTERVENTION, "seasonal_demand", 101)
    with pytest.raises(BudgetExceededError):
        sim.run(UNCHANGED_INTERVENTION, "baseline_demand", 102)

    sim2 = BudgetedSimulator(allowed_families=DEV_SCENARIO_FAMILIES, budget=10)
    for held_fam in HELDOUT_SCENARIO_FAMILIES:
        with pytest.raises(HeldoutLeakageError):
            sim2.run(UNCHANGED_INTERVENTION, held_fam, 201)


def test_recorded_results_artifact_verifies():
    data = _load_results()
    check = verify_results(data)
    assert check["valid"] is True, check["errors"]
    assert data["provenance"] == "simulated"
    assert data["simulation_counts_as_real_outcome"] is False
    assert data["verdict"] == "keep_conventional_optimizer"
    assert data["selected_arm"] == "conventional_optimization"


def test_verify_rejects_tampered_real_outcome_or_provenance():
    d1 = deepcopy(_load_results())
    d1["simulation_counts_as_real_outcome"] = True
    assert not verify_results(d1)["valid"]

    d2 = deepcopy(_load_results())
    d2["provenance"] = "observed"
    assert not verify_results(d2)["valid"]


def test_verify_rejects_budget_breach_and_verdict_tampering():
    d1 = deepcopy(_load_results())
    d1["arms"]["conventional_optimization"]["simulator_calls"] = 2001
    assert not verify_results(d1)["valid"]

    d2 = deepcopy(_load_results())
    d2["verdict"] = "ai_assisted_design_selected_sim_only"
    d2["selected_arm"] = "ai_assisted_design"
    assert not verify_results(d2)["valid"]


def test_verify_rejects_overlapping_families_and_too_few_seeds():
    d1 = deepcopy(_load_results())
    d1["heldout_scenario_families"] = ["baseline_demand", "supplier_outage", "credit_tightening"]
    assert not verify_results(d1)["valid"]

    d2 = deepcopy(_load_results())
    d2["heldout_seeds"] = [201, 202, 203]
    assert not verify_results(d2)["valid"]


def test_experiment_reproduces_recorded_results_deterministically():
    recorded = _load_results()
    fresh = run_experiment(
        dev_seeds=tuple(recorded["dev_seeds"]),
        heldout_seeds=tuple(recorded["heldout_seeds"]),
        budget=recorded["simulator_call_budget"],
    )
    assert fresh["verdict"] == recorded["verdict"]
    assert fresh["selected_arm"] == recorded["selected_arm"]
    for name in ("deterministic_baseline", "conventional_optimization", "ai_assisted_design"):
        assert fresh["arms"][name]["intervention"] == recorded["arms"][name]["intervention"]
        assert fresh["arms"][name]["simulator_calls"] == recorded["arms"][name]["simulator_calls"]
        assert fresh["arms"][name]["heldout"] == recorded["arms"][name]["heldout"]
        assert fresh["arms"][name]["accepted"] == recorded["arms"][name]["accepted"]


def test_order_commitment_convex_combination_does_not_inflate():
    # At raw_dist_order == 150 and c_commit == 0.875, convex blend stays 150 (not ~209)
    r0 = simulate_network(UNCHANGED_INTERVENTION, "baseline_demand", 101)
    r1 = simulate_network(Intervention(order_commitment_ratio=0.875), "baseline_demand", 101)
    # Distributor ending inventory should not balloon by hundreds of excess units
    assert r1["final_states"]["distributor_1"]["inventory"] < r0["final_states"]["distributor_1"]["inventory"] + 150


def test_distributor_accounts_for_open_producer_backlog():
    # Under supplier_outage, distributor should not accumulate unbounded excess stock after recovery
    r = simulate_network(UNCHANGED_INTERVENTION, "supplier_outage", 201)
    assert r["final_states"]["distributor_1"]["inventory"] < 300


def test_customer_backlog_expires_after_max_backlog_weeks():
    # Total fulfilled + lost + final remaining backlog must equal total demand
    r = simulate_network(UNCHANGED_INTERVENTION, "demand_shock", 204)
    end_bl = r["final_states"]["distributor_1"]["backlog"]
    assert r["total_fulfilled"] + r["total_lost"] + end_bl == r["total_demand"]


def test_intervention_space_matches_five_preregistered_levers():
    from env.supply_network import INTERVENTION_BOUNDS
    from eval.eco_supply import PARAM_NAMES
    expected = (
        "shared_demand_forecast",
        "order_commitment_ratio",
        "payment_terms_weeks",
        "distributor_inventory_pooling",
        "supplier_capacity_reservation",
    )
    assert PARAM_NAMES == expected
    assert tuple(INTERVENTION_BOUNDS.keys()) == expected


def test_surrogate_snaps_payment_terms_to_simulated_integer_values(monkeypatch):
    import eval.eco_supply as es
    seen_payment_u = []
    orig_fit = es._fit_ridge

    def spy_fit(X, y, lam=0.05):
        for row in X:
            # feature index 1+2 = 3 is normalized payment_terms_weeks (0, 0.25, 0.5, 0.75, 1.0)
            seen_payment_u.append(row[3])
        return orig_fit(X, y, lam=lam)

    monkeypatch.setattr(es, "_fit_ridge", spy_fit)
    sim = BudgetedSimulator(allowed_families=DEV_SCENARIO_FAMILIES, budget=250)
    es.run_ai_assisted_design(sim, dev_seeds=(101, 102, 103, 104))
    assert seen_payment_u
    for u_val in seen_payment_u:
        assert abs(u_val * 4.0 - round(u_val * 4.0)) < 1e-9


def test_verify_rejects_out_of_bounds_or_extra_lever_intervention():
    d1 = deepcopy(_load_results())
    d1["arms"]["conventional_optimization"]["intervention"]["supplier_capacity_reservation"] = 1.0
    assert not verify_results(d1)["valid"]

    d2 = deepcopy(_load_results())
    d2["arms"]["conventional_optimization"]["intervention"]["safety_stock_weeks"] = 0.5
    assert not verify_results(d2)["valid"]
