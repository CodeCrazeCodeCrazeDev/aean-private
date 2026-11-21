"""Read-only structural audit across AEAN's three state backends.

This control declares a system of record per record family and checks the
integrity that can be established without merging stores. It deliberately does
not claim cross-store atomicity, full semantic reconciliation, crash recovery
qualification, or migration readiness. ``reconcile_venture_kernel`` adds one
bounded semantic check — venture-ledger results vs kernel reports for the
venture named by each JSONL filename — reported under
``venture_kernel_reconciliation``; the global
``semantic_cross_store_reconciliation`` flag stays False because that check
covers only the result/report seam, not every record family.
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


def _jsonl_events(path: Path) -> list[dict]:
    import json
    events = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                events.append(json.loads(line))
    return events


def reconcile_venture_kernel(ledger_path: str | Path,
                             kernel_db: str | Path) -> dict:
    """Bounded semantic check: venture JSONL results vs kernel reports.

    Read-only. For the venture named by the ledger filename stem it
    verifies that every ``result`` event cites an existing evidence id,
    follows an approved review of a real proposal, and never rests on
    simulated evidence; and that every committed kernel report for the
    venture carries verifier linkage. Empty sides report
    ``status='no_records'`` — absence is not a mismatch.
    """
    ledger_path, kernel_db = Path(ledger_path), Path(kernel_db)
    venture = ledger_path.stem
    errors: list[str] = []
    warnings: list[str] = []
    checked = 0
    events = _jsonl_events(ledger_path)
    by_id = {e.get("id"): e for e in events if e.get("id")}
    proposals = {e.get("id") for e in events
                 if e.get("kind") == "proposal"}
    evidence_basis = {e.get("id"): (e.get("basis") or "")
                      for e in events if e.get("kind") == "evidence"}
    evidence_sources = {e.get("source_id") for e in events
                        if e.get("kind") == "evidence"}
    evidence_sources.discard(None)
    prop_evidence = {e.get("id"): [
        i for i in (e.get("evidence_ids") or [])]
        for e in events if e.get("kind") == "proposal"}
    approved = {(e.get("proposal_id")) for e in events
                if e.get("kind") == "review" and e.get("approved")}
    results = [e for e in events if e.get("kind") == "result"]
    kernel_reports = 0
    con = sqlite3.connect(f"file:{kernel_db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if {"ventures", "reports", "verifications"} <= tables:
            row = con.execute(
                "SELECT id FROM ventures WHERE name=?",
                (venture,)).fetchone()
            if row is not None:
                vid = row["id"]
                reports = con.execute(
                    "SELECT id,status,verifier_id,verified_at "
                    "FROM reports WHERE venture_id=?", (vid,)).fetchall()
                kernel_reports = len(reports)
                for rep in reports:
                    if rep["status"] == "committed":
                        verified = con.execute(
                            "SELECT COUNT(*) c FROM verifications "
                            "WHERE report_id=?", (rep["id"],)
                        ).fetchone()["c"]
                        if not rep["verifier_id"] or verified == 0:
                            errors.append(
                                f"kernel report {rep['id']} committed "
                                "without verifier linkage")
    finally:
        con.close()
    for res in results:
        checked += 1
        pid = res.get("proposal_id")
        if pid not in proposals:
            errors.append(f"result cites missing proposal {pid}")
        if pid not in approved:
            errors.append(f"result {res.get('id')} has no approved "
                          f"review for proposal {pid}")
        cited = prop_evidence.get(pid, [])
        missing_ev = [i for i in cited if i not in evidence_basis]
        if missing_ev:
            errors.append(f"proposal {pid} cites missing evidence "
                          f"{missing_ev}")
        elif cited and all("simulated" in evidence_basis[i]
                           for i in cited):
            errors.append(f"proposal {pid} rests solely on simulated "
                          "evidence")
        sid = res.get("source_id")
        if not sid:
            errors.append(f"result {res.get('id')} has no source_id")
        elif sid not in evidence_sources and sid not in by_id:
            # source_id is a free-form provenance pointer to an external
            # source; unmatched is a warning, not a chain break
            warnings.append(f"result {res.get('id')} source_id {sid} "
                            "matches no evidence source or event")
        if res.get("basis") not in (None, "reported_by_source"):
            errors.append(f"result {res.get('id')} has unexpected "
                          f"basis {res.get('basis')}")
    status = ("mismatch" if errors else
              "no_records" if checked == 0 and kernel_reports == 0
              else "consistent")
    return {"venture": venture, "status": status, "checked": checked,
            "kernel_reports": kernel_reports, "errors": errors,
            "warnings": warnings}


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

    reconciliation = []
    if kernel_db is not None:
        for kind, path in requested:
            if kind == "jsonl" and path.is_file() and \
                    Path(kernel_db).is_file():
                rec = reconcile_venture_kernel(path, kernel_db)
                reconciliation.append(rec)
                errors.extend(f"{rec['venture']}: {e}"
                              for e in rec["errors"])

    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "systems_of_record": SYSTEMS_OF_RECORD,
        "stores": stores,
        "union_summary": union_summary,
        "venture_kernel_reconciliation": reconciliation,
        "mutates": False,
        "merges_stores": False,
        "cross_store_atomicity": False,
        "semantic_cross_store_reconciliation": False,
        "crash_recovery_qualified": False,
        "migration_authorized": False,
    }

