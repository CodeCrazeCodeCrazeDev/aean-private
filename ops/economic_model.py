"""Evidence-labelled preliminary economics for AEAN's first service.

This module is deliberately a calculator, not an accounting ledger and not an
authorization system.  It preserves one currency per case, uses Decimal for
money, exposes important marketplace failure modes, and refuses to promote an
assumption-only sensitivity analysis as measured commercial viability.
"""

from __future__ import annotations

from copy import deepcopy
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_HALF_EVEN
import hashlib
import json
from typing import Any, Mapping


CONTRACT = "economic-model-v1"
MONEY = Decimal("0.01")
SIX = Decimal("0.000001")

NUMERIC_INPUTS = (
    "price_per_order", "forecast_orders_per_month",
    "new_customers_per_month", "cash_acquisition_cost_per_customer",
    "acquisition_minutes_per_customer", "delivery_minutes_per_order",
    "review_minutes_per_order", "support_minutes_per_order",
    "rework_minutes_per_order", "operator_hourly_cost",
    "tool_cost_per_order", "vendor_cost_per_order",
    "fixed_cost_per_month", "payment_fee_rate", "payment_fee_fixed",
    "refund_rate", "chargeback_rate", "tax_reserve_rate",
    "regulatory_reserve_per_order", "bypass_rate",
    "disintermediation_rate", "cold_start_loss_rate",
    "competition_volume_loss_rate", "competition_price_pressure_rate",
    "lifetime_orders_per_customer", "operator_capacity_minutes_per_month",
    "opening_cash", "sales_cycle_days",
    "collection_lag_days", "provider_settlement_days",
    "vendor_payment_days", "horizon_months",
)

RATE_INPUTS = {
    "payment_fee_rate", "refund_rate", "chargeback_rate",
    "tax_reserve_rate", "bypass_rate", "disintermediation_rate",
    "cold_start_loss_rate", "competition_volume_loss_rate",
    "competition_price_pressure_rate",
}

BASES = {"assumed", "unknown", "observed", "measured", "contractual"}
EVIDENTIARY_BASES = {"observed", "measured", "contractual"}
REGULATORY_STATES = {"unresolved", "reviewed", "authorized"}
OBLIGATION_STATES = {"unresolved", "accepted", "not_applicable"}


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def content_hash(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _decimal(value: Any, name: str) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a non-negative decimal or null")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{name} must be a non-negative decimal or null") from exc
    if not result.is_finite() or result < 0:
        raise ValueError(f"{name} must be a non-negative finite decimal")
    if name in RATE_INPUTS and result > 1:
        raise ValueError(f"{name} must be between 0 and 1")
    return result


def _money(value: Decimal) -> str:
    return format(value.quantize(MONEY, rounding=ROUND_HALF_EVEN), "f")


def _ratio(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return format(value.quantize(SIX, rounding=ROUND_HALF_EVEN), "f")


def _provenance_map(groups: list[Mapping[str, Any]]) -> dict[str, dict]:
    mapped: dict[str, dict] = {}
    for group in groups:
        basis = group.get("basis")
        source_id = group.get("source_id")
        as_of = group.get("as_of")
        fields = group.get("inputs")
        if basis not in BASES:
            raise ValueError("invalid economic input basis")
        if not isinstance(source_id, str) or not source_id.strip():
            raise ValueError("economic provenance source_id is required")
        if not isinstance(as_of, str) or not as_of.strip():
            raise ValueError("economic provenance as_of is required")
        if not isinstance(fields, list) or not fields:
            raise ValueError("economic provenance inputs are required")
        for field in fields:
            if field not in NUMERIC_INPUTS:
                raise ValueError(f"unknown economic provenance input: {field}")
            mapped[field] = {"basis": basis, "source_id": source_id,
                             "as_of": as_of}
    return mapped


def _cash_projection(*, opening_cash: Decimal, monthly_collections: Decimal,
                     monthly_outflows: Decimal, lag_days: Decimal,
                     horizon_months: int) -> dict:
    lag_months = int((lag_days / Decimal(30)).to_integral_value(
        rounding=ROUND_CEILING))
    cash = opening_cash
    minimum = cash
    death_month = None
    trace = []
    for month in range(1, horizon_months + 1):
        collected = monthly_collections if month > lag_months else Decimal(0)
        cash += collected - monthly_outflows
        minimum = min(minimum, cash)
        if cash < 0 and death_month is None:
            death_month = month
        trace.append({"month": month, "collections": _money(collected),
                      "outflows": _money(monthly_outflows),
                      "ending_cash": _money(cash)})
    return {
        "lag_months": lag_months, "survives_horizon": death_month is None,
        "death_month": death_month, "minimum_cash": _money(minimum),
        "ending_cash": _money(cash), "trace": trace,
    }


def evaluate_scenario(inputs: Mapping[str, Any], provenance_groups: list,
                      *, currency: str, regulatory_status: str,
                      vendor_obligations: list[Mapping[str, Any]],
                      real_outcome_evidence: bool) -> dict:
    """Evaluate one matched scenario without converting currencies."""
    if not isinstance(currency, str) or len(currency) != 3 or not currency.isupper():
        raise ValueError("currency must be one uppercase ISO-style code")
    if regulatory_status not in REGULATORY_STATES:
        raise ValueError("invalid regulatory status")
    if not isinstance(real_outcome_evidence, bool):
        raise ValueError("real_outcome_evidence must be boolean")
    obligations = []
    for item in vendor_obligations:
        if (not isinstance(item, Mapping) or
                item.get("status") not in OBLIGATION_STATES or
                not isinstance(item.get("name"), str) or
                not item["name"].strip()):
            raise ValueError("invalid vendor obligation")
        obligations.append({"name": item["name"], "status": item["status"]})

    values = {name: _decimal(inputs.get(name), name) for name in NUMERIC_INPUTS}
    provenance = _provenance_map(provenance_groups)
    absent_provenance = sorted(set(NUMERIC_INPUTS) - set(provenance))
    if absent_provenance:
        raise ValueError("missing provenance for: " + ", ".join(absent_provenance))
    inconsistent = sorted(
        name for name, value in values.items()
        if (value is None) != (provenance[name]["basis"] == "unknown"))
    if inconsistent:
        raise ValueError("unknown values and provenance disagree for: " +
                         ", ".join(inconsistent))
    if values["refund_rate"] is not None and values["chargeback_rate"] is not None:
        if values["refund_rate"] + values["chargeback_rate"] > 1:
            raise ValueError("refund_rate plus chargeback_rate cannot exceed 1")

    missing = sorted(name for name, value in values.items() if value is None)
    evidence_count = sum(provenance[name]["basis"] in EVIDENTIARY_BASES
                         for name in NUMERIC_INPUTS)
    evidence = {
        "material_input_count": len(NUMERIC_INPUTS),
        "evidentiary_input_count": evidence_count,
        "evidentiary_coverage": _ratio(
            Decimal(evidence_count) / Decimal(len(NUMERIC_INPUTS))),
        "all_material_inputs_evidentiary": evidence_count == len(NUMERIC_INPUTS),
        "real_outcome_evidence": real_outcome_evidence,
        "provenance": provenance,
    }
    unresolved_obligations = sorted(
        item["name"] for item in obligations if item["status"] == "unresolved")
    common = {
        "contract": CONTRACT, "currency": currency,
        "missing_inputs": missing, "evidence": evidence,
        "regulatory_status": regulatory_status,
        "vendor_obligations": obligations,
        "unresolved_vendor_obligations": unresolved_obligations,
        "authority_granted": False, "payment_authorized": False,
    }
    if missing:
        return {**common, "status": "deferred_missing_inputs",
                "metrics": None, "commercially_verified": False,
                "decision": "gather_missing_evidence"}

    v = values
    if v["horizon_months"] <= 0 or \
            v["horizon_months"] != v["horizon_months"].to_integral_value():
        raise ValueError("horizon_months must be a positive whole number")
    if v["operator_capacity_minutes_per_month"] <= 0:
        raise ValueError("operator capacity must be positive")
    orders = (v["forecast_orders_per_month"]
              * (1 - v["cold_start_loss_rate"])
              * (1 - v["competition_volume_loss_rate"])
              * (1 - v["bypass_rate"])
              * (1 - v["disintermediation_rate"]))
    effective_price = v["price_per_order"] * (1 - v["competition_price_pressure_rate"])
    booked_revenue = orders * effective_price
    refund_exposure = booked_revenue * v["refund_rate"]
    chargeback_exposure = booked_revenue * v["chargeback_rate"]
    recognized_revenue = booked_revenue - refund_exposure - chargeback_exposure
    payment_cost = (booked_revenue * v["payment_fee_rate"]
                    + orders * v["payment_fee_fixed"])
    service_minutes = (v["delivery_minutes_per_order"]
                       + v["review_minutes_per_order"]
                       + v["support_minutes_per_order"]
                       + v["rework_minutes_per_order"])
    service_labor = orders * service_minutes / Decimal(60) * v["operator_hourly_cost"]
    variable_nonlabor = orders * (v["tool_cost_per_order"]
                                  + v["vendor_cost_per_order"]
                                  + v["regulatory_reserve_per_order"])
    cost_of_service = service_labor + variable_nonlabor + payment_cost
    gross_profit = recognized_revenue - cost_of_service
    cash_cac = (v["new_customers_per_month"]
                * v["cash_acquisition_cost_per_customer"])
    acquisition_labor = (v["new_customers_per_month"]
                         * v["acquisition_minutes_per_customer"]
                         / Decimal(60) * v["operator_hourly_cost"])
    total_operator_minutes = (orders * service_minutes
                              + v["new_customers_per_month"]
                              * v["acquisition_minutes_per_customer"])
    capacity_violation = total_operator_minutes > \
        v["operator_capacity_minutes_per_month"]
    tax_reserve = recognized_revenue * v["tax_reserve_rate"]
    contribution_before_fixed = (gross_profit - cash_cac
                                 - acquisition_labor - tax_reserve)
    contribution_after_fixed = contribution_before_fixed - v["fixed_cost_per_month"]
    gross_margin = (gross_profit / recognized_revenue
                    if recognized_revenue else None)
    contribution_margin = (contribution_after_fixed / recognized_revenue
                           if recognized_revenue else None)
    acquired = v["new_customers_per_month"]
    fully_loaded_cac = ((cash_cac + acquisition_labor) / acquired
                        if acquired else None)
    unit_contribution = (contribution_before_fixed / orders if orders else None)
    ltv = (unit_contribution * v["lifetime_orders_per_customer"]
           if unit_contribution is not None else None)
    ltv_cac = (ltv / fully_loaded_cac
               if ltv is not None and fully_loaded_cac not in (None, 0)
               else None)
    cash_conversion_days = max(
        Decimal(0), v["sales_cycle_days"] + v["collection_lag_days"]
        + v["provider_settlement_days"] - v["vendor_payment_days"])
    monthly_outflows = (cost_of_service + cash_cac + acquisition_labor
                        + tax_reserve + v["fixed_cost_per_month"])
    projection = _cash_projection(
        opening_cash=v["opening_cash"],
        monthly_collections=recognized_revenue,
        monthly_outflows=monthly_outflows,
        lag_days=v["collection_lag_days"] + v["provider_settlement_days"],
        horizon_months=int(v["horizon_months"]),
    )
    economically_positive = (contribution_after_fixed > 0
                              and not capacity_violation
                              and projection["survives_horizon"])
    commercially_verified = bool(
        economically_positive and evidence["all_material_inputs_evidentiary"]
        and real_outcome_evidence and regulatory_status == "authorized"
        and not unresolved_obligations)
    metrics = {
        "effective_orders_per_month": _ratio(orders),
        "effective_price_per_order": _money(effective_price),
        "booked_revenue": _money(booked_revenue),
        "refund_exposure": _money(refund_exposure),
        "chargeback_exposure": _money(chargeback_exposure),
        "recognized_revenue": _money(recognized_revenue),
        "payment_processing_cost": _money(payment_cost),
        "service_labor_minutes": _ratio(orders * service_minutes),
        "service_labor_cost": _money(service_labor),
        "variable_nonlabor_cost": _money(variable_nonlabor),
        "gross_profit": _money(gross_profit),
        "gross_margin": _ratio(gross_margin),
        "cash_acquisition_cost": _money(cash_cac),
        "acquisition_labor_cost": _money(acquisition_labor),
        "fully_loaded_cac_per_customer": (
            _money(fully_loaded_cac) if fully_loaded_cac is not None else None),
        "ltv_before_cac_and_fixed": _money(ltv) if ltv is not None else None,
        "ltv_cac_ratio": _ratio(ltv_cac),
        "tax_reserve": _money(tax_reserve),
        "fixed_cost": _money(v["fixed_cost_per_month"]),
        "contribution_before_fixed": _money(contribution_before_fixed),
        "contribution_after_fixed": _money(contribution_after_fixed),
        "contribution_margin": _ratio(contribution_margin),
        "operational_minutes_per_order": _ratio(service_minutes),
        "total_operator_minutes": _ratio(total_operator_minutes),
        "operator_capacity_minutes": _ratio(
            v["operator_capacity_minutes_per_month"]),
        "operator_capacity_violation": capacity_violation,
        "cash_conversion_days": _ratio(cash_conversion_days),
        "cash_projection": projection,
    }
    if commercially_verified:
        decision = "eligible_for_separate_commercial_authorization_review"
    elif economically_positive:
        decision = "sensitivity_positive_but_unverified"
    else:
        decision = "fails_preliminary_economic_gate"
    return {**common, "status": "calculated", "metrics": metrics,
            "economically_positive": economically_positive,
            "commercially_verified": commercially_verified,
            "decision": decision}


def evaluate_document(document: Mapping[str, Any]) -> dict:
    if document.get("protocol_id") != CONTRACT:
        raise ValueError("unsupported economic model protocol")
    if document.get("zero_new_spending") is not True:
        raise ValueError("this protocol requires zero new spending")
    authorization = document.get("authorization")
    if not isinstance(authorization, Mapping) or \
            str(authorization.get("cash_spending_authorized")) != "0":
        raise ValueError("cash spending authorization must remain zero")
    offers = document.get("offers")
    if not isinstance(offers, list) or not offers:
        raise ValueError("at least one offer is required")
    offer_results = []
    shared_inputs = document.get("shared_inputs", {})
    shared_provenance = document.get("shared_provenance", [])
    if not isinstance(shared_inputs, Mapping) or \
            set(shared_inputs) - set(NUMERIC_INPUTS):
        raise ValueError("invalid shared economic inputs")
    if not isinstance(shared_provenance, list):
        raise ValueError("shared_provenance must be a list")
    seen = set()
    for offer in offers:
        offer_id = offer.get("offer_id")
        if not isinstance(offer_id, str) or not offer_id or offer_id in seen:
            raise ValueError("offer ids must be unique non-empty strings")
        seen.add(offer_id)
        base_inputs = offer.get("base_inputs")
        scenarios = offer.get("scenarios")
        if not isinstance(base_inputs, Mapping) or not isinstance(scenarios, list):
            raise ValueError("offer base inputs and scenarios are required")
        scenario_results = []
        scenario_ids = set()
        for scenario in scenarios:
            scenario_id = scenario.get("scenario_id")
            if not isinstance(scenario_id, str) or not scenario_id or \
                    scenario_id in scenario_ids:
                raise ValueError("scenario ids must be unique within an offer")
            scenario_ids.add(scenario_id)
            inputs = deepcopy(dict(shared_inputs))
            inputs.update(base_inputs)
            overrides = scenario.get("overrides", {})
            if not isinstance(overrides, Mapping) or \
                    set(overrides) - set(NUMERIC_INPUTS):
                raise ValueError("scenario contains invalid overrides")
            inputs.update(overrides)
            provenance = list(shared_provenance) + list(
                offer.get("provenance", [])) + list(
                scenario.get("provenance", []))
            result = evaluate_scenario(
                inputs, provenance, currency=offer.get("currency"),
                regulatory_status=offer.get("regulatory_status"),
                vendor_obligations=offer.get("vendor_obligations", []),
                real_outcome_evidence=offer.get("real_outcome_evidence"),
            )
            scenario_results.append({"scenario_id": scenario_id, **result})
        required = {"base", "adverse"}
        if not required <= scenario_ids:
            raise ValueError("every offer requires base and adverse scenarios")
        calculated = [r for r in scenario_results if r["status"] == "calculated"]
        all_positive = (len(calculated) == len(scenario_results)
                        and all(r["economically_positive"] for r in calculated))
        verified = (all_positive and all(r["commercially_verified"]
                                        for r in calculated))
        offer_results.append({
            "offer_id": offer_id, "name": offer.get("name"),
            "scenarios": scenario_results,
            "all_scenarios_economically_positive": all_positive,
            "commercially_verified": verified,
            "offer_decision": (
                "eligible_for_separate_commercial_authorization_review"
                if verified else "not_commercially_verified"),
        })
    return {
        "protocol_id": CONTRACT, "input_sha256": content_hash(document),
        "offers": offer_results,
        "commercially_verified_offer_count": sum(
            row["commercially_verified"] for row in offer_results),
        "program_decision": "retain_research_pilot",
        "authority_granted": False, "payment_authorized": False,
        "new_spending": "0.00",
    }
