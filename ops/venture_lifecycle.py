"""venture-lifecycle-v1 — read-only projection of venture ledgers onto
the Autonomous Economic Intelligence lifecycle (docs/61).

Maps each venture's hash-chained JSONL records — plus optional kernel
SQLite counts — onto the five ordered stages of
``autonomous-economic-intelligence-v1``:

    discover -> create -> validate -> operate -> manage

This is a *position report*, not a gate verdict. ``records_present``
means signal records exist; it never means the stage's exit gate was
verified — those gates require human/operator judgment the ledger
cannot supply. ``exit_gates_verified`` is therefore structurally false.

Coverage vocabulary per stage:
    no_records            no signal records in scope
    records_present       ledger signal records exist (gate unverified)
    no_kernel_view        operate stage, no kernel db supplied
    venture_not_in_kernel operate stage, kernel db lacks this venture
    no_operate_records    kernel venture exists, zero operate counts
    kernel_records_present kernel counts > 0 (gate unverified)
    records_unverified    diagnostic ledger rows failed chain/semantic trust

Nothing here writes; ledgers are read through ops/ledger_read and the
kernel db is opened ``mode=ro``.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Mapping

from ops import ledger_read

PROTOCOL = "venture-lifecycle-v1"
STAGES = ("discover", "create", "validate", "operate", "manage")
CONTRACT_ID = "autonomous-economic-intelligence-v1"
DEFAULT_CONTRACT = "audit/autonomous_economic_intelligence_v1.json"

# Which venture-ledger event kinds evidence each stage. Overlap is
# deliberate: outcomes feed validate (measurement) and manage (adaptation);
# corrections feed discover (evidence integrity) and manage (belief repair).
STAGE_KINDS: dict[str, frozenset] = {
    "discover": frozenset({"evidence", "correction"}),
    "create": frozenset({"venture", "artifact", "artifact_review"}),
    "validate": frozenset({"proposal", "review", "result", "outcomes"}),
    "operate": frozenset(),
    "manage": frozenset({"reopen", "outcomes", "correction"}),
}

# Kernel outcome_* tables that evidence the manage stage: finance
# (settlements/receipts), oversight (disputes/refunds/reviews) and
# governance (deletions). Measurement tables (outcome_records) stay
# validate-side; execution tables stay operate-side.
MANAGE_KERNEL_TABLES = (
    "outcome_settlements", "outcome_settlement_receipts",
    "outcome_disputes", "outcome_refunds", "outcome_order_reviews",
    "outcome_deletions",
)

SOURCED_BASES = {"observed", "reported_by_source"}
HYPOTHESIS_BASES = {"inferred", "simulated", "counterfactual", "proxy",
                    "missing", "draft", "operator_input"}

# Outcome-order kernel tables (ops/outcome_orders.py) — counted per
# venture when present; each count is guarded so schema drift in one
# table can never break the whole read.
OUTCOME_TABLES = (
    "outcome_packages", "outcome_claims", "outcome_orders",
    "outcome_order_dependencies", "outcome_order_transitions",
    "outcome_delivery_receipts", "outcome_order_reviews",
    "outcome_records", "outcome_settlements", "outcome_disputes",
    "outcome_refunds", "outcome_settlement_receipts",
    "outcome_deletions",
)


def _load_contract(path: str | Path | None,
                   root: Path | None = None) -> tuple[dict, list]:
    """Read the AEI contract for stage names/exit gates. Returns
    ({stage_id: {...}}, errors). An unreadable or drifted contract is
    reported, never fatal — the projection still runs on STAGES."""
    root = root or Path(__file__).resolve().parents[1]
    rel = path or (root / DEFAULT_CONTRACT)
    try:
        data = json.loads(Path(rel).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {}, [f"contract unreadable: {exc}"]
    errors: list[str] = []
    if data.get("protocol_id") != CONTRACT_ID:
        errors.append("contract protocol_id mismatch")
    stages = data.get("venture_lifecycle")
    meta: dict[str, dict] = {}
    declared: tuple = ()
    if isinstance(stages, list):
        declared = tuple(s.get("id") for s in stages
                         if isinstance(s, Mapping))
        for stage in stages:
            if isinstance(stage, Mapping) and isinstance(
                    stage.get("id"), str):
                meta[stage["id"]] = stage
    if declared != STAGES:
        errors.append("contract stage ids/order do not match STAGES")
    return meta, errors


def _count_kind(events: list[dict], kind: str) -> int:
    return sum(1 for e in events if e.get("kind") == kind)


# Marketplace JSON catalog envelopes -> record collection key.
# contract id is authoritative; filename stem is the fallback, and the
# match method is reported so a guess is never silent.
MARKETPLACE_CONTRACTS = {
    "work-order-v1": "orders",
    "quote-v1": "quotes",
    "dispute-v1": "disputes",
    "settlement-v1": "records",
    "package-registry-v1": "catalog",
}
MARKETPLACE_FILES = {
    "work_orders": "orders", "work-orders": "orders",
    "quotes": "quotes", "disputes": "disputes",
    "settlement": "records", "settlements": "records",
    "packages": "catalog",
}


def marketplace_counts(marketplace_dir: str,
                       venture_id: str | None = None) -> dict:
    """Read-only counts over marketplace JSON catalogs.

    Returns per-file {contract, collection, records, venture_linked,
    matched_by} plus totals. ``venture_linked`` counts records whose
    ``venture_id`` field equals the venture slug — catalog-level facts,
    never proof of execution or revenue.
    """
    out: dict[str, Any] = {"dir": marketplace_dir, "files": {},
                           "total_records": 0, "venture_linked": 0}
    root = Path(marketplace_dir)
    if not root.is_dir():
        out["error"] = "marketplace dir does not exist"
        return out
    for path in sorted(root.rglob("*.json")):
        rel = str(path.relative_to(root))
        entry: dict[str, Any] = {"records": None}
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            entry["error"] = f"unreadable: {exc}"
            out["files"][rel] = entry
            continue
        if not isinstance(doc, dict):
            entry["error"] = "top level is not an object"
            out["files"][rel] = entry
            continue
        contract = doc.get("contract")
        collection = MARKETPLACE_CONTRACTS.get(contract)
        matched_by = "contract" if collection else None
        if collection is None:
            collection = MARKETPLACE_FILES.get(path.stem.lower())
            matched_by = "filename" if collection else None
        entry["contract"] = contract
        entry["matched_by"] = matched_by
        if collection is None or not isinstance(doc.get(collection), dict):
            entry["note"] = "no mapped record collection"
            out["files"][rel] = entry
            continue
        records = doc[collection]
        entry["collection"] = collection
        entry["records"] = len(records)
        linked = 0
        if venture_id:
            for rec in records.values():
                if isinstance(rec, dict) and \
                        str(rec.get("venture_id")) == venture_id:
                    linked += 1
        entry["venture_linked"] = linked if venture_id else None
        out["total_records"] += len(records)
        out["venture_linked"] += linked
        out["files"][rel] = entry
    return out


def _evidence_split(view: ledger_read.LedgerView) -> dict:
    sourced = hypothesis = 0
    for e in view.evidence():
        basis = e.get("basis")
        if basis in SOURCED_BASES:
            sourced += 1
        elif basis in HYPOTHESIS_BASES:
            hypothesis += 1
    return {"evidence_records": len(view.evidence()),
            "sourced_evidence": sourced,
            "hypothesis_evidence": hypothesis}


def _validate_signals(view: ledger_read.LedgerView,
                      registry_specs: list | None = None,
                      today: str | None = None) -> dict:
    props = view.proposals()
    out = {
        "proposals": len(props),
        "approved_proposals": sum(
            1 for p in props if p.review and p.review.get("approved")),
        "closed_proposals": sum(1 for p in props if p.result),
        "reopened_proposals": sum(1 for p in props if p.reopened),
        "outcomes_records": _count_kind(view.events, "outcomes"),
        "mean_abs_error": view.summary()["mean_abs_error"],
    }
    if registry_specs is not None:
        import time
        from ops import metrics as _metrics
        today = today or time.strftime("%Y-%m-%d", time.gmtime())
        by_id = {p.event["id"]: p for p in props
                 if p.event.get("id") is not None}
        out["registry_specs"] = len(registry_specs)
        overdue = []
        for spec in registry_specs:
            pv = by_id.get(spec.get("proposal_id"))
            if pv is None or pv.result is not None:
                continue
            comp = _metrics.compute(view.events, spec)
            if _metrics.due(spec, comp, today):
                overdue.append(spec.get("id"))
        # predictions past their declared horizon without a paired
        # outcome — the honest flag for the validate exit gate
        out["overdue_metrics"] = overdue
    return out


def _manage_signals(view: ledger_read.LedgerView) -> dict:
    return {
        "reopen_records": _count_kind(view.events, "reopen"),
        "outcomes_records": _count_kind(view.events, "outcomes"),
        "correction_records": _count_kind(view.events, "correction"),
    }


def kernel_operate_counts(db_path: str, venture_name: str) -> dict:
    """Read-only operate-stage counts from a kernel SQLite db.

    Returns kernel_venture_id plus per-table counts; a missing table or
    absent venture yields None/zero fields — never an invented count.
    """
    out: dict[str, Any] = {"kernel_venture_id": None, "tasks": None,
                           "tool_receipts": None, "pending_items": None}
    try:
        db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        out["error"] = f"kernel db unreadable: {exc}"
        return out
    try:
        tables = {r[0] for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "ventures" not in tables:
            out["error"] = "kernel db has no ventures table"
            return out
        row = db.execute(
            "SELECT id FROM ventures WHERE name=?",
            (venture_name,)).fetchone()
        if row is None:
            return out
        vid = row[0]
        out["kernel_venture_id"] = vid
        for table, key in (("tasks", "tasks"),
                           ("tool_receipts", "tool_receipts"),
                           ("pending_items", "pending_items")):
            if table in tables:
                out[key] = db.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE venture_id=?",
                    (vid,)).fetchone()[0]
        oo = {}
        for table in OUTCOME_TABLES:
            if table not in tables:
                continue
            try:
                oo[table] = db.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE venture_id=?",
                    (vid,)).fetchone()[0]
            except sqlite3.Error:
                continue
        if oo:
            out["outcome_orders"] = oo
    except sqlite3.Error as exc:
        out["error"] = f"kernel read failed: {exc}"
    finally:
        db.close()
    return out


def _operate_coverage(counts: dict | None,
                      marketplace: dict | None = None) -> tuple[str, dict]:
    signals: dict[str, Any] = {}
    if marketplace is not None:
        signals["marketplace"] = marketplace
    mkt_linked = (marketplace or {}).get("venture_linked") or 0
    if counts is None:
        if mkt_linked:
            return "marketplace_records_present", signals
        return "no_kernel_view", signals
    if counts.get("error"):
        signals["kernel"] = {"error": counts["error"]}
        if mkt_linked:
            return "marketplace_records_present", signals
        return "no_kernel_view", signals
    if counts.get("kernel_venture_id") is None:
        signals["kernel"] = counts
        if mkt_linked:
            return "marketplace_records_present", signals
        return "venture_not_in_kernel", signals
    totals = [counts.get(k) for k in
              ("tasks", "tool_receipts", "pending_items")]
    totals = [t for t in totals if isinstance(t, int)]
    oo_hit = any(v > 0 for v in
                 (counts.get("outcome_orders") or {}).values())
    signals["kernel"] = counts
    if any(t > 0 for t in totals) or oo_hit or mkt_linked:
        return "kernel_records_present", signals
    return "no_operate_records", signals


def project(view: ledger_read.LedgerView, *,
            kernel_counts: dict | None = None,
            marketplace: dict | None = None,
            registry_specs: list | None = None,
            contract: Mapping[str, Any] | None = None,
            contract_errors: list | None = None) -> dict:
    """Project one loaded ledger onto the five lifecycle stages."""
    contract = contract or {}
    contract_errors = contract_errors or []
    stages: dict[str, dict] = {}
    for sid in STAGES:
        meta = contract.get(sid) or {}
        if sid == "operate":
            coverage, signals = _operate_coverage(kernel_counts,
                                                  marketplace)
        else:
            kinds = STAGE_KINDS[sid]
            records = [e for e in view.events
                       if e.get("kind") in kinds]
            if sid == "discover":
                signals = _evidence_split(view)
            elif sid == "create":
                signals = {
                    "genesis_present": bool(view.venture),
                    "artifacts": _count_kind(view.events, "artifact"),
                    "artifact_reviews": _count_kind(
                        view.events, "artifact_review"),
                }
            elif sid == "validate":
                signals = _validate_signals(view, registry_specs)
            else:
                signals = _manage_signals(view)
                if kernel_counts:
                    oo = kernel_counts.get("outcome_orders") or {}
                    km = {t: oo[t] for t in MANAGE_KERNEL_TABLES
                          if t in oo}
                    if km:
                        signals["kernel_management"] = km
            signals["signal_records"] = len(records)
            manage_hit = sid == "manage" and any(
                v > 0 for v in
                (signals.get("kernel_management") or {}).values())
            coverage = ("records_unverified"
                        if records and not view.ok else
                        "records_present"
                        if records or manage_hit else "no_records")
        stages[sid] = {
            "coverage": coverage,
            "signals": signals,
            "exit_gate": meta.get("exit_gate"),
            "known_limits": meta.get("known_limits") or [],
        }

    present = {sid for sid in STAGES
               if stages[sid]["coverage"] in
               ("records_present", "kernel_records_present",
                "marketplace_records_present")}
    position = (STAGES[max(i for i, s in enumerate(STAGES)
                          if s in present)] if present else None)
    skipped = [s for s in STAGES[:STAGES.index(position)]
               if stages[s]["coverage"] in
               ("no_records", "no_operate_records", "venture_not_in_kernel",
                "records_unverified")
               ] if position else []
    pos = position or "pre_lifecycle"
    if not view.ok:
        next_step = ("repair venture ledger chain/semantics before "
                     "trusting lifecycle position")
    elif pos == "pre_lifecycle":
        next_step = ("record sourced evidence to enter the discover stage")
    elif skipped:
        next_step = ("fill skipped stage(s) before " + pos + ": " +
                     ", ".join(skipped))
    else:
        gate = stages[pos].get("exit_gate") or "see contract"
        next_step = f"{pos} exit gate (operator-verified): {gate}"
    return {
        "protocol": PROTOCOL,
        "venture_id": view.venture_id,
        "business_type": view.business_type,
        "ok": view.ok,
        "chain_ok": view.chain["ok"],
        "semantic_ok": view.semantic_verified,
        "verification_error": view.verification_error,
        "trusted": view.ok,
        "chain_checked": view.chain.get("checked"),
        "contract_bound": not contract_errors,
        "contract_errors": contract_errors,
        "position": pos,
        "skipped_stages": skipped,
        "next_step": next_step,
        "stages": stages,
        "exit_gates_verified": False,
        "mutates": False,
        "authorizes": False,
        "warnings": view.warnings,
    }


def _registry_specs(ventures_dir: str, venture_id: str) -> list | None:
    from ops.metrics import load_registry
    path = Path(ventures_dir) / f"{venture_id}-metrics.json"
    return load_registry(str(path)) if path.exists() else None


def project_venture(ventures_dir: str, venture_id: str, *,
                    kernel_db: str | None = None,
                    marketplace_dir: str | None = None,
                    contract_path: str | Path | None = None) -> dict:
    view = ledger_read.load_venture(ventures_dir, venture_id)
    meta, errors = _load_contract(contract_path)
    counts = (kernel_operate_counts(kernel_db, venture_id)
              if kernel_db else None)
    mkt = (marketplace_counts(marketplace_dir, venture_id)
           if marketplace_dir else None)
    specs = _registry_specs(ventures_dir, venture_id)
    return project(view, kernel_counts=counts, marketplace=mkt,
                   registry_specs=specs,
                   contract=meta, contract_errors=errors)


def summarize(ventures_dir: str, *,
              kernel_db: str | None = None,
              marketplace_dir: str | None = None,
              contract_path: str | Path | None = None) -> dict:
    """All ledgers in a ventures dir -> one row per venture."""
    meta, errors = _load_contract(contract_path)
    rows = []
    for vid in ledger_read.list_ventures(ventures_dir):
        view = ledger_read.load_venture(ventures_dir, vid)
        counts = (kernel_operate_counts(kernel_db, vid)
                  if kernel_db else None)
        mkt = (marketplace_counts(marketplace_dir, vid)
               if marketplace_dir else None)
        doc = project(view, kernel_counts=counts, marketplace=mkt,
                      registry_specs=_registry_specs(ventures_dir, vid),
                      contract=meta, contract_errors=errors)
        rows.append({
            "venture_id": vid,
            "business_type": doc["business_type"],
            "ok": doc["ok"],
            "chain_ok": doc["chain_ok"],
            "semantic_ok": doc["semantic_ok"],
            "position": doc["position"],
            "next_step": doc["next_step"],
            "skipped_stages": doc["skipped_stages"],
            "coverage": {s: doc["stages"][s]["coverage"] for s in STAGES},
        })
    return {
        "protocol": PROTOCOL,
        "ventures_dir": ventures_dir,
        "kernel_db": kernel_db,
        "marketplace_dir": marketplace_dir,
        "contract_bound": not errors,
        "contract_errors": errors,
        "ventures": rows,
        "mutates": False,
        "authorizes": False,
        "exit_gates_verified": False,
    }
