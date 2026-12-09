"""Read-only economic normalization/reduction for business-state drafts.

This module reduces explicit source-scope snapshots into a draft
``BusinessStateService.append_version`` argument mapping.  It never writes
source stores, never calls ``append_version``, and never turns missing scopes,
projections, simulations or forecasts into actual state.  Missing or
incomplete evidence remains ``unknown`` or fails closed under
``economic-normalization-contract-v1``.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping
from urllib.parse import quote

from ops.business_state import (
    CORE_VARIABLES,
    EXPECTED_UNITS,
    MONEY_VARIABLES,
    VARIABLE_ALLOWED_RECORD_KINDS,
)

CONTRACT = "economic-normalization-contract-v1"
OWNER_CONTRACT = "business-state-ownership-contract-v1"
NORMALIZATION_RULES = "v1"
SCOPE_READER_PROTOCOL = "economic-source-scope-reader-v1"
_ALLOWED_BASES = {"real_venture_records", "synthetic_rehearsal", "demo_fixture"}
_ZERO_HASH = "sha256:" + "0" * 64
_AGGREGATE_VARIABLES = {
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
_DECLARATION_KINDS = {
    "kernel_artifact",
    "kernel_report",
    "venture_evidence_event",
    "operator_scope_declaration",
}
_POINT_RECORD_KINDS = {
    "kernel_venture_row", "kernel_ventures_row", "kernel_artifact",
    "kernel_report", "venture_evidence_event", "operator_scope_declaration",
}
_PROJECTION_KINDS = {
    "forecast_artifact", "scenario_output", "simulation_artifact",
    "lifecycle_position_snapshot", "economic_model_input", "scenario_input",
    "simulation_result", "forecast_projection", "lifecycle_projection",
}


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


def _sha256(value: Any) -> str:
    return "sha256:" + hashlib.sha256(
        _canonical_json(value).encode("utf-8")).hexdigest()


def _parse_time(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a timezone-aware ISO timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be a valid ISO timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _iso(value: datetime | float | int) -> str:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return datetime.fromtimestamp(float(value), tz=timezone.utc).isoformat()
    return value.astimezone(timezone.utc).isoformat()


def _epoch(value: Any, field: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{field} must be a timestamp")
    if isinstance(value, (int, float)):
        return float(value)
    return _parse_time(value, field).timestamp()


def _period_bounds(period: str) -> tuple[datetime, datetime]:
    if not isinstance(period, str) or len(period) != 7 or period[4] != "-":
        raise ValueError("accounting_period must be YYYY-MM")
    year, month = int(period[:4]), int(period[5:])
    if month < 1 or month > 12:
        raise ValueError("accounting_period month is invalid")
    start = datetime(year, month, 1, tzinfo=timezone.utc)
    end = (datetime(year + 1, 1, 1, tzinfo=timezone.utc)
           if month == 12 else datetime(year, month + 1, 1, tzinfo=timezone.utc))
    return start, end


def _contract_path() -> Path:
    return Path(__file__).resolve().parents[1] / "audit" / "economic_normalization_contract_v1.json"


def _load_contract() -> dict:
    return json.loads(_contract_path().read_text(encoding="utf-8"))


def _base_result(request: Mapping[str, Any], *, status: str,
                 payload: dict | None = None,
                 source_manifest: dict | None = None,
                 scope_snapshots: dict | None = None,
                 unresolved: list | None = None,
                 conflicts: dict | None = None,
                 warnings: list | None = None,
                 scope_fingerprint_material: list | None = None) -> dict:
    request_fingerprint = _sha256(request)
    scope_material = sorted(scope_fingerprint_material or [])
    run_hash = _sha256({
        "contract": CONTRACT,
        "request": request_fingerprint,
        "scopes": scope_material,
    })
    return {
        "contract": CONTRACT,
        "status": status,
        "mutates": False,
        "writes_business_state": False,
        "authorizes": False,
        "request_fingerprint": request_fingerprint,
        "normalization_run_id": "economic-normalization:" + run_hash.split(":", 1)[1][:24],
        "payload": payload,
        "payload_fingerprint": None if payload is None else _sha256(payload),
        "source_manifest": source_manifest or {
            "contract": OWNER_CONTRACT,
            "normalization_rules": NORMALIZATION_RULES,
            "sources": [],
            "completeness": [],
            "financial_inputs": [],
        },
        "scope_snapshots": scope_snapshots or {},
        "unresolved_scopes": unresolved or [],
        "conflicts": conflicts or {},
        "warnings": warnings or [],
        "reconciliation_status": {
            "status": "draft_only",
            "fresh": status == "ready_for_operator_review",
            "append_version_called": False,
        },
    }


def _unresolved(scope_id: str, variable: str, status: str, reason: str) -> dict:
    return {
        "scope_id": scope_id,
        "variable": variable,
        "reader_status": status,
        "reason": reason,
    }


def _resolve_candidate_ref(candidate: Mapping[str, Any], *, request: Mapping,
                           source_state_reader, observed_at: str,
                           known_at: str, independence_token: str | None = None,
                           expected_tip: str | None = None) -> tuple[dict | None, dict | None]:
    required = ("store", "record_kind", "record_locator")
    if not all(isinstance(candidate.get(key), str) and candidate[key]
               for key in required):
        return None, {"status": "invalid_source", "reason": "source reference lacks store/kind/locator"}
    candidate_scope = candidate.get("venture_scope") or request["venture_scope"]
    candidate_basis = candidate.get("data_basis") or request["data_basis"]
    if candidate_scope != request["venture_scope"]:
        return None, {"status": "invalid_source",
                      "reason": "source reference crosses the requested venture scope"}
    if candidate_basis != request["data_basis"]:
        return None, {"status": "invalid_source",
                      "reason": "source reference mixes data_basis values"}
    ref = {
        "store": candidate["store"],
        "record_kind": candidate["record_kind"],
        "record_locator": candidate["record_locator"],
        "venture_scope": candidate_scope,
        "data_basis": candidate_basis,
        "content_hash": candidate.get("content_hash") or _ZERO_HASH,
        "observed_at": candidate.get("observed_at") or observed_at,
        "known_at": candidate.get("known_at") or known_at,
        "independence_token": candidate.get("independence_token") or
                              independence_token or
                              f"{candidate['record_kind']}:{candidate['record_locator']}",
    }
    if ref["record_kind"] in _PROJECTION_KINDS:
        return None, {"status": "invalid_source", "reason": "projection or simulated source cannot populate actual state"}
    try:
        state = source_state_reader.read(ref)
    except Exception as exc:
        return None, {"status": "reader_unavailable", "reason": str(exc)}
    status = state.get("status")
    tip = state.get("tip")
    if status != "active":
        return ref, {"status": status or "invalid_source", "tip": tip,
                     "reason": "source is not active"}
    if not isinstance(tip, str) or not tip.startswith("sha256:"):
        return ref, {"status": "invalid_source", "tip": tip,
                     "reason": "reader returned malformed tip"}
    if expected_tip and tip != expected_tip:
        return ref, {"status": "stale_source", "tip": tip,
                     "reason": "source tip does not match scope snapshot"}
    if ref["content_hash"] != _ZERO_HASH and ref["content_hash"] != tip:
        return ref, {"status": "stale_source", "tip": tip,
                     "reason": "source tip advanced"}
    ref["content_hash"] = tip
    return ref, None


def _record_source_ref(record: Mapping[str, Any], *, request: Mapping,
                       observed_at: str, known_at: str,
                       source_state_reader) -> tuple[dict | None, dict | None]:
    fields = record.get("fields") or {}
    record_observed = record.get("observed_at") or fields.get("observed_at") or observed_at
    record_known = record.get("known_at") or fields.get("known_at") or known_at
    if isinstance(record_observed, (int, float)) and not isinstance(record_observed, bool):
        record_observed = _iso(record_observed)
    if isinstance(record_known, (int, float)) and not isinstance(record_known, bool):
        record_known = _iso(record_known)
    candidate = {
        "store": record.get("store") or "sqlite:kernel",
        "record_kind": record.get("record_kind"),
        "record_locator": record.get("record_locator"),
        "venture_scope": request["venture_scope"],
        "data_basis": request["data_basis"],
        "content_hash": record.get("tip") or _ZERO_HASH,
        "observed_at": record_observed,
        "known_at": record_known,
        "independence_token": record.get("independence_token") or
                              fields.get("independence_token") or
                              fields.get("source_hash") or
                              f"{record.get('record_kind')}:{record.get('record_locator')}",
    }
    return _resolve_candidate_ref(
        candidate, request=request, source_state_reader=source_state_reader,
        observed_at=observed_at, known_at=known_at,
        expected_tip=record.get("tip"))


def _scope_snapshot(scope_id: str, variable: str, selector: Mapping,
                    scope_result: Mapping[str, Any], refs: list[dict],
                    *, complete: bool, algorithm_note: str) -> dict:
    record_ids = [
        {"record_kind": ref["record_kind"],
         "record_locator": ref["record_locator"],
         "tip": ref["content_hash"]}
        for ref in sorted(refs, key=lambda row: _canonical_json(row))
    ]
    tip = _sha256({
        "contract": CONTRACT,
        "scope_id": scope_id,
        "selector": selector,
        "records": record_ids,
    })
    return {
        "scope_id": scope_id,
        "variable": variable,
        "selector": dict(selector),
        "record_refs": refs,
        "record_count": len(refs),
        "tip_fingerprint": tip,
        "read_at": scope_result.get("read_at") or _iso(datetime.now(timezone.utc)),
        "complete_scope": complete,
        "reader_status": scope_result.get("status") or scope_result.get("scope_status") or "active",
        "algorithm_note": algorithm_note,
    }


def _variable_base(*, value: Any, unknown_status: str, units: str | None,
                   currency: str | None, basis: str,
                   verification_status: str, source_refs: list[dict],
                   derivation_kind: str, derivation_method: str,
                   observed_at: str, known_at: str,
                   period: dict | None, unknown_reason: str | None = None,
                   conflict_id: str | None = None,
                   stale_reason: str | None = None) -> dict:
    variable = {
        "value": value,
        "unknown_status": unknown_status,
        "units": units,
        "currency": currency,
        "epistemic_basis": basis,
        "verification_status": verification_status,
        "source_refs": source_refs,
        "derivation": {
            "kind": derivation_kind,
            "method": derivation_method,
            "inputs": [ref["record_locator"] for ref in source_refs],
        },
        "observed_at": observed_at,
        "known_at": known_at,
        "valid_for_period": period,
        "freshness": {"as_of": known_at, "max_age_seconds": 86400},
    }
    if unknown_reason:
        variable["unknown_reason"] = unknown_reason
    if conflict_id:
        variable["conflict_id"] = conflict_id
    if stale_reason:
        variable["stale_reason"] = stale_reason
    return variable


def _unknown(name: str, request: Mapping, reason: str,
             *, period: dict | None = None) -> dict:
    return _variable_base(
        value=None, unknown_status="unknown",
        units=EXPECTED_UNITS.get(name),
        currency=request["currency"] if name in MONEY_VARIABLES else None,
        basis="missing", verification_status="not_applicable",
        source_refs=[], derivation_kind="no_evidence",
        derivation_method="missing", observed_at=request["valid_at"],
        known_at=request["known_at"], period=period,
        unknown_reason=reason)


def _not_applicable(name: str, request: Mapping, reason: str) -> dict:
    return _variable_base(
        value=None, unknown_status="not_applicable",
        units=EXPECTED_UNITS.get(name), currency=None,
        basis="missing", verification_status="not_applicable",
        source_refs=[], derivation_kind="business_model",
        derivation_method="explicit_not_applicable",
        observed_at=request["valid_at"], known_at=request["known_at"],
        period=None, unknown_reason=reason)


def _known(name: str, value: Any, refs: list[dict], request: Mapping,
           *, method: str, observed_at: str | None = None,
           period: dict | None = None, basis: str = "reported_by_source",
           verification_status: str = "unverified") -> dict:
    return _variable_base(
        value=value, unknown_status="known",
        units=EXPECTED_UNITS.get(name),
        currency=request["currency"] if name in MONEY_VARIABLES else None,
        basis=basis, verification_status=verification_status,
        source_refs=refs, derivation_kind="normalized_scope_reduction",
        derivation_method=method,
        observed_at=observed_at or request["valid_at"],
        known_at=request["known_at"], period=period)


def _conflicted(name: str, refs: list[dict], request: Mapping,
                conflict_id: str, *, period: dict | None = None) -> dict:
    return _variable_base(
        value=None, unknown_status="conflicted",
        units=EXPECTED_UNITS.get(name),
        currency=request["currency"] if name in MONEY_VARIABLES else None,
        basis="reported_by_source", verification_status="disputed",
        source_refs=refs, derivation_kind="normalized_scope_reduction",
        derivation_method="conflict_preserved", observed_at=request["valid_at"],
        known_at=request["known_at"], period=period, conflict_id=conflict_id)


def _allowed_ref(record: Mapping[str, Any], name: str) -> bool:
    return record.get("record_kind") in VARIABLE_ALLOWED_RECORD_KINDS.get(name, set())


def _journal_scope_id(variable: str, request: Mapping) -> str:
    if variable == "cash_recorded_minor":
        return f"finance.posted_journal.cash_balance.{request['currency']}.{request['valid_at']}"
    if variable == "monthly_revenue_recorded_minor":
        return f"finance.posted_journal.revenue.{request['currency']}.{request['accounting_period']}"
    return f"finance.posted_journal.expense.{request['currency']}.{request['accounting_period']}"


def _journal_selector(variable: str, request: Mapping) -> dict:
    account_type = "asset"
    account_code = None
    if variable == "monthly_revenue_recorded_minor":
        account_type = "revenue"
    elif variable == "monthly_cost_recorded_minor":
        account_type = "expense"
    elif variable == "cash_recorded_minor":
        account_code = "cash"
    return {
        "scope_kind": "journal_lines",
        "venture_scope": request["venture_scope"],
        "kernel_venture_id": request["kernel_venture_id"],
        "currency": request["currency"],
        "account_type": account_type,
        "account_code": account_code,
        "period": request["accounting_period"] if variable != "cash_recorded_minor" else None,
        "valid_at": request["valid_at"],
        "known_at": request["known_at"],
    }


def _read_scope(source_scope_reader, *, scope_id: str, variable: str,
                selector: Mapping, declaration: Mapping | None,
                unresolved: list, algorithm_note: str) -> tuple[dict | None, dict | None]:
    try:
        result = source_scope_reader.read_scope(selector)
    except Exception as exc:
        unresolved.append(_unresolved(scope_id, variable, "reader_unavailable", str(exc)))
        return None, None
    if not isinstance(result, Mapping):
        unresolved.append(_unresolved(scope_id, variable, "invalid_source", "scope reader returned a non-object"))
        return None, None
    status = result.get("status") or result.get("scope_status") or "active"
    if status != "active":
        unresolved.append(_unresolved(scope_id, variable, status,
                                      result.get("reason") or "scope is not active"))
        return None, None
    records = result.get("records")
    if not isinstance(records, list):
        unresolved.append(_unresolved(scope_id, variable, "invalid_source", "scope reader returned no records list"))
        return None, None
    snapshot = {
        "scope_id": scope_id,
        "variable": variable,
        "selector": dict(selector),
        "scope_result": result,
        "complete_scope": bool(declaration and declaration.get("complete_scope")),
        "algorithm_note": algorithm_note,
    }
    return dict(result), snapshot


def _declaration_by_variable(request: Mapping) -> tuple[dict[str, dict], list, list, list]:
    declarations = {}
    basis_refs = []
    unresolved = []
    warnings = []
    for row in request.get("scope_declarations") or []:
        if not isinstance(row, Mapping):
            unresolved.append(_unresolved("scope_declaration", "all", "invalid_source",
                                          "scope declaration is not an object"))
            continue
        variable = row.get("variable")
        scope_id = row.get("scope_id")
        required = ("scope_id", "variable", "selector", "complete_scope",
                    "basis_ref", "declared_by", "declared_at",
                    "valid_for_period")
        missing = [field for field in required if field not in row]
        if missing or not isinstance(variable, str) or \
                variable not in CORE_VARIABLES or \
                not isinstance(scope_id, str) or not scope_id:
            unresolved.append(_unresolved(str(scope_id or "scope_declaration"),
                                          str(variable or "unknown"),
                                          "malformed_scope_declaration",
                                          "declaration lacks required fields or recognized variable: " +
                                          ",".join(missing)))
            continue
        if variable in declarations:
            unresolved.append(_unresolved(scope_id, variable,
                                          "malformed_scope_declaration",
                                          "duplicate variable scope declaration"))
            continue
        selector = row.get("selector")
        basis = row.get("basis_ref")
        if not isinstance(selector, Mapping) or not isinstance(basis, Mapping):
            unresolved.append(_unresolved(scope_id, variable,
                                          "malformed_scope_declaration",
                                          "selector and basis_ref must be objects"))
            continue
        if selector.get("venture_scope") not in (None, request["venture_scope"]) or \
                selector.get("period") not in (None, request["accounting_period"]):
            unresolved.append(_unresolved(scope_id, variable,
                                          "malformed_scope_declaration",
                                          "declaration selector does not match the request scope/period"))
            continue
        if row.get("valid_for_period") != request["accounting_period"]:
            unresolved.append(_unresolved(scope_id, variable,
                                          "stale_source",
                                          "scope declaration is not valid for the requested period"))
            continue
        try:
            declared_at = _parse_time(row.get("declared_at"), "declared_at")
            if declared_at > _parse_time(request["known_at"], "known_at"):
                raise ValueError("declared_at cannot exceed known_at")
        except ValueError as exc:
            unresolved.append(_unresolved(scope_id, variable,
                                          "malformed_scope_declaration", str(exc)))
            continue
        if basis.get("record_kind") not in _DECLARATION_KINDS:
            unresolved.append(_unresolved(scope_id, variable,
                                          "malformed_scope_declaration",
                                          "basis_ref record kind cannot carry scope completeness"))
            continue
        if row.get("declared_by") != request.get("actor"):
            unresolved.append(_unresolved(scope_id, variable,
                                          "malformed_scope_declaration",
                                          "declared_by must match the operator actor"))
            continue
        if row.get("complete_scope") is not True:
            unresolved.append(_unresolved(scope_id, variable,
                                          "incomplete_scope",
                                          "scope declaration is not marked complete"))
            continue
        declarations[variable] = dict(row)
        basis_refs.append(dict(basis))
    return declarations, basis_refs, unresolved, warnings


def _latest_numeric_variable(name: str, scope_id: str, selector: Mapping,
                             request: Mapping, source_state_reader,
                             source_scope_reader, declaration: Mapping | None,
                             unresolved: list, conflicts: dict,
                             scope_snapshots: dict, manifest_refs: list,
                             scope_material: list, failed: list,
                             period: dict) -> dict:
    if declaration is None:
        unresolved.append(_unresolved(scope_id, name, "missing_scope",
                                      "complete scope declaration is absent"))
        return _unknown(name, request,
                        "complete enumerable declaration scope is absent",
                        period=period)
    if declaration.get("scope_id") != scope_id:
        unresolved.append(_unresolved(scope_id, name,
                                      "malformed_scope_declaration",
                                      "declaration scope_id does not bind the resolved scope"))
        return _unknown(name, request, "scope declaration does not bind this scope",
                        period=period)
    scope_result, raw_snapshot = _read_scope(
        source_scope_reader, scope_id=scope_id, variable=name,
        selector=selector, declaration=declaration,
        unresolved=unresolved,
        algorithm_note="latest active declaration; independent conflicting values preserved")
    if scope_result is None:
        return _unknown(name, request, "scalar scope reader unavailable", period=period)
    refs = []
    by_token: dict[str, set[int]] = {}
    for row in scope_result.get("records", []):
        if not _allowed_ref(row, name):
            continue
        fields = row.get("fields") or {}
        value = fields.get("value")
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            unresolved.append(_unresolved(
                scope_id, name, "invalid_source",
                "capacity record lacks a nonnegative integer value"))
            continue
        ref, failure = _record_source_ref(
            row, request=request, observed_at=request["valid_at"],
            known_at=request["known_at"], source_state_reader=source_state_reader)
        if failure:
            unresolved.append(_unresolved(
                scope_id, name, failure.get("status", "invalid_source"),
                failure.get("reason", "capacity source ref failed")))
            continue
        refs.append(ref)
        by_token.setdefault(ref["independence_token"], set()).add(value)
    if unresolved and any(row["variable"] == name for row in unresolved):
        return _unknown(name, request, "capacity scope is stale or invalid", period=period)
    if any(len(bucket) > 1 for bucket in by_token.values()):
        key = f"copied_evidence_divergence:{name}:{scope_id}"
        conflicts[key] = {
            "variable": name,
            "scope_id": scope_id,
            "source_refs": refs,
            "status": "failed_closed",
        }
        failed.append("copied_evidence_divergence")
        return _unknown(name, request, "copied evidence carries divergent values",
                        period=period)
    values = {value for bucket in by_token.values() for value in bucket}
    if len(by_token) > 1 and len(values) > 1:
        conflicts[f"conflict:{name}:{scope_id}"] = {
            "variable": name,
            "scope_id": scope_id,
            "source_refs": refs,
            "status": "unresolved",
        }
        return _conflicted(name, refs, request,
                           conflict_id=f"conflict:{name}:{scope_id}", period=period)
    if not values:
        return _unknown(name, request, "no_evidence", period=period)
    value = next(iter(values))
    snapshot = _scope_snapshot(
        scope_id, name, selector, scope_result, refs,
        complete=bool(declaration and declaration.get("complete_scope")),
        algorithm_note=raw_snapshot["algorithm_note"])
    scope_snapshots[scope_id] = snapshot
    scope_material.append(snapshot["tip_fingerprint"])
    manifest_refs.extend(refs)
    return _known(name, value, refs, request,
                  method="latest_active_declaration", period=period,
                  basis="reported_by_source", verification_status="unverified")


def _financial_variables(request: Mapping, source_state_reader,
                         source_scope_reader, declarations: Mapping,
                         unresolved: list, conflicts: dict,
                         scope_snapshots: dict, manifest_refs: list,
                         scope_material: list, failed: list) -> dict:
    variables = {}
    period_start, period_end = _period_bounds(request["accounting_period"])
    period = {"period_start": _iso(period_start), "period_end": _iso(period_end)}
    for name in ("cash_recorded_minor", "monthly_revenue_recorded_minor",
                 "monthly_cost_recorded_minor"):
        scope_id = _journal_scope_id(name, request)
        selector = _journal_selector(name, request)
        declaration = declarations.get(name)
        if declaration is None:
            unresolved.append(_unresolved(scope_id, name, "missing_scope",
                                          "complete scope declaration is absent"))
            variables[name] = _unknown(
                name, request, "complete enumerable journal scope declaration is absent",
                period=period if name != "cash_recorded_minor" else None)
            continue
        if declaration.get("scope_id") != scope_id:
            unresolved.append(_unresolved(scope_id, name,
                                          "malformed_scope_declaration",
                                          "declaration scope_id does not bind the resolved journal scope"))
            variables[name] = _unknown(
                name, request, "scope declaration does not bind this journal scope",
                period=period if name != "cash_recorded_minor" else None)
            continue
        scope_result, raw_snapshot = _read_scope(
            source_scope_reader, scope_id=scope_id, variable=name,
            selector=selector, declaration=declaration,
            unresolved=unresolved,
            algorithm_note="posted journal lines; reversal entries included; supporting records never double-counted")
        if scope_result is None:
            variables[name] = _unknown(name, request, "journal scope reader unavailable",
                                       period=period if name != "cash_recorded_minor" else None)
            continue
        records = scope_result["records"]
        currencies = set(scope_result.get("currencies") or [])
        for row in records:
            fields = row.get("fields") or {}
            if fields.get("currency"):
                currencies.add(fields["currency"])
        if len(currencies) > 1:
            conflicts["mixed_currency"] = {
                "variable": name,
                "currencies": sorted(currencies),
                "status": "failed_closed",
            }
            failed.append("mixed_currency")
            variables[name] = _unknown(name, request, "mixed_currency",
                                       period=period if name != "cash_recorded_minor" else None)
            continue
        accounts = [row for row in records if row.get("scope_role") == "account"]
        entries = [row for row in records if row.get("scope_role") == "entry"]
        lines = [row for row in records if row.get("scope_role") == "line"]
        if not accounts:
            unresolved.append(_unresolved(scope_id, name, "no_nonempty_anchor",
                                          "no account anchor exists in the declared journal scope"))
            variables[name] = _unknown(name, request, "no_nonempty_anchor",
                                       period=period if name != "cash_recorded_minor" else None)
            continue
        active_refs = []
        source_statuses = []
        for row in accounts + entries + lines:
            status = row.get("source_status") or "active"
            source_statuses.append(status)
            if status == "superseded":
                continue
            if status != "active":
                unresolved.append(_unresolved(scope_id, name, status,
                                              f"non-active source record {row.get('record_locator')}"))
                continue
            if not _allowed_ref(row, name):
                continue
            ref, failure = _record_source_ref(
                row, request=request,
                observed_at=request["valid_at"], known_at=request["known_at"],
                source_state_reader=source_state_reader)
            if failure:
                if failure.get("status") == "superseded":
                    continue
                unresolved.append(_unresolved(scope_id, name,
                                              failure.get("status", "invalid_source"),
                                              failure.get("reason", "source ref failed")))
                continue
            active_refs.append(ref)
        if any(status in {"corrected", "withdrawn", "stale_source"} for status in source_statuses):
            failed.append("invalid_source")
        if unresolved and any(row["variable"] == name for row in unresolved):
            variables[name] = _unknown(name, request, "journal scope is stale or invalid",
                                       period=period if name != "cash_recorded_minor" else None)
            continue
        account_ids = {row.get("fields", {}).get("account_id") for row in accounts}
        signed = 0
        entry_lines: dict[str, list[Mapping]] = {}
        for row in lines:
            fields = row.get("fields") or {}
            entry_id = fields.get("entry_id")
            debit = fields.get("debit_minor")
            credit = fields.get("credit_minor")
            if isinstance(debit, bool) or isinstance(credit, bool) or \
                    not isinstance(debit, int) or not isinstance(credit, int):
                unresolved.append(_unresolved(scope_id, name, "invalid_source",
                                              "journal line lacks integer minor units"))
                failed.append("invalid_source")
                continue
            entry_lines.setdefault(str(entry_id), []).append(fields)
            if fields.get("account_id") not in account_ids:
                continue
            if name == "monthly_revenue_recorded_minor":
                signed += credit - debit
            else:
                signed += debit - credit
        for entry_id, rows in entry_lines.items():
            debits = sum(row["debit_minor"] for row in rows)
            credits = sum(row["credit_minor"] for row in rows)
            if debits != credits:
                conflicts[f"unbalanced_journal_entry:{entry_id}"] = {
                    "variable": name,
                    "entry_id": entry_id,
                    "status": "failed_closed",
                }
                failed.append("unbalanced_journal_entry")
        if "unbalanced_journal_entry" in failed:
            variables[name] = _unknown(name, request, "unbalanced_journal_entry",
                                       period=period if name != "cash_recorded_minor" else None)
            continue
        variables[name] = _known(
            name, signed, active_refs, request,
            method="journal_signed_sum", observed_at=request["valid_at"],
            period=period if name != "cash_recorded_minor" else None,
            basis="observed", verification_status="unverified")
        snapshot_refs = [ref for ref in active_refs]
        scope_snapshots[scope_id] = _scope_snapshot(
            scope_id, name, selector, scope_result, snapshot_refs,
            complete=True,
            algorithm_note=raw_snapshot["algorithm_note"])
        scope_material.append(scope_snapshots[scope_id]["tip_fingerprint"])
        manifest_refs.extend(snapshot_refs)
    return variables


def _manifest_source_rows(refs: Iterable[dict], *, known_at: str,
                          complete_variables: set[str]) -> list[dict]:
    rows = []
    seen = set()
    for ref in refs:
        key = (ref["store"], ref["record_kind"], ref["record_locator"])
        if key in seen:
            continue
        seen.add(key)
        rows.append({
            "source_ref": ref,
            "tip_fingerprint": ref["content_hash"],
            "read_at": known_at,
            "scope_complete": True,
        })
    return sorted(rows, key=_canonical_json)


def build_business_state_payload(request: Mapping[str, Any], *,
                                 source_state_reader,
                                 source_scope_reader) -> dict:
    """Return a deterministic draft payload or a blocked/failed result."""
    if not isinstance(request, Mapping):
        return _base_result({}, status="failed_closed",
                          conflicts={"malformed_request": {"status": "failed_closed"}},
                          warnings=["request must be an object"])
    request = dict(request)
    try:
        required = _load_contract()["request_shape"]["required_fields"]
        missing = [field for field in required if field not in request]
        if request.get("contract") != CONTRACT or missing:
            raise ValueError("request contract or required fields are invalid: " + ",".join(missing))
        if request.get("data_basis") not in _ALLOWED_BASES:
            raise ValueError("data_basis is not recognized")
        if request["data_basis"] != "synthetic_rehearsal":
            return _base_result(request, status="blocked",
                                unresolved=[_unresolved("request", "all", "blocked",
                                                        f"{request['data_basis']} drafts are not enabled in v1 implementation")],
                                warnings=["operator approval currently limits normalizer output to synthetic_rehearsal"])
        if not isinstance(request.get("venture_scope"), str) or \
                not request["venture_scope"].strip():
            raise ValueError("venture_scope must be nonempty")
        if isinstance(request.get("kernel_venture_id"), bool) or \
                not isinstance(request.get("kernel_venture_id"), int) or \
                request["kernel_venture_id"] <= 0:
            raise ValueError("kernel_venture_id must be a positive integer")
        if not isinstance(request.get("currency"), str) or \
                len(request["currency"]) != 3 or not request["currency"].isupper():
            raise ValueError("currency must be an uppercase ISO-4217 code")
        if not isinstance(request.get("business_model"), str) or \
                not request["business_model"].strip():
            raise ValueError("business_model must be nonempty")
        if not isinstance(request.get("actor"), str) or \
                not request["actor"].startswith("operator"):
            raise ValueError("actor must identify an operator principal")
        if not isinstance(request.get("idempotency_key"), str) or \
                not request["idempotency_key"].strip():
            raise ValueError("idempotency_key must be nonempty")
        if not isinstance(request.get("scope_declarations"), list):
            raise ValueError("scope_declarations must be a list")
        valid_dt = _parse_time(request["valid_at"], "valid_at")
        known_dt = _parse_time(request["known_at"], "known_at")
        if valid_dt > known_dt:
            raise ValueError("valid_at cannot exceed known_at")
        _period_bounds(request["accounting_period"])
    except Exception as exc:
        return _base_result(request, status="failed_closed",
                            conflicts={"malformed_request": {"status": "failed_closed", "reason": str(exc)}},
                            warnings=[str(exc)])

    declarations, declaration_refs, declaration_unresolved, warnings = _declaration_by_variable(request)
    unresolved = list(declaration_unresolved)
    conflicts: dict[str, dict] = {}
    failed: list[str] = []
    scope_snapshots: dict[str, dict] = {}
    scope_material: list[str] = []
    manifest_refs: list[dict] = []

    # Resolve scope-declaration carriers as provenance, not as normalized values.
    resolved_declaration_refs = []
    for candidate in declaration_refs:
        ref, failure = _resolve_candidate_ref(
            candidate, request=request, source_state_reader=source_state_reader,
            observed_at=request["valid_at"], known_at=request["known_at"])
        if failure:
            unresolved.append(_unresolved("scope_declaration", "all",
                                          failure.get("status", "invalid_source"),
                                          failure.get("reason", "scope declaration basis failed")))
        else:
            resolved_declaration_refs.append(ref)
            manifest_refs.append(ref)
            scope_material.append(ref["content_hash"])
    resolved_declaration_locators = {
        ref["record_locator"] for ref in resolved_declaration_refs
    }
    for name, declaration in list(declarations.items()):
        locator = declaration["basis_ref"]["record_locator"]
        if locator not in resolved_declaration_locators:
            unresolved.append(_unresolved(
                declaration["scope_id"], name, "invalid_source",
                "scope declaration basis did not resolve as an active source"))
            del declarations[name]

    period_start, period_end = _period_bounds(request["accounting_period"])
    period = {"period_start": _iso(period_start), "period_end": _iso(period_end)}
    variables: dict[str, dict] = {}

    # Venture identity/status is mandatory.
    venture_scope_id = "kernel.venture_identity.current"
    venture_selector = {
        "scope_kind": "venture_row",
        "venture_scope": request["venture_scope"],
        "kernel_venture_id": request["kernel_venture_id"],
        "valid_at": request["valid_at"],
    }
    venture_result, _ = _read_scope(
        source_scope_reader, scope_id=venture_scope_id,
        variable="venture_status", selector=venture_selector,
        declaration=None, unresolved=unresolved,
        algorithm_note="exactly one active kernel venture row; lifecycle projections excluded")
    if venture_result is None:
        failed.append("venture_identity")
        variables["venture_status"] = _unknown("venture_status", request, "canonical venture identity is unavailable")
    else:
        rows = [row for row in venture_result["records"]
                if row.get("scope_role") == "venture"]
        if len(rows) != 1:
            failed.append("venture_identity")
            unresolved.append(_unresolved(venture_scope_id, "venture_status", "invalid_source",
                                          "venture row scope is missing or ambiguous"))
            variables["venture_status"] = _unknown("venture_status", request, "canonical venture identity is unavailable")
        else:
            ref, failure = _record_source_ref(
                rows[0], request=request, observed_at=request["valid_at"],
                known_at=request["known_at"], source_state_reader=source_state_reader)
            fields = rows[0].get("fields") or {}
            status = fields.get("status")
            if failure or status not in {"active", "paused", "wound_down", "closed"}:
                failed.append("venture_identity")
                variables["venture_status"] = _unknown("venture_status", request, "canonical venture identity is unavailable")
            else:
                variables["venture_status"] = _known(
                    "venture_status", status, [ref], request,
                    method="single_source", observed_at=request["valid_at"],
                    basis="reported_by_source", verification_status="unverified")
                scope_snapshots[venture_scope_id] = _scope_snapshot(
                    venture_scope_id, "venture_status", venture_selector,
                    venture_result, [ref], complete=True,
                    algorithm_note="exactly one active kernel venture row; lifecycle projections excluded")
                scope_material.append(scope_snapshots[venture_scope_id]["tip_fingerprint"])
                manifest_refs.append(ref)

    variables.update(_financial_variables(
        request, source_state_reader, source_scope_reader, declarations,
        unresolved, conflicts, scope_snapshots, manifest_refs,
        scope_material, failed))

    # Reconciled cash requires an explicit operator-approved statement
    # reconciliation artifact.  The current implementation deliberately does
    # not infer bank cash from journal or provider transaction records.
    variables["cash_reconciled_minor"] = _unknown(
        "cash_reconciled_minor", request,
        "no explicit reconciled statement-balance source scope is available")

    variables["cash_reserve_required_minor"] = _unknown(
        "cash_reserve_required_minor", request,
        "cash-reserve constraint scope is incomplete")
    operator_scope_id = f"operator_capacity.available.{request['accounting_period']}"
    variables["operator_capacity_minutes_per_month"] = _latest_numeric_variable(
        "operator_capacity_minutes_per_month", operator_scope_id,
        {"scope_kind": "latest_numeric",
         "venture_scope": request["venture_scope"],
         "field": "operator_capacity_minutes_per_month",
         "period": request["accounting_period"],
         "valid_at": request["valid_at"]},
        request, source_state_reader, source_scope_reader,
        declarations.get("operator_capacity_minutes_per_month"),
        unresolved, conflicts, scope_snapshots, manifest_refs,
        scope_material, failed, period)
    variables["committed_operator_minutes_per_month"] = _unknown(
        "committed_operator_minutes_per_month", request,
        "typed work-commitment scope is missing", period=period)
    variables["active_customers"] = _unknown(
        "active_customers", request, "customer relationship scope is missing")
    variables["paying_customers"] = _unknown(
        "paying_customers", request, "verified payment/customer scope is incomplete")
    variables["qualified_leads"] = _unknown(
        "qualified_leads", request, "consented lead or qualification scope is unavailable")
    variables["open_customer_commitments"] = _unknown(
        "open_customer_commitments", request, "open customer commitment scope is missing")
    delivery_scope_id = f"operator_capacity.delivery.{request['accounting_period']}"
    variables["delivery_capacity_units_per_month"] = _latest_numeric_variable(
        "delivery_capacity_units_per_month", delivery_scope_id,
        {"scope_kind": "latest_numeric",
         "venture_scope": request["venture_scope"],
         "field": "delivery_capacity_units_per_month",
         "period": request["accounting_period"],
         "valid_at": request["valid_at"]},
        request, source_state_reader, source_scope_reader,
        declarations.get("delivery_capacity_units_per_month"),
        unresolved, conflicts, scope_snapshots, manifest_refs,
        scope_material, failed, period)
    if "no_inventory" in str(request.get("business_model", "")):
        variables["inventory_units"] = _not_applicable(
            "inventory_units", request, "business model explicitly carries no inventory")
    else:
        variables["inventory_units"] = _unknown(
            "inventory_units", request, "business-model applicability or inventory scope is unresolved")
    variables["unresolved_obligations_count"] = _unknown(
        "unresolved_obligations_count", request, "complete obligation union is unavailable")
    variables["contact_allowed"] = _unknown(
        "contact_allowed", request, "contact authority or suppression scope is unavailable")
    variables["regulatory_status"] = _unknown(
        "regulatory_status", request, "regulatory review scope is unavailable")

    ordered_variables = {name: variables[name] for name in CORE_VARIABLES}
    completeness = []
    for name in _AGGREGATE_VARIABLES:
        declaration = declarations.get(name)
        if declaration and ordered_variables[name]["unknown_status"] == "known":
            basis = declaration["basis_ref"]
            completeness.append({
                "variable": name,
                "scope_id": declaration["scope_id"],
                "complete_scope": True,
                "basis_ref": basis["record_locator"],
            })
    completeness = sorted(completeness, key=lambda row: (row["variable"], row["scope_id"]))
    financial_inputs = []
    for name in ("cash_recorded_minor", "monthly_revenue_recorded_minor",
                 "monthly_cost_recorded_minor"):
        variable = ordered_variables[name]
        if variable["unknown_status"] != "known":
            continue
        anchors = [ref for ref in variable["source_refs"]
                   if ref["record_kind"] in {"financial_account", "financial_accounts"}]
        anchor = anchors[0] if anchors else variable["source_refs"][0]
        financial_inputs.append({
            "variable": name,
            "value": variable["value"],
            "currency": request["currency"],
            "source_ref": anchor,
        })
    manifest_refs.extend(ref for variable in ordered_variables.values()
                         for ref in variable["source_refs"])
    manifest = {
        "contract": OWNER_CONTRACT,
        "normalization_rules": NORMALIZATION_RULES,
        "sources": _manifest_source_rows(
            manifest_refs, known_at=request["known_at"],
            complete_variables=_AGGREGATE_VARIABLES),
        "completeness": completeness,
        "financial_inputs": sorted(financial_inputs, key=_canonical_json),
    }
    payload = {
        "valid_at": request["valid_at"],
        "known_at": request["known_at"],
        "actor": request["actor"],
        "idempotency_key": request["idempotency_key"],
        "variables": ordered_variables,
        "belief_distributions": {},
        "assumptions": {},
        "constraints": {},
        "evidence_refs": [],
        "entity_refs": [],
        "data_basis": request["data_basis"],
        "simulation_basis": {
            "contains_simulated_state": False,
            "simulation_refs": [],
            "actual_state_basis": "source_backed",
        },
        "source_manifest": manifest,
    }

    if failed:
        status = "failed_closed"
    elif not request.get("scope_declarations"):
        status = "blocked"
    elif unresolved and any(row.get("reader_status") in {
            "stale_source", "corrected", "withdrawn", "superseded",
            "invalid_source"} for row in unresolved):
        status = "failed_closed"
    elif unresolved and any(row.get("reader_status") in {
            "malformed_scope_declaration", "incomplete_scope"}
            for row in unresolved):
        status = "blocked"
    elif unresolved and not declarations:
        status = "blocked"
    else:
        status = "ready_for_operator_review"
    if status == "blocked":
        payload = None
    return _base_result(
        request, status=status, payload=payload, source_manifest=manifest,
        scope_snapshots=scope_snapshots, unresolved=unresolved,
        conflicts=conflicts, warnings=warnings,
        scope_fingerprint_material=scope_material)


class KernelScopeReader:
    """Read-only kernel-SQLite scope reader for implemented v1 scopes.

    It supports the bounded venture-row and joined financial-journal scopes
    needed by the first reducer. Unsupported scope kinds raise ``ValueError``
    and therefore remain unknown/blocked rather than fabricated.
    """

    def __init__(self, kernel_db: str | Path | None = None, *,
                 connection: sqlite3.Connection | None = None,
                 clock: Callable[[], float] = time.time):
        if kernel_db is None and connection is None:
            raise ValueError("kernel_db or connection is required")
        self.kernel_db = None if kernel_db is None else Path(kernel_db)
        self._db = connection
        self.clock = clock

    def close(self) -> None:
        if self.kernel_db is not None and self._db is not None:
            self._db.close()
            self._db = None

    @property
    def db(self) -> sqlite3.Connection:
        if self._db is None:
            if self.kernel_db is None:
                raise ValueError("kernel database is required")
            if not self.kernel_db.exists():
                raise ValueError("kernel database does not exist")
            posix = self.kernel_db.resolve().as_posix()
            uri = "file:" + quote(posix, safe="/:") + "?mode=ro"
            self._db = sqlite3.connect(uri, uri=True)
            self._db.row_factory = sqlite3.Row
        return self._db

    @staticmethod
    def _jsonable(value: Any) -> Any:
        if isinstance(value, bytes):
            return {"bytes_hex": value.hex()}
        if isinstance(value, (str, int, float, bool)) or value is None:
            return value
        return str(value)

    @classmethod
    def _row_dict(cls, row: sqlite3.Row | Mapping[str, Any]) -> dict:
        if isinstance(row, sqlite3.Row):
            return {key: cls._jsonable(row[key]) for key in row.keys()}
        return {key: cls._jsonable(value) for key, value in row.items()}

    @classmethod
    def _tip(cls, row: sqlite3.Row | Mapping[str, Any]) -> str:
        return _sha256(cls._row_dict(row))

    def _venture_id(self, selector: Mapping[str, Any]) -> tuple[int, str]:
        scope = selector["venture_scope"]
        rows = self.db.execute("SELECT id,name FROM ventures WHERE name=?",
                               (scope,)).fetchall()
        if len(rows) != 1:
            raise ValueError("venture scope is missing or ambiguous")
        return int(rows[0]["id"]), rows[0]["name"]

    def read_scope(self, selector: Mapping[str, Any]) -> dict:
        if not isinstance(selector, Mapping):
            raise ValueError("scope selector must be an object")
        kind = selector.get("scope_kind")
        if kind == "venture_row":
            return self._venture_row(selector)
        if kind == "journal_lines":
            return self._journal_lines(selector)
        raise ValueError("unsupported scope kind: " + str(kind))

    def _venture_row(self, selector: Mapping[str, Any]) -> dict:
        venture_id, _ = self._venture_id(selector)
        row = self.db.execute("SELECT * FROM ventures WHERE id=?",
                              (venture_id,)).fetchone()
        if row is None:
            raise ValueError("venture row is missing")
        fields = self._row_dict(row)
        return {
            "status": "active",
            "read_at": _iso(datetime.fromtimestamp(self.clock(), tz=timezone.utc)),
            "records": [{
                "scope_role": "venture",
                "store": "sqlite:kernel",
                "record_kind": "kernel_ventures_row",
                "record_locator": f"kernel_ventures_row:{venture_id}",
                "tip": self._tip(row),
                "source_status": "active",
                "fields": fields,
            }],
        }

    def _journal_lines(self, selector: Mapping[str, Any]) -> dict:
        venture_id, _ = self._venture_id(selector)
        currency = selector["currency"]
        account_type = selector["account_type"]
        account_code = selector.get("account_code")
        period = selector.get("period")
        valid_epoch = _epoch(selector["valid_at"], "valid_at")

        account_sql = ("SELECT * FROM financial_accounts WHERE venture_id=? "
                       "AND account_type=?")
        params: list[Any] = [venture_id, account_type]
        if account_code:
            account_sql += " AND code=?"
            params.append(account_code)
        all_accounts = self.db.execute(account_sql, params).fetchall()
        currencies = {row["currency"] for row in all_accounts}
        accounts = [row for row in all_accounts if row["currency"] == currency]
        account_ids = [row["account_id"] for row in accounts]
        if not account_ids:
            return {"status": "active", "records": [], "currencies": sorted(currencies),
                    "read_at": _iso(datetime.fromtimestamp(self.clock(), tz=timezone.utc))}
        account_placeholders = ",".join("?" for _ in account_ids)
        entry_sql = (
            "SELECT DISTINCT e.* FROM financial_journal_entries e "
            "JOIN financial_journal_lines l ON l.entry_id=e.entry_id "
            f"WHERE e.venture_id=? AND e.occurred_at<=? AND l.account_id IN ({account_placeholders})")
        entry_params: list[Any] = [venture_id, valid_epoch] + account_ids
        if period:
            entry_sql += " AND e.period=?"
            entry_params.append(period)
        all_entries = self.db.execute(entry_sql, entry_params).fetchall()
        currencies.update(row["currency"] for row in all_entries)
        entries = [row for row in all_entries if row["currency"] == currency]
        entry_ids = [row["entry_id"] for row in entries]
        line_rows = []
        if entry_ids:
            line_sql = (
                "SELECT l.*, e.venture_id AS venture_id, e.entry_type AS entry_type, "
                "e.reference_type AS reference_type, e.reference_id AS reference_id, "
                "e.currency AS currency, e.period AS period, e.occurred_at AS occurred_at, "
                "e.reversal_of AS reversal_of, a.account_type AS account_type, "
                "a.code AS account_code, a.currency AS account_currency "
                "FROM financial_journal_lines l "
                "JOIN financial_journal_entries e ON e.entry_id=l.entry_id "
                "JOIN financial_accounts a ON a.account_id=l.account_id "
                f"WHERE l.entry_id IN ({','.join('?' for _ in entry_ids)}) "
                "ORDER BY e.occurred_at,l.entry_id,l.line_no")
            line_rows = self.db.execute(line_sql, entry_ids).fetchall()
            currencies.update(row["currency"] for row in line_rows)
            currencies.update(row["account_currency"] for row in line_rows)

        reversed_entries = set()
        if entries:
            rows = self.db.execute(
                "SELECT reversal_of FROM financial_journal_entries WHERE reversal_of IS NOT NULL").fetchall()
            reversed_entries = {row["reversal_of"] for row in rows}
        records = []
        for row in accounts:
            records.append({
                "scope_role": "account",
                "store": "sqlite:kernel",
                "record_kind": "financial_account",
                "record_locator": f"financial_account:{row['account_id']}",
                "tip": self._tip(row),
                "source_status": "active",
                "fields": {**self._row_dict(row), "independence_token": f"account:{row['account_id']}"},
            })
        for row in entries:
            status = "superseded" if row["entry_id"] in reversed_entries else "active"
            records.append({
                "scope_role": "entry",
                "store": "sqlite:kernel",
                "record_kind": "financial_journal_entry",
                "record_locator": f"financial_journal_entry:{row['entry_id']}",
                "tip": self._tip(row),
                "source_status": status,
                "fields": {**self._row_dict(row), "independence_token": f"entry:{row['entry_id']}"},
            })
        for row in line_rows:
            status = "superseded" if row["entry_id"] in reversed_entries else "active"
            tip_row = {
                "entry_id": row["entry_id"],
                "line_no": row["line_no"],
                "account_id": row["account_id"],
                "debit_minor": row["debit_minor"],
                "credit_minor": row["credit_minor"],
                "memo": row["memo"],
                "venture_id": row["venture_id"],
            }
            records.append({
                "scope_role": "line",
                "store": "sqlite:kernel",
                "record_kind": "financial_journal_line",
                "record_locator": f"financial_journal_line:{row['entry_id']}:{row['line_no']}",
                "tip": self._tip(tip_row),
                "source_status": status,
                "fields": {**self._row_dict(row), "independence_token": f"line:{row['entry_id']}:{row['line_no']}"},
            })
        return {
            "status": "active",
            "records": records,
            "currencies": sorted(currencies),
            "read_at": _iso(datetime.fromtimestamp(self.clock(), tz=timezone.utc)),
        }
