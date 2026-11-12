"""observation-adapter-v1 — non-destructive PerceptionFabric ->
observation-v1 projection (CG-02 next_change, docs/38).

PerceptionFabric's observations table is narrower than the
observation-v1 contract (docs/38 §Interface contracts): it has no
subject, currency, period, correction-linkage or ownership column.
This adapter projects each stored row into an observation-v1 record,
marking absent fields with explicit unknown states — it never invents
subject, currency, period, correction history or ownership.

Read-only: observations are read through a SQLite ``mode=ro`` URI;
PerceptionFabric is never constructed here because its __init__ runs
schema DDL. Source reliability is joined from the ``sources`` table.
An optional ``subject_resolver(kind, source) -> str`` may supply the
subject from an authoritative mapping; without it subject stays
``unknown`` — the honest default.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Callable, Mapping

ADAPTER = "observation-adapter-v1"
CONTRACT = "observation-v1"

# Contract fields with NO upstream column in ops/perception.py SCHEMA.
# Exposed verbatim so consumers see the gap instead of inferring it.
SOURCE_GAPS = (
    "subject",        # observations has kind+source, no entity/venture
    "currency",       # units is free text; no ISO currency field
    "period",         # no reporting-period column
    "corrections",    # flagged marks duplicates/copies, not supersession
    "ownership",      # provenance is free text; no owner/access column
)

_UNKNOWN = {"state": "unknown", "value": None}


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
        "subject": ({"state": "provided", "value": subject}
                    if subject else _unknown(
                        "no subject column upstream; pass "
        "subject_resolver or mark unknown")),
        "value_state": value_state,
        "value": float(value) if value is not None else None,
        "units": ({"state": "provided", "value": row.get("units")}
                  if row.get("units") else
                  _unknown("units column empty")),
        "currency": _unknown("no currency column upstream; units is "
                             "free text and is not parsed"),
        "period": _unknown("no reporting-period column upstream"),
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
        "corrections": _unknown("store tracks flags, not supersession; "
                                "no correction linkage exists"),
        "ownership": _unknown("no owner/access column; provenance text "
                              "preserved verbatim below"),
        "provenance": row.get("provenance"),
    }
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
                       if subject_resolver else None)
            records.append(adapt_row(
                row,
                source_reliability=reliability.get(row.get("source")),
                subject=subject))
        return _doc(records, "ok")
    finally:
        con.close()


def _doc(records: list[dict], status: str) -> dict:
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
        "source_gaps": list(SOURCE_GAPS),
        "record_count": len(records),
        "counts": counts,
        "records": records,
    }


def to_jsonable(doc: Mapping[str, Any]) -> str:
    return json.dumps(doc, sort_keys=True, indent=1, default=str)
