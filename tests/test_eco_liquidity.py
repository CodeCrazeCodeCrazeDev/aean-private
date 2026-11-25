"""Tests for eco-liquidity-v1 forecasting & capital allocation (C18 / Domain D-VII)."""

from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path

import pytest

from env.supply_network import Intervention
from eval.eco_liquidity import (
    MAX_FIRM_CAP,
    PARTICIPANT_IDS,
    RESERVE_BUDGET,
    fit_risk_weighted_allocation,
    measure_liquidity_profiles,
    verify_liquidity_results,
)
from scripts.eco_liquidity_analysis import main as cli_main

RESULTS_PATH = Path("evaluation/eco_liquidity_v1/results.json")


def test_risk_weighted_allocation_conserves_budget_and_enforces_cap():
    # Extreme imbalance triggers water-filling cap on supplier_a.
    headrooms = {
        "supplier_a": Decimal("10.00"),
        "supplier_b": Decimal("5000.00"),
        "producer_a": Decimal("5000.00"),
        "producer_b": Decimal("5000.00"),
        "distributor_1": Decimal("5000.00"),
    }
    alloc = fit_risk_weighted_allocation(headrooms, budget=RESERVE_BUDGET, max_firm_cap=MAX_FIRM_CAP)
    assert sum(alloc.values(), Decimal("0")) == RESERVE_BUDGET
    assert alloc["supplier_a"] == MAX_FIRM_CAP
    for pid in PARTICIPANT_IDS:
        assert Decimal("0.00") <= alloc[pid] <= MAX_FIRM_CAP


def test_fit_risk_weighted_allocation_rejects_infeasible_cap():
    headrooms = {pid: Decimal("1000.00") for pid in PARTICIPANT_IDS}
    with pytest.raises(ValueError):
        fit_risk_weighted_allocation(headrooms, budget=Decimal("5000.00"), max_firm_cap=Decimal("500.00"))


def test_measure_liquidity_profiles_is_deterministic():
    p1 = measure_liquidity_profiles(Intervention(), ("demand_shock",), (201,), checkpoints=(4, 12, 26))
    p2 = measure_liquidity_profiles(Intervention(), ("demand_shock",), (201,), checkpoints=(4, 12, 26))
    assert p1 == p2
    for pid in PARTICIPANT_IDS:
        assert p1["min_headroom"][pid] >= p1["min_cash"][pid]


def test_tracked_results_artifact_is_valid_and_simulated():
    assert RESULTS_PATH.exists()
    data = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    ok, errs = verify_liquidity_results(data)
    assert ok, f"unexpected verification errors: {errs}"
    assert data["provenance"] == "simulated"
    assert data["simulation_counts_as_real_outcome"] is False
    assert data["advisory_only"] is True
    assert data["authorizes_execution"] is False
    assert data["payment_executed"] is False


def test_verifier_rejects_tampered_safety_budget_cap_and_bottleneck():
    data = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))

    bad_pay = copy.deepcopy(data)
    bad_pay["payment_executed"] = True
    assert verify_liquidity_results(bad_pay)[0] is False

    bad_sum = copy.deepcopy(data)
    bad_sum["arms"]["ai_assisted_design"]["policies"]["risk_weighted_allocation"]["allocations"]["supplier_a"] = "999.00"
    assert verify_liquidity_results(bad_sum)[0] is False

    bad_cap = copy.deepcopy(data)
    allocs = bad_cap["arms"]["ai_assisted_design"]["policies"]["risk_weighted_allocation"]["allocations"]
    allocs["supplier_a"] = "1500.00"
    allocs["supplier_b"] = "500.00"
    allocs["producer_a"] = "0.00"
    allocs["producer_b"] = "0.00"
    allocs["distributor_1"] = "0.00"
    assert verify_liquidity_results(bad_cap)[0] is False

    bad_worst = copy.deepcopy(data)
    bad_worst["arms"]["ai_assisted_design"]["policies"]["risk_weighted_allocation"]["worst_case_bottleneck_headroom"] = "99999.00"
    assert verify_liquidity_results(bad_worst)[0] is False


def test_cli_verify_and_show_succeed():
    assert cli_main(["verify", "--output", str(RESULTS_PATH)]) == 0
    assert cli_main(["show", "--output", str(RESULTS_PATH)]) == 0
