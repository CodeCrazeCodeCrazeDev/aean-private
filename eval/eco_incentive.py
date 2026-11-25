"""Mechanism-design and strategic-adoption analysis for eco-supply-v1 (G10 / C15).

Evaluates whether interventions from eco-supply-v1 satisfy:
1. Direct Individual Rationality (IR): every participant gains or breaks even
   relative to the unchanged network without side payments.
2. Budget-Balanced Transfer Feasibility: whether a strictly zero-sum transfer
   vector (sum(t_i) == 0) exists to make every participant individually rational
   (feasible iff aggregate participant surplus delta >= 0).
3. Unilateral Defection / Strategic Stability: whether any participant can
   profitably deviate by reverting its controllable intervention lever(s) to the
   unchanged baseline while all other levers remain active.

All results are strictly synthetic (provenance="simulated",
simulation_counts_as_real_outcome=False) and advisory-only.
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

ANALYSIS_ID = "eco-incentive-v1"
CONTRACT_VERSION = "1.0.0"
QUANT = Decimal("0.01")

PARTICIPANT_IDS: tuple[str, ...] = (
    "supplier_a",
    "supplier_b",
    "producer_a",
    "producer_b",
    "distributor_1",
)

# Exclusive single-firm levers: only distributor_1 is a sole-firm tier in
# env/supply_network.py, so only its exclusive levers represent a true
# single-firm unilateral defection without simultaneously altering other firms'
# policy parameters.
EXCLUSIVE_FIRM_LEVERS: dict[str, tuple[str, ...]] = {
    "supplier_a": (),
    "supplier_b": (),
    "producer_a": (),
    "producer_b": (),
    "distributor_1": ("distributor_inventory_pooling",),
}

# Shared tier/network levers that affect multiple firms simultaneously in
# env/supply_network.py; reverting them is a tier/coalition rollback covering
# every directly affected firm, not a single-firm unilateral defection.
SHARED_TIER_LEVERS: dict[str, dict[str, Any]] = {
    "capacity_reservation_contract": {
        "members": PARTICIPANT_IDS,
        "levers": ("supplier_capacity_reservation",),
    },
    "order_commitment_contract": {
        "members": ("producer_a", "producer_b", "distributor_1"),
        "levers": ("order_commitment_ratio",),
    },
    "network_forecast_sharing": {
        "members": PARTICIPANT_IDS,
        "levers": ("shared_demand_forecast",),
    },
    "network_payment_terms": {
        "members": PARTICIPANT_IDS,
        "levers": ("payment_terms_weeks",),
    },
}

REFERENCE_DEFAULTS: dict[str, Any] = Intervention().to_dict()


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


def _mean_participant_profits(
    intervention: Intervention,
    families: tuple[str, ...],
    seeds: tuple[int, ...],
) -> dict[str, Decimal]:
    totals = {pid: Decimal("0") for pid in PARTICIPANT_IDS}
    n = len(families) * len(seeds)
    for fam in families:
        for seed in seeds:
            sim = simulate_network(intervention, fam, seed)
            for pid in PARTICIPANT_IDS:
                totals[pid] += Decimal(str(sim["participant_profits"][pid]))
    return {pid: _q(totals[pid] / Decimal(n)) for pid in PARTICIPANT_IDS}


def compute_budget_balanced_transfers(
    profit_deltas: dict[str, Decimal],
) -> dict[str, Any]:
    """Compute a strictly zero-sum transfer vector restoring IR if feasible.

    Theorem (budget balance + individual rationality):
    There exists t with sum(t_i) == 0 and delta_i + t_i >= 0 for all i
    if and only if sum(delta_i) >= 0.
    """
    aggregate_surplus = _q(sum(profit_deltas.values(), Decimal("0")))
    if aggregate_surplus < Decimal("0"):
        return {
            "feasible": False,
            "aggregate_surplus_delta": str(aggregate_surplus),
            "required_external_subsidy": str(_q(-aggregate_surplus)),
            "transfers": None,
            "post_transfer_deltas": None,
            "transfer_sum": None,
        }

    transfers: dict[str, Decimal] = {pid: Decimal("0.00") for pid in PARTICIPANT_IDS}
    losers = {pid: -d for pid, d in profit_deltas.items() if d < Decimal("0")}
    gainers = {pid: d for pid, d in profit_deltas.items() if d > Decimal("0")}
    total_needed = sum(losers.values(), Decimal("0"))
    total_gain = sum(gainers.values(), Decimal("0"))

    if total_needed > Decimal("0") and total_gain > Decimal("0"):
        for pid, loss in losers.items():
            transfers[pid] = _q(loss)
        gainer_ids = sorted(gainers.keys(), key=lambda p: (-gainers[p], p))
        for pid in gainer_ids:
            share = _q(total_needed * gainers[pid] / total_gain)
            share = min(share, gainers[pid])
            transfers[pid] = -share
        residual = _q(sum(transfers.values(), Decimal("0")))
        if residual != Decimal("0.00"):
            for pid in gainer_ids:
                candidate = transfers[pid] - residual
                if profit_deltas[pid] + candidate >= Decimal("0"):
                    transfers[pid] = _q(candidate)
                    break

    post = {pid: _q(profit_deltas[pid] + transfers[pid]) for pid in PARTICIPANT_IDS}
    t_sum = _q(sum(transfers.values(), Decimal("0")))
    ir_restored = all(v >= Decimal("0") for v in post.values()) and t_sum == Decimal("0.00")
    return {
        "feasible": ir_restored,
        "aggregate_surplus_delta": str(aggregate_surplus),
        "required_external_subsidy": "0.00",
        "transfers": {pid: str(transfers[pid]) for pid in PARTICIPANT_IDS},
        "post_transfer_deltas": {pid: str(post[pid]) for pid in PARTICIPANT_IDS},
        "transfer_sum": str(t_sum),
    }


def _evaluate_unilateral_defections(
    intervention: Intervention,
    adopted_profits: dict[str, Decimal],
    families: tuple[str, ...],
    seeds: tuple[int, ...],
) -> dict[str, Any]:
    iv_dict = intervention.to_dict()
    by_participant: dict[str, Any] = {}
    profitable_defectors: list[str] = []

    for pid in PARTICIPANT_IDS:
        levers = EXCLUSIVE_FIRM_LEVERS[pid]
        defected_dict = dict(iv_dict)
        changed_levers: list[str] = []
        for lever in levers:
            if defected_dict[lever] != REFERENCE_DEFAULTS[lever]:
                defected_dict[lever] = REFERENCE_DEFAULTS[lever]
                changed_levers.append(lever)

        if not changed_levers:
            by_participant[pid] = {
                "controllable_levers": list(levers),
                "reverted_levers": [],
                "adopted_profit": str(adopted_profits[pid]),
                "defection_profit": str(adopted_profits[pid]),
                "defection_gain": "0.00",
                "profitable_defection": False,
            }
            continue

        defected_iv = _intervention_from_dict(defected_dict)
        defected_profits = _mean_participant_profits(defected_iv, families, seeds)
        gain = _q(defected_profits[pid] - adopted_profits[pid])
        profitable = gain > Decimal("0.00")
        if profitable:
            profitable_defectors.append(pid)
        by_participant[pid] = {
            "controllable_levers": list(levers),
            "reverted_levers": changed_levers,
            "adopted_profit": str(adopted_profits[pid]),
            "defection_profit": str(defected_profits[pid]),
            "defection_gain": str(gain),
            "profitable_defection": profitable,
        }

    tier_rollbacks: dict[str, Any] = {}
    for tier_name, spec in SHARED_TIER_LEVERS.items():
        defected_dict = dict(iv_dict)
        changed = []
        for lever in spec["levers"]:
            if defected_dict[lever] != REFERENCE_DEFAULTS[lever]:
                defected_dict[lever] = REFERENCE_DEFAULTS[lever]
                changed.append(lever)
        if not changed:
            tier_rollbacks[tier_name] = {
                "scope": "tier_coalition",
                "members": list(spec["members"]),
                "reverted_levers": [],
                "member_gains": {m: "0.00" for m in spec["members"]},
                "coalition_gain": "0.00",
                "profitable_coalition_rollback": False,
            }
            continue
        defected_profits = _mean_participant_profits(_intervention_from_dict(defected_dict), families, seeds)
        m_gains = {m: _q(defected_profits[m] - adopted_profits[m]) for m in spec["members"]}
        c_gain = _q(sum(m_gains.values(), Decimal("0")))
        tier_rollbacks[tier_name] = {
            "scope": "tier_coalition",
            "members": list(spec["members"]),
            "reverted_levers": changed,
            "member_gains": {m: str(g) for m, g in m_gains.items()},
            "coalition_gain": str(c_gain),
            "profitable_coalition_rollback": c_gain > Decimal("0.00"),
        }

    return {
        "exclusive_single_firm_scope": True,
        "nash_stable": len(profitable_defectors) == 0,
        "profitable_defectors": profitable_defectors,
        "by_participant": by_participant,
        "tier_coalition_rollbacks": tier_rollbacks,
    }


def analyze_intervention_incentives(
    intervention: Intervention,
    families: tuple[str, ...] = HELDOUT_SCENARIO_FAMILIES,
    seeds: tuple[int, ...] = DEFAULT_HELDOUT_SEEDS,
) -> dict[str, Any]:
    """Run full IR, budget-balanced transfer, and unilateral-defection analysis."""
    ref_profits = _mean_participant_profits(Intervention(), families, seeds)
    iv_profits = _mean_participant_profits(intervention, families, seeds)
    deltas = {pid: _q(iv_profits[pid] - ref_profits[pid]) for pid in PARTICIPANT_IDS}

    adopters = [pid for pid in PARTICIPANT_IDS if deltas[pid] >= Decimal("0")]
    blocking = [pid for pid in PARTICIPANT_IDS if deltas[pid] < Decimal("0")]
    direct_ir = len(blocking) == 0

    transfer_analysis = compute_budget_balanced_transfers(deltas)
    defection_analysis = _evaluate_unilateral_defections(
        intervention, iv_profits, families, seeds
    )

    if direct_ir and defection_analysis["nash_stable"]:
        verdict = "self_enforcing_adoption"
    elif not transfer_analysis["feasible"]:
        verdict = "requires_external_subsidy_or_redesign"
    elif not defection_analysis["nash_stable"]:
        verdict = "vulnerable_to_unilateral_defection"
    else:
        verdict = "adoptable_with_budget_balanced_transfers"

    return {
        "intervention": intervention.to_dict(),
        "n_episodes": len(families) * len(seeds),
        "families": list(families),
        "reference_mean_profits": {pid: str(ref_profits[pid]) for pid in PARTICIPANT_IDS},
        "intervention_mean_profits": {pid: str(iv_profits[pid]) for pid in PARTICIPANT_IDS},
        "profit_deltas": {pid: str(deltas[pid]) for pid in PARTICIPANT_IDS},
        "direct_individual_rationality": direct_ir,
        "voluntary_adoption_rate": round(len(adopters) / len(PARTICIPANT_IDS), 4),
        "voluntary_adopters": adopters,
        "blocking_coalition": blocking,
        "budget_balanced_transfers": transfer_analysis,
        "unilateral_defection": defection_analysis,
        "mechanism_verdict": verdict,
    }


def run_eco_incentive_analysis(
    supply_results_path: Path | str = Path("evaluation/eco_supply_v1/results.json"),
    output_path: Path | str | None = None,
) -> dict[str, Any]:
    """Analyze all three eco-supply-v1 arms on held-out and dev suites."""
    src = Path(supply_results_path)
    supply = json.loads(src.read_text(encoding="utf-8"))
    arms_out: dict[str, Any] = {}

    for arm_name in ("deterministic_baseline", "conventional_optimization", "ai_assisted_design"):
        iv = _intervention_from_dict(supply["arms"][arm_name]["intervention"])
        arms_out[arm_name] = {
            "heldout": analyze_intervention_incentives(iv, HELDOUT_SCENARIO_FAMILIES, DEFAULT_HELDOUT_SEEDS),
            "dev": analyze_intervention_incentives(iv, DEV_SCENARIO_FAMILIES, DEFAULT_DEV_SEEDS),
        }

    adoptable = [
        name
        for name, data in arms_out.items()
        if data["heldout"]["mechanism_verdict"]
        in ("self_enforcing_adoption", "adoptable_with_budget_balanced_transfers")
    ]
    if adoptable:
        best = max(
            adoptable,
            key=lambda n: Decimal(
                arms_out[n]["heldout"]["budget_balanced_transfers"]["aggregate_surplus_delta"]
            ),
        )
        overall_recommendation = f"adopt_{best}_with_incentive_mechanism"
    else:
        overall_recommendation = "redesign_interventions_for_positive_surplus_and_incentive_compatibility"

    report: dict[str, Any] = {
        "analysis_id": ANALYSIS_ID,
        "contract_version": CONTRACT_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_experiment": supply.get("experiment_id", "eco-supply-v1"),
        "source_results_path": str(src),
        "provenance": "simulated",
        "simulation_counts_as_real_outcome": False,
        "advisory_only": True,
        "authorizes_execution": False,
        "arms": arms_out,
        "overall_recommendation": overall_recommendation,
    }

    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def verify_incentive_results(data: dict[str, Any]) -> tuple[bool, list[str]]:
    """Verify structural, provenance, and exact-accounting invariants."""
    errors: list[str] = []
    if data.get("analysis_id") != ANALYSIS_ID:
        errors.append(f"analysis_id must be {ANALYSIS_ID!r}")
    if data.get("provenance") != "simulated":
        errors.append("provenance must be 'simulated'")
    if data.get("simulation_counts_as_real_outcome") is not False:
        errors.append("simulation_counts_as_real_outcome must be False")
    if data.get("advisory_only") is not True or data.get("authorizes_execution") is not False:
        errors.append("must be advisory_only=True and authorizes_execution=False")

    arms = data.get("arms")
    expected_arms = ("deterministic_baseline", "conventional_optimization", "ai_assisted_design")
    if not isinstance(arms, dict) or not all(a in arms for a in expected_arms):
        errors.append("arms must include all three eco-supply-v1 arms")
        return False, errors

    for arm_name in expected_arms:
        for split in ("heldout", "dev"):
            block = arms[arm_name].get(split)
            if not isinstance(block, dict):
                errors.append(f"{arm_name}.{split} missing")
                continue
            deltas = block.get("profit_deltas", {})
            if set(deltas.keys()) != set(PARTICIPANT_IDS):
                errors.append(f"{arm_name}.{split}: missing participant_ids")
                continue
            agg = _q(sum((Decimal(str(v)) for v in deltas.values()), Decimal("0")))
            bbt = block.get("budget_balanced_transfers", {})
            if Decimal(str(bbt.get("aggregate_surplus_delta", "999999"))) != agg:
                errors.append(f"{arm_name}.{split}: aggregate_surplus_delta mismatch")
            if agg < Decimal("0") and bbt.get("feasible") is not False:
                errors.append(f"{arm_name}.{split}: negative surplus cannot have feasible budget-balanced transfer")
            if bbt.get("feasible") is True:
                t_map = bbt.get("transfers")
                post = bbt.get("post_transfer_deltas")
                if not isinstance(t_map, dict) or set(t_map.keys()) != set(PARTICIPANT_IDS):
                    errors.append(f"{arm_name}.{split}: transfers must cover all participants")
                    continue
                if not isinstance(post, dict) or set(post.keys()) != set(PARTICIPANT_IDS):
                    errors.append(f"{arm_name}.{split}: post_transfer_deltas must cover all participants")
                    continue
                t_sum = _q(sum((Decimal(str(t_map[pid])) for pid in PARTICIPANT_IDS), Decimal("0")))
                if t_sum != Decimal("0.00"):
                    errors.append(f"{arm_name}.{split}: transfer_sum {t_sum} != 0.00")
                for pid in PARTICIPANT_IDS:
                    computed_post = _q(Decimal(str(deltas[pid])) + Decimal(str(t_map[pid])))
                    recorded_post = Decimal(str(post[pid]))
                    if computed_post != recorded_post:
                        errors.append(
                            f"{arm_name}.{split}: post_transfer_deltas[{pid}]={recorded_post} != delta+transfer={computed_post}"
                        )
                    if computed_post < Decimal("0"):
                        errors.append(f"{arm_name}.{split}: post-transfer IR violated for {pid}")

    return len(errors) == 0, errors
