"""store-bridge-v1 — read-only cross-store dependency boundary (G07).

AEAN business state is split across three authoritative backends
(declared by ``store-consistency-v1``): the SQLite kernel, venture
JSONL ledgers and JSON registry catalogs. ``store-adapters-v1`` gives
one read contract surface; this module adds the missing *dependency*
half: which records in one store reference records in another, and
whether those references resolve — without merging stores, routing
writes, or authorizing migration (all structural false).

Edge types (declared in ``audit/store_bridge_v1.json``):

  venture_identity        kernel ventures.name <-> ledger slug <->
                          catalog entity venture_id
  kernel_internal_fk      venture_id columns -> ventures.id,
                          verifications.report_id -> reports.id,
                          tool_receipts.task_id -> tasks.id,
                          reports.task_id -> tasks.id (nullable)
  jsonl_internal_reference  proposal.evidence_ids -> evidence ids,
                          result.proposal_id -> proposal ids,
                          genesis venture_id == ledger slug
  catalog_venture_binding catalog entity venture_id resolves against
                          the supplied identity universe (or is
                          reported external_unchecked when no identity
                          store was supplied)

Everything here is read-only: SQLite is opened ``mode=ro``, JSON/JSONL
are parsed, never written. A broken ledger chain fails closed and
reference checks on that ledger are skipped — references inside a
tampered ledger are untrustworthy.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Iterable

from ops import ledger_read

PROTOCOL = "store-bridge-v1"

MAX_SAMPLES = 5


def _ro(db_path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def _tables(con: sqlite3.Connection) -> set:
    return {r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}


def _columns(con: sqlite3.Connection, table: str) -> set:
    return {r[1] for r in con.execute(f"PRAGMA table_info({table})")}


def _fk_count(con: sqlite3.Connection, child: str, child_col: str,
              parent: str, parent_col: str,
              extra_where: str = "") -> tuple[int, int, list]:
    """(checked, dangling, sample dangling child_col values)."""
    scope = f" WHERE {extra_where}" if extra_where else ""
    conds = [f"{child_col} NOT IN (SELECT {parent_col} FROM {parent})"]
    if extra_where:
        conds.append(extra_where)
    where = " WHERE " + " AND ".join(conds)
    total = con.execute(
        f"SELECT COUNT(*) FROM {child}{scope}").fetchone()[0]
    dangling = con.execute(
        f"SELECT COUNT(*) FROM {child}{where}").fetchone()[0]
    rows = con.execute(
        f"SELECT {child_col} AS v FROM {child}{where} "
        f"LIMIT {MAX_SAMPLES}").fetchall()
    return total, dangling, [r["v"] for r in rows]


def _kernel_report(db_path: Path, errors: list) -> dict:
    out: dict[str, Any] = {"path": str(db_path), "ventures": [],
                           "fk_checks": [], "venture_fk_tables": []}
    if not db_path.is_file():
        errors.append(f"kernel db missing: {db_path}")
        out["error"] = "missing"
        return out
    con = _ro(db_path)
    try:
        tables = _tables(con)
        if "ventures" not in tables:
            errors.append(f"kernel ventures table absent: {db_path}")
            out["error"] = "ventures table absent"
            return out
        ventures = [dict(r) for r in con.execute(
            "SELECT id, name FROM ventures ORDER BY id")]
        out["ventures"] = ventures
        out["venture_ids"] = [v["id"] for v in ventures]
        out["venture_names"] = [v["name"] for v in ventures]

        # venture_id -> ventures.id for every table that declares the
        # column (kernel SCHEMA + outcome_orders SCHEMA share the kernel
        # venture id space; NULLs are never flagged).
        for table in sorted(tables):
            if table == "ventures" or "venture_id" not in _columns(con, table):
                continue
            total, dangling, samples = _fk_count(
                con, table, "venture_id", "ventures", "id")
            out["venture_fk_tables"].append(
                {"table": table, "checked": total, "dangling": dangling})
            if dangling:
                errors.append(
                    f"kernel {table}.venture_id dangling: {dangling} "
                    f"row(s) reference no ventures.id (samples {samples})")

        named = [
            ("verifications", "report_id", "reports", "id", ""),
            ("tool_receipts", "task_id", "tasks", "id", ""),
            ("reports", "task_id", "tasks", "id", "task_id IS NOT NULL"),
        ]
        for child, ccol, parent, pcol, extra in named:
            if child not in tables or parent not in tables:
                continue
            if ccol not in _columns(con, child):
                continue
            total, dangling, samples = _fk_count(
                con, child, ccol, parent, pcol, extra_where=extra)
            out["fk_checks"].append(
                {"check": f"{child}.{ccol}", "parent": f"{parent}.{pcol}",
                 "checked": total, "dangling": dangling})
            if dangling:
                errors.append(
                    f"kernel {child}.{ccol} dangling: {dangling} row(s) "
                    f"reference no {parent}.{pcol} (samples {samples})")
    finally:
        con.close()
    return out


def _ledger_report(ventures_dir: Path, slug: str, errors: list) -> dict:
    out: dict[str, Any] = {"slug": slug, "path": str(
        ventures_dir / f"{slug}.jsonl")}
    view = ledger_read.load_venture(str(ventures_dir), slug)
    out["chain"] = view.chain
    if not view.chain.get("ok"):
        errors.append(
            f"jsonl chain broken for {slug}: {view.chain.get('reason')}")
        out["references_checked"] = False
        return out
    events = view.events
    evidence_ids = {e.get("id") for e in events if e.get("kind") == "evidence"}
    proposal_ids = {e.get("id") for e in events if e.get("kind") == "proposal"}
    dangling_evidence, dangling_proposal = [], []
    for e in events:
        if e.get("kind") == "proposal":
            for ref in e.get("evidence_ids") or []:
                if ref not in evidence_ids:
                    dangling_evidence.append(
                        {"proposal": e.get("id"), "missing_evidence": ref})
        elif e.get("kind") == "result" and e.get("proposal_id"):
            if e["proposal_id"] not in proposal_ids:
                dangling_proposal.append(
                    {"result": e.get("id"),
                     "missing_proposal": e["proposal_id"]})
    genesis = events[0] if events else {}
    if genesis.get("kind") == "venture":
        vid = genesis.get("venture_id")
        if vid is not None and vid != slug:
            errors.append(
                f"jsonl genesis venture_id mismatch for {slug}: "
                f"ledger says {vid!r}")
            out["genesis_mismatch"] = vid
        elif vid is None:
            out["genesis_venture_id"] = "absent"
    out.update({
        "references_checked": True,
        "proposals": len(proposal_ids),
        "evidence": len(evidence_ids),
        "dangling_proposal_evidence": dangling_evidence,
        "dangling_result_proposal": dangling_proposal,
    })
    if dangling_evidence:
        errors.append(
            f"jsonl {slug}: {len(dangling_evidence)} proposal evidence "
            f"reference(s) resolve to no evidence event")
    if dangling_proposal:
        errors.append(
            f"jsonl {slug}: {len(dangling_proposal)} result proposal "
            f"reference(s) resolve to no proposal event")
    return out


def _catalog_entities(path: Path) -> tuple[list[dict], str | None]:
    """Return (entity dicts, error). Mirrors adapt_catalog's shape:
    top-level dict, 'contract'/'idempotency' keys skipped, collections
    are dicts of id -> entity dict."""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [], f"catalog unreadable: {path}: {type(exc).__name__}"
    if not isinstance(doc, dict):
        return [], f"catalog shape not a dict: {path}"
    entities: list[dict] = []
    for key, coll in doc.items():
        if key in ("contract", "idempotency") or not isinstance(coll, dict):
            continue
        for eid, ent in coll.items():
            if isinstance(ent, dict):
                row = dict(ent)
                row["_catalog_id"] = eid
                entities.append(row)
    return entities, None


def _catalog_report(catalogs: Iterable[str | Path], identity: set,
                     errors: list) -> dict:
    out: dict[str, Any] = {"files": [], "matched": 0,
                           "unmatched": [], "external_unchecked": 0}
    for raw in catalogs:
        path = Path(raw)
        entry: dict[str, Any] = {"path": str(path), "exists": path.is_file()}
        if not path.is_file():
            errors.append(f"catalog missing: {path}")
            out["files"].append(entry)
            continue
        entities, err = _catalog_entities(path)
        if err:
            errors.append(err)
            entry["error"] = err
            out["files"].append(entry)
            continue
        refs = 0
        unmatched = []
        for ent in entities:
            if "venture_id" not in ent:
                continue
            refs += 1
            value = str(ent["venture_id"])
            if not identity:
                out["external_unchecked"] += 1
                continue
            if value in identity:
                out["matched"] += 1
            else:
                unmatched.append({"catalog_id": ent.get("_catalog_id"),
                                  "venture_id": value})
        entry["entities_with_venture_id"] = refs
        if unmatched:
            out["unmatched"].extend(
                {"path": str(path), **u} for u in unmatched)
            errors.append(
                f"catalog venture binding unmatched in {path}: "
                f"{len(unmatched)} record(s) reference no supplied "
                f"venture identity")
        out["files"].append(entry)
    return out


def bridge_report(*, kernel_db: str | Path | None = None,
                  ventures_dir: str | Path | None = None,
                  catalogs: Iterable[str | Path] = ()) -> dict:
    """Read-only dependency-boundary audit across the supplied stores.

    Never writes; every store is opened read-only or parsed. Fails
    closed: any dangling declared reference makes ``valid`` false.
    """
    errors: list[str] = []
    report: dict[str, Any] = {
        "protocol_id": PROTOCOL,
        "valid": False,
        "errors": errors,
        "mutates": False,
        "merges_stores": False,
        "write_routing": False,
        "atomic_cross_store_commits": False,
        "migration_authorized": False,
        "semantic_cross_store_reconciliation": False,
        "crash_recovery_qualified": False,
        "canonical_store_established": False,
        "ar_005_closed": False,
        "g07_closed": False,
    }

    kernel: dict[str, Any] = {"supplied": kernel_db is not None}
    ledgers: list[dict] = []
    identity: set[str] = set()

    if kernel_db is not None:
        kernel = _kernel_report(Path(kernel_db), errors)
        identity.update(kernel.get("venture_names") or [])
        identity.update(str(i) for i in kernel.get("venture_ids") or [])
    if ventures_dir is not None:
        vdir = Path(ventures_dir)
        if not vdir.is_dir():
            errors.append(f"ventures dir missing: {vdir}")
        else:
            for slug in ledger_read.list_ventures(str(vdir)):
                identity.add(slug)
                ledgers.append(_ledger_report(vdir, slug, errors))

    catalogs = list(catalogs)
    if kernel_db is None and ventures_dir is None and not catalogs:
        errors.append("at least one store must be supplied")

    catalog_report = _catalog_report(catalogs, identity, errors) if catalogs \
        else {"files": [], "matched": 0, "unmatched": [],
              "external_unchecked": 0}

    kernel_only = sorted(
        set(kernel.get("venture_names") or []) -
        {entry["slug"] for entry in ledgers}) if kernel_db is not None else []
    ledger_only = sorted(
        {entry["slug"] for entry in ledgers} -
        set(kernel.get("venture_names") or [])) if ventures_dir is not None \
        else [entry["slug"] for entry in ledgers]

    report.update({
        "kernel": kernel,
        "ledgers": ledgers,
        "catalogs": catalog_report,
        "identity": {
            "kernel_ventures": len(kernel.get("ventures") or []),
            "ledgers": len(ledgers),
            "identity_values": len(identity),
        },
        "venture_identity": {
            "kernel_names_without_ledger": kernel_only,
            "ledger_slugs_without_kernel": ledger_only,
        },
        "not_checked": [
            "polymorphic kernel events.entity/entity_id references",
            "JSONL reopen/correction/outcomes event references",
            "catalog-internal entity relations beyond venture binding",
            "semantic cross-store reconciliation",
            "cross-store atomic commits",
            "crash recovery and migration/rollback",
        ],
    })
    report["valid"] = not errors
    return report
