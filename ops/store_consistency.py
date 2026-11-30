"""Read-only structural audit across AEAN's three state backends.

This control declares a system of record per record family and checks the
integrity that can be established without merging stores. It deliberately does
not claim cross-store atomicity, full semantic reconciliation, crash recovery
qualification, or migration readiness. ``reconcile_venture_kernel`` adds one
bounded semantic check — venture-ledger results vs kernel reports for the
venture named by each ledger's signed genesis event — reported under
``venture_kernel_reconciliation``; the global
``semantic_cross_store_reconciliation`` flag stays False because that check
covers only the result/report seam, not every record family.
"""
from __future__ import annotations

import hashlib
import math
import sqlite3
from datetime import date
from pathlib import Path
from typing import Iterable

from aean.memory import VentureWorkspace
from ops.kernel import Operator
from ops.store_adapters import (
    adapt_catalog, adapt_jsonl, adapt_kernel, union_view)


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

LEDGER_EVIDENCE_BASIS = {
    "observed", "reported_by_source", "inferred", "simulated",
    "counterfactual", "proxy",
}
REALIZED_RESULT_BASIS = {"observed", "reported_by_source"}
KERNEL_REPORT_STATUSES = {"draft", "verified", "committed", "rejected"}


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
    return VentureWorkspace._read_events(str(path))


def _iso_date(value) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def reconcile_venture_kernel(ledger_path: str | Path,
                             kernel_db: str | Path) -> dict:
    """Bounded semantic check: venture JSONL results vs kernel reports.

    Read-only. The ledger's hash chain and venture genesis event are
    verified before its rows are interpreted. For the venture named by
    the signed genesis ``venture_id`` — filename divergence is reported
    as a warning — it verifies that
    every ``result`` cites a real proposal, follows the proposal's sole
    approved review, uses finite realized-evidence fields, and is backed
    by at least one observed/reported evidence premise. Verified or
    committed kernel reports must carry verifier linkage. Empty sides
    report ``status='no_records'`` — absence is not a mismatch.
    """
    ledger_path, kernel_db = Path(ledger_path), Path(kernel_db)
    filename_venture = ledger_path.stem
    venture = filename_venture
    errors: list[str] = []
    warnings: list[str] = []
    checked = 0
    kernel_reports = 0

    try:
        events = _jsonl_events(ledger_path)
    except (OSError, ValueError) as exc:
        return {"venture": venture, "filename_venture": filename_venture,
                "status": "unreadable", "checked": 0,
                "kernel_reports": 0,
                "errors": [f"jsonl unreadable: {exc}"],
                "warnings": [], "chain_verified": False,
                "semantic_verified": False,
                "verification_error": str(exc)}

    try:
        VentureWorkspace._verify_integrity(events)
        chain_ok = True
    except ValueError as exc:
        chain_ok = False
        errors.append("jsonl event chain invalid")
        semantic_error = str(exc)
    else:
        semantic_error = None

    semantic_ok = False
    if chain_ok:
        try:
            VentureWorkspace._verify_events(events)
            semantic_ok = True
        except ValueError as exc:
            semantic_error = str(exc)
            errors.append(
                f"jsonl semantic validation invalid: {semantic_error}")

    genesis = events[0] if events else {}
    if (genesis.get("kind") != "venture"
            or not isinstance(genesis.get("venture_id"), str)
            or not genesis.get("venture_id")):
        errors.append("venture ledger lacks a valid genesis event")
    else:
        venture = genesis["venture_id"]
        if venture != filename_venture:
            warnings.append(
                f"venture filename {filename_venture} differs from genesis "
                f"venture_id {venture}; using genesis identity")
    if (not isinstance(genesis.get("business_type"), str)
            or not genesis.get("business_type")):
        errors.append("venture genesis lacks a business_type")
    if sum(e.get("kind") == "venture" for e in events) != 1:
        errors.append("venture ledger must contain exactly one genesis event")
    if (semantic_ok and errors
            and any("genesis" in error or "business_type" in error
                    for error in errors)):
        semantic_ok = False
        semantic_error = "venture ledger lacks valid genesis metadata"

    event_ids: set[str] = set()
    positions: dict[str, int] = {}
    for pos, event in enumerate(events):
        eid = event.get("id")
        if not isinstance(eid, str) or not eid:
            errors.append(f"event at position {pos} has no valid id")
        elif eid in event_ids:
            errors.append(f"duplicate event id {eid}")
        else:
            event_ids.add(eid)
            positions[eid] = pos

    proposals: dict[str, dict] = {}
    proposal_evidence: dict[str, list[str]] = {}
    evidence_basis: dict[str, object] = {}
    evidence_sources: set[str] = set()
    reviews_by_pid: dict[str, list[dict]] = {}
    results: list[dict] = []

    def _finite_number(value, *, low=None, high=None) -> bool:
        return (type(value) in (int, float)
                and math.isfinite(value)
                and (low is None or value >= low)
                and (high is None or value <= high))

    if chain_ok and semantic_ok:
        for event in events:
            kind = event.get("kind")
            eid = event.get("id")
            if kind == "evidence":
                if isinstance(eid, str):
                    evidence_basis[eid] = event.get("basis")
                if (not isinstance(event.get("claim"), str)
                        or not event.get("claim")
                        or not isinstance(event.get("source_id"), str)
                        or not event.get("source_id")):
                    errors.append(
                        f"evidence {eid} lacks claim or source_id")
                if isinstance(event.get("source_id"), str):
                    evidence_sources.add(event["source_id"])
                if event.get("basis") not in LEDGER_EVIDENCE_BASIS:
                    errors.append(
                        f"evidence {eid} has unsupported basis "
                        f"{event.get('basis')}")
                observed = _iso_date(event.get("observed_at"))
                known = _iso_date(event.get("known_at"))
                if (observed is None or known is None
                        or observed > known or known > date.today()):
                    errors.append(
                        f"evidence {eid} has invalid observed/known dates")
                fields = event.get("fields")
                if fields is not None:
                    if not isinstance(fields, dict):
                        errors.append(
                            f"evidence {eid} fields is not an object")
                    else:
                        for name, entry in fields.items():
                            if not isinstance(entry, dict):
                                errors.append(
                                    f"evidence {eid} field {name} is not an object")
                                continue
                            if (entry.get("basis") not in LEDGER_EVIDENCE_BASIS
                                    or not isinstance(entry.get("source_id"), str)
                                    or not entry.get("source_id")):
                                errors.append(
                                    f"evidence {eid} field {name} lacks valid provenance")
                            value = entry.get("value")
                            if isinstance(value, float) and not math.isfinite(value):
                                errors.append(
                                    f"evidence {eid} field {name} is non-finite")
                            field_known = _iso_date(entry.get("known_at"))
                            if (field_known is None
                                    or field_known > date.today()
                                    or (observed is not None
                                        and field_known < observed)):
                                errors.append(
                                    f"evidence {eid} field {name} has invalid known_at")
            elif kind == "proposal":
                if isinstance(eid, str):
                    proposals.setdefault(eid, event)
                predicted = event.get("predicted_value")
                cost_cap = event.get("cost_cap")
                if not _finite_number(predicted, low=0.0, high=1.0):
                    errors.append(
                        f"proposal {eid} has invalid predicted_value")
                if not _finite_number(cost_cap, low=0.0):
                    errors.append(f"proposal {eid} has invalid cost_cap")
                cited = event.get("evidence_ids")
                if (not isinstance(cited, list) or not cited
                        or any(not isinstance(item, str) or not item
                               for item in cited)):
                    errors.append(
                        f"proposal {eid} has malformed evidence_ids")
                    cited = []
                elif len(set(cited)) != len(cited):
                    errors.append(
                        f"proposal {eid} cites duplicate evidence ids")
                if isinstance(eid, str):
                    proposal_evidence[eid] = cited
            elif kind == "review":
                pid = event.get("proposal_id")
                if not isinstance(pid, str) or not pid:
                    errors.append(f"review {eid} has malformed proposal_id")
                    continue
                reviews_by_pid.setdefault(pid, []).append(event)
                if (not isinstance(event.get("reviewer"), str)
                        or not event.get("reviewer")
                        or not isinstance(event.get("approved"), bool)
                        or not _finite_number(
                            event.get("approved_budget"), low=0.0)):
                    errors.append(
                        f"review {eid} has malformed approval fields")
            elif kind == "result":
                results.append(event)

        approved: set[str] = set()
        result_counts: dict[str, int] = {}
        for pid, reviews in reviews_by_pid.items():
            if len(reviews) != 1:
                errors.append(
                    f"proposal {pid} has {len(reviews)} reviews")
            for review in reviews:
                proposal = proposals.get(pid)
                if proposal is None:
                    errors.append(f"review cites missing proposal {pid}")
                    continue
                if positions.get(review.get("id"), -1) <= positions.get(pid, -1):
                    errors.append(
                        f"review {review.get('id')} does not follow proposal {pid}")
                budget = review.get("approved_budget")
                if review.get("approved") is True:
                    approved.add(pid)
                    if (_finite_number(budget)
                            and _finite_number(proposal.get("cost_cap"))
                            and budget > proposal["cost_cap"]):
                        errors.append(
                            f"review {review.get('id')} approves budget above cap")
                elif _finite_number(budget) and budget != 0:
                    errors.append(
                        f"rejected review {review.get('id')} carries a budget")

        for res in results:
            checked += 1
            pid = res.get("proposal_id")
            if not isinstance(pid, str) or not pid:
                errors.append(
                    f"result {res.get('id')} has malformed proposal_id")
                continue
            result_counts[pid] = result_counts.get(pid, 0) + 1
            if result_counts[pid] > 1:
                errors.append(f"proposal {pid} has duplicate results")
            proposal = proposals.get(pid)
            if proposal is None:
                errors.append(f"result cites missing proposal {pid}")
                continue
            if pid not in approved:
                errors.append(f"result {res.get('id')} has no approved "
                              f"review for proposal {pid}")
            else:
                review = reviews_by_pid.get(pid, [{}])[0]
                if positions.get(res.get("id"), -1) <= positions.get(
                        review.get("id"), -1):
                    errors.append(
                        f"result {res.get('id')} does not follow its review")
            if positions.get(res.get("id"), -1) <= positions.get(pid, -1):
                errors.append(
                    f"result {res.get('id')} does not follow proposal {pid}")
            if res.get("metric") != proposal.get("metric"):
                errors.append(
                    f"result {res.get('id')} metric does not match proposal")
            if not _finite_number(res.get("metric_value"), low=0.0, high=1.0):
                errors.append(
                    f"result {res.get('id')} has invalid metric_value")
            observed = _iso_date(res.get("observed_at"))
            known = _iso_date(res.get("known_at"))
            created_at = proposal.get("created_at")
            proposal_day = _iso_date(
                created_at[:10] if isinstance(created_at, str) else None)
            if (observed is None or known is None or observed > known
                    or known > date.today()
                    or (proposal_day is not None and observed < proposal_day)):
                errors.append(
                    f"result {res.get('id')} has invalid observed/known dates")
            sid = res.get("source_id")
            if not isinstance(sid, str) or not sid:
                errors.append(f"result {res.get('id')} has no source_id")
            elif sid not in evidence_sources:
                warnings.append(f"result {res.get('id')} source_id {sid} "
                                "matches no evidence source")
            if res.get("basis") not in REALIZED_RESULT_BASIS:
                errors.append(f"result {res.get('id')} is not labeled as "
                              "realized evidence")
            cited = proposal_evidence.get(pid, [])
            missing_ev = [item for item in cited
                          if item not in evidence_basis]
            if missing_ev:
                errors.append(f"proposal {pid} cites missing evidence "
                              f"{missing_ev}")
            elif cited and not any(
                    evidence_basis[item] in REALIZED_RESULT_BASIS
                    for item in cited):
                errors.append(f"proposal {pid} rests solely on simulated, "
                              "inferred, or proxy evidence")

    try:
        con = sqlite3.connect(f"file:{kernel_db}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        try:
            tables = {r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            if {"ventures", "reports", "verifications"} <= tables:
                row = con.execute(
                    "SELECT id FROM ventures WHERE name=?",
                    (venture,)).fetchone()
                if row is None:
                    warnings.append(
                        f"kernel venture {venture} is absent")
                else:
                    vid = row["id"]
                    reports = con.execute(
                        "SELECT id,status,verifier_id,verified_at "
                        "FROM reports WHERE venture_id=?",
                        (vid,)).fetchall()
                    kernel_reports = len(reports)
                    for rep in reports:
                        if rep["status"] not in KERNEL_REPORT_STATUSES:
                            errors.append(
                                f"kernel report {rep['id']} has invalid "
                                f"status {rep['status']}")
                            continue
                        if rep["status"] in {"verified", "committed"}:
                            verified = con.execute(
                                "SELECT COUNT(*) c FROM verifications "
                                "WHERE report_id=?", (rep["id"],)
                            ).fetchone()["c"]
                            if (not rep["verifier_id"]
                                    or rep["verified_at"] is None
                                    or verified == 0):
                                errors.append(
                                    f"kernel report {rep['id']} "
                                    f"{rep['status']} without verifier linkage")
            else:
                errors.append("kernel report verification schema is absent")
        finally:
            con.close()
    except (OSError, sqlite3.Error) as exc:
        errors.append(f"kernel store unreadable: {type(exc).__name__}")

    status = ("mismatch" if errors else
              "no_records" if checked == 0 and kernel_reports == 0
              else "consistent")
    return {"venture": venture, "filename_venture": filename_venture,
            "status": status, "checked": checked,
            "kernel_reports": kernel_reports, "errors": errors,
            "warnings": warnings, "chain_verified": chain_ok,
            "semantic_verified": semantic_ok,
            "verification_error": semantic_error}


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
        try:
            before = _sha(path)
        except OSError as exc:
            errors.append(
                f"{kind} store unreadable: {path}: {type(exc).__name__}")
            row["unchanged"] = False
            stores.append(row)
            continue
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
                    "ok": (item.get("chain_verified") is True
                           and item.get("semantic_verified") is True),
                    "checked": item.get("events", 0),
                    "reason": item.get("verification_error")
                    or item.get("unreadable"),
                }
                if item.get("chain_verified") is not True:
                    errors.append(f"jsonl event chain invalid: {path}")
                elif item.get("semantic_verified") is not True:
                    errors.append(f"jsonl semantic validation invalid: {path}")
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
        try:
            after = _sha(path)
        except OSError as exc:
            errors.append(
                f"{kind} store unreadable after read: {path}: "
                f"{type(exc).__name__}")
            after = None
        row["sha256_after"] = after
        row["unchanged"] = after == before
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
                try:
                    rec = reconcile_venture_kernel(path, kernel_db)
                except Exception as exc:  # reconciliation must fail closed
                    rec = {"venture": path.stem,
                           "filename_venture": path.stem,
                           "status": "unreadable",
                           "checked": 0, "kernel_reports": 0,
                           "errors": [f"reconciliation failed: "
                                      f"{type(exc).__name__}"],
                           "warnings": [], "chain_verified": False,
                           "semantic_verified": False,
                           "verification_error": type(exc).__name__}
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

