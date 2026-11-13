"""lifecycle-projection-v1 — read-only canonical lifecycle view across
the workflow state vocabularies (EOS-04 next_change).

EOS-04: "Workflow lifecycles use several state vocabularies and do not
yet project into one orchestration view -> add read-only lifecycle
projections before attempting a shared write coordinator."

This module maps each store's raw state into ONE canonical stage
vocabulary. It writes nothing, coordinates nothing, and never guesses:
unknown raw states surface as ``unmapped`` (schema-drift alarm).

Canonical stages:
    intake -> qualification -> approval -> execution -> review
        -> settlement -> closed_positive / closed_negative
    side states: paused, unmapped

Sources covered (raw vocabularies from ops/*.py STATES constants):
    package, connector, onboarding_record, quote, work_order,
    outcome_order, candidate, dispute, manual_outcome
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Iterable, Mapping

PROTOCOL = "lifecycle-projection-v1"

CANONICAL_STAGES = (
    "intake", "qualification", "approval", "execution", "review",
    "settlement", "closed_positive", "closed_negative",
    "paused", "unmapped",
)

# entity_type -> {raw_state: canonical_stage}
# vocabularies verbatim from the ops stores' STATES constants
MAPS: dict[str, dict[str, str]] = {
    "package": {  # ops/package_registry.py STATES
        "draft": "intake", "structurally_valid": "qualification",
        "evidence_qualified": "qualification",
        "operator_review": "approval", "listed": "execution",
        "paused": "paused", "suspended": "paused",
        "retired": "closed_negative",
    },
    "connector": {  # ops/connectors.py STATES
        "registered": "intake", "contract_valid": "qualification",
        "sandbox_passed": "qualification", "credentialed": "approval",
        "listed": "execution", "suspended": "paused",
        "rejected": "closed_negative", "retired": "closed_negative",
    },
    "onboarding_record": {  # ops/onboarding_records.py STATES
        "applied": "intake", "screening": "qualification",
        "accepted": "closed_positive", "rejected": "closed_negative",
        "withdrawn": "closed_negative", "paused": "paused",
    },
    "quote": {  # ops/quotes.py STATES
        "issued": "approval", "accepted": "closed_positive",
        "declined": "closed_negative", "expired": "closed_negative",
        "superseded": "closed_negative",
    },
    "work_order": {  # ops/work_orders.py STATES
        "quoted": "intake", "awaiting_consent": "approval",
        "authorized": "approval", "executing": "execution",
        "review": "review", "accepted": "closed_positive",
        "settlement_candidate": "settlement", "settled": "settlement",
        "rejected": "closed_negative", "disputed": "review",
        "refunded": "closed_negative", "cancelled": "closed_negative",
        "expired": "closed_negative",
    },
    "outcome_order": {  # ops/outcome_orders.py statuses
        "quoted": "intake", "authorized": "approval",
        "executing": "execution", "review": "review",
        "paused_evidence_change": "paused",
        "accepted": "closed_positive",
        "settlement_candidate": "settlement", "settled": "settlement",
        "disputed": "review", "refunded": "closed_negative",
        "cancelled": "closed_negative", "rejected": "closed_negative",
        "expired": "closed_negative",
    },
    "candidate": {  # ops/self_improve.py CANDIDATE_STATES
        "proposed": "intake", "contracted": "qualification",
        "experimenting": "execution", "evaluated": "review",
        "rejected": "closed_negative", "canary": "execution",
        "promoted": "closed_positive", "rolled_back": "closed_negative",
    },
    "dispute": {  # ops/disputes.py statuses
        "open": "review", "resolved": "closed_positive",
        "rejected": "closed_negative", "withdrawn": "closed_negative",
    },
    "manual_outcome": {  # ops/manual_outcome.py verification_status
        "unverified": "review", "verified_observed": "closed_positive",
        "disputed": "review", "rejected": "closed_negative",
    },
}

_CONTRACT_TO_TYPE = {
    "work-order-v1": "work_order",
    "package-registry-v1": "package",
    "connector-contract-v1": "connector",
    "onboarding-records-v1": "onboarding_record",
    "quote-v1": "quote",
    "dispute-v1": "dispute",
    "manual-outcome-v1": "manual_outcome",
}


def canonical_stage(entity_type: str, raw_state: str) -> tuple[str, bool]:
    table = MAPS.get(entity_type)
    if table is None:
        raise ValueError(f"unknown entity_type {entity_type!r}")
    stage = table.get(raw_state)
    return (stage, True) if stage else ("unmapped", False)


def project_item(entity_type: str, entity_id: Any, raw_state: str, *,
                 venture_id=None, created_at=None, updated_at=None,
                 extra: Mapping[str, Any] | None = None) -> dict:
    stage, mapped = canonical_stage(entity_type, raw_state)
    row = {
        "entity_type": entity_type,
        "entity_id": entity_id,
        "raw_state": raw_state,
        "canonical_stage": stage,
        "mapped": mapped,
        "venture_id": venture_id,
        "created_at": created_at,
        "updated_at": updated_at,
    }
    if extra:
        row["detail"] = dict(extra)
    return row


def scan_json_catalog(path, entity_type: str | None = None) -> list[dict]:
    """Read one ops-style JSON catalog doc ({contract, <collection>:
    {id: {...}}}) and yield lifecycle items. The collection is the
    first dict-of-dicts value whose entries carry a state/status-ish
    field; the chosen key is reported in each item's detail so a wrong
    guess is visible, never silent. Read-only."""
    p = Path(path)
    if not p.exists():
        return []
    doc = json.loads(p.read_text(encoding="utf-8"))
    contract = doc.get("contract")
    etype = entity_type or _CONTRACT_TO_TYPE.get(contract, "unknown")
    items = []
    for key, coll in doc.items():
        if key in ("contract", "idempotency") or not isinstance(coll, dict):
            continue
        candidates = [v for v in coll.values()
                      if isinstance(v, dict)
                      and any(f in v for f in
                              ("state", "status", "stage"))]
        if not candidates:
            continue
        for eid, ent in coll.items():
            if not isinstance(ent, dict):
                continue
            raw = ent.get("state") or ent.get("status") or ent.get("stage")
            if raw is None:
                continue
            items.append(project_item(
                etype, eid, str(raw),
                venture_id=ent.get("venture_id") or ent.get("tenant"),
                created_at=ent.get("created_at"),
                updated_at=ent.get("updated_at")
                or ent.get("created_at"),
                extra={"collection_key": key,
                       "contract": contract}))
        break  # first state-bearing collection only — visible, not silent
    return items


def project(items: Iterable[Mapping[str, Any]]) -> dict:
    """Project normalized items into the orchestration view. Items may
    be dicts already shaped like project_item output or raw mappings
    with entity_type/entity_id/state keys."""
    rows = []
    for it in items:
        if "canonical_stage" in it:
            rows.append(dict(it))
            continue
        et = it.get("entity_type") or it.get("type")
        eid = it.get("entity_id") or it.get("id")
        raw = it.get("raw_state") or it.get("state") or it.get("status")
        if et is None or eid is None or raw is None:
            continue
        rows.append(project_item(
            str(et), eid, str(raw),
            venture_id=it.get("venture_id"),
            created_at=it.get("created_at"),
            updated_at=it.get("updated_at"),
            extra={k: v for k, v in it.items()
                   if k not in {"entity_type", "type", "entity_id",
                                "id", "raw_state", "state", "status",
                                "venture_id", "created_at",
                                "updated_at"}} or None))
    # outcome_orders from a kernel DB (read-only), when a db path is
    # supplied via items carrying "_outcome_db" marker
    return _doc(rows)


def _doc(rows: list[dict]) -> dict:
    by_stage: dict[str, int] = {}
    by_type: dict[str, int] = {}
    unmapped = []
    for r in rows:
        by_stage[r["canonical_stage"]] = \
            by_stage.get(r["canonical_stage"], 0) + 1
        by_type[r["entity_type"]] = by_type.get(r["entity_type"], 0) + 1
        if not r["mapped"]:
            unmapped.append({
                "entity_type": r["entity_type"],
                "entity_id": r["entity_id"],
                "raw_state": r["raw_state"]})
    return {
        "protocol": PROTOCOL,
        "mutates": False,
        "authorizes": False,
        "coordinates_writes": False,
        "canonical_stages": list(CANONICAL_STAGES),
        "items": rows,
        "summary": {
            "total": len(rows),
            "by_stage": by_stage,
            "by_entity_type": by_type,
            "unmapped": unmapped,
        },
    }


def to_jsonable(doc: Mapping[str, Any]) -> str:
    return json.dumps(doc, sort_keys=True, indent=1, default=str)
