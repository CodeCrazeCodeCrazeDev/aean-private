"""Tests for eco-incentive-v1 mechanism-design & strategic-adoption analysis (G10 / C15)."""

from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path

from env.supply_network import Intervention
from eval.eco_incentive import (
    PARTICIPANT_IDS,
    analyze_intervention_incentives,
    compute_budget_balanced_transfers,
    verify_incentive_results,
)
from scripts.eco_incentive_analysis import main as cli_main

RESULTS_PATH = Path("evaluation/eco_incentive_v1/results.json")


def test_budget_balanced_transfers_feasible_on_positive_surplus():
    deltas = {
        "supplier_a": Decimal("-100.00"),
        "supplier_b": Decimal("250.00"),
        "producer_a": Decimal("-50.00"),
        "producer_b": Decimal("80.00"),
        "distributor_1": Decimal("20.00"),
    }
    res = compute_budget_balanced_transfers(deltas)
    assert res["feasible"] is True
    assert res["transfer_sum"] == "0.00"
    assert res["required_external_subsidy"] == "0.00"
    for pid in PARTICIPANT_IDS:
        assert Decimal(res["post_transfer_deltas"][pid]) >= Decimal("0.00")
    total_t = sum(Decimal(v) for v in res["transfers"].values())
    assert total_t == Decimal("0.00")


def test_budget_balanced_transfers_impossible_on_negative_surplus():
    deltas = {
        "supplier_a": Decimal("-200.00"),
        "supplier_b": Decimal("50.00"),
        "producer_a": Decimal("-100.00"),
        "producer_b": Decimal("-10.00"),
        "distributor_1": Decimal("0.00"),
    }
    res = compute_budget_balanced_transfers(deltas)
    assert res["feasible"] is False
    assert res["aggregate_surplus_delta"] == "-260.00"
    assert res["required_external_subsidy"] == "260.00"
    assert res["transfers"] is None


def test_unchanged_network_is_self_enforcing_and_deterministic():
    r1 = analyze_intervention_incentives(Intervention(), ("demand_shock",), (201, 202))
    r2 = analyze_intervention_incentives(Intervention(), ("demand_shock",), (201, 202))
    assert r1 == r2
    assert r1["direct_individual_rationality"] is True
    assert r1["unilateral_defection"]["nash_stable"] is True
    assert r1["mechanism_verdict"] == "self_enforcing_adoption"
    assert all(v == "0.00" for v in r1["profit_deltas"].values())


def test_tracked_results_artifact_is_valid_and_simulated():
    assert RESULTS_PATH.exists()
    data = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    ok, errs = verify_incentive_results(data)
    assert ok, f"unexpected verification errors: {errs}"
    assert data["provenance"] == "simulated"
    assert data["simulation_counts_as_real_outcome"] is False
    assert data["advisory_only"] is True
    assert data["authorizes_execution"] is False


def test_verifier_rejects_tampered_provenance_and_budget_imbalance():
    data = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))

    bad_prov = copy.deepcopy(data)
    bad_prov["simulation_counts_as_real_outcome"] = True
    ok, _ = verify_incentive_results(bad_prov)
    assert ok is False

    bad_surplus = copy.deepcopy(data)
    bad_surplus["arms"]["conventional_optimization"]["heldout"]["budget_balanced_transfers"]["feasible"] = True
    ok2, _ = verify_incentive_results(bad_surplus)
    assert ok2 is False

    bad_sum = copy.deepcopy(data)
    bad_sum["arms"]["ai_assisted_design"]["heldout"]["budget_balanced_transfers"]["transfers"]["supplier_a"] = "999.99"
    ok3, _ = verify_incentive_results(bad_sum)
    assert ok3 is False


def test_cli_verify_and_show_succeed():
    assert cli_main(["verify", "--output", str(RESULTS_PATH)]) == 0
    assert cli_main(["show", "--output", str(RESULTS_PATH)]) == 0


def test_verifier_rejects_empty_transfers_with_fabricated_post_deltas():
    data = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    tampered = copy.deepcopy(data)
    bbt = tampered["arms"]["ai_assisted_design"]["heldout"]["budget_balanced_transfers"]
    bbt["transfers"] = {}
    ok, errs = verify_incentive_results(tampered)
    assert ok is False
    assert any("transfers must cover all participants" in e for e in errs)

    tampered2 = copy.deepcopy(data)
    bbt2 = tampered2["arms"]["ai_assisted_design"]["heldout"]["budget_balanced_transfers"]
    bbt2["transfers"] = {pid: "0.00" for pid in PARTICIPANT_IDS}
    ok2, errs2 = verify_incentive_results(tampered2)
    assert ok2 is False
    assert any("!= delta+transfer=" in e or "post-transfer IR violated" in e for e in errs2)


def test_shared_network_levers_are_reported_under_tier_coalition_not_single_firm_defection():
    data = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    ud = data["arms"]["ai_assisted_design"]["heldout"]["unilateral_defection"]
    assert ud["exclusive_single_firm_scope"] is True
    for pid in ("supplier_a", "supplier_b", "producer_a", "producer_b"):
        assert ud["by_participant"][pid]["reverted_levers"] == []
    assert "network_forecast_sharing" in ud["tier_coalition_rollbacks"]
    assert ud["tier_coalition_rollbacks"]["network_forecast_sharing"]["scope"] == "tier_coalition"


def test_payment_terms_and_order_commitment_are_network_rollbacks_with_all_affected_firms():
    from eval.eco_incentive import EXCLUSIVE_FIRM_LEVERS, SHARED_TIER_LEVERS

    assert EXCLUSIVE_FIRM_LEVERS["distributor_1"] == ("distributor_inventory_pooling",)
    assert "network_payment_terms" in SHARED_TIER_LEVERS
    assert set(SHARED_TIER_LEVERS["network_payment_terms"]["members"]) == set(PARTICIPANT_IDS)
    assert set(SHARED_TIER_LEVERS["network_forecast_sharing"]["members"]) == set(PARTICIPANT_IDS)
    assert "distributor_1" in SHARED_TIER_LEVERS["order_commitment_contract"]["members"]
