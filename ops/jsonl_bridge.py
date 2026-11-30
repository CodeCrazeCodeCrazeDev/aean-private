"""Bridge: import a VentureWorkspace JSONL audit log into the kernel DB.

The JSONL file stays the authoritative record -- every imported row
points back to `<file>#<event hash>` via the artifact locator so a
verifier can reach the original material. Imported claims enter as
DRAFT reports only: importing is reconciliation, never verification.

Provenance mapping: an event's own `basis` is preserved when it is a
kernel PROVENANCE value; `operator_input` maps to reported_by_source
(the operator is the source); anything else becomes reported_by_source
with the original basis kept in the artifact excerpt.

Re-running the import on the same file+venture is idempotent: events
whose hash already has an artifact locator are skipped.
"""
from __future__ import annotations

import json
import os
from datetime import datetime

from aean.memory import VentureWorkspace
from .kernel import Operator, PROVENANCE

_BASIS_MAP = {"operator_input": "reported_by_source"}
IMPORT_AGENT = "jsonl-import"


def _ts(value: str | None) -> float | None:
    """ISO date or datetime -> epoch; None stays None."""
    if not value:
        return None
    for fmt in (value, value + "T00:00:00"):
        try:
            return datetime.fromisoformat(fmt).timestamp()
        except ValueError:
            continue
    return None


def _provenance(event: dict) -> str:
    basis = _BASIS_MAP.get(event.get("basis"),
                           event.get("basis", "reported_by_source"))
    return basis if basis in PROVENANCE else "reported_by_source"


def _claim_text(event: dict) -> str:
    for key in ("claim", "hypothesis", "metric", "reason", "summary"):
        if event.get(key):
            return f"{event['kind']}: {event[key]}"
    return f"{event['kind']}: {event.get('id', '')}"


def _excerpt(event: dict) -> str:
    keep = {k: v for k, v in event.items()
            if k not in ("hash", "previous_hash", "created_at")}
    return json.dumps(keep, sort_keys=True, default=str)[:4000]


def _venture_id_for(kernel: Operator, name: str) -> int:
    row = kernel.db.execute(
        "SELECT id FROM ventures WHERE name=?", (name,)).fetchone()
    return row["id"] if row else kernel.create_venture(name)


def import_venture_workspace(kernel: Operator, jsonl_path: str,
                             venture_name: str | None = None) -> dict:
    """Import one workspace log. Returns a reconciliation report."""
    # VentureWorkspace.__init__ verifies the whole hash chain before
    # anything is imported -- a tampered log refuses at this line.
    with open(jsonl_path, encoding="utf-8") as f:
        first = json.loads(f.readline())
    ws = VentureWorkspace(jsonl_path, venture_id=first["venture_id"])
    name = venture_name or ws.venture_id
    vid = _venture_id_for(kernel, name)
    if kernel.agent_role(IMPORT_AGENT) is None:
        kernel.register_agent(IMPORT_AGENT, role="importer")

    loc_prefix = os.path.abspath(jsonl_path) + "#"
    imported = {r["locator"] for r in kernel.db.execute(
        "SELECT locator FROM artifacts WHERE venture_id=? AND "
        "locator LIKE ?", (vid, loc_prefix + "%"))}

    counts, skipped = {}, 0
    for ev in ws.events:
        loc = loc_prefix + ev["hash"]
        if loc in imported:
            skipped += 1
            continue
        kind = ev["kind"]
        # artifact+report land in ONE transaction: a crash between the
        # two can no longer leave a locator that marks the event
        # imported while its report never existed.
        with kernel.batch_tx():
            aid = kernel.store_artifact(
                vid, source_id=ev.get("source_id") or f"jsonl:{kind}",
                locator=loc, excerpt=_excerpt(ev),
                observed_at=_ts(ev.get("observed_at"))
                or _ts(ev.get("created_at")),
                agent_id=IMPORT_AGENT)
            kernel.submit_report(
                vid, IMPORT_AGENT, _claim_text(ev), _provenance(ev),
                confidence=ev.get("confidence", 0.5), evidence=[aid],
                known_at=_ts(ev.get("known_at"))
                or _ts(ev.get("created_at")))
        counts[kind] = counts.get(kind, 0) + 1

    return {"venture_id": vid, "venture": name,
            "imported": counts, "skipped_existing": skipped,
            "total_events": len(ws.events),
            "hash_chain": "verified",
            "reports_status": "draft_only"}


def reconcile(kernel: Operator, jsonl_path: str) -> dict:
    """Post-import check: every jsonl hash has an artifact locator and
    every imported report is still draft (nothing was auto-verified).

    Both checks are scoped to the ledger's own venture: artifacts or
    reports imported under a DIFFERENT kernel venture must not satisfy
    -- or fail -- this venture's reconcile."""
    with open(jsonl_path, encoding="utf-8") as f:
        events = [json.loads(l) for l in f if l.strip()]
    vname = events[0].get("venture_id") if events else None
    vrow = (kernel.db.execute(
        "SELECT id FROM ventures WHERE name=?", (vname,)).fetchone()
        if vname else None)
    vid = vrow["id"] if vrow else None
    loc_prefix = os.path.abspath(jsonl_path) + "#"
    if vid is None:
        have, verified = set(), 0
    else:
        have = {r["locator"] for r in kernel.db.execute(
            "SELECT locator FROM artifacts WHERE venture_id=? AND "
            "locator LIKE ?", (vid, loc_prefix + "%"))}
        verified = kernel.db.execute(
            "SELECT COUNT(*) c FROM reports WHERE agent_id=? AND "
            "venture_id=? AND status!='draft'",
            (IMPORT_AGENT, vid)).fetchone()["c"]
    missing = [e["id"] for e in events
               if loc_prefix + e["hash"] not in have]
    chain = kernel.verify_event_chain()
    return {"events": len(events), "missing_artifacts": missing,
            "auto_verified_reports": verified,
            "event_chain": chain,
            "ok": not missing and verified == 0 and chain["ok"]}
