"""observation-adapter-v1 — non-destructive PerceptionFabric ->
observation-v1 projection (CG-02 next_change, docs/38).

Current stores can supply context. Older rows and absent fields remain
explicitly unknown. Ownership and correction metadata are caller-supplied
and do not establish access rights or verify supersession.

Read-only: observations are read through a SQLite ``mode=ro`` URI;
PerceptionFabric is never constructed here because its __init__ runs
schema DDL. Source reliability is joined from the ``sources`` table.
An optional ``subject_resolver(kind, source) -> str`` may supply the
subject when the stored row omits it.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Callable, Mapping

ADAPTER = "observation-adapter-v1"
CONTRACT = "observation-v1"

CONTEXT_COLUMNS = {
    "subject": "subject",
    "currency": "currency",
    "period": "period",
    "corrections": "corrects_id",
    "ownership": "owner_id",
}
SOURCE_GAPS = tuple(CONTEXT_COLUMNS)


def _unknown(reason: str) -> dict:
    return {"state": "unknown", "value": None, "reason": reason}


def adapt_row(row: Mapping[str, Any], *,
              source_reliability: float | None = None,
              subject: str | None = None) -> dict:
    """One observations-table row -> one observation-v1 record.

    ``row`` keys follow ops/perception.py: id, source, kind, value,
    ts_event, ts_arrival, latency_ms, quality, noise, missingness,
    provenance, flagged, created_at, event_id, origin_id, units.
    """
    value = row.get("value")
    value_state = "observed" if value is not None else "unknown"
    flags = [f for f in str(row.get("flagged") or "").split(",") if f]
    rec = {
        "contract": CONTRACT,
        "observation_id": f"pf-obs:{row.get('id')}",
        "adapter": ADAPTER,
        "metric_kind": row.get("kind"),
        "value_state": value_state,
        "value": float(value) if value is not None else None,
        "units": ({"state": "provided", "value": row.get("units")}
                  if row.get("units") else
                  _unknown("units column empty")),
        "event_time": row.get("ts_event"),
        "arrival_time": row.get("ts_arrival"),
        "recorded_at": row.get("created_at"),
        "latency_ms": row.get("latency_ms"),
        "source": {
            "name": row.get("source"),
            "reliability": source_reliability,
        },
        "quality": {
            "value": row.get("quality"),
            "noise": row.get("noise"),
            "missingness": row.get("missingness"),
        },
        "flags": flags,
        "lineage": {
            "event_id": row.get("event_id"),
            "origin_id": row.get("origin_id"),
            "copied_evidence": "copied_evidence" in flags,
        },
        "provenance": row.get("provenance"),
    }
    for field, column in CONTEXT_COLUMNS.items():
        context = row.get(column)
        if field == "subject" and not context:
            context = subject
        rec[field] = ({"state": "provided", "value": context}
                      if context else _unknown(f"{column} unavailable"))
    return rec


def project_observations(db_path,
                         subject_resolver: Callable[[str, str], str]
                         | None = None) -> dict:
    """Project every observations row in a kernel-style SQLite DB into
    observation-v1 records. Read-only (mode=ro URI); missing
    observations/sources tables yield zero records, not an error."""
    path = Path(db_path)
    if not path.exists():
        return _doc([], "db_missing")
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "observations" not in tables:
            return _doc([], "table_missing")
        reliability = {}
        if "sources" in tables:
            for r in con.execute("SELECT name, reliability"
                                 " FROM sources"):
                reliability[r["name"]] = r["reliability"]
        records = []
        for r in con.execute(
                "SELECT * FROM observations ORDER BY id"):
            row = dict(r)
            subject = (subject_resolver(row.get("kind") or "",
                                        row.get("source") or "")
                       if subject_resolver and not row.get("subject") else None)
            records.append(adapt_row(
                row,
                source_reliability=reliability.get(row.get("source")),
                subject=subject))
        return _doc(records, "ok", [
            field for field in SOURCE_GAPS
            if any(rec[field]["state"] == "unknown" for rec in records)
        ])
    finally:
        con.close()


def _doc(records: list[dict], status: str,
         source_gaps: list[str] | None = None) -> dict:
    counts = {"observed": 0, "unknown_value": 0,
              "provided_subject": 0}
    for rec in records:
        counts["observed" if rec["value_state"] == "observed"
               else "unknown_value"] += 1
        if rec["subject"]["state"] == "provided":
            counts["provided_subject"] += 1
    return {
        "adapter": ADAPTER,
        "contract": CONTRACT,
        "status": status,
        "mutates": False,
        "authorizes": False,
        "source_gaps": list(SOURCE_GAPS) if source_gaps is None else source_gaps,
        "record_count": len(records),
        "counts": counts,
        "records": records,
    }


def to_jsonable(doc: Mapping[str, Any]) -> str:
    return json.dumps(doc, sort_keys=True, indent=1, default=str)
