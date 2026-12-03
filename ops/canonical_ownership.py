"""canonical-ownership-v1 — machine-checked ownership boundaries for
AEAN's fragmented business-state stores.

This module does not merge SQLite, JSON and JSONL state and does not
create a write coordinator. It declares which store owns each record
family *for which scope*, which surfaces are projections, and where
ownership is still missing. The audit then checks the drift cases that
would make those boundaries ambiguous:

* the research hypothesis board must not grow truth fields owned by the
  canonical hypothesis engine;
* the two order stores must keep disjoint id namespaces;
* venture ledger decision/outcome ids must not be duplicated across
  authoritative JSONL chains;
* outcome-order outcome rows must point at an order in the same store.

``valid`` means the declared boundaries are internally consistent for
the supplied stores. ``canonical_ownership_complete`` is separately and
structurally false while forecast artifacts have no canonical versioned owner
and observation/capability ownership remain partial. A valid audit is therefore
not a claim that state unification, migration, production qualification or
cross-store recovery is finished.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Iterable, Mapping

from aean.memory import VentureWorkspace
from ops.hypothesis_bridge import project_hypothesis_bridge

PROTOCOL = "canonical-ownership-v1"

REQUIRED_FAMILIES = (
    "observations",
    "evidence",
    "business_state",
    "hypotheses",
    "forecasts",
    "decisions",
    "experiments",
    "outcomes",
    "capability_measurements",
)

# The registry is intentionally explicit about scope. "scoped" means a
# record has exactly one authoritative owner once its workflow scope is
# known; it does not mean the scopes have been merged into one database.
OWNERSHIP: dict[str, dict[str, Any]] = {
    "observations": {
        "status": "scoped_partial",
        "authoritative_scopes": [
            {
                "scope": "durable externally consequential source material",
                "owner": "sqlite:kernel.artifacts",
                "backend": "sqlite",
                "write_path": "ops.kernel.Operator.store_artifact",
            },
            {
                "scope": "venture experiment source observations",
                "owner": "jsonl:<venture>.jsonl evidence events",
                "backend": "jsonl",
                "write_path": "aean.memory.VentureWorkspace.add_evidence",
            },
        ],
        "derived_or_projected": [
            "ops.observation_adapter.project_observations",
            "ops.store_adapters.union_view",
        ],
        "known_gaps": [
            "PerceptionFabric rows carry subject/currency/period/"
            "correction/ownership fields since 2026-12-01; population "
            "of those fields remains caller-dependent",
        ],
    },
    "evidence": {
        "status": "scoped",
        "authoritative_scopes": [
            {
                "scope": "kernel-gated evidence claims",
                "owner": "sqlite:kernel.reports",
                "backend": "sqlite",
                "write_path": "ops.kernel.Operator.submit_report",
            },
            {
                "scope": "durable source artifacts cited by kernel evidence claims",
                "owner": "sqlite:kernel.artifacts",
                "backend": "sqlite",
                "write_path": "ops.kernel.Operator.store_artifact",
            },
            {
                "scope": "kernel verification history for evidence claims",
                "owner": "sqlite:kernel.verifications",
                "backend": "sqlite",
                "write_path": "ops.kernel.Operator.verify_report",
            },
            {
                "scope": "protected-action execution receipts",
                "owner": "sqlite:kernel.tool_receipts",
                "backend": "sqlite",
                "write_path": "ops.kernel.Operator.execute_tool",
            },
            {
                "scope": "venture experiment evidence",
                "owner": "jsonl:<venture>.jsonl evidence events",
                "backend": "jsonl",
                "write_path": "aean.memory.VentureWorkspace.add_evidence",
            },
        ],
        "derived_or_projected": [
            "ops.store_adapters.adapt_kernel",
            "ops.store_adapters.adapt_jsonl",
            "ops.store_adapters.union_view",
        ],
        "known_gaps": [
            "copied evidence is not independent evidence",
            "the union view is read-side only and non-authoritative",
        ],
    },
    "business_state": {
        "status": "scoped",
        "authoritative_scopes": [
            {
                "scope": "canonical versioned business-state snapshot "
                         "(materialized projection, versioned by "
                         "business_state:<venture>:vN locator)",
                "owner": "sqlite:kernel.artifacts",
                "backend": "sqlite",
                "write_path": "ops.business_state.materialize",
                "scope": "versioned normalized venture economic and operating state assertions",
                "owner": "sqlite:kernel.business_state",
                "write_path": "ops.business_state.BusinessStateService.append_version",
            },
        ],
        "derived_or_projected": [
            "ops.lifecycle_projection",
            "ops.order_projection",
            "ops.venture_lifecycle",
            "ops.store_adapters.union_view",
        ],
        "known_gaps": [
            "derived projections must not overwrite source-store state",
            "snapshots are canonical versions of a derived view - the "
            "projection inputs remain authoritative in their own families",
            "no automatic migration or backfill is authorized in contract v1",
            "real source reader coverage is bounded and unsupported logical records fail closed",
            "automatic economic normalization/reduction is not implemented by the owner or reader",
            "cross-store atomic writes and production qualification are not claimed",
        ],
    },
    "hypotheses": {
        "status": "scoped",
        "authoritative_scopes": [
            {
                "scope": "canonical hypothesis mechanism, predictions, falsifiers, posterior and lifecycle",
                "owner": "sqlite:kernel.hypotheses2",
                "backend": "sqlite",
                "write_path": "ops.hypotheses.HypothesisEngine.propose",
            },
        ],
        "derived_or_projected": [
            "sqlite:kernel.hypotheses research statement board",
            "ops.hypothesis_bridge.project_hypothesis_bridge",
        ],
        "known_gaps": [
            "research-board rows may be unpaired working statements; the bridge never synchronizes truth",
        ],
    },
    "forecasts": {
        "status": "scoped_partial",
        "authoritative_scopes": [
            {
                "scope": "decision-bound preregistered predictions "
                         "(predicted_value + metric committed at "
                         "proposal time)",
                "owner": "jsonl:<venture>.jsonl proposal events",
                "backend": "jsonl",
                "write_path": "aean.memory.VentureWorkspace."
                              "draft_experiment",
            },
        ],
        "derived_or_projected": [
            "belief.forecaster",
            "belief.summary.BeliefSummary",
            "scripts.forecast_baselines",
            "aean.worldsim simulated futures",
        ],
        "known_gaps": [
            "standalone forecast artifacts (belief.forecaster outputs "
            "not bound to a decision) have no versioned owner",
            "simulated or counterfactual futures cannot become evidence by projection",
        ],
    },
    "decisions": {
        "status": "scoped",
        "authoritative_scopes": [
            {
                "scope": "venture experiment proposal and operator review decisions",
                "owner": "jsonl:<venture>.jsonl proposal/review events",
                "backend": "jsonl",
                "write_path": "aean.memory.VentureWorkspace.draft_experiment/review_experiment",
            },
            {
                "scope": "execution-authority approval decisions",
                "owner": "sqlite:kernel.pending_items",
                "backend": "sqlite",
                "write_path": "ops.approvals.Approvals.decide",
            },
        ],
        "derived_or_projected": [
            "ops.decision_envelope",
            "ops.decision_trace",
            "scripts.venture_decision_report",
        ],
        "known_gaps": [
            "a venture review never grants execution authority",
            "a kernel approval never rewrites the preregistered experiment decision",
        ],
    },
    "experiments": {
        "status": "scoped",
        "authoritative_scopes": [
            {
                "scope": "venture metric experiments and preregistered predictions",
                "owner": "jsonl:<venture>.jsonl proposal events",
                "backend": "jsonl",
                "write_path": "aean.memory.VentureWorkspace draft_experiment",
            },
            {
                "scope": "audited outcome-order experiment contracts",
                "owner": "sqlite:kernel.outcome_orders",
                "backend": "sqlite",
                "write_path": "ops.outcome_orders.OutcomeOrderService.create_order",
            },
        ],
        "derived_or_projected": [
            "ops.order_projection",
            "ops.lifecycle_projection",
        ],
        "known_gaps": [
            "the two order/experiment lifecycles remain separate; no shared write coordinator exists",
        ],
    },
    "outcomes": {
        "status": "scoped",
        "authoritative_scopes": [
            {
                "scope": "venture metric results",
                "owner": "jsonl:<venture>.jsonl result events",
                "backend": "jsonl",
                "write_path": "aean.memory.VentureWorkspace.record_result",
            },
            {
                "scope": "outcome-order realized outcomes",
                "owner": "sqlite:kernel.outcome_records",
                "backend": "sqlite",
                "write_path": "ops.outcome_orders.OutcomeOrderService.record_outcome",
            },
            {
                "scope": "manual Stage-2 outcome records",
                "owner": "json:manual-outcome-v1 registry",
                "backend": "json",
                "write_path": "ops.manual_outcome.ManualOutcomeStore.record_outcome",
            },
        ],
        "derived_or_projected": [
            "ops.store_adapters outcome projection",
            "scripts.outcome_loop",
            "ops.decision_corpus",
        ],
        "known_gaps": [
            "delayed harm and reopen state are workflow-specific and not yet universal",
        ],
    },
    "capability_measurements": {
        "status": "scoped_partial",
        "authoritative_scopes": [
            {
                "scope": "current self-improvement capability state",
                "owner": "sqlite:kernel.capabilities",
                "backend": "sqlite",
                "write_path": "ops.self_improve.SelfImproveLoop.record_capability",
            },
            {
                "scope": "open or closed capability gaps",
                "owner": "sqlite:kernel.capability_gaps",
                "backend": "sqlite",
                "write_path": "ops.self_improve.SelfImproveLoop.record_capability",
            },
            {
                "scope": "candidate evaluation contracts and release evaluation results",
                "owner": "sqlite:kernel.eval_contracts+release_evaluations",
                "backend": "sqlite",
                "write_path": "ops.self_improve.SelfImproveLoop.lock_eval_contract/freeze_release",
            },
        ],
        "derived_or_projected": [
            "ops.capability_map",
            "ops.self_coverage",
            "eval.track append-only run evidence",
        ],
        "known_gaps": [
            "frozen evaluation artifacts are evidence of a run, not current capability truth",
            "unmeasured capabilities must remain unknown rather than zero",
        ],
    },
}

HYPOTHESIS_TRUTH_FIELDS = (
    "status", "prior", "posterior", "mechanism", "predictions", "falsifiers",
)
WORK_ORDER_PREFIX = "wo-"
OUTCOME_ORDER_PREFIX = "ord-"


def validate_registry(registry: Mapping[str, Any] = OWNERSHIP) -> dict:
    """Validate the static ownership registry itself."""
    errors: list[str] = []
    if tuple(registry) != REQUIRED_FAMILIES:
        errors.append("ownership registry must cover the exact required family order")
    for family in REQUIRED_FAMILIES:
        rule = registry.get(family)
        if not isinstance(rule, Mapping):
            errors.append(f"{family}: missing ownership rule")
            continue
        status = rule.get("status")
        if status not in {"scoped", "scoped_partial", "derived_only", "missing"}:
            errors.append(f"{family}: unknown ownership status {status!r}")
        scopes = rule.get("authoritative_scopes")
        if not isinstance(scopes, list):
            errors.append(f"{family}: authoritative_scopes must be a list")
            scopes = []
        if status in {"scoped", "scoped_partial"} and not scopes:
            errors.append(f"{family}: scoped ownership requires at least one scope")
        if status in {"derived_only", "missing"} and scopes:
            errors.append(f"{family}: {status} cannot declare authoritative scopes")
        seen_owners: set[str] = set()
        for scope in scopes:
            for key in ("scope", "owner", "backend", "write_path"):
                if not isinstance(scope.get(key), str) or not scope.get(key):
                    errors.append(f"{family}: authoritative scope missing {key}")
            owner = str(scope.get("owner", ""))
            if owner in seen_owners:
                errors.append(f"{family}: duplicate authoritative owner {owner}")
            seen_owners.add(owner)
            if scope.get("backend") not in {"sqlite", "json", "jsonl"}:
                errors.append(f"{family}: unknown backend {scope.get('backend')!r}")
            if "projection" in owner or "derived" in owner or "union" in owner:
                errors.append(f"{family}: derived view cannot be authoritative")
        if not isinstance(rule.get("derived_or_projected"), list):
            errors.append(f"{family}: derived_or_projected must be a list")
        if not isinstance(rule.get("known_gaps"), list):
            errors.append(f"{family}: known_gaps must be a list")
    return {"valid": not errors, "errors": errors}


def _connect_ro(path: Path) -> sqlite3.Connection | None:
    if not path.is_file():
        return None
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def _tables(con: sqlite3.Connection) -> set[str]:
    return {r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}


def _columns(con: sqlite3.Connection, table: str) -> set[str]:
    return {r[1] for r in con.execute(f"PRAGMA table_info({table})")}


def _count(con: sqlite3.Connection, table: str) -> int:
    return int(con.execute(f"SELECT COUNT(*) c FROM {table}").fetchone()["c"])


def _inspect_kernel(kernel_db: str | Path | None) -> tuple[dict, list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    info: dict[str, Any] = {"supplied": kernel_db is not None}
    if kernel_db is None:
        info["status"] = "not_supplied"
        return info, errors, warnings
    path = Path(kernel_db)
    info.update({"path": str(path), "exists": path.is_file()})
    if not path.is_file():
        errors.append(f"kernel db missing: {path}")
        info["status"] = "missing"
        return info, errors, warnings
    before = path.read_bytes()
    con = _connect_ro(path)
    if con is None:
        errors.append(f"kernel db unreadable: {path}")
        info["status"] = "unreadable"
        return info, errors, warnings
    try:
        tables = _tables(con)
        info["tables_present"] = sorted(tables)
        hypotheses: dict[str, Any] = {}
        if "hypotheses" in tables:
            board_cols = _columns(con, "hypotheses")
            forbidden = sorted(set(board_cols) & set(HYPOTHESIS_TRUTH_FIELDS))
            hypotheses["board_columns"] = sorted(board_cols)
            hypotheses["forbidden_truth_columns"] = forbidden
            hypotheses["board_rows"] = _count(con, "hypotheses")
            if forbidden:
                errors.append(
                    "research hypothesis board contains canonical truth fields: "
                    + ",".join(forbidden))
            if hypotheses["board_rows"] and "hypotheses2" not in tables:
                errors.append(
                    "research hypothesis board has rows but canonical hypotheses2 owner is absent")
        if "hypotheses2" in tables:
            hypotheses["engine_rows"] = _count(con, "hypotheses2")
        bridge = project_hypothesis_bridge(path)
        hypotheses["bridge_summary"] = bridge.get("summary", {})
        hypotheses["bridge_status"] = bridge.get("status")
        if bridge.get("summary", {}).get("unpaired_engine") or \
                bridge.get("summary", {}).get("unpaired_board"):
            warnings.append(
                "hypothesis bridge has unpaired rows; they remain visible working records, not synchronized truth")
        info["hypotheses"] = hypotheses

        orders: dict[str, Any] = {}
        outcome_ids: set[str] = set()
        if "outcome_orders" in tables:
            rows = list(con.execute(
                "SELECT order_id,venture_id,status FROM outcome_orders"))
            outcome_ids = {str(r["order_id"]) for r in rows}
            orders["outcome_order_count"] = len(rows)
            bad_prefix = sorted(oid for oid in outcome_ids
                                if not oid.startswith(OUTCOME_ORDER_PREFIX))
            orders["outcome_namespace_violations"] = bad_prefix
            if bad_prefix:
                errors.append(
                    "outcome_orders contains ids outside the ord- namespace: "
                    + ",".join(bad_prefix[:5]))
        else:
            orders["outcome_order_count"] = 0
        if "outcome_records" in tables:
            outcome_rows = list(con.execute(
                "SELECT outcome_id,order_id,venture_id FROM outcome_records"))
            orders["outcome_record_count"] = len(outcome_rows)
            missing = []
            for row in outcome_rows:
                owner = con.execute(
                    "SELECT venture_id FROM outcome_orders WHERE order_id=?",
                    (row["order_id"],)).fetchone()
                try:
                    same_venture = owner is not None and int(
                        owner["venture_id"]) == int(row["venture_id"])
                except (TypeError, ValueError):
                    same_venture = False
                if not same_venture:
                    missing.append(str(row["outcome_id"]))
            orders["outcome_records_missing_same_venture_order"] = sorted(missing)
            if missing:
                errors.append(
                    "outcome_records reference missing or cross-venture orders: "
                    + ",".join(sorted(missing)[:5]))
        else:
            orders["outcome_record_count"] = 0
        info["orders"] = orders
        info["capability_tables"] = {
            name: name in tables for name in (
                "capabilities", "capability_gaps", "eval_contracts",
                "release_evaluations")
        }
        info["status"] = "ok"
    except sqlite3.Error as exc:
        errors.append(f"kernel schema unreadable for ownership audit: {exc}")
        info["status"] = "schema_error"
    finally:
        con.close()
    info["unchanged"] = path.read_bytes() == before
    if not info["unchanged"]:
        errors.append(f"read-only ownership audit changed kernel db: {path}")
    return info, errors, warnings


def _load_jsonl(path: Path) -> list[dict]:
    return VentureWorkspace._read_events(str(path))


def _inspect_ledgers(paths: Iterable[str | Path]) -> tuple[list[dict], list[str]]:
    errors: list[str] = []
    rows: list[dict] = []
    seen: dict[tuple[str, str], str] = {}
    for supplied in paths:
        path = Path(supplied)
        row: dict[str, Any] = {"path": str(path), "exists": path.is_file()}
        if not path.is_file():
            errors.append(f"venture ledger missing: {path}")
            rows.append(row)
            continue
        before = path.read_bytes()
        try:
            events = _load_jsonl(path)
        except Exception as exc:
            errors.append(f"venture ledger unreadable: {path}: {type(exc).__name__}")
            errors.append(f"venture ledger chain invalid: {path}")
            row["status"] = "unreadable"
            row["chain_verified"] = False
            row["semantic_verified"] = False
            rows.append(row)
            continue
        row["events"] = len(events)
        try:
            VentureWorkspace._verify_integrity(events)
            row["chain_verified"] = bool(events)
        except (TypeError, ValueError, AttributeError):
            row["chain_verified"] = False
        row["semantic_verified"] = False
        if row["chain_verified"]:
            try:
                VentureWorkspace._verify_events(events)
                row["semantic_verified"] = True
            except (TypeError, ValueError, AttributeError):
                row["semantic_verified"] = False
        if not row["chain_verified"]:
            errors.append(f"venture ledger chain invalid: {path}")
        elif not row["semantic_verified"]:
            errors.append(f"venture ledger semantic validation invalid: {path}")
        first = events[0] if events else {}
        row["venture_id"] = first.get("venture_id")
        if first.get("kind") != "venture" or row["venture_id"] != path.stem:
            errors.append(f"venture ledger genesis does not match filename: {path}")
        counts: dict[str, int] = {}
        local_ids: set[tuple[str, str]] = set()
        for event in events:
            kind = str(event.get("kind"))
            if kind in {"evidence", "proposal", "review", "result"}:
                counts[kind] = counts.get(kind, 0) + 1
                event_id = event.get("id")
                if isinstance(event_id, str) and event_id:
                    key = (kind, event_id)
                    if key in local_ids:
                        errors.append(
                            f"duplicate authoritative {kind} id {event_id} inside {path.name}")
                    elif key in seen:
                        errors.append(
                            f"authoritative {kind} id {event_id} appears in both {seen[key]} and {path.name}")
                    else:
                        seen[key] = path.name
                    local_ids.add(key)
        row["authoritative_event_counts"] = counts
        row["unchanged"] = path.read_bytes() == before
        if not row["unchanged"]:
            errors.append(f"read-only ownership audit changed ledger: {path}")
        rows.append(row)
    return rows, errors


def _inspect_work_order_catalogs(paths: Iterable[str | Path],
                                 outcome_ids: set[str]) -> tuple[list[dict], list[str]]:
    errors: list[str] = []
    rows: list[dict] = []
    seen: dict[str, str] = {}
    for supplied in paths:
        path = Path(supplied)
        row: dict[str, Any] = {"path": str(path), "exists": path.is_file()}
        if not path.is_file():
            errors.append(f"work-order catalog missing: {path}")
            rows.append(row)
            continue
        before = path.read_bytes()
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"work-order catalog unreadable: {path}: {type(exc).__name__}")
            row["status"] = "unreadable"
            rows.append(row)
            continue
        if not isinstance(doc, dict):
            errors.append(f"work-order catalog root must be an object: {path}")
            row["status"] = "invalid_root"
            row["unchanged"] = path.read_bytes() == before
            if not row["unchanged"]:
                errors.append(f"read-only ownership audit changed catalog: {path}")
            rows.append(row)
            continue
        row["contract"] = doc.get("contract")
        if row["contract"] != "work-order-v1":
            errors.append(f"work-order catalog contract missing or unsupported: {path}")
        orders = doc.get("orders") or {}
        if not isinstance(orders, dict):
            errors.append(f"work-order catalog orders must be an object: {path}")
            orders = {}
        ids = sorted(str(order_id) for order_id in orders)
        bad_prefix = [oid for oid in ids if not oid.startswith(WORK_ORDER_PREFIX)]
        overlap = sorted(set(ids) & outcome_ids)
        mismatched = []
        malformed_rows = []
        for order_id, order in orders.items():
            if not isinstance(order, dict):
                malformed_rows.append(str(order_id))
            elif order.get("work_order_id") != order_id:
                mismatched.append(str(order_id))
        duplicated = []
        for oid in ids:
            if oid in seen:
                duplicated.append(oid)
            else:
                seen[oid] = path.name
        row.update({
            "work_order_count": len(ids),
            "namespace_violations": bad_prefix,
            "outcome_order_id_overlap": overlap,
            "cross_catalog_duplicates": sorted(duplicated),
            "key_id_mismatches": sorted(mismatched),
            "malformed_rows": sorted(malformed_rows),
        })
        if malformed_rows:
            errors.append(
                f"work-order catalog {path.name} contains non-object order rows")
        if mismatched:
            errors.append(
                f"work-order catalog {path.name} row ids do not match their keys")
        if bad_prefix:
            errors.append(
                f"work-order catalog {path.name} contains ids outside the wo- namespace")
        if overlap:
            errors.append(
                f"work-order catalog {path.name} shares order ids with outcome_orders")
        if duplicated:
            errors.append(
                f"work-order id duplicated across JSON catalogs: {sorted(duplicated)[:5]}")
        row["unchanged"] = path.read_bytes() == before
        if not row["unchanged"]:
            errors.append(f"read-only ownership audit changed catalog: {path}")
        rows.append(row)
    return rows, errors


def audit_canonical_ownership(*, kernel_db: str | Path | None = None,
                              venture_ledgers: Iterable[str | Path] = (),
                              work_order_catalogs: Iterable[str | Path] = ()) -> dict:
    """Read-only ownership-boundary audit over supplied stores."""
    venture_ledgers = list(venture_ledgers)
    work_order_catalogs = list(work_order_catalogs)
    errors: list[str] = []
    warnings: list[str] = []
    registry = validate_registry()
    errors.extend(f"registry: {error}" for error in registry["errors"])

    supplied: list[tuple[str, Path]] = []
    if kernel_db is not None:
        supplied.append(("kernel-db", Path(kernel_db)))
    supplied.extend(("venture-ledger", Path(path)) for path in venture_ledgers)
    supplied.extend(("work-order-catalog", Path(path)) for path in work_order_catalogs)
    if not supplied:
        errors.append("at least one authoritative store must be supplied")
    physical: dict[str, str] = {}
    for kind, path in supplied:
        key = str(path.resolve()).casefold()
        if key in physical:
            errors.append(
                f"same physical store supplied as both {physical[key]} and {kind}: {path}")
        else:
            physical[key] = kind

    kernel, kernel_errors, kernel_warnings = _inspect_kernel(kernel_db)
    errors.extend(kernel_errors)
    warnings.extend(kernel_warnings)
    outcome_ids: set[str] = set()
    if kernel.get("orders", {}).get("outcome_order_count"):
        # Re-read only the ids needed for cross-store disjointness. The
        # connection remains mode=ro; no service constructor is used.
        path = Path(kernel_db) if kernel_db is not None else None
        con = _connect_ro(path) if path is not None else None
        if con is not None:
            try:
                if "outcome_orders" in _tables(con):
                    outcome_ids = {str(r[0]) for r in con.execute(
                        "SELECT order_id FROM outcome_orders")}
            finally:
                con.close()

    ledgers, ledger_errors = _inspect_ledgers(venture_ledgers)
    errors.extend(ledger_errors)
    catalogs, catalog_errors = _inspect_work_order_catalogs(
        work_order_catalogs, outcome_ids)
    errors.extend(catalog_errors)

    statuses = [OWNERSHIP[family]["status"] for family in REQUIRED_FAMILIES]
    summary = {
        "families": len(REQUIRED_FAMILIES),
        "scoped": statuses.count("scoped"),
        "scoped_partial": statuses.count("scoped_partial"),
        "derived_only": statuses.count("derived_only"),
        "missing": statuses.count("missing"),
        "canonical_ownership_complete": False,
        "completion_blockers": [
            "forecast artifacts have no canonical versioned owner",
            "observation and capability ownership remain partial",
            "standalone forecast artifacts unversioned (decision-bound "
            "predictions are owned)",
        ],
    }
    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "registry_validation": registry,
        "ownership_map": OWNERSHIP,
        "kernel": kernel,
        "venture_ledgers": ledgers,
        "work_order_catalogs": catalogs,
        "summary": summary,
        "mutates": False,
        "authorizes": False,
        "merges_stores": False,
        "migration_authorized": False,
        "atomic_cross_store_writes": False,
        "cross_store_write_contract": "JSONL stays authoritative; the "
            "kernel mirror writes each artifact+report pair in one "
            "transaction (ops.kernel.batch_tx) and re-import is "
            "idempotent - true cross-store atomicity is structurally "
            "impossible; reconciliation is the contract",
        "canonical_ownership_complete": False,
    }


def to_jsonable(doc: Mapping[str, Any]) -> str:
    return json.dumps(doc, sort_keys=True, indent=1, default=str)
