"""Explicit read-only source-state readers for business-state contract v1.

These readers resolve selected authoritative kernel-SQLite and venture-JSONL
records for freshness/correction checks. They never write, migrate, backfill,
repair, or reinterpret source records. Unsupported stores and record kinds fail
closed instead of being treated as active evidence.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import quote

from aean.memory import VentureWorkspace

PROTOCOL = "business-state-source-reader-v1"
_ZERO_HASH = "sha256:" + "0" * 64


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


def _prefixed_hash(value: Any) -> str:
    return "sha256:" + hashlib.sha256(
        _canonical_json(value).encode("utf-8")).hexdigest()


def _jsonable(value: Any) -> Any:
    if isinstance(value, bytes):
        return {"bytes_hex": value.hex()}
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _row_dict(row: sqlite3.Row) -> dict:
    return {key: _jsonable(row[key]) for key in row.keys()}


def _row_tip(row: sqlite3.Row | Mapping[str, Any]) -> str:
    value = _row_dict(row) if isinstance(row, sqlite3.Row) else dict(row)
    return _prefixed_hash(value)


_KERNEL_ROW_SOURCES = {
    "financial_account": ("financial_accounts", "account_id"),
    "financial_accounts": ("financial_accounts", "account_id"),
    "financial_journal_entry": ("financial_journal_entries", "entry_id"),
    "financial_journal_entries": ("financial_journal_entries", "entry_id"),
    "financial_provider_record": ("financial_provider_records", "provider_record_id"),
    "financial_provider_records": ("financial_provider_records", "provider_record_id"),
    "financial_reconciliation": ("financial_reconciliations", "reconciliation_id"),
    "financial_reconciliations": ("financial_reconciliations", "reconciliation_id"),
    "kernel_venture_row": ("ventures", "id"),
    "kernel_ventures_row": ("ventures", "id"),
    "commercial_case": ("commercial_cases", "id"),
    "commercial_event": ("commercial_events", "id"),
    "kernel_report": ("reports", "id"),
}
_JOURNAL_LINE_KINDS = {"financial_journal_line", "financial_journal_lines"}
_JSONL_EVENT_KINDS = {
    "venture_evidence_event": "evidence",
    "venture_proposal_event": "proposal",
    "venture_review_event": "review",
    "venture_result_event": "result",
    "venture_outcomes_event": "outcomes",
    "venture_artifact_event": "artifact",
    "venture_correction_event": "correction",
}


def reader_coverage() -> dict:
    """Declared resolver coverage; absence from this map means fail closed."""
    return {
        "protocol": PROTOCOL,
        "sqlite:kernel": sorted(
            list(_KERNEL_ROW_SOURCES) + sorted(_JOURNAL_LINE_KINDS)),
        "artifact:kernel": ["kernel_artifact"],
        "jsonl:venture": sorted(_JSONL_EVENT_KINDS),
        "json:catalog": [],
        "private:scoped": [],
        "notes": [
            "coverage means the record can be resolved and fingerprinted; it does not make that record semantically authoritative for every variable",
            "unsupported logical record kinds fail closed rather than being assumed active",
        ],
    }


class RealSourceStateReader:
    """Resolve real source tips through read-only kernel SQLite and JSONL access.

    ``venture_ledgers`` is an explicit mapping from venture slug to ledger path.
    The reader deliberately does not scan directories or infer which ledger is
    authoritative for a venture.
    """

    def __init__(self, kernel_db: str | Path | None = None, *,
                 venture_ledgers: Mapping[str, str | Path] | None = None):
        self.kernel_db = None if kernel_db is None else Path(kernel_db)
        self.venture_ledgers = {
            str(key): Path(value) for key, value in (venture_ledgers or {}).items()}
        self._db = None

    def close(self) -> None:
        if self._db is not None:
            self._db.close()
            self._db = None

    def __enter__(self):
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    @property
    def db(self) -> sqlite3.Connection:
        if self.kernel_db is None:
            raise ValueError("kernel database path is required for sqlite sources")
        if not self.kernel_db.exists():
            raise ValueError("kernel database does not exist")
        if self._db is None:
            posix = self.kernel_db.resolve().as_posix()
            uri = "file:" + quote(posix, safe="/:") + "?mode=ro"
            self._db = sqlite3.connect(uri, uri=True)
            self._db.row_factory = sqlite3.Row
        return self._db

    def read(self, source_ref: Mapping[str, Any]) -> dict:
        """Return ``{"status", "tip"}`` or raise a fail-closed reader error."""
        if not isinstance(source_ref, Mapping):
            raise ValueError("source reference must be an object")
        store = source_ref.get("store")
        kind = source_ref.get("record_kind")
        locator = source_ref.get("record_locator")
        scope = source_ref.get("venture_scope")
        if not all(isinstance(value, str) and value
                   for value in (store, kind, locator, scope)):
            raise ValueError("source reference lacks store/kind/locator/scope")
        if store == "sqlite:kernel":
            return self._read_kernel_row(kind, locator, scope)
        if store == "artifact:kernel":
            if kind != "kernel_artifact":
                raise ValueError("unsupported kernel artifact record kind: " + kind)
            return self._read_table_row(
                "artifacts", "id", locator, scope,
                prefixes=("kernel_artifact:", "artifact:"))
        if store == "jsonl:venture":
            return self._read_venture_event(kind, locator, scope)
        raise ValueError("unsupported source store for real reader: " + store)

    def make_source_ref(self, *, store: str, record_kind: str,
                        record_locator: str, venture_scope: str,
                        data_basis: str, observed_at: str, known_at: str,
                        independence_token: str) -> dict:
        """Build a correctly fingerprinted source ref without writing anything."""
        ref = {
            "store": store,
            "record_kind": record_kind,
            "record_locator": record_locator,
            "venture_scope": venture_scope,
            "data_basis": data_basis,
            "content_hash": _ZERO_HASH,
            "observed_at": observed_at,
            "known_at": known_at,
            "independence_token": independence_token,
        }
        state = self.read(ref)
        if state.get("status") != "active" or not state.get("tip"):
            raise ValueError("source is not active and cannot authorize a new ref")
        ref["content_hash"] = state["tip"]
        return ref

    # ------------------------------------------------------------- sqlite

    def _venture(self, venture_scope: str) -> sqlite3.Row:
        rows = self.db.execute(
            "SELECT * FROM ventures WHERE name=?", (venture_scope,)).fetchall()
        if len(rows) != 1:
            raise ValueError("venture scope is missing or ambiguous in kernel")
        return rows[0]

    def _table_exists(self, table: str) -> bool:
        return self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
            (table,)).fetchone() is not None

    @staticmethod
    def _locator_value(locator: str, prefixes: tuple[str, ...]) -> str:
        value = locator
        for prefix in prefixes:
            if value.startswith(prefix):
                value = value[len(prefix):]
                break
        if not value:
            raise ValueError("source locator lacks a record identifier")
        return value

    def _read_kernel_row(self, kind: str, locator: str,
                         venture_scope: str) -> dict:
        if kind in _JOURNAL_LINE_KINDS:
            return self._read_journal_line(locator, venture_scope)
        spec = _KERNEL_ROW_SOURCES.get(kind)
        if spec is None:
            raise ValueError("unsupported kernel source record kind: " + kind)
        table, key = spec
        prefixes = (kind + ":", table + ":", "venture:" if table == "ventures" else kind + ":")
        return self._read_table_row(table, key, locator, venture_scope,
                                    prefixes=prefixes)

    def _read_table_row(self, table: str, key: str, locator: str,
                        venture_scope: str, *,
                        prefixes: tuple[str, ...]) -> dict:
        if not self._table_exists(table):
            raise ValueError("source table is absent: " + table)
        value = self._locator_value(locator, prefixes)
        row = self.db.execute(
            f"SELECT * FROM {table} WHERE {key}=?", (value,)).fetchone()
        if row is None and key == "id":
            try:
                numeric = int(value)
            except ValueError as exc:
                raise ValueError("numeric source id is malformed") from exc
            row = self.db.execute(
                f"SELECT * FROM {table} WHERE {key}=?", (numeric,)).fetchone()
        if row is None:
            raise ValueError("source row is missing")
        venture = self._venture(venture_scope)
        if table == "ventures":
            if int(row["id"]) != int(venture["id"]):
                raise ValueError("source row belongs to a different venture")
        elif "venture_id" in row.keys() and int(row["venture_id"]) != int(venture["id"]):
            raise ValueError("source row belongs to a different venture")
        status = "active"
        if table == "financial_journal_entries":
            reversed_row = self.db.execute(
                "SELECT entry_id FROM financial_journal_entries WHERE reversal_of=?",
                (row["entry_id"],)).fetchone()
            if reversed_row is not None:
                status = "superseded"
        if table == "commercial_cases" and row["state"] == "deleted":
            status = "withdrawn"
        return {"status": status, "tip": _row_tip(row)}

    def _read_journal_line(self, locator: str, venture_scope: str) -> dict:
        if not self._table_exists("financial_journal_lines"):
            raise ValueError("source table is absent: financial_journal_lines")
        value = self._locator_value(
            locator, ("financial_journal_line:", "financial_journal_lines:"))
        parts = value.rsplit(":", 1)
        if len(parts) != 2:
            raise ValueError("journal line locator must be <entry_id>:<line_no>")
        entry_id, line_no_text = parts
        try:
            line_no = int(line_no_text)
        except ValueError as exc:
            raise ValueError("journal line number is malformed") from exc
        venture = self._venture(venture_scope)
        row = self.db.execute(
            "SELECT l.*, e.venture_id AS venture_id FROM financial_journal_lines l "
            "JOIN financial_journal_entries e ON e.entry_id=l.entry_id "
            "WHERE l.entry_id=? AND l.line_no=?", (entry_id, line_no)).fetchone()
        if row is None:
            raise ValueError("source journal line is missing")
        if int(row["venture_id"]) != int(venture["id"]):
            raise ValueError("source row belongs to a different venture")
        reversal = self.db.execute(
            "SELECT entry_id FROM financial_journal_entries WHERE reversal_of=?",
            (entry_id,)).fetchone()
        return {"status": "superseded" if reversal else "active",
                "tip": _row_tip(row)}

    # -------------------------------------------------------------- jsonl

    def _read_venture_event(self, kind: str, locator: str,
                            venture_scope: str) -> dict:
        expected_kind = _JSONL_EVENT_KINDS.get(kind)
        if expected_kind is None:
            raise ValueError("unsupported venture-ledger record kind: " + kind)
        path = self.venture_ledgers.get(venture_scope)
        if path is None:
            raise ValueError("no explicit venture ledger mapping for scope: " + venture_scope)
        if not path.exists():
            raise ValueError("venture ledger does not exist: " + venture_scope)
        events = VentureWorkspace._read_events(str(path))
        VentureWorkspace._verify_events(events)
        needle = locator.rsplit("#", 1)[-1]
        for prefix in ("venture_event:", expected_kind + ":", kind + ":"):
            if needle.startswith(prefix):
                needle = needle[len(prefix):]
                break
        matches = [event for event in events
                   if event.get("hash") == needle or event.get("id") == needle]
        if len(matches) != 1:
            raise ValueError("venture event locator is missing or ambiguous")
        event = matches[0]
        if event.get("kind") != expected_kind:
            raise ValueError("venture event kind does not match the source reference")
        status = "active"
        if expected_kind == "evidence":
            corrected = any(
                row.get("kind") == "correction" and
                row.get("evidence_id") == event.get("id")
                for row in events)
            if corrected:
                status = "corrected"
        return {"status": status, "tip": "sha256:" + event["hash"]}
