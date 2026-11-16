"""Frozen-shim tests for ops/composition_schema.

The module has no live importers, but frozen evaluation manifests pin its
bytes (evaluation/next-four-v1/frozen/release.json), so its union-schema
semantics must keep working verbatim: column union, lossless NOT NULL
relaxation and record-family backfill.
"""
from __future__ import annotations

import sqlite3

import pytest

from ops.composition_schema import (COLUMNS, PATTERN_COLUMNS,
                                    ensure_attack_schema, ensure_pattern_schema)


class _Op:
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row


def _cols(op, table):
    return {r["name"] for r in op.db.execute(f"PRAGMA table_info({table})")}


def _notnull(op, table):
    return {r["name"] for r in op.db.execute(f"PRAGMA table_info({table})")
            if r["notnull"]}


def test_attack_schema_fresh_db_creates_union_columns():
    op = _Op()
    ensure_attack_schema(op)
    assert _cols(op, "attacks") == {"id"} | set(COLUMNS)
    # every record-family column accepts NULL — each family leaves the
    # other's empty by design
    assert _notnull(op, "attacks") == set()


def test_attack_schema_lossless_notnull_relaxation():
    op = _Op()
    # legacy research-style table: hypothesis_id NOT NULL breaks adversary
    # inserts until the lossless rebuild relaxes it
    op.db.execute("CREATE TABLE attacks(id INTEGER PRIMARY KEY, "
                  "hypothesis_id INTEGER NOT NULL)")
    op.db.execute("INSERT INTO attacks(hypothesis_id) VALUES (7)")
    ensure_attack_schema(op)
    rows = op.db.execute("SELECT id, hypothesis_id FROM attacks").fetchall()
    assert [(r["id"], r["hypothesis_id"]) for r in rows] == [(1, 7)]
    assert _cols(op, "attacks") == {"id"} | set(COLUMNS)
    # adversary-style insert with no hypothesis_id now works
    op.db.execute("INSERT INTO attacks(adversary_id, target) VALUES (1, 'x')")


def test_pattern_schema_creates_columns_and_backfills_family():
    op = _Op()
    ensure_pattern_schema(op)
    assert _cols(op, "winning_patterns") == {"id"} | set(PATTERN_COLUMNS)

    # legacy revenue row: kind set, pattern_type NULL, outcome_metric a name
    op.db.execute("INSERT INTO winning_patterns(kind, outcome_metric) "
                  "VALUES ('refund', 'rate')")
    # legacy venture row: pattern_type set, kind NULL, numeric outcome_metric
    op.db.execute("INSERT INTO winning_patterns(pattern_type, outcome_metric) "
                  "VALUES ('pivot', 0.5)")
    ensure_pattern_schema(op)
    fams = {(r["kind"], r["pattern_type"]): (r["record_family"],
            r["metric_name"], r["metric_value"])
            for r in op.db.execute("SELECT * FROM winning_patterns")}
    assert fams[("refund", None)] == ("revenue", "rate", None)
    assert fams[(None, "pivot")] == ("venture", None, 0.5)


def test_ensure_schema_is_idempotent():
    op = _Op()
    ensure_attack_schema(op)
    ensure_pattern_schema(op)
    ensure_attack_schema(op)
    ensure_pattern_schema(op)
    assert _cols(op, "attacks") == {"id"} | set(COLUMNS)
    assert _cols(op, "winning_patterns") == {"id"} | set(PATTERN_COLUMNS)
