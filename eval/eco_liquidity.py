"""Multi-participant liquidity forecasting and capital allocation (C18 / Domain D-VII).

Measures per-participant liquidity headroom (cash + credit_line) across
checkpoint horizons on eco-supply-v1, fits a constrained risk-weighted
working-capital reserve allocator strictly on dev scenarios (zero held-out
leakage), and compares no_reserve, uniform_allocation, and
risk_weighted_allocation on blind held-out disruptions.

All results are strictly synthetic (provenance="simulated",
simulation_counts_as_real_outcome=False, advisory_only=True,
authorizes_execution=False, payment_executed=False).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from env.supply_network import (
    DEV_SCENARIO_FAMILIES,
    HELDOUT_SCENARIO_FAMILIES,
    Intervention,
    simulate_network,
)
from eval.eco_supply import DEFAULT_DEV_SEEDS, DEFAULT_HELDOUT_SEEDS

ANALYSIS_ID = "eco-liquidity-v1"
CONTRACT_VERSION = "1.0.0"
QUANT = Decimal("0.01")
RESERVE_BUDGET = Decimal("2000.00")
MAX_FIRM_CAP = Decimal("1000.00")  # 50% concentration limit
CHECKPOINT_WEEKS: tuple[int, ...] = (4, 8, 12, 16, 20, 26)

PARTICIPANT_IDS: tuple[str, ...] = (
    "supplier_a",
    "supplier_b",
    "producer_a",
    "producer_b",
    "distributor_1",
)


def _q(val: Decimal) -> Decimal:
    return val.quantize(QUANT, rounding=ROUND_HALF_UP)


def _intervention_from_dict(d: dict[str, Any]) -> Intervention:
    return Intervention(
        shared_demand_forecast=float(d["shared_demand_forecast"]),
        order_commitment_ratio=float(d["order_commitment_ratio"]),
        payment_terms_weeks=int(d["payment_terms_weeks"]),
        distributor_inventory_pooling=float(d["distributor_inventory_pooling"]),
        supplier_capacity_reservation=float(d["supplier_capacity_reservation"]),
    )


def measure_liquidity_profiles(
    intervention: Intervention,
    families: tuple[str, ...],
    seeds: tuple[int, ...],
    checkpoints: tuple[int, ...] = CHECKPOINT_WEEKS,
) -> dict[str, Any]:
    """Measure per-participant min cash and min liquidity headroom across episodes."""
    episode_min_headroom: list[dict[str, Decimal]] = []
    overall_min_cash: dict[str, Decimal | None] = {pid: None for pid in PARTICIPANT_IDS}
    overall_min_headroom: dict[str, Decimal | None] = {pid: None for pid in PARTICIPANT_IDS}

    for fam in families:
        for seed in seeds:
            ep_min_hr: dict[str, Decimal | None] = {pid: None for pid in PARTICIPANT_IDS}
            for wk in checkpoints:
                sim = simulate_network(intervention, fam, seed, periods=wk)
                states = sim["final_states"]
                for pid in PARTICIPANT_IDS:
                    cash = Decimal(str(states[pid]["cash"]))
                    credit = Decimal(str(states[pid]["credit_line"]))
                    hr = _q(cash + credit)
                    if ep_min_hr[pid] is None or hr < ep_min_hr[pid]:
                        ep_min_hr[pid] = hr
                    if overall_min_cash[pid] is None or cash < overall_min_cash[pid]:
                        overall_min_cash[pid] = _q(cash)
                    if overall_min_headroom[pid] is None or hr < overall_min_headroom[pid]:
                        overall_min_headroom[pid] = hr
            episode_min_headroom.append({pid: ep_min_hr[pid] for pid in PARTICIPANT_IDS})  # type: ignore[misc]

    return {
        "n_episodes": len(episode_min_headroom),
        "min_cash": {pid: overall_min_cash[pid] for pid in PARTICIPANT_IDS},
        "min_headroom": {pid: overall_min_headroom[pid] for pid in PARTICIPANT_IDS},
        "episode_min_headroom": episode_min_headroom,
    }


def fit_risk_weighted_allocation(
    dev_min_headroom: dict[str, Decimal],
    budget: Decimal = RESERVE_BUDGET,
    max_firm_cap: Decimal = MAX_FIRM_CAP,
) -> dict[str, Decimal]:
    """Allocate reserve budget inversely to dev minimum liquidity headroom.

    Enforces exact budget conservation (sum == budget), non-negativity, and
    per-firm concentration cap (allocation_i <= max_firm_cap).
    """
    if budget < Decimal("0"):
        raise ValueError("budget must be non-negative")
    if max_firm_cap * Decimal(len(PARTICIPANT_IDS)) < budget:
        raise ValueError("budget exceeds total capacity under max_firm_cap")

    # Inverse-headroom risk scores: lower headroom => higher liquidity risk.
    scores: dict[str, Decimal] = {}
    for pid in PARTICIPANT_IDS:
        denom = max(dev_min_headroom[pid], Decimal("1.00"))
        scores[pid] = Decimal("1000000") / denom

    alloc: dict[str, Decimal] = {pid: Decimal("0.00") for pid in PARTICIPANT_IDS}
    remaining = _q(budget)
    uncapped = set(PARTICIPANT_IDS)

    # Water-filling under per-firm cap.
    while uncapped and remaining > Decimal("0.00"):
        total_score = sum((scores[pid] for pid in uncapped), Decimal("0"))
        newly_capped: list[str] = []
        for pid in sorted(uncapped):
            proposed = _q(alloc[pid] + remaining * scores[pid] / total_score)
            if proposed >= max_firm_cap:
                newly_capped.append(pid)
        if newly_capped:
            for pid in newly_capped:
                delta = _q(max_firm_cap - alloc[pid])
                alloc[pid] = _q(max_firm_cap)
                remaining = _q(remaining - delta)
                uncapped.remove(pid)
        else:
            for pid in sorted(uncapped):
                add = _q(remaining * scores[pid] / total_score)
                alloc[pid] = _q(alloc[pid] + add)
            remaining = Decimal("0.00")
            break

    # Exact cent reconciliation on highest-risk participant with cap headroom.
    diff = _q(budget - sum(alloc.values(), Decimal("0")))
    if diff != Decimal("0.00"):
        ranked = sorted(PARTICIPANT_IDS, key=lambda p: (-scores[p], p))
        for pid in ranked:
            candidate = _q(alloc[pid] + diff)
            if Decimal("0.00") <= candidate <= max_firm_cap:
                alloc[pid] = candidate
                break

    return alloc


def evaluate_allocation_policy(
    allocations: dict[str, Decimal],
    heldout_profile: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate bottleneck liquidity headroom under a given reserve allocation."""
    ep_bottlenecks: list[Decimal] = []
    min_by_firm: dict[str, Decimal | None] = {pid: None for pid in PARTICIPANT_IDS}

    for ep in heldout_profile["episode_min_headroom"]:
        ep_hr = {pid: _q(ep[pid] + allocations[pid]) for pid in PARTICIPANT_IDS}
        ep_bottlenecks.append(min(ep_hr.values()))
        for pid in PARTICIPANT_IDS:
            if min_by_firm[pid] is None or ep_hr[pid] < min_by_firm[pid]:
                min_by_firm[pid] = ep_hr[pid]

    worst_bottleneck = min(ep_bottlenecks)
    mean_bottleneck = _q(sum(ep_bottlenecks, Decimal("0")) / Decimal(len(ep_bottlenecks)))
    return {
        "allocations": {pid: str(_q(allocations[pid])) for pid in PARTICIPANT_IDS},
        "allocation_sum": str(_q(sum(allocations.values(), Decimal("0")))),
        "worst_case_bottleneck_headroom": str(_q(worst_bottleneck)),
        "mean_bottleneck_headroom": str(_q(mean_bottleneck)),
        "min_headroom_by_participant": {pid: str(_q(min_by_firm[pid])) for pid in PARTICIPANT_IDS},  # type: ignore[arg-type]
    }


def run_eco_liquidity_analysis(
    supply_results_path: Path | str = Path("evaluation/eco_supply_v1/results.json"),
    output_path: Path | str | None = None,
) -> dict[str, Any]:
    """Run dev-fitted liquidity forecasting & capital allocation across eco-supply-v1 arms."""
    src = Path(supply_results_path)
    supply = json.loads(src.read_text(encoding="utf-8"))
    uniform_alloc = {pid: _q(RESERVE_BUDGET / Decimal(len(PARTICIPANT_IDS))) for pid in PARTICIPANT_IDS}
    zero_alloc = {pid: Decimal("0.00") for pid in PARTICIPANT_IDS}

    arms_out: dict[str, Any] = {}
    risk_wins = 0
    arm_names = ("deterministic_baseline", "conventional_optimization", "ai_assisted_design")

    for arm_name in arm_names:
        iv = _intervention_from_dict(supply["arms"][arm_name]["intervention"])
        dev_prof = measure_liquidity_profiles(iv, DEV_SCENARIO_FAMILIES, DEFAULT_DEV_SEEDS)
        ho_prof = measure_liquidity_profiles(iv, HELDOUT_SCENARIO_FAMILIES, DEFAULT_HELDOUT_SEEDS)

        risk_alloc = fit_risk_weighted_allocation(dev_prof["min_headroom"])
        pol_none = evaluate_allocation_policy(zero_alloc, ho_prof)
        pol_uniform = evaluate_allocation_policy(uniform_alloc, ho_prof)
        pol_risk = evaluate_allocation_policy(risk_alloc, ho_prof)

        gain_vs_uniform = _q(
            Decimal(pol_risk["worst_case_bottleneck_headroom"])
            - Decimal(pol_uniform["worst_case_bottleneck_headroom"])
        )
        if gain_vs_uniform > Decimal("0.00"):
            risk_wins += 1

        arms_out[arm_name] = {
            "dev_min_headroom": {pid: str(dev_prof["min_headroom"][pid]) for pid in PARTICIPANT_IDS},
            "heldout_min_cash_unallocated": {pid: str(ho_prof["min_cash"][pid]) for pid in PARTICIPANT_IDS},
            "policies": {
                "no_reserve": pol_none,
                "uniform_allocation": pol_uniform,
                "risk_weighted_allocation": pol_risk,
            },
            "risk_weighted_worst_headroom_gain_vs_uniform": str(gain_vs_uniform),
        }

    selected_policy = "risk_weighted_allocation" if risk_wins == len(arm_names) else "uniform_allocation"
    report: dict[str, Any] = {
        "analysis_id": ANALYSIS_ID,
        "contract_version": CONTRACT_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_experiment": supply.get("experiment_id", "eco-supply-v1"),
        "source_results_path": str(src),
        "reserve_budget": str(RESERVE_BUDGET),
        "max_firm_cap": str(MAX_FIRM_CAP),
        "checkpoints_weeks": list(CHECKPOINT_WEEKS),
        "provenance": "simulated",
        "simulation_counts_as_real_outcome": False,
        "advisory_only": True,
        "authorizes_execution": False,
        "payment_executed": False,
        "arms": arms_out,
        "selected_allocator": selected_policy,
    }

    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def verify_liquidity_results(data: dict[str, Any]) -> tuple[bool, list[str]]:
    """Verify provenance, safety flags, budget conservation, and cap invariants."""
    errors: list[str] = []
    if data.get("analysis_id") != ANALYSIS_ID:
        errors.append(f"analysis_id must be {ANALYSIS_ID!r}")
    if data.get("provenance") != "simulated":
        errors.append("provenance must be 'simulated'")
    if data.get("simulation_counts_as_real_outcome") is not False:
        errors.append("simulation_counts_as_real_outcome must be False")
    if (
        data.get("advisory_only") is not True
        or data.get("authorizes_execution") is not False
        or data.get("payment_executed") is not False
    ):
        errors.append("must be advisory_only=True, authorizes_execution=False, payment_executed=False")

    budget = Decimal(str(data.get("reserve_budget", "-1")))
    cap = Decimal(str(data.get("max_firm_cap", "-1")))
    arms = data.get("arms")
    expected_arms = ("deterministic_baseline", "conventional_optimization", "ai_assisted_design")
    if not isinstance(arms, dict) or not all(a in arms for a in expected_arms):
        errors.append("arms must include all three eco-supply-v1 arms")
        return False, errors

    for arm_name in expected_arms:
        policies = arms[arm_name].get("policies", {})
        for pol_name, expected_sum in (
            ("no_reserve", Decimal("0.00")),
            ("uniform_allocation", budget),
            ("risk_weighted_allocation", budget),
        ):
            pol = policies.get(pol_name)
            if not isinstance(pol, dict):
                errors.append(f"{arm_name}.{pol_name}: missing policy")
                continue
            allocs = pol.get("allocations")
            if not isinstance(allocs, dict) or set(allocs.keys()) != set(PARTICIPANT_IDS):
                errors.append(f"{arm_name}.{pol_name}: allocations must cover all participants")
                continue
            total = Decimal("0.00")
            for pid in PARTICIPANT_IDS:
                v = Decimal(str(allocs[pid]))
                if v < Decimal("0.00") or v > cap:
                    errors.append(f"{arm_name}.{pol_name}: allocation {pid}={v} out of [0, {cap}]")
                total += v
            if _q(total) != _q(expected_sum):
                errors.append(f"{arm_name}.{pol_name}: allocation sum {total} != {expected_sum}")
            min_by = pol.get("min_headroom_by_participant") or {}
            if set(min_by.keys()) != set(PARTICIPANT_IDS):
                errors.append(f"{arm_name}.{pol_name}: min_headroom_by_participant incomplete")
                continue
            computed_worst = min(Decimal(str(min_by[pid])) for pid in PARTICIPANT_IDS)
            if computed_worst != Decimal(str(pol.get("worst_case_bottleneck_headroom", "-999999"))):
                errors.append(f"{arm_name}.{pol_name}: worst_case_bottleneck_headroom mismatch")

    return len(errors) == 0, errors
