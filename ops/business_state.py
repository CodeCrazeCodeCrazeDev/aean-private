"""Canonical business-state ownership service (contract v1).

This module owns *normalized business-state assertions* in the kernel SQLite
store. It does not own raw evidence, does not mutate source stores, does not
perform migration/backfill, and does not claim cross-store atomicity. The
initial writer authority is intentionally narrow: only the local operator
principal may append versions.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import time
from datetime import datetime, timezone
from typing import Any, Callable, Mapping

from ops.kernel import Operator, PermissionDenied
import sqlite3
from .kernel import Operator
from . import venture_lifecycle

CONTRACT = "business-state-ownership-contract-v1"
NORMALIZATION_RULES = "v1"

CORE_VARIABLES = (
    "venture_status",
    "cash_recorded_minor",
    "cash_reconciled_minor",
    "monthly_revenue_recorded_minor",
    "monthly_cost_recorded_minor",
    "cash_reserve_required_minor",
    "operator_capacity_minutes_per_month",
    "committed_operator_minutes_per_month",
    "active_customers",
    "paying_customers",
    "qualified_leads",
    "open_customer_commitments",
    "delivery_capacity_units_per_month",
    "inventory_units",
    "unresolved_obligations_count",
    "contact_allowed",
    "regulatory_status",
)

MONEY_VARIABLES = {
    "cash_recorded_minor",
    "cash_reconciled_minor",
    "monthly_revenue_recorded_minor",
    "monthly_cost_recorded_minor",
    "cash_reserve_required_minor",
}
INTEGER_VARIABLES = {
    "operator_capacity_minutes_per_month",
    "committed_operator_minutes_per_month",
    "active_customers",
    "paying_customers",
    "qualified_leads",
    "open_customer_commitments",
    "delivery_capacity_units_per_month",
    "inventory_units",
    "unresolved_obligations_count",
}
EXPECTED_UNITS = {
    "cash_recorded_minor": "currency_minor",
    "cash_reconciled_minor": "currency_minor",
    "monthly_revenue_recorded_minor": "currency_minor_per_month",
    "monthly_cost_recorded_minor": "currency_minor_per_month",
    "cash_reserve_required_minor": "currency_minor",
    "operator_capacity_minutes_per_month": "minutes_per_month",
    "committed_operator_minutes_per_month": "minutes_per_month",
    "active_customers": "count",
    "paying_customers": "count",
    "qualified_leads": "count",
    "open_customer_commitments": "count",
    "delivery_capacity_units_per_month": "units_per_month",
    "inventory_units": "count",
    "unresolved_obligations_count": "count",
}
CATEGORICAL_OR_BOOLEAN_VARIABLES = {
    "venture_status", "contact_allowed", "regulatory_status",
}

VARIABLE_ALLOWED_RECORD_KINDS = {
    "venture_status": {
        "kernel_ventures_row", "kernel_venture_row",
        "operator_wind_down_or_pause_record", "operator_wind_down_record",
        "operator_pause_record",
    },
    "cash_recorded_minor": {
        "financial_accounts", "financial_account",
        "financial_journal_entries", "financial_journal_entry",
        "financial_journal_lines", "financial_journal_line",
    },
    "cash_reconciled_minor": {
        "financial_provider_records", "financial_provider_record",
        "financial_reconciliations", "financial_reconciliation",
        "operator_approved_statement_reconciliation_artifact",
    },
    "monthly_revenue_recorded_minor": {
        "financial_journal_entries", "financial_journal_entry",
        "financial_journal_lines", "financial_journal_line",
        "verified_commercial_payment_records", "verified_commercial_payment_record",
    },
    "monthly_cost_recorded_minor": {
        "financial_journal_entries", "financial_journal_entry",
        "financial_journal_lines", "financial_journal_line",
        "verified_commercial_expense_records", "verified_commercial_expense_record",
    },
    "cash_reserve_required_minor": {
        "operator_operating_constraint_record",
        "financial_account_minimum_balance_minor",
        "contractual_obligation_record",
    },
    "operator_capacity_minutes_per_month": {
        "dated_operator_operating_constraint_record",
        "operator_operating_constraint_record",
        "venture_evidence_event",
    },
    "committed_operator_minutes_per_month": {
        "typed_obligation_record", "work_commitment_record",
    },
    "active_customers": {
        "commercial_case", "commercial_event", "customer_relationship_record",
    },
    "paying_customers": {
        "verified_commercial_payment_event",
        "reconciled_financial_customer_payment_entry",
    },
    "qualified_leads": {
        "consented_contact_record", "commercial_qualification_record",
    },
    "open_customer_commitments": {
        "commercial_obligation", "outcome_order_obligation",
        "typed_support_commitment", "typed_delivery_commitment",
    },
    "delivery_capacity_units_per_month": {
        "operator_capacity_declaration", "measured_delivery_capability_record",
    },
    "inventory_units": {"inventory_record"},
    "unresolved_obligations_count": {
        "financial_obligation", "commercial_commitment", "outcome_order",
        "risk_obligation_record", "compliance_obligation_record",
    },
    "contact_allowed": {
        "tenant_permission_snapshot", "operator_approved_contact_scope",
        "suppression_record", "withdrawal_record",
    },
    "regulatory_status": {
        "operator_regulatory_review_record", "qualified_human_review_reference",
        "escalation_record",
    },
}

COMPLETENESS_VARIABLES = {
    "cash_recorded_minor",
    "monthly_revenue_recorded_minor",
    "monthly_cost_recorded_minor",
    "committed_operator_minutes_per_month",
    "active_customers",
    "paying_customers",
    "qualified_leads",
    "open_customer_commitments",
    "unresolved_obligations_count",
}

UNKNOWN_STATUSES = {"known", "unknown", "conflicted", "stale", "not_applicable"}
EPISTEMIC_BASES = {
    "observed", "reported_by_source", "operator_input", "inferred", "proxy",
    "missing", "simulated", "counterfactual",
}
ACTUAL_PROHIBITED_BASES = {"simulated", "counterfactual"}
VERIFICATION_STATUSES = {
    "unverified", "verified", "disputed", "withdrawn", "not_applicable",
}
ALLOWED_SOURCE_STORES = {
    "sqlite:kernel", "jsonl:venture", "json:catalog", "artifact:kernel",
    "private:scoped",
}
DATA_BASES = {
    "real_venture_records", "synthetic_rehearsal", "demo_fixture",
}
PROHIBITED_RECORD_KINDS = {
    "lifecycle_projection", "economic_model_input", "scenario_input",
    "simulation_result", "forecast_projection", "synthetic_fixture",
    "legacy_cash_ledger", "cash_ledger", "provider_payment_claim",
}
VARIABLE_REQUIRED_FIELDS = {
    "value", "unknown_status", "units", "currency", "epistemic_basis",
    "verification_status", "source_refs", "derivation", "observed_at",
    "known_at", "valid_for_period", "freshness",
}
SOURCE_REQUIRED_FIELDS = {
    "store", "record_kind", "record_locator", "venture_scope", "data_basis",
    "content_hash", "observed_at", "known_at", "independence_token",
}
SENSITIVE_ENTITY_KEYS = {
    "email", "phone", "phone_number", "name", "full_name", "address",
    "message", "private_message", "password", "secret", "credential",
    "credentials", "token", "access_token",
}
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

SCHEMA = """
CREATE TABLE IF NOT EXISTS business_state_versions(
  venture_id INTEGER NOT NULL,
  state_version INTEGER NOT NULL,
  venture_slug TEXT NOT NULL,
  contract TEXT NOT NULL,
  valid_at TEXT NOT NULL,
  known_at TEXT NOT NULL,
  recorded_at TEXT NOT NULL,
  supersedes TEXT,
  previous_state_hash TEXT,
  state_hash TEXT NOT NULL,
  input_fingerprint TEXT NOT NULL,
  payload_json TEXT NOT NULL,
  idempotency_key TEXT NOT NULL,
  request_hash TEXT NOT NULL,
  actor TEXT NOT NULL,
  invalidates_json TEXT NOT NULL,
  PRIMARY KEY(venture_id,state_version),
  UNIQUE(venture_id,state_hash),
  UNIQUE(venture_id,idempotency_key)
);
CREATE TABLE IF NOT EXISTS business_state_values(
  venture_id INTEGER NOT NULL,
  state_hash TEXT NOT NULL,
  variable_name TEXT NOT NULL,
  value_json TEXT NOT NULL,
  unknown_status TEXT NOT NULL,
  epistemic_basis TEXT NOT NULL,
  units TEXT,
  currency TEXT,
  PRIMARY KEY(state_hash,variable_name)
);
CREATE TABLE IF NOT EXISTS business_state_sources(
  venture_id INTEGER NOT NULL,
  state_hash TEXT NOT NULL,
  source_seq INTEGER NOT NULL,
  store TEXT NOT NULL,
  record_kind TEXT NOT NULL,
  record_locator TEXT NOT NULL,
  venture_scope TEXT NOT NULL,
  data_basis TEXT NOT NULL,
  content_hash TEXT NOT NULL,
  independence_token TEXT NOT NULL,
  source_json TEXT NOT NULL,
  PRIMARY KEY(state_hash,source_seq)
);
CREATE TABLE IF NOT EXISTS business_state_conflicts(
  venture_id INTEGER NOT NULL,
  state_hash TEXT NOT NULL,
  variable_name TEXT NOT NULL,
  conflict_id TEXT NOT NULL,
  conflict_json TEXT NOT NULL,
  status TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY(state_hash,variable_name,conflict_id)
);
CREATE TABLE IF NOT EXISTS business_state_invalidation_links(
  venture_id INTEGER NOT NULL,
  state_hash TEXT NOT NULL,
  invalidated_state_hash TEXT NOT NULL,
  reason TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY(state_hash,invalidated_state_hash)
);
CREATE TRIGGER IF NOT EXISTS business_state_versions_no_update
BEFORE UPDATE ON business_state_versions
BEGIN SELECT RAISE(ABORT,'business-state versions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS business_state_versions_no_delete
BEFORE DELETE ON business_state_versions
BEGIN SELECT RAISE(ABORT,'business-state versions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS business_state_values_no_update
BEFORE UPDATE ON business_state_values
BEGIN SELECT RAISE(ABORT,'business-state values are immutable'); END;
CREATE TRIGGER IF NOT EXISTS business_state_values_no_delete
BEFORE DELETE ON business_state_values
BEGIN SELECT RAISE(ABORT,'business-state values are immutable'); END;
CREATE TRIGGER IF NOT EXISTS business_state_sources_no_update
BEFORE UPDATE ON business_state_sources
BEGIN SELECT RAISE(ABORT,'business-state sources are immutable'); END;
CREATE TRIGGER IF NOT EXISTS business_state_sources_no_delete
BEFORE DELETE ON business_state_sources
BEGIN SELECT RAISE(ABORT,'business-state sources are immutable'); END;
CREATE TRIGGER IF NOT EXISTS business_state_conflicts_no_update
BEFORE UPDATE ON business_state_conflicts
BEGIN SELECT RAISE(ABORT,'business-state conflicts are immutable'); END;
CREATE TRIGGER IF NOT EXISTS business_state_conflicts_no_delete
BEFORE DELETE ON business_state_conflicts
BEGIN SELECT RAISE(ABORT,'business-state conflicts are immutable'); END;
CREATE TRIGGER IF NOT EXISTS business_state_invalidation_no_update
BEFORE UPDATE ON business_state_invalidation_links
BEGIN SELECT RAISE(ABORT,'business-state invalidation links are immutable'); END;
CREATE TRIGGER IF NOT EXISTS business_state_invalidation_no_delete
BEFORE DELETE ON business_state_invalidation_links
BEGIN SELECT RAISE(ABORT,'business-state invalidation links are immutable'); END;
"""


def _canonical_json(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), sort_keys=True,
                      allow_nan=False)


def _sha256_text(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _parse_time(value: Any, field: str) -> datetime:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{field} must be a timezone-aware ISO timestamp")
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a timezone-aware ISO timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be a valid ISO timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _iso_now(clock: Callable[[], float]) -> str:
    return datetime.fromtimestamp(clock(), tz=timezone.utc).isoformat()


def _deep_json_copy(value: Any) -> Any:
    return json.loads(json.dumps(value, allow_nan=False))


class BusinessStateService:
    """Append/read canonical normalized business-state versions.

    The service is deliberately small: callers supply normalized variable
    assertions and source manifests; the service validates contract semantics,
    writes one immutable version in one kernel transaction, and applies
    read-time reconciliation labels without rewriting history.
    """

    def __init__(self, operator: Operator, *, source_state_reader=None,
                 fault_injector=None, clock: Callable[[], float] = time.time):
        self.op = operator
        self.source_state_reader = source_state_reader
        self.fault_injector = fault_injector
        self.clock = clock
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        self.op.db.executescript(SCHEMA)
        self.op.db.commit()

    # ---------- public interface ----------

    def append_version(self, venture_id: int, *, valid_at, known_at,
                       actor: str, idempotency_key: str,
                       variables: dict, belief_distributions: dict,
                       assumptions: dict, constraints: dict,
                       evidence_refs: list, entity_refs: list,
                       data_basis: str, simulation_basis: dict,
                       source_manifest: dict) -> dict:
        venture_slug = self._venture_slug(venture_id)
        self._authorize_operator(venture_id, actor, "business_state:write")
        if not isinstance(idempotency_key, str) or not idempotency_key.strip():
            raise ValueError("idempotency_key must be nonempty")

        raw_input = {
            "venture_id": venture_slug,
            "valid_at": valid_at,
            "known_at": known_at,
            "actor": actor,
            "idempotency_key": idempotency_key,
            "variables": variables,
            "belief_distributions": belief_distributions,
            "assumptions": assumptions,
            "constraints": constraints,
            "evidence_refs": evidence_refs,
            "entity_refs": entity_refs,
            "data_basis": data_basis,
            "simulation_basis": simulation_basis,
            "source_manifest": source_manifest,
        }
        request_hash = _sha256_text(_canonical_json(raw_input))

        existing = self.op.db.execute(
            "SELECT payload_json,request_hash FROM business_state_versions "
            "WHERE venture_id=? AND idempotency_key=?",
            (venture_id, idempotency_key)).fetchone()
        if existing:
            if existing["request_hash"] != request_hash:
                raise ValueError(
                    "idempotency key was already used with a different payload")
            return json.loads(existing["payload_json"])

        normalized = self._validate_and_normalize(
            venture_id=venture_id,
            venture_slug=venture_slug,
            valid_at=valid_at,
            known_at=known_at,
            actor=actor,
            idempotency_key=idempotency_key,
            variables=variables,
            belief_distributions=belief_distributions,
            assumptions=assumptions,
            constraints=constraints,
            evidence_refs=evidence_refs,
            entity_refs=entity_refs,
            data_basis=data_basis,
            simulation_basis=simulation_basis,
            source_manifest=source_manifest,
        )
        previous = self._latest_row(venture_id)
        state_version = 1 if previous is None else int(previous["state_version"]) + 1
        previous_hash = None if previous is None else previous["state_hash"]
        if previous is not None:
            previous_valid = _parse_time(previous["valid_at"], "previous valid_at")
            if normalized["_valid_dt"] < previous_valid:
                raise ValueError("valid_at must not regress within a venture chain")

        input_fingerprint = _sha256_text(_canonical_json({
            "contract": CONTRACT,
            "normalization_rules": NORMALIZATION_RULES,
            "source_manifest": normalized["source_manifest"],
        }))
        invalidates = self._invalidated_previous_states(venture_id)
        content = {
            "contract": CONTRACT,
            "state_version": state_version,
            "venture_id": venture_slug,
            "valid_at": normalized["_valid_at_iso"],
            "known_at": normalized["_known_at_iso"],
            "supersedes": previous_hash,
            "previous_state_hash": previous_hash,
            "input_fingerprint": input_fingerprint,
            "source_manifest": normalized["source_manifest"],
            "variables": normalized["variables"],
            "belief_distributions": normalized["belief_distributions"],
            "assumptions": normalized["assumptions"],
            "constraints": normalized["constraints"],
            "evidence_refs": normalized["evidence_refs"],
            "entity_refs": normalized["entity_refs"],
            "unknowns": normalized["unknowns"],
            "conflicts": normalized["conflicts"],
            "data_basis": data_basis,
            "simulation_basis": normalized["simulation_basis"],
        }
        state_hash = _sha256_text(_canonical_json(content))
        recorded_at = _iso_now(self.clock)
        payload = dict(content)
        payload.update({
            "kernel_venture_id": venture_id,
            "recorded_at": recorded_at,
            "state_hash": state_hash,
            "reconciliation_status": {
                "status": "current",
                "fresh": True,
                "stale_variables": [],
                "invalidated_sources": [],
                "stale_sources": [],
            },
            "write_receipt": {
                "idempotency_key": idempotency_key,
                "request_hash": request_hash,
                "actor": actor,
                "recorded_at": recorded_at,
                "replayed": False,
            },
            "invalidates": invalidates,
        })
        payload_json = _canonical_json(payload)

        with self.op._tx("business_state_appended", "venture", venture_id,
                         actor, state_version=state_version,
                         state_hash=state_hash):
            self.op.db.execute(
                "INSERT INTO business_state_versions("
                "venture_id,state_version,venture_slug,contract,valid_at,"
                "known_at,recorded_at,supersedes,previous_state_hash,"
                "state_hash,input_fingerprint,payload_json,idempotency_key,"
                "request_hash,actor,invalidates_json) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (venture_id, state_version, venture_slug, CONTRACT,
                 normalized["_valid_at_iso"], normalized["_known_at_iso"],
                 recorded_at, previous_hash, previous_hash,
                 state_hash, input_fingerprint, payload_json, idempotency_key,
                 request_hash, actor, _canonical_json(invalidates)))
            for name, variable in normalized["variables"].items():
                self.op.db.execute(
                    "INSERT INTO business_state_values("
                    "venture_id,state_hash,variable_name,value_json,"
                    "unknown_status,epistemic_basis,units,currency) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    (venture_id, state_hash, name, _canonical_json(variable),
                     variable["unknown_status"], variable["epistemic_basis"],
                     variable.get("units"), variable.get("currency")))
            for seq, ref in enumerate(normalized["all_source_refs"]):
                self.op.db.execute(
                    "INSERT INTO business_state_sources("
                    "venture_id,state_hash,source_seq,store,record_kind,"
                    "record_locator,venture_scope,data_basis,content_hash,"
                    "independence_token,source_json) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (venture_id, state_hash, seq, ref["store"],
                     ref["record_kind"], ref["record_locator"],
                     ref["venture_scope"], ref["data_basis"],
                     ref["content_hash"], ref["independence_token"],
                     _canonical_json(ref)))
            for conflict in normalized["conflicts"]:
                self.op.db.execute(
                    "INSERT INTO business_state_conflicts("
                    "venture_id,state_hash,variable_name,conflict_id,"
                    "conflict_json,status,created_at) VALUES(?,?,?,?,?,?,?)",
                    (venture_id, state_hash, conflict["variable"],
                     conflict["conflict_id"], _canonical_json(conflict),
                     "open", recorded_at))
            for invalidated in invalidates:
                self.op.db.execute(
                    "INSERT INTO business_state_invalidation_links("
                    "venture_id,state_hash,invalidated_state_hash,reason,"
                    "created_at) VALUES(?,?,?,?,?)",
                    (venture_id, state_hash, invalidated,
                     "source_withdrawn_or_corrected", recorded_at))
            self._inject_fault("before_commit")

        return _deep_json_copy(payload)

    def current(self, venture_id: int, *, principal_id: str) -> dict:
        self._venture_slug(venture_id, require_active=False)
        self._authorize_operator(venture_id, principal_id, "business_state:read")
        row = self._latest_row(venture_id)
        if row is None:
            return {"status": "absent", "kernel_venture_id": venture_id}
        return self._reconciled_payload(row)

    def as_of(self, venture_id: int, timestamp, *, principal_id: str) -> dict:
        self._venture_slug(venture_id, require_active=False)
        self._authorize_operator(venture_id, principal_id, "business_state:read")
        as_of_dt = _parse_time(timestamp, "as_of timestamp")
        rows = self.op.db.execute(
            "SELECT * FROM business_state_versions WHERE venture_id=? "
            "ORDER BY state_version DESC", (venture_id,)).fetchall()
        for row in rows:
            if _parse_time(row["valid_at"], "valid_at") <= as_of_dt:
                # Historical reads are interpretation snapshots of the accepted
                # version itself. Later source-tip or withdrawal facts are
                # current-read reconciliation labels, not retroactive edits to
                # what was known at the historical valid_at.
                return json.loads(row["payload_json"])
        return {"status": "absent", "kernel_venture_id": venture_id}

    def version_count(self, venture_id: int, *, principal_id: str) -> int:
        self._venture_slug(venture_id, require_active=False)
        self._authorize_operator(venture_id, principal_id, "business_state:read")
        row = self.op.db.execute(
            "SELECT COUNT(*) AS n FROM business_state_versions WHERE venture_id=?",
            (venture_id,)).fetchone()
        return int(row["n"])

    def version_by_hash(self, venture_id: int, state_hash: str,
                        *, principal_id: str) -> dict | None:
        self._venture_slug(venture_id, require_active=False)
        self._authorize_operator(venture_id, principal_id, "business_state:read")
        row = self.op.db.execute(
            "SELECT payload_json FROM business_state_versions "
            "WHERE venture_id=? AND state_hash=?",
            (venture_id, state_hash)).fetchone()
        return None if row is None else json.loads(row["payload_json"])

    # ---------- validation and normalization ----------

    def _venture_slug(self, venture_id: int, *, require_active: bool = True) -> str:
        if isinstance(venture_id, bool) or not isinstance(venture_id, int):
            raise ValueError("venture_id must be an integer")
        row = self.op.db.execute(
            "SELECT name,status FROM ventures WHERE id=?", (venture_id,)).fetchone()
        if row is None:
            raise ValueError("venture does not exist")
        if require_active and row["status"] != "active":
            raise ValueError("venture is not active")
        if require_active:
            duplicates = self.op.db.execute(
                "SELECT COUNT(*) AS n FROM ventures WHERE name=?",
                (row["name"],)).fetchone()["n"]
            if duplicates != 1:
                raise ValueError(
                    "venture slug is ambiguous; business-state writes fail closed")
        return row["name"]

    def _authorize_operator(self, venture_id: int, principal: str,
                            action: str) -> None:
        # Operator acceptance for v1 is deliberately narrower than the general
        # autonomy ladder: only the local operator principal may use even an
        # explicitly granted business-state permission. Model and worker
        # identities fail closed before the kernel permission/tenant checks.
        if principal != "operator":
            raise PermissionError(f"{action} requires the operator principal")
        try:
            self.op.require(venture_id, action, 1, principal)
        except PermissionDenied as exc:
            raise PermissionError(str(exc)) from exc

    def _validate_and_normalize(self, *, venture_id: int, venture_slug: str,
                                valid_at, known_at, actor: str,
                                idempotency_key: str, variables: dict,
                                belief_distributions: dict,
                                assumptions: dict, constraints: dict,
                                evidence_refs: list, entity_refs: list,
                                data_basis: str, simulation_basis: dict,
                                source_manifest: dict) -> dict:
        if data_basis not in DATA_BASES:
            raise ValueError("data_basis is not recognized")
        valid_dt = _parse_time(valid_at, "valid_at")
        known_dt = _parse_time(known_at, "known_at")
        if valid_dt > known_dt:
            raise ValueError("valid_at cannot be after known_at")
        now_dt = datetime.fromtimestamp(self.clock(), tz=timezone.utc)
        if valid_dt > now_dt:
            raise ValueError("valid_at cannot be future-dated")
        if known_dt > now_dt:
            raise ValueError("known_at cannot be future-dated")
        valid_at_iso = valid_dt.isoformat()
        known_at_iso = known_dt.isoformat()

        if not isinstance(variables, dict):
            raise ValueError("variables must be a mapping")
        missing = [name for name in CORE_VARIABLES if name not in variables]
        if missing:
            raise ValueError("missing required core variables: " + ",".join(missing))
        variables_copy = _deep_json_copy(variables)
        normalized_variables = {}
        all_refs = []
        for name, variable in variables_copy.items():
            normalized = self._validate_variable(
                name, variable, venture_slug, data_basis, known_dt)
            normalized_variables[name] = normalized
            all_refs.extend(normalized.get("source_refs") or [])

        entity_copy = self._validate_entity_refs(entity_refs, venture_slug,
                                                 data_basis)
        for ref in entity_copy:
            all_refs.append(ref["source_ref"])

        manifest = self._validate_source_manifest(
            source_manifest, venture_slug, data_basis)
        self._enforce_manifest_coverage(manifest, normalized_variables)
        self._validate_financial_inputs(
            manifest, normalized_variables, venture_slug, data_basis)
        self._enforce_zero_completeness(normalized_variables, manifest)
        assumptions_copy, assumption_refs = self._validate_assumptions(
            assumptions, simulation_basis, venture_slug, data_basis)
        beliefs_copy, belief_refs = self._validate_belief_distributions(
            belief_distributions, venture_slug, data_basis)
        constraints_copy, constraint_refs = self._validate_constraints(
            constraints, venture_slug, data_basis)
        simulation_copy = self._validate_simulation_basis(simulation_basis)

        explicit_refs = self._validate_explicit_evidence_refs(
            evidence_refs, venture_slug, data_basis)
        all_refs.extend(assumption_refs)
        all_refs.extend(belief_refs)
        all_refs.extend(constraint_refs)
        all_refs.extend(explicit_refs)
        union_refs = self._dedupe_refs(all_refs)
        unknowns = []
        for name, variable in normalized_variables.items():
            if variable["unknown_status"] in {"unknown", "stale", "conflicted"}:
                unknowns.append({
                    "variable": name,
                    "unknown_status": variable["unknown_status"],
                    "reason": variable.get("unknown_reason") or
                              variable.get("stale_reason") or
                              ("conflicting independent sources remain unresolved"
                               if variable["unknown_status"] == "conflicted" else
                               "no complete source-backed evidence"),
                    "decision_criticality": "core",
                })
        conflicts = []
        for name, variable in normalized_variables.items():
            if variable["unknown_status"] == "conflicted":
                conflicts.append({
                    "variable": name,
                    "conflict_id": variable.get("conflict_id"),
                    "source_refs": variable.get("source_refs", []),
                    "status": "unresolved",
                })

        refs_to_check = list(union_refs)
        refs_to_check.extend(row["source_ref"] for row in manifest["sources"])
        refs_to_check.extend(
            row["source_ref"] for row in manifest.get("financial_inputs") or [])
        for ref in refs_to_check:
            if _parse_time(ref["known_at"], "source known_at") > known_dt:
                raise ValueError("source known_at cannot exceed version known_at")
        for row in manifest["sources"]:
            if _parse_time(row["read_at"], "manifest read_at") > known_dt:
                raise ValueError("manifest read_at cannot exceed version known_at")

        return {
            "variables": normalized_variables,
            "belief_distributions": beliefs_copy,
            "assumptions": assumptions_copy,
            "constraints": constraints_copy,
            "evidence_refs": union_refs,
            "entity_refs": entity_copy,
            "unknowns": unknowns,
            "conflicts": conflicts,
            "source_manifest": manifest,
            "simulation_basis": simulation_copy,
            "all_source_refs": union_refs,
            "_valid_dt": valid_dt,
            "_valid_at_iso": valid_at_iso,
            "_known_at_iso": known_at_iso,
        }

    def _validate_variable(self, name: str, variable: Any, venture_slug: str,
                           data_basis: str, version_known_dt: datetime) -> dict:
        if not isinstance(variable, dict):
            raise ValueError(f"variable {name} must be an object")
        missing = VARIABLE_REQUIRED_FIELDS - set(variable)
        if missing:
            raise ValueError(f"variable {name} missing fields: {sorted(missing)}")
        status = variable["unknown_status"]
        if status not in UNKNOWN_STATUSES:
            raise ValueError(f"variable {name} has unknown unknown_status")
        basis = variable["epistemic_basis"]
        if basis not in EPISTEMIC_BASES:
            raise ValueError(f"variable {name} has unknown epistemic_basis")
        if basis in ACTUAL_PROHIBITED_BASES:
            raise ValueError(
                f"simulated or counterfactual values cannot populate actual variable {name}")
        if variable["verification_status"] not in VERIFICATION_STATUSES:
            raise ValueError(f"variable {name} has unknown verification_status")

        refs = variable["source_refs"]
        if not isinstance(refs, list):
            raise ValueError(f"variable {name} source_refs must be a list")
        checked_refs = [self._validate_source_ref(ref, venture_slug, data_basis,
                                                  f"{name}.source_refs")
                        for ref in refs]
        allowed_kinds = VARIABLE_ALLOWED_RECORD_KINDS.get(name)
        if allowed_kinds:
            for ref in checked_refs:
                if ref["record_kind"] not in allowed_kinds:
                    raise ValueError(
                        f"source record kind {ref['record_kind']} cannot authorize variable {name}")
        variable = dict(variable)
        variable["source_refs"] = checked_refs
        self._validate_units_shape(name, variable)
        self._validate_period_and_freshness(name, variable)

        value = variable["value"]
        if name == "venture_status" and status != "known":
            raise ValueError("venture_status must be explicitly known")
        if status in {"unknown", "not_applicable"}:
            if value is not None:
                raise ValueError(
                    f"unknown variable {name} cannot serialize a zero or value")
            if status == "unknown" and not variable.get("unknown_reason"):
                raise ValueError(f"unknown variable {name} requires an explicit reason")
            if not checked_refs and basis != "missing":
                raise ValueError(
                    f"unknown variable {name} without source refs requires missing basis")
        if checked_refs and basis == "missing":
            raise ValueError(
                f"variable {name} cannot be both source-backed and missing")
        elif status == "known":
            if value is None:
                raise ValueError(f"known variable {name} must carry a value")
            if not checked_refs:
                raise ValueError(f"known variable {name} lacks provenance")
        elif status == "conflicted":
            if value is not None:
                raise ValueError(
                    f"conflicted variable {name} cannot serialize a selected value")
            if len({ref["independence_token"] for ref in checked_refs}) < 2 or \
                    not variable.get("conflict_id"):
                raise ValueError(
                    f"conflicted variable {name} requires two independent refs and conflict_id")
        elif status == "stale":
            if not checked_refs or not variable.get("stale_reason"):
                raise ValueError(f"stale variable {name} lacks staleness provenance")

        observed_dt = _parse_time(variable["observed_at"], f"{name}.observed_at")
        known_dt = _parse_time(variable["known_at"], f"{name}.known_at")
        if observed_dt > known_dt:
            raise ValueError(f"variable {name} observed_at cannot exceed known_at")
        if known_dt > version_known_dt:
            raise ValueError(f"variable {name} known_at exceeds version known_at")

        if status in {"known", "stale"}:
            self._validate_value_type(name, value, variable)
        self._validate_derivation(name, variable)
        return variable

    def _validate_units_shape(self, name: str, variable: dict) -> None:
        units = variable.get("units")
        currency = variable.get("currency")
        expected_units = EXPECTED_UNITS.get(name)
        if expected_units is not None and units != expected_units:
            raise ValueError(f"{name} requires units {expected_units}")
        if name in CATEGORICAL_OR_BOOLEAN_VARIABLES and units is not None:
            raise ValueError(f"{name} must not carry units")
        if name in MONEY_VARIABLES:
            if (not isinstance(currency, str)
                    or not re.fullmatch(r"[A-Z]{3}", currency)):
                raise ValueError(
                    f"{name} requires an ISO-4217 currency")
        elif name in INTEGER_VARIABLES:
            if not isinstance(units, str) or not units:
                raise ValueError(f"{name} requires explicit units")
            if currency is not None and (not isinstance(currency, str) or
                                         not re.fullmatch(r"[A-Z]{3}", currency)):
                raise ValueError(f"{name} currency must be ISO-4217")
        elif currency is not None and (not isinstance(currency, str) or
                                       not re.fullmatch(r"[A-Z]{3}", currency)):
            raise ValueError(f"{name} currency must be ISO-4217")

    @staticmethod
    def _validate_period_and_freshness(name: str, variable: dict) -> None:
        period = variable.get("valid_for_period")
        rate_variables = {
            "monthly_revenue_recorded_minor", "monthly_cost_recorded_minor",
            "operator_capacity_minutes_per_month",
            "committed_operator_minutes_per_month",
            "delivery_capacity_units_per_month",
        }
        if name in rate_variables and not isinstance(period, dict):
            raise ValueError(f"{name} requires a valid_for_period object")
        if isinstance(period, dict):
            if not period.get("period_start") or not period.get("period_end"):
                raise ValueError(f"{name} valid_for_period requires start and end")
            start = _parse_time(period["period_start"], f"{name}.period_start")
            end = _parse_time(period["period_end"], f"{name}.period_end")
            if start > end:
                raise ValueError(f"{name} period_start cannot exceed period_end")
        elif period is not None:
            raise ValueError(f"{name} valid_for_period must be an object or null")
        freshness = variable.get("freshness")
        if not isinstance(freshness, dict):
            raise ValueError(f"{name} freshness must be an object")
        if "as_of" not in freshness:
            raise ValueError(f"{name} freshness requires as_of")
        freshness_as_of = _parse_time(
            freshness["as_of"], f"{name}.freshness.as_of")
        variable_known = _parse_time(variable["known_at"], f"{name}.known_at")
        if freshness_as_of > variable_known:
            raise ValueError(f"{name} freshness as_of cannot exceed known_at")
        max_age = freshness.get("max_age_seconds")
        if max_age is not None and (isinstance(max_age, bool) or
                                    not isinstance(max_age, (int, float)) or
                                    max_age < 0):
            raise ValueError(f"{name} max_age_seconds must be nonnegative")

    def _validate_value_type(self, name: str, value: Any, variable: dict) -> None:
        units = variable.get("units")
        currency = variable.get("currency")
        if name in MONEY_VARIABLES:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{name} must use integer minor units")
            if units != EXPECTED_UNITS.get(name) or not isinstance(currency, str) or \
                    not re.fullmatch(r"[A-Z]{3}", currency):
                raise ValueError(f"{name} requires contract units and ISO currency")
            return
        if currency is not None and (not isinstance(currency, str) or
                                     not re.fullmatch(r"[A-Z]{3}", currency)):
            raise ValueError(f"{name} currency must be ISO-4217")
        if name in INTEGER_VARIABLES:
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a nonnegative integer")
            if not units:
                raise ValueError(f"{name} requires explicit units")
        elif name == "contact_allowed":
            if not isinstance(value, bool):
                raise ValueError("contact_allowed must be boolean")
        elif name == "venture_status":
            if value not in {"active", "paused", "wound_down", "closed"}:
                raise ValueError("venture_status is not recognized")
        elif name == "regulatory_status":
            if not isinstance(value, str) or not value:
                raise ValueError("regulatory_status must be a nonempty string")
        if units is None and name not in {"venture_status", "contact_allowed",
                                          "regulatory_status"}:
            raise ValueError(f"{name} requires explicit units")

    def _validate_derivation(self, name: str, variable: dict) -> None:
        derivation = variable.get("derivation")
        if not isinstance(derivation, dict):
            raise ValueError(f"variable {name} derivation must be an object")
        if not derivation.get("kind") or not derivation.get("method"):
            raise ValueError(f"variable {name} derivation lacks kind/method")
        inputs = derivation.get("inputs")
        if not isinstance(inputs, list):
            raise ValueError(f"variable {name} derivation inputs must be a list")
        if any(not isinstance(item, str) or not item for item in inputs):
            raise ValueError(f"variable {name} derivation inputs must be nonempty strings")
        if len(set(inputs)) != len(inputs):
            raise ValueError(f"variable {name} derivation inputs are duplicated")
        locators = {ref["record_locator"] for ref in variable.get("source_refs", [])}
        if locators and not inputs:
            raise ValueError(
                f"variable {name} source-backed derivation lacks input references")
        if inputs and not locators.issuperset(inputs):
            raise ValueError(
                f"variable {name} derivation inputs lack source provenance")
        if (derivation.get("kind") == "direct_copy"
                and derivation.get("method") == "single_source"
                and len(inputs) != 1):
            raise ValueError(
                f"variable {name} direct single-source derivation requires exactly one input")

    def _validate_source_ref(self, ref: Any, venture_slug: str,
                             data_basis: str, context: str) -> dict:
        if not isinstance(ref, dict):
            raise ValueError(f"{context} must contain source-ref objects")
        missing = SOURCE_REQUIRED_FIELDS - set(ref)
        if missing:
            raise ValueError(f"{context} missing fields: {sorted(missing)}")
        ref = _deep_json_copy(ref)
        for field in ("store", "record_kind", "record_locator",
                      "venture_scope", "data_basis", "independence_token"):
            if not isinstance(ref[field], str) or not ref[field]:
                raise ValueError(f"{context}.{field} must be a nonempty string")
        if ref["venture_scope"] != venture_slug:
            raise ValueError("cross-venture source reference rejected")
        if EMAIL_RE.search(ref["record_locator"]):
            raise ValueError("source record_locator contains raw email content")
        if ref["store"] not in ALLOWED_SOURCE_STORES:
            raise ValueError("source store is not allowed by the contract")
        if ref["data_basis"] != data_basis:
            raise ValueError("synthetic, demo and real source bases cannot be mixed")
        if ref["record_kind"] in PROHIBITED_RECORD_KINDS or \
                "projection" in str(ref["record_kind"]):
            raise ValueError("projection/scenario records cannot source actual state")
        if not isinstance(ref["content_hash"], str) or \
                not re.fullmatch(r"sha256:[0-9a-f]{64}", ref["content_hash"]):
            raise ValueError("source content_hash must be a sha256 digest")
        observed = _parse_time(ref["observed_at"], "source observed_at")
        known = _parse_time(ref["known_at"], "source known_at")
        if observed > known:
            raise ValueError("source observed_at cannot exceed known_at")
        source_state = self._read_source_state(ref)
        if source_state.get("status") in {"withdrawn", "corrected", "superseded"}:
            raise ValueError("withdrawn or corrected source cannot authorize a new version")
        if source_state.get("tip") != ref["content_hash"]:
            raise ValueError(
                "source tip has advanced; new versions must fingerprint the current source")
        return ref

    def _validate_source_manifest(self, manifest: Any, venture_slug: str,
                                  data_basis: str) -> dict:
        if not isinstance(manifest, dict):
            raise ValueError("source_manifest must be an object")
        if manifest.get("contract") != CONTRACT:
            raise ValueError("source_manifest contract mismatch")
        if manifest.get("normalization_rules") != NORMALIZATION_RULES:
            raise ValueError("unsupported normalization rules")
        if not isinstance(manifest.get("sources"), list):
            raise ValueError("source_manifest.sources must be a list")
        if not isinstance(manifest.get("completeness"), list):
            raise ValueError("source_manifest.completeness must be a list")
        manifest = _deep_json_copy(manifest)
        seen_source_rows = set()
        for row in manifest["sources"]:
            if not isinstance(row, dict) or "source_ref" not in row:
                raise ValueError("manifest source rows require source_ref")
            row["source_ref"] = self._validate_source_ref(
                row["source_ref"], venture_slug, data_basis, "manifest.source_ref")
            source_key = (
                row["source_ref"]["store"], row["source_ref"]["record_kind"],
                row["source_ref"]["record_locator"])
            if source_key in seen_source_rows:
                raise ValueError("duplicate or divergent manifest source row is ambiguous")
            seen_source_rows.add(source_key)
            if row.get("tip_fingerprint") != row["source_ref"]["content_hash"]:
                raise ValueError("manifest tip fingerprint does not match source content")
            _parse_time(row.get("read_at"), "manifest read_at")
            if not isinstance(row.get("scope_complete"), bool):
                raise ValueError("manifest scope_complete must be boolean")
        seen_completeness = set()
        for row in manifest["completeness"]:
            if not isinstance(row, dict) or not row.get("variable"):
                raise ValueError("completeness rows require variable")
            completeness_key = (row["variable"], row.get("scope_id"))
            if completeness_key in seen_completeness:
                raise ValueError("duplicate completeness scope is ambiguous")
            seen_completeness.add(completeness_key)
            if not isinstance(row.get("scope_id"), str) or not row["scope_id"]:
                raise ValueError("completeness rows require scope_id")
            if not isinstance(row.get("complete_scope"), bool):
                raise ValueError("complete_scope must be boolean")
            if row["complete_scope"] and not row.get("basis_ref"):
                raise ValueError("complete zero scope requires basis_ref")
        manifest["sources"] = sorted(manifest["sources"], key=_canonical_json)
        manifest["completeness"] = sorted(
            manifest["completeness"],
            key=lambda row: (row.get("variable", ""), row.get("scope_id", "")))
        if isinstance(manifest.get("financial_inputs"), list):
            manifest["financial_inputs"] = sorted(
                manifest["financial_inputs"], key=_canonical_json)
        return manifest

    @staticmethod
    def _enforce_manifest_coverage(manifest: dict, variables: dict) -> None:
        manifest_keys = {
            _canonical_json(row["source_ref"]) for row in manifest["sources"]
        }
        manifest_locators = {
            row["source_ref"]["record_locator"] for row in manifest["sources"]
        }
        for name, variable in variables.items():
            for ref in variable.get("source_refs") or []:
                if _canonical_json(ref) not in manifest_keys:
                    raise ValueError(
                        f"source manifest omits source ref used by variable {name}")
        for row in manifest["completeness"]:
            if (row.get("complete_scope")
                    and row.get("basis_ref") not in manifest_locators):
                raise ValueError("completeness basis_ref is not in the source manifest")

    def _validate_financial_inputs(self, manifest: dict, variables: dict,
                                   venture_slug: str, data_basis: str) -> None:
        grouped: dict[str, list[dict]] = {}
        for row in manifest.get("financial_inputs") or []:
            if not isinstance(row, dict) or not row.get("variable"):
                raise ValueError("financial input rows require variable")
            if (isinstance(row.get("value"), bool)
                    or not isinstance(row.get("value"), int)):
                raise ValueError("financial input values must use integer minor units")
            if (not isinstance(row.get("currency"), str)
                    or not re.fullmatch(r"[A-Z]{3}", row["currency"])):
                raise ValueError("financial input currency must be ISO-4217")
            if "source_ref" not in row:
                raise ValueError("financial input lacks source_ref")
            row["source_ref"] = self._validate_source_ref(
                row["source_ref"], venture_slug, data_basis,
                "financial_input.source_ref")
            grouped.setdefault(row["variable"], []).append(row)
        for variable, rows in grouped.items():
            currencies = {row.get("currency") for row in rows}
            if len(currencies) > 1:
                raise ValueError(
                    "mixed-currency financial inputs fail closed in contract v1")
            by_token: dict[str, set] = {}
            for row in rows:
                ref = row.get("source_ref") or {}
                token = ref.get("independence_token")
                if not token:
                    raise ValueError("financial input lacks independence_token")
                by_token.setdefault(token, set()).add(row.get("value"))
            if any(len(values) > 1 for values in by_token.values()):
                raise ValueError("copied/non-independent financial inputs disagree")
            values = {row.get("value") for row in rows}
            if len(by_token) > 1 and len(values) > 1:
                raise ValueError("conflicting independent financial inputs fail closed")
            if variable in variables:
                variable_currency = variables[variable].get("currency")
                if variable_currency and any(
                        row.get("currency") != variable_currency for row in rows):
                    raise ValueError(
                        "financial input currency does not match the variable currency")
                if variables[variable]["unknown_status"] == "known":
                    variable_value = variables[variable]["value"]
                    if any(row.get("value") != variable_value for row in rows):
                        raise ValueError(
                            "financial input does not reconcile to variable value")

    def _enforce_zero_completeness(self, variables: dict, manifest: dict) -> None:
        completeness = {}
        for row in manifest["completeness"]:
            if row["variable"] not in variables:
                raise ValueError("completeness row references an undeclared variable")
            completeness.setdefault(row["variable"], []).append(row)
        for name in COMPLETENESS_VARIABLES:
            variable = variables[name]
            if variable["unknown_status"] != "known":
                continue
            rows = completeness.get(name) or []
            if (not rows or any(row["complete_scope"] is not True or
                                not row.get("basis_ref") for row in rows)):
                raise ValueError(
                    f"{name} requires explicit complete source scopes before zero or totals are meaningful")

    def _validate_ref_list(self, refs: Any, venture_slug: str,
                           data_basis: str, context: str) -> list:
        if not isinstance(refs, list):
            raise ValueError(f"{context} must be a list")
        return [self._validate_source_ref(ref, venture_slug, data_basis, context)
                for ref in refs]

    def _validate_assumptions(self, assumptions: Any, simulation_basis: dict,
                              venture_slug: str, data_basis: str) -> tuple[dict, list]:
        if not isinstance(assumptions, dict):
            raise ValueError("assumptions must be a mapping")
        result = _deep_json_copy(assumptions)
        simulation_refs = set((simulation_basis or {}).get("simulation_refs") or [])
        all_refs = []
        for key, row in result.items():
            if not isinstance(row, dict):
                raise ValueError(f"assumption {key} must be an object")
            for field in ("value", "epistemic_basis", "source_refs",
                          "introduced_at", "owner", "expires_or_review_by"):
                if field not in row:
                    raise ValueError(f"assumption {key} missing {field}")
            row["source_refs"] = self._validate_ref_list(
                row["source_refs"], venture_slug, data_basis,
                f"assumption {key}.source_refs")
            all_refs.extend(row["source_refs"])
            _parse_time(row["introduced_at"], f"assumption {key}.introduced_at")
            _parse_time(row["expires_or_review_by"],
                        f"assumption {key}.expires_or_review_by")
            if (row["epistemic_basis"] in ACTUAL_PROHIBITED_BASES
                    and row.get("simulation_ref") not in simulation_refs):
                raise ValueError(f"simulated assumption {key} lacks labelled simulation_ref")
        return result, all_refs

    def _validate_belief_distributions(self, distributions: Any,
                                       venture_slug: str,
                                       data_basis: str) -> tuple[dict, list]:
        if not isinstance(distributions, dict):
            raise ValueError("belief_distributions must be a mapping")
        result = _deep_json_copy(distributions)
        all_refs = []
        required = ("target_variable", "distribution_type", "parameters",
                    "calibration_scope", "model_version", "evidence_refs",
                    "as_of")
        for key, row in result.items():
            if not isinstance(row, dict):
                raise ValueError(f"belief distribution {key} must be an object")
            for field in required:
                if field not in row:
                    raise ValueError(f"belief distribution {key} missing {field}")
            if not isinstance(row["parameters"], dict):
                raise ValueError(f"belief distribution {key} parameters must be an object")
            row["evidence_refs"] = self._validate_ref_list(
                row["evidence_refs"], venture_slug, data_basis,
                f"belief distribution {key}.evidence_refs")
            all_refs.extend(row["evidence_refs"])
            _parse_time(row["as_of"], f"belief distribution {key}.as_of")
        return result, all_refs

    def _validate_constraints(self, constraints: Any, venture_slug: str,
                              data_basis: str) -> tuple[dict, list]:
        if not isinstance(constraints, dict):
            raise ValueError("constraints must be a mapping")
        result = _deep_json_copy(constraints)
        all_refs = []
        required = ("constraint_id", "kind", "severity", "value_or_expression",
                    "source_refs", "valid_from", "valid_until",
                    "authority_status")
        for key, row in result.items():
            if not isinstance(row, dict):
                raise ValueError(f"constraint {key} must be an object")
            for field in required:
                if field not in row:
                    raise ValueError(f"constraint {key} missing {field}")
            row["source_refs"] = self._validate_ref_list(
                row["source_refs"], venture_slug, data_basis,
                f"constraint {key}.source_refs")
            all_refs.extend(row["source_refs"])
            valid_from = _parse_time(row["valid_from"], f"constraint {key}.valid_from")
            valid_until = _parse_time(row["valid_until"], f"constraint {key}.valid_until")
            if valid_from > valid_until:
                raise ValueError(f"constraint {key} valid range is inverted")
        return result, all_refs

    @staticmethod
    def _validate_simulation_basis(value: Any) -> dict:
        if not isinstance(value, dict):
            raise ValueError("simulation_basis must be an object")
        if not isinstance(value.get("contains_simulated_state"), bool):
            raise ValueError("contains_simulated_state must be boolean")
        if not isinstance(value.get("simulation_refs"), list):
            raise ValueError("simulation_refs must be a list")
        if not value.get("actual_state_basis"):
            raise ValueError("actual_state_basis is required")
        return _deep_json_copy(value)

    def _validate_entity_refs(self, entity_refs: Any, venture_slug: str,
                              data_basis: str) -> list:
        if not isinstance(entity_refs, list):
            raise ValueError("entity_refs must be a list")
        result = []
        for row in _deep_json_copy(entity_refs):
            if not isinstance(row, dict):
                raise ValueError("entity references must be objects")
            def scan_private_content(value):
                if isinstance(value, dict):
                    for key, nested in value.items():
                        if str(key).lower() in SENSITIVE_ENTITY_KEYS:
                            return True
                        if scan_private_content(nested):
                            return True
                elif isinstance(value, (list, tuple)):
                    return any(scan_private_content(item) for item in value)
                elif isinstance(value, str) and EMAIL_RE.search(value):
                    return True
                return False

            if scan_private_content(row):
                raise ValueError("entity reference contains private/sensitive content")
            for field in ("role", "entity_alias", "alias_hash", "source_ref"):
                if field not in row:
                    raise ValueError("entity reference missing " + field)
            if not isinstance(row["alias_hash"], str) or \
                    not re.fullmatch(r"sha256:[0-9a-f]{64}", row["alias_hash"]):
                raise ValueError("entity alias_hash must be a scoped sha256 digest")
            alias = str(row["entity_alias"]).encode("utf-8")
            direct = "sha256:" + hashlib.sha256(alias).hexdigest()
            scoped = "sha256:" + hashlib.sha256(
                venture_slug.encode("utf-8") + b"\x00" + alias).hexdigest()
            if row["alias_hash"] not in {direct, scoped}:
                raise ValueError("entity alias_hash does not match the scoped alias")
            row["source_ref"] = self._validate_source_ref(
                row["source_ref"], venture_slug, data_basis, "entity_ref.source_ref")
            result.append(row)
        return result

    def _validate_explicit_evidence_refs(self, refs: Any, venture_slug: str,
                                         data_basis: str) -> list:
        if not isinstance(refs, list):
            raise ValueError("evidence_refs must be a list")
        return [self._validate_source_ref(ref, venture_slug, data_basis,
                                          "evidence_refs") for ref in refs]

    @staticmethod
    def _dedupe_refs(refs: list[dict]) -> list[dict]:
        result = []
        seen = set()
        for ref in refs:
            key = _canonical_json(ref)
            if key not in seen:
                seen.add(key)
                result.append(ref)
        return sorted(result, key=_canonical_json)

    # ---------- persistence/read reconciliation ----------

    def _latest_row(self, venture_id: int):
        return self.op.db.execute(
            "SELECT * FROM business_state_versions WHERE venture_id=? "
            "ORDER BY state_version DESC LIMIT 1", (venture_id,)).fetchone()

    def _read_source_state(self, ref: dict) -> dict:
        reader = self.source_state_reader
        if reader is None:
            raise ValueError(
                "explicit source_state_reader is required; missing readers fail closed")
        if hasattr(reader, "read"):
            result = reader.read(ref)
        elif callable(reader):
            result = reader(ref)
        else:
            raise ValueError("source_state_reader must be callable or expose read()")
        if not isinstance(result, dict):
            raise ValueError("source_state_reader returned a non-object")
        if "status" not in result or "tip" not in result:
            raise ValueError("source_state_reader result requires status and tip")
        status = result["status"]
        if status not in {"active", "withdrawn", "corrected", "superseded"}:
            raise ValueError("source_state_reader returned an unknown source status")
        tip = result["tip"]
        if not isinstance(tip, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", tip):
            raise ValueError("source_state_reader returned an invalid source tip")
        return {"status": status, "tip": tip}

    def _iter_payload_refs(self, payload: dict):
        """Yield every validated provenance-bearing source reference once."""
        candidates = []
        for variable in payload.get("variables", {}).values():
            candidates.extend(variable.get("source_refs") or [])
        for row in payload.get("entity_refs") or []:
            if row.get("source_ref"):
                candidates.append(row["source_ref"])
        for row in payload.get("assumptions", {}).values():
            candidates.extend(row.get("source_refs") or [])
        for row in payload.get("belief_distributions", {}).values():
            candidates.extend(row.get("evidence_refs") or [])
        for row in payload.get("constraints", {}).values():
            candidates.extend(row.get("source_refs") or [])
        candidates.extend(payload.get("evidence_refs") or [])
        manifest = payload.get("source_manifest") or {}
        for row in manifest.get("sources") or []:
            if row.get("source_ref"):
                candidates.append(row["source_ref"])
        for row in manifest.get("financial_inputs") or []:
            if row.get("source_ref"):
                candidates.append(row["source_ref"])
        seen = set()
        for ref in candidates:
            if not isinstance(ref, dict):
                continue
            key = (ref.get("store"), ref.get("record_kind"),
                   ref.get("record_locator"), ref.get("content_hash"))
            if key not in seen:
                seen.add(key)
                yield ref

    def _invalidated_previous_states(self, venture_id: int) -> list[str]:
        rows = self.op.db.execute(
            "SELECT payload_json FROM business_state_versions WHERE venture_id=? "
            "ORDER BY state_version", (venture_id,)).fetchall()
        invalidated = []
        seen = set()
        for row in rows:
            payload = json.loads(row["payload_json"])
            if any(self._read_source_state(ref).get("status") in
                   {"withdrawn", "corrected", "superseded"}
                   for ref in self._iter_payload_refs(payload)):
                state_hash = payload["state_hash"]
                if state_hash not in seen:
                    seen.add(state_hash)
                    invalidated.append(state_hash)
        return invalidated

    def _reconciled_payload(self, row) -> dict:
        payload = json.loads(row["payload_json"])
        stale_variables = []
        invalidated_sources = []
        stale_sources = []
        checked_at = _iso_now(self.clock)
        state_cache = {}

        def read_state(ref):
            key = _canonical_json(ref)
            if key not in state_cache:
                state_cache[key] = self._read_source_state(ref)
            return state_cache[key]

        variables = copy.deepcopy(payload["variables"])
        for name, variable in variables.items():
            variable_stale = False
            variable_invalid = False
            for ref in variable.get("source_refs") or []:
                state = read_state(ref)
                if state.get("status") in {"withdrawn", "corrected", "superseded"}:
                    variable_invalid = True
                    invalidated_sources.append(ref["record_locator"])
                elif state.get("tip") != ref.get("content_hash"):
                    variable_stale = True
            if variable_invalid:
                variable["unknown_status"] = "stale"
                variable.setdefault("freshness", {})["stale"] = True
                variable["freshness"]["invalidated"] = True
                variable["freshness"]["stale_reason"] = (
                    "source_withdrawn_or_corrected")
                variable["freshness"]["invalidation_reason"] = (
                    "source_withdrawn_or_corrected")
                stale_variables.append(name)
            elif variable_stale:
                variable["unknown_status"] = "stale"
                variable.setdefault("freshness", {})["stale"] = True
                variable["freshness"]["stale_reason"] = "source_tip_advanced"
                stale_variables.append(name)
        payload["variables"] = variables

        for ref in self._iter_payload_refs(payload):
            state = read_state(ref)
            if state.get("status") in {"withdrawn", "corrected", "superseded"}:
                invalidated_sources.append(ref["record_locator"])
            elif state.get("tip") != ref.get("content_hash"):
                stale_sources.append(ref["record_locator"])

        prior_unknowns = {
            row.get("variable"): row for row in payload.get("unknowns", [])
            if isinstance(row, dict)
        }
        unknowns = []
        for name, variable in variables.items():
            if variable.get("unknown_status") in {"unknown", "stale", "conflicted"}:
                prior = prior_unknowns.get(name) or {}
                unknowns.append({
                    "variable": name,
                    "unknown_status": variable["unknown_status"],
                    "reason": variable.get("unknown_reason") or
                              variable.get("stale_reason") or
                              variable.get("freshness", {}).get("stale_reason") or
                              prior.get("reason") or
                              "no complete source-backed evidence",
                    "decision_criticality": prior.get(
                        "decision_criticality", "core"),
                })
        payload["unknowns"] = unknowns
        if invalidated_sources:
            status = "invalidated"
        elif stale_variables or stale_sources:
            status = "stale"
        else:
            status = payload.get("reconciliation_status", {}).get("status", "current")
            if status not in {"current", "stale", "invalidated", "source_changed"}:
                status = "current"
        payload["reconciliation_status"] = {
            "status": status,
            "fresh": not stale_variables and not invalidated_sources and not stale_sources,
            "stale_variables": sorted(set(stale_variables)),
            "invalidated_sources": sorted(set(invalidated_sources)),
            "stale_sources": sorted(set(stale_sources)),
            "checked_at": checked_at,
        }
        return payload

    def _inject_fault(self, point: str) -> None:
        if self.fault_injector is not None:
            self.fault_injector(point)


# ---------------------------------------------------------------------------
SOURCE_ID = "business_state"
LOCATOR_PREFIX = "business_state:"

# Venture-projection snapshot write path (ucr-line; union-merged in integration-v1).
# CLASSIFICATION (D4 remediation 2026-12-03): DERIVED ARTIFACTS. These snapshots
# are versioned copies of a derived projection; they are NOT canonical normalized
# economic state and carry no independent economic authority. The sole canonical
# normalized economic-state writer within scope is BusinessStateService.append_version().
# Simulations, forecasts, inferred values and projections MUST NOT be written here
# as authoritative observed facts; correction/supersession flows through source
# stores, never through snapshot rewriting.
# ---------------------------------------------------------------------------

def _locator(venture_id: str, version: int) -> str:
    return f"{LOCATOR_PREFIX}{venture_id}:v{version}"


def latest_version(con: sqlite3.Connection, kernel_venture_id: int,
                   venture_id: str) -> int:
    """Highest stored snapshot version for this venture (0 = none)."""
    prefix = f"{LOCATOR_PREFIX}{venture_id}:v"
    rows = con.execute(
        "SELECT locator FROM artifacts WHERE venture_id=? AND "
        "locator LIKE ?", (kernel_venture_id, prefix + "%")).fetchall()
    best = 0
    for (loc,) in rows:
        try:
            best = max(best, int(loc.rsplit("v", 1)[1]))
        except (ValueError, IndexError):
            continue
    return best


def materialize(kernel: Operator, ventures_dir: str, venture_id: str, *,
                kernel_db: str | None = None,
                marketplace_dir: str | None = None,
                agent_id: str | None = None) -> dict:
    """Project the venture's business state and store it as the next
    canonical versioned snapshot. Returns the stored record metadata."""
    snapshot = venture_lifecycle.project_venture(
        ventures_dir, venture_id, kernel_db=kernel_db,
        marketplace_dir=marketplace_dir)
    row = kernel.db.execute(
        "SELECT id FROM ventures WHERE name=?", (venture_id,)).fetchone()
    if row is None:
        raise ValueError(f"venture {venture_id} is not registered in "
                         "the kernel — register it before materializing "
                         "a canonical business-state snapshot")
    vid = row["id"]
    version = latest_version(kernel.db, vid, venture_id) + 1
    record = {
        "venture_id": venture_id,
        "version": version,
        "materialized_at": time.time(),
        "snapshot": snapshot,
        "input_fingerprints": {
            "projection_sha256": hashlib.sha256(
                json.dumps(snapshot, sort_keys=True, default=str)
                .encode()).hexdigest(),
            "chain_ok": snapshot.get("chain_ok"),
            "kernel_db": kernel_db,
        },
    }
    aid = kernel.store_artifact(
        vid, source_id=SOURCE_ID, locator=_locator(venture_id, version),
        excerpt=json.dumps(record, sort_keys=True, default=str),
        agent_id=agent_id)
    return {"venture_id": venture_id, "version": version,
            "artifact_id": aid, "locator": _locator(venture_id, version),
            "position": snapshot.get("position")}


def load_latest(kernel: Operator, venture_id: str) -> dict | None:
    """Read the newest canonical snapshot; None if never materialized."""
    row = kernel.db.execute(
        "SELECT id FROM ventures WHERE name=?", (venture_id,)).fetchone()
    if row is None:
        return None
    prefix = f"{LOCATOR_PREFIX}{venture_id}:v%"
    rows = kernel.db.execute(
        "SELECT locator, excerpt FROM artifacts WHERE venture_id=? AND "
        "locator LIKE ? ORDER BY id", (row["id"], prefix)).fetchall()
    best, best_v = None, 0
    for loc, content in rows:
        try:
            v = int(loc.rsplit("v", 1)[1])
        except (ValueError, IndexError):
            continue
        if v > best_v:
            best_v, best = v, content
    return json.loads(best) if best else None
