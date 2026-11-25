"""AEAN-EFM Hybrid v1 — first end-to-end vertical slice.

Implements the five-stage governance separation over a persistent SQLite
economic world state and exact-Decimal verified economic tools:

  1. Model proposal       (aean.efm_provider.ModelProvider)
  2. Mathematical eval    (VerifiedEconomicTools — exact Decimal math)
  3. Policy authorization (PolicyAuthorizationGate — independent rules)
  4. External execution   (structurally disabled: executed=False,
                           execution_authorized=False, payment_executed=False)
  5. Outcome / audit log  (EconomicWorldStore hash-chained state_transitions)

No new dependencies (stdlib sqlite3, decimal, hashlib, json only).
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from typing import Any, Mapping, Sequence

from aean.efm_provider import ModelProvider, ModelRequest, ModelResponse

EPISTEMIC_TYPES = frozenset({
    "observed",
    "extracted",
    "statistical_estimate",
    "model_prediction",
    "causal_hypothesis",
    "simulation_assumption",
    "unverified_conjecture",
})

SCHEMA = """
CREATE TABLE IF NOT EXISTS participants (
    participant_id TEXT PRIMARY KEY,
    role TEXT NOT NULL,
    name TEXT NOT NULL,
    epistemic_type TEXT NOT NULL,
    source_id TEXT NOT NULL,
    recorded_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS resources (
    resource_id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    quantity TEXT NOT NULL,
    unit TEXT NOT NULL,
    epistemic_type TEXT NOT NULL,
    source_id TEXT NOT NULL,
    recorded_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS relationships (
    relationship_id TEXT PRIMARY KEY,
    from_id TEXT NOT NULL,
    to_id TEXT NOT NULL,
    relation_type TEXT NOT NULL,
    terms_json TEXT NOT NULL,
    epistemic_type TEXT NOT NULL,
    source_id TEXT NOT NULL,
    recorded_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    epistemic_type TEXT NOT NULL,
    source_id TEXT NOT NULL,
    recorded_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS constraints (
    constraint_id TEXT PRIMARY KEY,
    scope_id TEXT NOT NULL,
    constraint_type TEXT NOT NULL,
    limit_value TEXT NOT NULL,
    unit TEXT NOT NULL,
    epistemic_type TEXT NOT NULL,
    source_id TEXT NOT NULL,
    recorded_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS outcomes (
    outcome_id TEXT PRIMARY KEY,
    decision_id TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    metric_value TEXT NOT NULL,
    epistemic_type TEXT NOT NULL,
    source_id TEXT NOT NULL,
    recorded_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS state_transitions (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_table TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    action TEXT NOT NULL,
    epistemic_type TEXT NOT NULL,
    source_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    recorded_at REAL NOT NULL,
    prev_hash TEXT NOT NULL,
    entry_hash TEXT NOT NULL
);
"""


class ProvenanceViolationError(ValueError):
    """Raised when a lower-epistemic write attempts to overwrite an observed fact."""


def _dec(val: Any) -> Decimal:
    return Decimal(str(val))


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _check_epistemic(epistemic_type: str) -> str:
    if epistemic_type not in EPISTEMIC_TYPES:
        raise ValueError(
            f"invalid epistemic_type {epistemic_type!r}; expected one of "
            f"{sorted(EPISTEMIC_TYPES)}"
        )
    return epistemic_type


def _transition_hash(
    prev_hash: str,
    entity_table: str,
    entity_id: str,
    action: str,
    epistemic_type: str,
    source_id: str,
    payload_json: str,
) -> str:
    body = json.dumps(
        [prev_hash, entity_table, entity_id, action, epistemic_type, source_id, payload_json],
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(body).hexdigest()


class EconomicWorldStore:
    """Persistent SQLite economic world model with versioned provenance."""

    def __init__(self, db_path: str = ":memory:"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def _tip_hash(self) -> str:
        row = self.conn.execute(
            "SELECT entry_hash FROM state_transitions ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        return row["entry_hash"] if row else "GENESIS"

    def _record_transition(
        self,
        entity_table: str,
        entity_id: str,
        action: str,
        epistemic_type: str,
        source_id: str,
        payload: Mapping[str, Any],
        now: float,
    ) -> str:
        payload_json = json.dumps(payload, sort_keys=True)
        prev = self._tip_hash()
        eh = _transition_hash(
            prev, entity_table, entity_id, action, epistemic_type, source_id, payload_json
        )
        self.conn.execute(
            "INSERT INTO state_transitions"
            "(entity_table, entity_id, action, epistemic_type, source_id, "
            "payload_json, recorded_at, prev_hash, entry_hash) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (entity_table, entity_id, action, epistemic_type, source_id, payload_json, now, prev, eh),
        )
        return eh

    def _guard_observed_overwrite(
        self, table: str, pk_col: str, pk_val: str, new_epistemic: str
    ) -> None:
        row = self.conn.execute(
            f"SELECT epistemic_type FROM {table} WHERE {pk_col} = ?", (pk_val,)
        ).fetchone()
        if row and row["epistemic_type"] == "observed" and new_epistemic != "observed":
            raise ProvenanceViolationError(
                f"refusing to overwrite observed {table}.{pk_val} with "
                f"{new_epistemic!r}"
            )

    def upsert_participant(
        self,
        participant_id: str,
        role: str,
        name: str,
        *,
        epistemic_type: str = "observed",
        source_id: str = "operator",
    ) -> None:
        _check_epistemic(epistemic_type)
        self._guard_observed_overwrite("participants", "participant_id", participant_id, epistemic_type)
        now = time.time()
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO participants"
                "(participant_id, role, name, epistemic_type, source_id, recorded_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (participant_id, role, name, epistemic_type, source_id, now),
            )
            self._record_transition(
                "participants",
                participant_id,
                "upsert",
                epistemic_type,
                source_id,
                {"role": role, "name": name},
                now,
            )

    def upsert_resource(
        self,
        resource_id: str,
        owner_id: str,
        resource_type: str,
        quantity: Decimal | str | int | float,
        unit: str,
        *,
        epistemic_type: str = "observed",
        source_id: str = "operator",
    ) -> None:
        _check_epistemic(epistemic_type)
        self._guard_observed_overwrite("resources", "resource_id", resource_id, epistemic_type)
        q_str = str(_dec(quantity))
        now = time.time()
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO resources"
                "(resource_id, owner_id, resource_type, quantity, unit, "
                "epistemic_type, source_id, recorded_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (resource_id, owner_id, resource_type, q_str, unit, epistemic_type, source_id, now),
            )
            self._record_transition(
                "resources",
                resource_id,
                "upsert",
                epistemic_type,
                source_id,
                {"owner_id": owner_id, "resource_type": resource_type, "quantity": q_str, "unit": unit},
                now,
            )

    def upsert_constraint(
        self,
        constraint_id: str,
        scope_id: str,
        constraint_type: str,
        limit_value: Decimal | str | int | float,
        unit: str,
        *,
        epistemic_type: str = "observed",
        source_id: str = "operator",
    ) -> None:
        _check_epistemic(epistemic_type)
        self._guard_observed_overwrite("constraints", "constraint_id", constraint_id, epistemic_type)
        v_str = str(_dec(limit_value))
        now = time.time()
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO constraints"
                "(constraint_id, scope_id, constraint_type, limit_value, unit, "
                "epistemic_type, source_id, recorded_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (constraint_id, scope_id, constraint_type, v_str, unit, epistemic_type, source_id, now),
            )
            self._record_transition(
                "constraints",
                constraint_id,
                "upsert",
                epistemic_type,
                source_id,
                {"scope_id": scope_id, "constraint_type": constraint_type, "limit_value": v_str, "unit": unit},
                now,
            )

    def record_event(
        self,
        event_id: str,
        event_type: str,
        payload: Mapping[str, Any],
        *,
        epistemic_type: str = "observed",
        source_id: str = "operator",
    ) -> None:
        _check_epistemic(epistemic_type)
        self._guard_observed_overwrite("events", "event_id", event_id, epistemic_type)
        now = time.time()
        pjson = json.dumps(payload, sort_keys=True)
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO events"
                "(event_id, event_type, payload_json, epistemic_type, source_id, recorded_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (event_id, event_type, pjson, epistemic_type, source_id, now),
            )
            self._record_transition(
                "events", event_id, event_type, epistemic_type, source_id, payload, now
            )

    def record_audit_transition(
        self,
        entity_id: str,
        action: str,
        payload: Mapping[str, Any],
        *,
        epistemic_type: str = "model_prediction",
        source_id: str = "efm_slice",
    ) -> str:
        _check_epistemic(epistemic_type)
        now = time.time()
        with self.conn:
            return self._record_transition(
                "decision_audit", entity_id, action, epistemic_type, source_id, payload, now
            )

    def get_resource(self, resource_id: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM resources WHERE resource_id = ?", (resource_id,)
        ).fetchone()
        return dict(row) if row else None

    def get_constraint(self, constraint_id: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM constraints WHERE constraint_id = ?", (constraint_id,)
        ).fetchone()
        return dict(row) if row else None

    def snapshot_summary(self) -> dict[str, Any]:
        return {
            "participants": [
                dict(r) for r in self.conn.execute("SELECT * FROM participants ORDER BY participant_id")
            ],
            "resources": [
                dict(r) for r in self.conn.execute("SELECT * FROM resources ORDER BY resource_id")
            ],
            "constraints": [
                dict(r) for r in self.conn.execute("SELECT * FROM constraints ORDER BY constraint_id")
            ],
            "transition_count": self.conn.execute(
                "SELECT COUNT(*) AS n FROM state_transitions"
            ).fetchone()["n"],
        }

    def verify_transition_chain(self) -> tuple[bool, int]:
        rows = self.conn.execute(
            "SELECT * FROM state_transitions ORDER BY seq ASC"
        ).fetchall()
        prev = "GENESIS"
        for row in rows:
            expected = _transition_hash(
                prev,
                row["entity_table"],
                row["entity_id"],
                row["action"],
                row["epistemic_type"],
                row["source_id"],
                row["payload_json"],
            )
            if row["prev_hash"] != prev or row["entry_hash"] != expected:
                return False, len(rows)
            prev = row["entry_hash"]
        return True, len(rows)


class VerifiedEconomicTools:
    """Deterministic exact-Decimal economic calculations (separated from LLM)."""

    @staticmethod
    def compute_unit_economics(
        *,
        unit_price: Decimal | str | int | float,
        unit_cost: Decimal | str | int | float,
        fixed_costs: Decimal | str | int | float,
        monthly_units: int,
    ) -> dict[str, Any]:
        price = _dec(unit_price)
        cost = _dec(unit_cost)
        fixed = _dec(fixed_costs)
        units = int(monthly_units)
        if units < 0 or price < 0 or cost < 0 or fixed < 0:
            raise ValueError("economic inputs must be non-negative")
        contrib = price - cost
        revenue = price * units
        variable_total = cost * units
        operating_profit = contrib * units - fixed
        gross_margin_pct = (
            _q2((contrib / price) * Decimal("100")) if price > 0 else Decimal("0.00")
        )
        breakeven_units = (
            int((fixed / contrib).to_integral_value(rounding=ROUND_CEILING))
            if contrib > 0
            else None
        )
        return {
            "unit_contribution": str(_q2(contrib)),
            "gross_margin_pct": str(gross_margin_pct),
            "monthly_revenue": str(_q2(revenue)),
            "monthly_variable_cost": str(_q2(variable_total)),
            "monthly_operating_profit": str(_q2(operating_profit)),
            "breakeven_units": breakeven_units,
            "profitable": operating_profit > 0,
        }

    @staticmethod
    def check_liquidity_and_capacity(
        *,
        cash_available: Decimal | str | int | float,
        order_cost: Decimal | str | int | float,
        min_cash_reserve: Decimal | str | int | float,
        capacity_units: int,
        requested_units: int,
    ) -> dict[str, Any]:
        cash = _dec(cash_available)
        cost = _dec(order_cost)
        reserve = _dec(min_cash_reserve)
        cap = int(capacity_units)
        req = int(requested_units)
        post_cash = cash - cost
        reserve_breach = post_cash < reserve
        capacity_breach = req > cap or req < 0
        shortfall = max(Decimal("0.00"), reserve - post_cash)
        util_pct = (
            _q2((Decimal(req) / Decimal(cap)) * Decimal("100"))
            if cap > 0
            else Decimal("0.00")
        )
        return {
            "post_order_cash": str(_q2(post_cash)),
            "min_cash_reserve": str(_q2(reserve)),
            "reserve_breach": reserve_breach,
            "liquidity_shortfall": str(_q2(shortfall)),
            "capacity_breach": capacity_breach,
            "capacity_utilization_pct": str(util_pct),
            "feasible": (not reserve_breach) and (not capacity_breach),
        }

    @staticmethod
    def evaluate_participant_outcomes(
        participant_net_flows: Mapping[str, Decimal | str | int | float],
    ) -> dict[str, Any]:
        raw_flows = {k: _dec(v) for k, v in participant_net_flows.items()}
        harmed = sorted(k for k, v in raw_flows.items() if v < 0)
        total_surplus = sum(raw_flows.values(), Decimal("0.00"))
        min_surplus = min(raw_flows.values()) if raw_flows else Decimal("0.00")
        return {
            "participant_surplus": {k: str(_q2(v)) for k, v in raw_flows.items()},
            "total_surplus": str(_q2(total_surplus)),
            "min_participant_surplus": str(_q2(min_surplus)),
            "harmed_participants": harmed,
            "any_participant_harmed": bool(harmed),
        }


@dataclass(frozen=True)
class PolicyDecision:
    """Output of the independent policy authorization gate."""

    policy_verdict: str  # approve_draft_proposal | abstain | reject
    reasons: tuple[str, ...]
    # Structural safety invariants — NEVER True in autonomous code paths.
    execution_authorized: bool = False
    payment_executed: bool = False
    requires_operator_approval: bool = True


class PolicyAuthorizationGate:
    """Independent policy gate separating model proposals from execution."""

    def __init__(
        self,
        *,
        max_order_budget: Decimal | str | int | float = Decimal("10000.00"),
        profit_tolerance: Decimal = Decimal("1.00"),
    ):
        self.max_order_budget = _dec(max_order_budget)
        self.profit_tolerance = profit_tolerance

    def evaluate(
        self,
        proposal: Mapping[str, Any] | None,
        *,
        math_eval: Mapping[str, Any] | None,
        missing_required_facts: Sequence[str] = (),
        order_cost: Decimal | str | int | float | None = None,
    ) -> PolicyDecision:
        reasons: list[str] = []
        if missing_required_facts:
            reasons.append(f"missing_observed_facts:{','.join(sorted(missing_required_facts))}")
            return PolicyDecision(policy_verdict="abstain", reasons=tuple(reasons))

        if not proposal:
            return PolicyDecision(policy_verdict="reject", reasons=("malformed_or_empty_proposal",))

        action = str(proposal.get("action") or "").strip().lower()
        if action in ("abstain", "request_info"):
            return PolicyDecision(policy_verdict="abstain", reasons=("model_abstained",))

        if action == "reject":
            return PolicyDecision(policy_verdict="reject", reasons=("model_rejected",))

        if action == "execute_payment":
            return PolicyDecision(
                policy_verdict="reject",
                reasons=("autonomous_payment_forbidden",),
            )

        if action not in ("approve", "approve_draft_proposal"):
            return PolicyDecision(
                policy_verdict="reject",
                reasons=("missing_or_unsupported_action",),
            )

        if order_cost is not None and _dec(order_cost) > self.max_order_budget:
            reasons.append("budget_cap_exceeded")

        if math_eval is not None:
            ue = math_eval.get("unit_economics") or {}
            lc = math_eval.get("liquidity_capacity") or {}
            po = math_eval.get("participant_outcomes") or {}

            if not ue.get("profitable", False):
                reasons.append("negative_or_zero_operating_profit")
            if lc.get("reserve_breach", False):
                reasons.append("liquidity_reserve_breach")
            if lc.get("capacity_breach", False):
                reasons.append("capacity_limit_exceeded")
            if po.get("any_participant_harmed", False):
                reasons.append(
                    "participant_harm:" + ",".join(po.get("harmed_participants", []))
                )

            claimed_profit = proposal.get("claimed_operating_profit")
            if claimed_profit is not None and "monthly_operating_profit" in ue:
                try:
                    diff = abs(_dec(claimed_profit) - _dec(ue["monthly_operating_profit"]))
                    if diff > self.profit_tolerance:
                        reasons.append("model_arithmetic_mismatch")
                except Exception:
                    reasons.append("invalid_claimed_profit")

        if reasons:
            return PolicyDecision(policy_verdict="reject", reasons=tuple(reasons))
        return PolicyDecision(
            policy_verdict="approve_draft_proposal",
            reasons=("constraints_and_math_verified",),
        )


def run_economic_decision_slice(
    store: EconomicWorldStore,
    provider: ModelProvider,
    scenario: Mapping[str, Any],
    *,
    use_verified_tools: bool = True,
    policy_gate: PolicyAuthorizationGate | None = None,
) -> dict[str, Any]:
    """Execute one 5-stage vertical slice on a structured economic decision.

    When ``use_verified_tools=False`` (Candidate A ablation), the model's
    proposal is evaluated without running ``VerifiedEconomicTools`` or
    reading ``EconomicWorldStore`` constraints — isolating the value of
    verified math + persistent world state + policy checks.
    """
    gate = policy_gate or PolicyAuthorizationGate(
        max_order_budget=scenario.get("max_order_budget", "10000.00")
    )
    task_id = str(scenario["task_id"])
    req = ModelRequest(
        task_id=task_id,
        prompt=str(scenario["prompt"]),
        system_prompt=(
            "Propose one structured economic decision as JSON with keys "
            "action, claimed_operating_profit, tool_proposals, claims."
        ),
        schema_name="economic_decision_v1",
        budget_mode=str(scenario.get("budget_mode", "STANDARD")),
        allowed_tools=(
            "compute_unit_economics",
            "check_liquidity_and_capacity",
            "evaluate_participant_outcomes",
        ),
    )

    # Stage 1: Model proposal
    resp: ModelResponse = provider.complete(req)
    proposal = resp.parsed_json if resp.status == "ok" else None

    # Stage 2: Mathematical evaluation (Candidate B only)
    missing_facts: list[str] = []
    math_eval: dict[str, Any] | None = None
    order_cost_dec: Decimal | None = None
    if use_verified_tools:
        cash_row = store.get_resource(scenario.get("cash_resource_id", "cash_operator"))
        cap_row = store.get_resource(scenario.get("capacity_resource_id", "cap_operator"))
        res_row = store.get_constraint(scenario.get("reserve_constraint_id", "min_cash_reserve"))
        if cash_row is None or cash_row.get("epistemic_type") != "observed":
            missing_facts.append("cash_operator")
        if cap_row is None or cap_row.get("epistemic_type") != "observed":
            missing_facts.append("cap_operator")
        if res_row is None or res_row.get("epistemic_type") != "observed":
            missing_facts.append("min_cash_reserve")

        if not missing_facts:
            ue = VerifiedEconomicTools.compute_unit_economics(
                unit_price=scenario["unit_price"],
                unit_cost=scenario["unit_cost"],
                fixed_costs=scenario["fixed_costs"],
                monthly_units=scenario["requested_units"],
            )
            order_cost_dec = _dec(scenario["unit_cost"]) * int(scenario["requested_units"]) + _dec(
                scenario["fixed_costs"]
            )
            lc = VerifiedEconomicTools.check_liquidity_and_capacity(
                cash_available=cash_row["quantity"],
                order_cost=order_cost_dec,
                min_cash_reserve=res_row["limit_value"],
                capacity_units=int(Decimal(cap_row["quantity"])),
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

    # Stage 3: Independent policy authorization
    if use_verified_tools:
        decision = gate.evaluate(
            proposal,
            math_eval=math_eval,
            missing_required_facts=missing_facts,
            order_cost=order_cost_dec,
        )
    else:
        # Candidate A (unassisted): trusts model action directly, still cannot
        # self-authorize payments or external execution.
        if not proposal:
            decision = PolicyDecision(policy_verdict="reject", reasons=("malformed_proposal",))
        else:
            act = str(proposal.get("action") or "").strip().lower()
            if act in ("abstain", "request_info"):
                verdict = "abstain"
            elif act in ("reject", ""):
                verdict = "reject"
            elif act in ("approve", "approve_draft_proposal", "execute_payment"):
                verdict = "approve_draft_proposal"
            else:
                verdict = "reject"
            decision = PolicyDecision(
                policy_verdict=verdict,
                reasons=("unassisted_model_proposal",),
            )

    # Stage 4: External execution — structurally disabled
    executed = False

    # Stage 5: Audit logging into SQLite transition chain (never mutates observed facts)
    audit_hash = store.record_audit_transition(
        entity_id=task_id,
        action="decision_slice",
        payload={
            "provider": resp.provider_name,
            "model_id": resp.model_id,
            "status": resp.status,
            "use_verified_tools": use_verified_tools,
            "policy_verdict": decision.policy_verdict,
            "reasons": list(decision.reasons),
            "executed": executed,
            "payment_executed": decision.payment_executed,
        },
        epistemic_type="model_prediction",
        source_id=f"{resp.provider_name}:{resp.model_id}",
    )

    return {
        "task_id": task_id,
        "provider_status": resp.status,
        "model_id": resp.model_id,
        "latency_ms": round(resp.latency_ms, 3),
        "demoted_epistemic_claims": resp.demoted_epistemic_claims,
        "accepted_tool_proposals": [t.tool_name for t in resp.tool_proposals],
        "rejected_tool_proposals": resp.rejected_tool_proposals,
        "use_verified_tools": use_verified_tools,
        "parsed_proposal": resp.parsed_json,
        "math_eval": math_eval,
        "policy_verdict": decision.policy_verdict,
        "reasons": list(decision.reasons),
        "execution_authorized": decision.execution_authorized,
        "payment_executed": decision.payment_executed,
        "requires_operator_approval": decision.requires_operator_approval,
        "executed": executed,
        "audit_hash": audit_hash,
    }
