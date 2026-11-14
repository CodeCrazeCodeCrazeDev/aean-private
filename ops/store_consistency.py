"""Read-only structural audit across AEAN's three state backends.

This control declares a system of record per record family and checks the
integrity that can be established without merging stores. It deliberately does
not claim cross-store atomicity, semantic reconciliation, crash recovery
qualification, or migration readiness.
"""
from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path
from typing import Iterable

from ops.kernel import Operator
from ops.store_adapters import adapt_catalog, adapt_jsonl, adapt_kernel, union_view


PROTOCOL = "store-consistency-v1"

SYSTEMS_OF_RECORD = {
    "authority_execution_and_outcome_orders": {
        "backend": "sqlite", "owner": "kernel", "authoritative": True,
    },
    "venture_experiment_history": {
        "backend": "jsonl", "owner": "venture_workspace", "authoritative": True,
    },
    "legacy_marketplace_registries": {
        "backend": "json", "owner": "named_registry", "authoritative": True,
    },
    "cross_store_lifecycle_and_evidence_views": {
        "backend": "derived_read_model", "owner": "none", "authoritative": False,
    },
}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _kernel_chain(path: Path) -> dict:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        tables = {row[0] for row in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "events" not in tables:
            return {"ok": False, "checked": 0, "reason": "events table absent"}
        columns = {row[1] for row in con.execute("PRAGMA table_info(events)")}
        if not {"prev_hash", "event_hash"} <= columns:
            return {"ok": False, "checked": 0,
                    "reason": "event hash columns absent"}
        previous, checked = None, 0
        for row in con.execute(
                "SELECT id,ts,kind,entity,entity_id,agent_id,data,"
                "prev_hash,event_hash FROM events ORDER BY id"):
            expected = Operator._event_hash(
                row["prev_hash"], row["ts"], row["kind"], row["entity"],
                row["entity_id"], row["agent_id"], row["data"])
            if row["prev_hash"] != previous or row["event_hash"] != expected:
                return {"ok": False, "checked": checked,
                        "bad_row": row["id"], "reason": "chain mismatch"}
            previous, checked = row["event_hash"], checked + 1
        return {"ok": True, "checked": checked}
    finally:
        con.close()


def audit_stores(*, kernel_db: str | Path | None = None,
                 venture_ledgers: Iterable[str | Path] = (),
                 catalogs: Iterable[str | Path] = ()) -> dict:
    """Audit requested stores without writing, copying, or reconciling them."""
    requested: list[tuple[str, Path]] = []
    if kernel_db is not None:
        requested.append(("sqlite", Path(kernel_db)))
    requested.extend(("jsonl", Path(path)) for path in venture_ledgers)
    requested.extend(("json", Path(path)) for path in catalogs)

    errors: list[str] = []
    if not requested:
        errors.append("at least one store must be supplied")
    normalized = [str(path.resolve()).casefold() for _, path in requested]
    if len(normalized) != len(set(normalized)):
        errors.append("the same physical store was supplied more than once")

    adapted, stores = [], []
    for kind, path in requested:
        row = {"kind": kind, "path": str(path), "exists": path.is_file()}
        if not path.is_file():
            errors.append(f"{kind} store missing: {path}")
            stores.append(row)
            continue
        before = _sha(path)
        row["sha256_before"] = before
        try:
            if kind == "sqlite":
                item = adapt_kernel(path)
                row["event_chain"] = _kernel_chain(path)
                if not row["event_chain"]["ok"]:
                    errors.append(
                        f"sqlite event chain invalid: {row['event_chain']['reason']}")
            elif kind == "jsonl":
                item = adapt_jsonl(path)
                row["event_chain"] = {
                    "ok": item.get("chain_verified") is True,
                    "checked": item.get("events", 0),
                }
                if not row["event_chain"]["ok"]:
                    errors.append(f"jsonl event chain invalid: {path}")
            else:
                item = adapt_catalog(path)
                if item.get("contract") in (None, "unknown"):
                    errors.append(f"catalog contract missing: {path}")
            adapted.append(item)
            row["ownership"] = item.get("ownership")
            row["records"] = {
                "evidence": len(item.get("evidence", [])),
                "outcomes": len(item.get("outcomes", [])),
            }
        except Exception as exc:  # malformed input fails closed
            errors.append(f"{kind} store unreadable: {path}: {type(exc).__name__}")
        after = _sha(path)
        row["sha256_after"] = after
        row["unchanged"] = before == after
        if not row["unchanged"]:
            errors.append(f"read-only audit changed store: {path}")
        stores.append(row)

    union_summary = None
    if adapted:
        try:
            union_summary = union_view(*adapted)["summary"]
        except ValueError as exc:
            errors.append(str(exc))

    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "systems_of_record": SYSTEMS_OF_RECORD,
        "stores": stores,
        "union_summary": union_summary,
        "mutates": False,
        "merges_stores": False,
        "cross_store_atomicity": False,
        "semantic_cross_store_reconciliation": False,
        "crash_recovery_qualified": False,
        "migration_authorized": False,
    }

