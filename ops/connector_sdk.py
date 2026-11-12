"""connector-sdk-v1 — implementer-facing helpers over
connector-contract-v1.

Spec: docs/36_CONNECTOR_SDK_V1.md. Makes writing a connector
declaration less error-prone: build a complete spec, validate it,
register it, and produce a deterministic sandbox report the operator
can cite when advancing the lifecycle.

The SDK grants NOTHING. It never executes a real connector —
`sandbox_probe` runs only operator-supplied LOCAL callables against
the declared tool names and returns a report; credentials, network
access and listing stay operator-side through ConnectorRegistry.
"""
from __future__ import annotations

import hashlib
import json
import time
from typing import Any, Callable

from .connectors import (APPROVAL_MINIMUM, CONTRACT, SIDEEFFECT_CLASSES,
                         ConnectorRegistry, validate_connector)

SDK_CONTRACT = "connector-sdk-v1"


def make_spec(*, connector_id: str, version: int, owner: str,
              capabilities: list[str], side_effect_class: str,
              autonomy_ceiling: int, data_scope: list[str],
              cost_model: dict, approval: str | None = None,
              dry_run: bool | None = None, credentials: list[str]
              | None = None, tools: list[str],
              receipts_required: bool = True) -> dict:
    """Build a connector-contract-v1 spec with contract defaults
    filled from the class minimums. Still run `validate` — this
    assembles a candidate, it does not approve it."""
    if approval is None:
        approval = APPROVAL_MINIMUM[side_effect_class]
    if dry_run is None:
        dry_run = side_effect_class != "read"
    return {
        "contract": CONTRACT,
        "connector_id": connector_id,
        "version": version,
        "owner": owner,
        "capabilities": list(capabilities),
        "side_effect_class": side_effect_class,
        "autonomy_ceiling": autonomy_ceiling,
        "data_scope": list(data_scope),
        "cost_model": dict(cost_model),
        "approval": approval,
        "dry_run": dry_run,
        "credentials": list(credentials or []),
        "tools": list(tools),
        "receipts_required": receipts_required,
    }


def validate(spec: dict) -> dict:
    """Thin pass-through so SDK users have one entry point."""
    return validate_connector(spec)


def register_valid(registry: ConnectorRegistry, spec: dict, *,
                   by: str = "operator") -> dict:
    """Register then immediately attempt the contract_valid
    transition. Returns {"entry":..., "contract_valid": bool,
    "errors": [...]}. An invalid spec stays visible at 'registered'
    with its errors reported — the catalog never hides bad input."""
    entry = registry.register(spec, by=by)
    res = validate_connector(spec)
    if res["valid"]:
        entry = registry.transition(spec["connector_id"],
                                    "contract_valid",
                                    spec["version"], by=by)
    return {"entry": entry, "contract_valid": res["valid"],
            "errors": res["errors"]}


def sandbox_probe(connector_id: str, version: int,
                  callables: dict[str, Callable[..., Any]], *,
                  declared_tools: list[str] | None = None,
                  sample_args: dict[str, dict] | None = None,
                  timeout_note: str = "") -> dict:
    """Run operator-supplied LOCAL callables for each declared tool.

    `callables` maps tool name -> callable invoked with
    `sample_args[tool]` kwargs. This NEVER touches network,
    credentials or live adapters — it exists so the operator has
    deterministic evidence to cite at the sandbox_passed transition.
    When `declared_tools` is given, coverage gaps are reported, never
    silently ignored. The report is hashed so the citation is
    verifiable.
    """
    tools = sorted(callables)
    results = {}
    ok_all = True
    for tool in tools:
        fn = callables[tool]
        t0 = time.perf_counter()
        try:
            kwargs = (sample_args or {}).get(tool) or {}
            out = fn(**kwargs)
            results[tool] = {"ok": True,
                             "elapsed_ms": round(
                                 (time.perf_counter() - t0) * 1000, 3),
                             "result_type": type(out).__name__}
        except Exception as exc:  # noqa: BLE001 — report, don't hide
            ok_all = False
            results[tool] = {"ok": False,
                             "elapsed_ms": round(
                                 (time.perf_counter() - t0) * 1000, 3),
                             "error": f"{type(exc).__name__}: "
                                      f"{exc}"[:200]}
    body = {"connector_id": connector_id, "version": version,
            "tools": tools, "results": results,
            "all_ok": ok_all, "timeout_note": timeout_note}
    if declared_tools is not None:
        declared = set(declared_tools)
        probed = set(tools)
        body["missing_tools"] = sorted(declared - probed)
        body["undeclared_tools"] = sorted(probed - declared)
    blob = json.dumps(body, sort_keys=True, default=str)
    body["report_sha256"] = hashlib.sha256(
        blob.encode()).hexdigest()
    body["contract"] = SDK_CONTRACT
    body["executes_real_connector"] = False
    body["advisory_only"] = True
    return body


def readiness(registry: ConnectorRegistry, connector_id: str,
              version: int | None = None) -> dict:
    """What stands between this version and 'listed': remaining
    transitions plus the concrete blockers for each. Read-only."""
    e = registry.get(connector_id, version)
    if e is None:
        return {"connector": connector_id, "status": "unknown",
                "remaining": [], "blockers": ["unknown_connector"]}
    state = e["state"]
    path = {"registered": ["contract_valid", "sandbox_passed",
                           "credentialed", "listed"],
            "contract_valid": ["sandbox_passed", "credentialed",
                               "listed"],
            "sandbox_passed": ["credentialed", "listed"],
            "credentialed": ["listed"],
            "listed": [], "suspended": ["credentialed", "retired"],
            "rejected": [], "retired": []}.get(state, [])
    blockers = []
    if state == "credentialed":
        blockers.append("operator_approval_required_for_listing")
    if state == "sandbox_passed" and \
            not e["spec"].get("credentials"):
        blockers.append("no_credentials_declared")
    return {"connector": f"{connector_id}@v{e['version']}",
            "state": state, "remaining": path,
            "blockers": blockers, "invocable": state == "listed"}
