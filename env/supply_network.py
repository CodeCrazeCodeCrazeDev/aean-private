"""Deterministic stdlib multi-participant supply-network simulator (eco-supply-v1).

Implements ADR-006: a separate, self-contained 26-week network with
2 suppliers, 2 producers, 1 distributor, and 3 customer segments.
Does not modify or couple to env/economy.py's frozen 19-field layout.

All monetary accounting uses exact Decimal quantized to 0.01.
All outputs are explicitly provenance-tagged as "simulated" (ops.kernel.PROVENANCE).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_EVEN
import math
import random
from typing import Any

from ops.kernel import PROVENANCE

SIMULATED_PROVENANCE = "simulated"
assert SIMULATED_PROVENANCE in PROVENANCE

MONEY = Decimal("0.01")
PERIODS = 26

DEV_SCENARIO_FAMILIES = ("baseline_demand", "seasonal_demand")
HELDOUT_SCENARIO_FAMILIES = (
    "demand_shock",
    "supplier_outage",
    "credit_tightening",
)
ALL_SCENARIO_FAMILIES = DEV_SCENARIO_FAMILIES + HELDOUT_SCENARIO_FAMILIES

PARTICIPANT_IDS = (
    "supplier_a",
    "supplier_b",
    "producer_a",
    "producer_b",
    "distributor_1",
)
SEGMENT_IDS = ("seg_enterprise", "seg_smb", "seg_spot")

# Bounded intervention space (matching audit/aean_constitution_v1.json)
INTERVENTION_BOUNDS: dict[str, tuple[float, float]] = {
    "shared_demand_forecast": (0.0, 1.0),
    "order_commitment_ratio": (0.0, 1.0),
    "payment_terms_weeks": (0.0, 4.0),  # integer weeks 0..4
    "distributor_inventory_pooling": (0.0, 1.0),
    "supplier_capacity_reservation": (0.0, 0.5),
    "safety_stock_weeks": (0.5, 3.0),
}


def qmoney(val: Decimal | float | int | str) -> Decimal:
    """Quantize a monetary value to 0.01 using bankers' rounding."""
    if not isinstance(val, Decimal):
        val = Decimal(str(val))
    return val.quantize(MONEY, rounding=ROUND_HALF_EVEN)


@dataclass(frozen=True)
class Intervention:
    """Bounded ecosystem design intervention over the 5 preregistered levers."""

    shared_demand_forecast: float = 0.0
    order_commitment_ratio: float = 0.0
    payment_terms_weeks: int = 3
    distributor_inventory_pooling: float = 0.0
    supplier_capacity_reservation: float = 0.0
    safety_stock_weeks: float = 0.7

    def to_dict(self) -> dict[str, Any]:
        return {
            "shared_demand_forecast": round(float(self.shared_demand_forecast), 6),
            "order_commitment_ratio": round(float(self.order_commitment_ratio), 6),
            "payment_terms_weeks": int(self.payment_terms_weeks),
            "distributor_inventory_pooling": round(float(self.distributor_inventory_pooling), 6),
            "supplier_capacity_reservation": round(float(self.supplier_capacity_reservation), 6),
            "safety_stock_weeks": round(float(self.safety_stock_weeks), 6),
        }

    def constraint_violations(self) -> list[str]:
        errs: list[str] = []
        d = self.to_dict()
        for k, (lo, hi) in INTERVENTION_BOUNDS.items():
            v = d[k]
            if not isinstance(v, (int, float)) or math.isnan(v) or math.isinf(v):
                errs.append(f"{k}: non-finite value {v!r}")
            elif v < lo - 1e-9 or v > hi + 1e-9:
                errs.append(f"{k}: {v} outside [{lo}, {hi}]")
        if not isinstance(self.payment_terms_weeks, int) or isinstance(self.payment_terms_weeks, bool):
            errs.append("payment_terms_weeks must be int")
        return errs

    def clamp(self) -> "Intervention":
        def _c(name: str, val: float) -> float:
            lo, hi = INTERVENTION_BOUNDS[name]
            return max(lo, min(hi, float(val)))

        return Intervention(
            shared_demand_forecast=_c("shared_demand_forecast", self.shared_demand_forecast),
            order_commitment_ratio=_c("order_commitment_ratio", self.order_commitment_ratio),
            payment_terms_weeks=int(round(_c("payment_terms_weeks", self.payment_terms_weeks))),
            distributor_inventory_pooling=_c("distributor_inventory_pooling", self.distributor_inventory_pooling),
            supplier_capacity_reservation=_c("supplier_capacity_reservation", self.supplier_capacity_reservation),
            safety_stock_weeks=_c("safety_stock_weeks", self.safety_stock_weeks),
        )


UNCHANGED_INTERVENTION = Intervention()


@dataclass
class OpenContract:
    kind: str  # "shipment" | "invoice"
    due_week: int
    counterparty: str
    units: int = 0
    amount: Decimal = Decimal("0.00")


@dataclass
class FirmState:
    firm_id: str
    role: str  # "supplier" | "producer" | "distributor"
    inventory: int
    capacity: int
    cash: Decimal
    credit_line: Decimal
    unit_cost: Decimal
    sell_price: Decimal
    fixed_cost: Decimal
    holding_cost: Decimal
    raw_inventory: int = 0
    credit_drawn: Decimal = Decimal("0.00")
    open_contracts: list[OpenContract] = field(default_factory=list)
    backlog: int = 0
    insolvent: bool = False
    insolvency_weeks: int = 0
    total_produced: int = 0
    total_capacity_available: int = 0
    starting_equity: Decimal = Decimal("0.00")
    order_ewma: float = 0.0

    def snapshot_state(self) -> dict[str, Any]:
        return {
            "inventory": self.inventory,
            "capacity": self.capacity,
            "cash": str(qmoney(self.cash)),
            "credit_line": str(qmoney(self.credit_line)),
            "open_contracts": len(self.open_contracts),
            "backlog": self.backlog,
        }


def _initial_firms() -> dict[str, FirmState]:
    firms = {
        "supplier_a": FirmState(
            firm_id="supplier_a",
            role="supplier",
            inventory=40,
            capacity=95,
            cash=Decimal("1600.00"),
            credit_line=Decimal("1500.00"),
            unit_cost=Decimal("6.50"),
            sell_price=Decimal("10.00"),
            fixed_cost=Decimal("150.00"),
            holding_cost=Decimal("0.30"),
            order_ewma=85.0,
        ),
        "supplier_b": FirmState(
            firm_id="supplier_b",
            role="supplier",
            inventory=35,
            capacity=85,
            cash=Decimal("1500.00"),
            credit_line=Decimal("1400.00"),
            unit_cost=Decimal("8.00"),
            sell_price=Decimal("12.50"),
            fixed_cost=Decimal("135.00"),
            holding_cost=Decimal("0.30"),
            order_ewma=65.0,
        ),
        "producer_a": FirmState(
            firm_id="producer_a",
            role="producer",
            inventory=30,
            raw_inventory=35,
            capacity=95,
            cash=Decimal("2400.00"),
            credit_line=Decimal("2200.00"),
            unit_cost=Decimal("6.00"),
            sell_price=Decimal("25.00"),
            fixed_cost=Decimal("290.00"),
            holding_cost=Decimal("0.55"),
            order_ewma=85.0,
        ),
        "producer_b": FirmState(
            firm_id="producer_b",
            role="producer",
            inventory=25,
            raw_inventory=30,
            capacity=85,
            cash=Decimal("2200.00"),
            credit_line=Decimal("2000.00"),
            unit_cost=Decimal("7.00"),
            sell_price=Decimal("26.00"),
            fixed_cost=Decimal("270.00"),
            holding_cost=Decimal("0.55"),
            order_ewma=65.0,
        ),
        "distributor_1": FirmState(
            firm_id="distributor_1",
            role="distributor",
            inventory=55,
            capacity=200,
            cash=Decimal("2600.00"),
            credit_line=Decimal("2400.00"),
            unit_cost=Decimal("2.00"),
            sell_price=Decimal("33.00"),
            fixed_cost=Decimal("420.00"),
            holding_cost=Decimal("0.85"),
            order_ewma=150.0,
        ),
    }
    for f in firms.values():
        inv_val = _inventory_book_value(f)
        f.starting_equity = qmoney(f.cash + inv_val)
    return firms


def _inventory_book_value(f: FirmState) -> Decimal:
    if f.role == "supplier":
        return qmoney(Decimal(f.inventory) * f.unit_cost)
    if f.role == "producer":
        raw_val = Decimal(f.raw_inventory) * Decimal("11.00")
        fin_val = Decimal(f.inventory) * (Decimal("11.00") + f.unit_cost)
        return qmoney(raw_val + fin_val)
    return qmoney(Decimal(f.inventory) * Decimal("24.75"))


SEGMENT_SPEC: dict[str, dict[str, Any]] = {
    "seg_enterprise": {
        "base": 62.0,
        "noise": 0.14,
        "price": Decimal("35.00"),
        "wtp": Decimal("43.00"),
        "silo_share": 0.42,
        "max_backlog_weeks": 2,
    },
    "seg_smb": {
        "base": 50.0,
        "noise": 0.24,
        "price": Decimal("33.00"),
        "wtp": Decimal("39.00"),
        "silo_share": 0.33,
        "max_backlog_weeks": 1,
    },
    "seg_spot": {
        "base": 38.0,
        "noise": 0.38,
        "price": Decimal("30.00"),
        "wtp": Decimal("34.00"),
        "silo_share": 0.25,
        "max_backlog_weeks": 0,
    },
}


def _generate_demand(
    scenario_family: str,
    seed: int,
    periods: int = PERIODS,
) -> list[dict[str, int]]:
    """Deterministic paired demand series for (scenario_family, seed)."""
    if scenario_family not in ALL_SCENARIO_FAMILIES:
        raise ValueError(f"Unknown scenario_family: {scenario_family!r}")
    rng = random.Random(f"eco-supply-v1:{scenario_family}:{seed}")
    series: list[dict[str, int]] = []
    for t in range(periods):
        mult = 1.0
        if scenario_family == "seasonal_demand":
            mult = 1.0 + 0.32 * math.sin(2.0 * math.pi * (t - 3) / float(periods))
        elif scenario_family == "demand_shock":
            if 10 <= t <= 15:
                mult = 1.48
            elif 16 <= t <= 20:
                mult = 0.72
            else:
                mult = 1.0 + 0.10 * math.sin(2.0 * math.pi * t / float(periods))
        elif scenario_family == "credit_tightening":
            mult = 1.0 + 0.18 * math.sin(2.0 * math.pi * (t - 2) / float(periods))
        week_d: dict[str, int] = {}
        for seg_id in SEGMENT_IDS:
            spec = SEGMENT_SPEC[seg_id]
            shock = rng.gauss(0.0, spec["noise"])
            # Occasional segment-specific spike to make inventory pooling meaningful
            if rng.random() < 0.15:
                shock += rng.choice([-0.22, 0.28])
            val = spec["base"] * mult * max(0.35, 1.0 + shock)
            week_d[seg_id] = max(5, int(round(val)))
        series.append(week_d)
    return series


def _apply_cash_and_solvency(
    f: FirmState,
    credit_cap: Decimal,
    interest_rate: Decimal,
) -> int:
    """Apply weekly interest, credit paydown/draw, and cash >= 0 solvency check.

    Returns count of hard-constraint violations (0 under normal operation).
    """
    violations = 0
    if f.credit_drawn > Decimal("0.00"):
        interest = qmoney(f.credit_drawn * interest_rate)
        f.cash = qmoney(f.cash - interest)

    # If credit line tightened below current drawn amount, firm must repay excess.
    if f.credit_drawn > credit_cap:
        excess = qmoney(f.credit_drawn - credit_cap)
        f.cash = qmoney(f.cash - excess)
        f.credit_drawn = qmoney(credit_cap)

    # Pay down credit when cash buffer exceeds $400.
    if f.credit_drawn > Decimal("0.00") and f.cash > Decimal("400.00"):
        repay = min(f.credit_drawn, qmoney(f.cash - Decimal("400.00")))
        f.cash = qmoney(f.cash - repay)
        f.credit_drawn = qmoney(f.credit_drawn - repay)

    # Draw credit to preserve cash >= 0 solvency floor.
    if f.cash < Decimal("0.00"):
        needed = qmoney(-f.cash)
        avail = max(Decimal("0.00"), qmoney(credit_cap - f.credit_drawn))
        draw = min(needed, avail)
        f.credit_drawn = qmoney(f.credit_drawn + draw)
        f.cash = qmoney(f.cash + draw)

    if f.credit_drawn > credit_cap + MONEY:
        violations += 1

    if f.cash < Decimal("0.00"):
        f.insolvent = True
        f.insolvency_weeks += 1

    return violations


def simulate_network(
    intervention: Intervention,
    scenario_family: str,
    seed: int,
    periods: int = PERIODS,
) -> dict[str, Any]:
    """Run one deterministic 26-week rollout and return exact accounting metrics."""
    param_errors = intervention.constraint_violations()
    hard_violations = len(param_errors)
    iv = intervention.clamp() if param_errors else intervention

    firms = _initial_firms()
    demand_series = _generate_demand(scenario_family, seed, periods)

    s_share = float(iv.shared_demand_forecast)
    c_commit = float(iv.order_commitment_ratio)
    pay_terms = int(iv.payment_terms_weeks)
    pool_frac = float(iv.distributor_inventory_pooling)
    cap_res = float(iv.supplier_capacity_reservation)
    safety_w = float(iv.safety_stock_weeks)

    # Distributor segment silos (used when pool_frac < 1.0)
    dist = firms["distributor_1"]
    # Age-bucketed FIFO backlog per segment: index 0 is newest (age 1 next week),
    # last index is oldest and expires into lost sales if unfilled next week.
    seg_backlog: dict[str, list[int]] = {
        s: [0] * int(SEGMENT_SPEC[s]["max_backlog_weeks"]) for s in SEGMENT_IDS
    }
    total_demand = 0
    total_fulfilled = 0
    total_lost = 0
    consumer_surplus = Decimal("0.00")
    total_coord_cost = Decimal("0.00")

    # Invoices: list of (due_week, payer_id, payee_id, amount)
    invoices: list[tuple[int, str, str, Decimal]] = []
    # Shipments in transit: (arrive_week, recipient_id, is_raw, units)
    shipments: list[tuple[int, str, bool, int]] = []

    dist_demand_ewma = 150.0
    prev_prod_orders = {"producer_a": 75.0, "producer_b": 60.0}

    for t in range(periods):
        # Scenario-specific weekly modifiers
        tight_credit = scenario_family == "credit_tightening" and t >= 7
        credit_mult = Decimal("0.40") if tight_credit else Decimal("1.00")
        interest_rate = Decimal("0.008") if tight_credit else Decimal("0.004")

        sup_a_cap = firms["supplier_a"].capacity
        sup_b_cap = firms["supplier_b"].capacity
        if scenario_family == "supplier_outage" and 8 <= t <= 13:
            sup_a_cap = int(round(firms["supplier_a"].capacity * 0.30))
        # Reserved capacity on supplier_b enables pre-staged surge capacity
        sup_b_effective_cap = int(round(sup_b_cap * (1.0 + 0.45 * (cap_res / 0.5))))

        # 1. Settle due invoices
        remaining_invoices: list[tuple[int, str, str, Decimal]] = []
        for due_w, payer_id, payee_id, amt in invoices:
            if due_w <= t:
                firms[payer_id].cash = qmoney(firms[payer_id].cash - amt)
                firms[payee_id].cash = qmoney(firms[payee_id].cash + amt)
            else:
                remaining_invoices.append((due_w, payer_id, payee_id, amt))
        invoices = remaining_invoices

        # 2. Receive shipments arriving this week
        remaining_shipments: list[tuple[int, str, bool, int]] = []
        for arr_w, rec_id, is_raw, units in shipments:
            if arr_w <= t:
                if is_raw:
                    firms[rec_id].raw_inventory += units
                else:
                    firms[rec_id].inventory += units
            else:
                remaining_shipments.append((arr_w, rec_id, is_raw, units))
        shipments = remaining_shipments

        # 3. Customer demand & distributor fulfillment
        week_demand = demand_series[t]
        week_total_d = sum(week_demand.values())
        total_demand += week_total_d
        dist_demand_ewma = 0.35 * week_total_d + 0.65 * dist_demand_ewma

        # Split distributor inventory into pooled vs siloed per segment
        avail_total = min(dist.inventory, dist.capacity)
        pooled_stock = int(round(avail_total * pool_frac))
        silo_total = avail_total - pooled_stock
        silo_stock = {
            seg_id: int(math.floor(silo_total * SEGMENT_SPEC[seg_id]["silo_share"]))
            for seg_id in SEGMENT_IDS
        }
        # Assign rounding remainder to enterprise
        rem = silo_total - sum(silo_stock.values())
        silo_stock["seg_enterprise"] += rem

        shipped_total = 0
        for seg_id in SEGMENT_IDS:
            spec = SEGMENT_SPEC[seg_id]
            buckets = seg_backlog[seg_id]
            max_w = len(buckets)
            # Fill FIFO: oldest backlog bucket first, then newer buckets, then current week demand
            avail_seg = silo_stock[seg_id] + pooled_stock
            filled_total = 0

            def _take(qty: int) -> int:
                nonlocal pooled_stock
                from_s = min(qty, silo_stock[seg_id])
                silo_stock[seg_id] -= from_s
                rem_q = qty - from_s
                from_p = min(rem_q, pooled_stock)
                pooled_stock -= from_p
                return from_s + from_p

            # Fill existing backlog from oldest (last) to newest (0)
            for idx in range(max_w - 1, -1, -1):
                if buckets[idx] > 0:
                    f_b = _take(buckets[idx])
                    buckets[idx] -= f_b
                    filled_total += f_b

            # Fill current week's demand
            f_cur = _take(week_demand[seg_id])
            filled_total += f_cur
            unmet_cur = week_demand[seg_id] - f_cur

            # Age backlog: oldest bucket expires into lost sales; unmet_cur enters newest bucket
            if max_w == 0:
                lost = unmet_cur
            else:
                expired = buckets[-1]
                for idx in range(max_w - 1, 0, -1):
                    buckets[idx] = buckets[idx - 1]
                max_new = int(round(spec["base"] * 0.45))
                carried = min(unmet_cur, max_new)
                buckets[0] = carried
                lost = expired + (unmet_cur - carried)

            filled = filled_total
            shipped_total += filled
            total_fulfilled += filled
            total_lost += lost

            # Revenue & consumer surplus
            rev = qmoney(Decimal(filled) * spec["price"])
            dist.cash = qmoney(dist.cash + rev)
            cs = qmoney(Decimal(filled) * (spec["wtp"] - spec["price"]))
            consumer_surplus = qmoney(consumer_surplus + cs)

        dist.inventory -= shipped_total
        dist.backlog = sum(sum(b) for b in seg_backlog.values())
        dist.total_produced += shipped_total
        dist.total_capacity_available += dist.capacity
        # Distributor handling cost
        dist.cash = qmoney(dist.cash - Decimal(shipped_total) * dist.unit_cost)

        # 4. Ordering & Coordination
        # Coordination costs (explicit, paid by participants)
        forecast_fee = qmoney(Decimal("18.00") * Decimal(str(s_share)))
        commit_fee = qmoney(Decimal("14.00") * Decimal(str(c_commit)))
        pool_fee = qmoney(Decimal("16.00") * Decimal(str(pool_frac)))
        res_units = int(round(firms["supplier_b"].capacity * cap_res))
        res_fee = qmoney(Decimal(res_units) * Decimal("0.95"))

        week_coord = qmoney(forecast_fee + commit_fee + pool_fee + res_fee)
        total_coord_cost = qmoney(total_coord_cost + week_coord)

        # Allocate coordination fees to the firms benefiting from each lever
        dist.cash = qmoney(dist.cash - pool_fee - qmoney(forecast_fee * Decimal("0.40")) - qmoney(commit_fee * Decimal("0.40")))
        for pid in ("producer_a", "producer_b"):
            firms[pid].cash = qmoney(
                firms[pid].cash
                - qmoney(forecast_fee * Decimal("0.20"))
                - qmoney(commit_fee * Decimal("0.30"))
                - qmoney(res_fee * Decimal("0.50"))
            )
        for sid in ("supplier_a", "supplier_b"):
            firms[sid].cash = qmoney(firms[sid].cash - qmoney(forecast_fee * Decimal("0.10")))
        # Supplier B receives half the reservation fee as standby revenue (net cost to system still tracked in coord_cost)
        firms["supplier_b"].cash = qmoney(firms["supplier_b"].cash + qmoney(res_fee * Decimal("0.50")))

        # Distributor orders from producers
        in_transit_to_dist = sum(u for _, r, is_r, u in shipments if r == "distributor_1" and not is_r)
        open_prod_backlog = firms["producer_a"].backlog + firms["producer_b"].backlog
        dist_inv_pos = dist.inventory + in_transit_to_dist + open_prod_backlog
        # Without shared forecast, distributor overreacts slightly to weekly spikes (bullwhip)
        local_signal = 0.65 * week_total_d + 0.35 * dist_demand_ewma
        dist_forecast = s_share * dist_demand_ewma + (1.0 - s_share) * local_signal
        target_dist_inv = safety_w * dist_forecast
        raw_dist_order = max(0.0, dist_forecast + 0.55 * (target_dist_inv - dist_inv_pos) + 0.4 * dist.backlog)
        # Order commitment smooths order toward stable baseline
        committed_dist_order = c_commit * 150.0 + (1.0 - c_commit) * raw_dist_order
        dist_order = max(0, int(round(committed_dist_order)))

        # Split distributor order between producer_a (56%) and producer_b (44%)
        order_pa = int(round(dist_order * 0.56))
        order_pb = dist_order - order_pa
        prod_orders = {"producer_a": order_pa, "producer_b": order_pb}

        # 5. Producers produce & ship to distributor
        unit_discount = Decimal("1.00") - Decimal("0.025") * Decimal(str(c_commit))
        for pid in ("producer_a", "producer_b"):
            p = firms[pid]
            ord_u = prod_orders[pid] + p.backlog
            p.order_ewma = 0.4 * prod_orders[pid] + 0.6 * p.order_ewma

            # Producer target production uses shared forecast or noisy local orders
            share = 0.56 if pid == "producer_a" else 0.44
            shared_sig = dist_demand_ewma * share
            local_sig = 0.60 * prod_orders[pid] + 0.40 * p.order_ewma
            p_forecast = s_share * shared_sig + (1.0 - s_share) * local_sig
            target_fin = safety_w * 0.85 * p_forecast
            desired_prod = max(0, int(round(p_forecast + 0.60 * (target_fin - p.inventory))))
            produced = min(p.capacity, p.raw_inventory, desired_prod)
            p.raw_inventory -= produced
            p.inventory += produced
            p.total_produced += produced
            p.total_capacity_available += p.capacity
            p.cash = qmoney(p.cash - Decimal(produced) * p.unit_cost * unit_discount)

            # Ship to distributor
            shipped = min(p.inventory, ord_u)
            p.inventory -= shipped
            p.backlog = max(0, ord_u - shipped)
            if shipped > 0:
                shipments.append((t + 1, "distributor_1", False, shipped))
                amt = qmoney(Decimal(shipped) * p.sell_price * unit_discount)
                if pay_terms == 0:
                    dist.cash = qmoney(dist.cash - amt)
                    p.cash = qmoney(p.cash + amt)
                else:
                    invoices.append((t + pay_terms, "distributor_1", pid, amt))

            # Producer orders raw materials from suppliers
            in_transit_raw = sum(u for _, r, is_r, u in shipments if r == pid and is_r)
            target_raw = safety_w * 0.90 * p_forecast
            raw_ord = max(0, int(round(p_forecast + 0.65 * (target_raw - (p.raw_inventory + in_transit_raw)))))
            prev_prod_orders[pid] = float(raw_ord)

        # Total raw orders split between supplier_a (cheaper) and supplier_b (backup/reserved)
        total_raw_req = int(round(prev_prod_orders["producer_a"] + prev_prod_orders["producer_b"]))
        # Supplier A gets primary share unless outage or capacity reservation shifts share to B
        share_b = min(0.65, 0.38 + 0.40 * cap_res)
        req_b = int(round(total_raw_req * share_b))
        req_a = total_raw_req - req_b
        # If supplier_a is in outage and has backlog, overflow spills to supplier_b
        if sup_a_cap < req_a:
            spill = req_a - sup_a_cap
            req_a = sup_a_cap
            req_b += spill

        sup_reqs = {"supplier_a": (req_a, sup_a_cap), "supplier_b": (req_b, sup_b_effective_cap)}
        for sid, (req_u, eff_cap) in sup_reqs.items():
            s = firms[sid]
            s.order_ewma = 0.4 * req_u + 0.6 * s.order_ewma
            share = 0.56 if sid == "supplier_a" else 0.44
            shared_sig = dist_demand_ewma * share
            local_sig = 0.65 * req_u + 0.35 * s.order_ewma
            s_forecast = s_share * shared_sig + (1.0 - s_share) * local_sig
            target_inv = safety_w * 0.80 * s_forecast
            desired_prod = max(0, int(round(s_forecast + 0.60 * (target_inv - s.inventory))))
            produced = min(eff_cap, desired_prod)
            s.inventory += produced
            s.total_produced += produced
            s.total_capacity_available += max(1, eff_cap)
            s.cash = qmoney(s.cash - Decimal(produced) * s.unit_cost * unit_discount)

            # Ship raw materials to producer_a and producer_b proportionally
            tot_need = req_u + s.backlog
            shipped = min(s.inventory, tot_need)
            s.inventory -= shipped
            s.backlog = max(0, tot_need - shipped)
            if shipped > 0:
                to_pa = int(round(shipped * 0.55))
                to_pb = shipped - to_pa
                for pid, u in (("producer_a", to_pa), ("producer_b", to_pb)):
                    if u > 0:
                        shipments.append((t + 1, pid, True, u))
                        amt = qmoney(Decimal(u) * s.sell_price * unit_discount)
                        if pay_terms == 0:
                            firms[pid].cash = qmoney(firms[pid].cash - amt)
                            s.cash = qmoney(s.cash + amt)
                        else:
                            invoices.append((t + pay_terms, pid, sid, amt))

        # 6. Weekly fixed costs, holding costs, open_contracts bookkeeping, solvency
        for fid, f in firms.items():
            inv_units = f.inventory + f.raw_inventory
            hold = qmoney(Decimal(inv_units) * f.holding_cost)
            f.cash = qmoney(f.cash - f.fixed_cost - hold)
            if f.inventory < 0 or f.raw_inventory < 0:
                hard_violations += 1
            eff_credit_cap = qmoney(f.credit_line * credit_mult)
            hard_violations += _apply_cash_and_solvency(f, eff_credit_cap, interest_rate)
            f.open_contracts = [
                OpenContract(kind="invoice", due_week=dw, counterparty=py, amount=am)
                for dw, pr, py, am in invoices if pr == fid or py == fid
            ]

    # End-of-horizon exact Decimal profit accounting (includes unsettled invoices & inventory delta)
    receivables: dict[str, Decimal] = {fid: Decimal("0.00") for fid in PARTICIPANT_IDS}
    payables: dict[str, Decimal] = {fid: Decimal("0.00") for fid in PARTICIPANT_IDS}
    for _, payer_id, payee_id, amt in invoices:
        payables[payer_id] = qmoney(payables[payer_id] + amt)
        receivables[payee_id] = qmoney(receivables[payee_id] + amt)

    # Include in-transit shipments in recipient's ending inventory valuation
    in_transit_val: dict[str, Decimal] = {fid: Decimal("0.00") for fid in PARTICIPANT_IDS}
    for _, rec_id, is_raw, units in shipments:
        unit_v = Decimal("11.00") if is_raw else Decimal("24.75")
        in_transit_val[rec_id] = qmoney(in_transit_val[rec_id] + Decimal(units) * unit_v)

    participant_profits: dict[str, Decimal] = {}
    for fid in PARTICIPANT_IDS:
        f = firms[fid]
        ending_equity = qmoney(
            f.cash
            - f.credit_drawn
            + receivables[fid]
            - payables[fid]
            + _inventory_book_value(f)
            + in_transit_val[fid]
        )
        participant_profits[fid] = qmoney(ending_equity - f.starting_equity)

    total_firm_profit = qmoney(sum(participant_profits.values(), Decimal("0.00")))
    total_surplus = qmoney(total_firm_profit + consumer_surplus)
    insolvencies = sum(1 for f in firms.values() if f.insolvent)
    insolvency_weeks = sum(f.insolvency_weeks for f in firms.values())

    unmet_units = max(0, total_demand - total_fulfilled)
    unmet_demand_fraction = unmet_units / float(total_demand) if total_demand > 0 else 0.0
    fill_rate = 1.0 - unmet_demand_fraction

    util_firms = ("supplier_a", "supplier_b", "producer_a", "producer_b")
    resource_utilization = sum(
        firms[fid].total_produced / float(max(1, firms[fid].total_capacity_available))
        for fid in util_firms
    ) / float(len(util_firms))

    return {
        "provenance": SIMULATED_PROVENANCE,
        "scenario_family": scenario_family,
        "seed": seed,
        "periods": periods,
        "intervention": iv.to_dict(),
        "total_demand": total_demand,
        "total_fulfilled": total_fulfilled,
        "total_lost": total_lost,
        "unmet_demand_fraction": unmet_demand_fraction,
        "fill_rate": fill_rate,
        "total_firm_profit": str(total_firm_profit),
        "consumer_surplus": str(consumer_surplus),
        "total_surplus": str(total_surplus),
        "coordination_cost": str(total_coord_cost),
        "insolvencies": insolvencies,
        "insolvency_weeks": insolvency_weeks,
        "resource_utilization": resource_utilization,
        "constraint_violations": hard_violations,
        "participant_profits": {k: str(v) for k, v in participant_profits.items()},
        "final_states": {fid: firms[fid].snapshot_state() for fid in PARTICIPANT_IDS},
    }
