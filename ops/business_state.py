"""Canonical business-state snapshots — closes the `business_state`
ownership gap in ops/canonical_ownership.py.

Design: the projection (`ops.venture_lifecycle.project_venture`) stays
derived and non-authoritative; what was missing is a canonical,
versioned record of that projection. This module is the single write
path: it projects, then stores the snapshot as a kernel artifact whose
locator `business_state:<venture_id>:v<N>` makes versioning explicit and
auditable. Source stores (JSONL ledgers, kernel tables) are never
overwritten — the snapshot records the input fingerprints it was
derived from, so a verifier can recompute and compare.

Writes through `kernel.store_artifact` so the artifact lands inside the
kernel's own artifact+event transaction.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time

from .kernel import Operator
from . import venture_lifecycle

SOURCE_ID = "business_state"
LOCATOR_PREFIX = "business_state:"


def _locator(venture_id: str, version: int) -> str:
    return f"{LOCATOR_PREFIX}{venture_id}:v{version}"


def latest_version(con: sqlite3.Connection, kernel_venture_id: int,
                   venture_id: str) -> int:
    """Highest stored snapshot version for this venture (0 = none)."""
    prefix = f"{LOCATOR_PREFIX}{venture_id}:v"
    rows = con.execute(
        "SELECT locator FROM artifacts WHERE venture_id=? AND "
        "locator LIKE ?", (kernel_venture_id, prefix + "%")).fetchall()
    best = 0
    for (loc,) in rows:
        try:
            best = max(best, int(loc.rsplit("v", 1)[1]))
        except (ValueError, IndexError):
            continue
    return best


def materialize(kernel: Operator, ventures_dir: str, venture_id: str, *,
                kernel_db: str | None = None,
                marketplace_dir: str | None = None,
                agent_id: str | None = None) -> dict:
    """Project the venture's business state and store it as the next
    canonical versioned snapshot. Returns the stored record metadata."""
    snapshot = venture_lifecycle.project_venture(
        ventures_dir, venture_id, kernel_db=kernel_db,
        marketplace_dir=marketplace_dir)
    row = kernel.db.execute(
        "SELECT id FROM ventures WHERE name=?", (venture_id,)).fetchone()
    if row is None:
        raise ValueError(f"venture {venture_id} is not registered in "
                         "the kernel — register it before materializing "
                         "a canonical business-state snapshot")
    vid = row["id"]
    version = latest_version(kernel.db, vid, venture_id) + 1
    record = {
        "venture_id": venture_id,
        "version": version,
        "materialized_at": time.time(),
        "snapshot": snapshot,
        "input_fingerprints": {
            "projection_sha256": hashlib.sha256(
                json.dumps(snapshot, sort_keys=True, default=str)
                .encode()).hexdigest(),
            "chain_ok": snapshot.get("chain_ok"),
            "kernel_db": kernel_db,
        },
    }
    aid = kernel.store_artifact(
        vid, source_id=SOURCE_ID, locator=_locator(venture_id, version),
        excerpt=json.dumps(record, sort_keys=True, default=str),
        agent_id=agent_id)
    return {"venture_id": venture_id, "version": version,
            "artifact_id": aid, "locator": _locator(venture_id, version),
            "position": snapshot.get("position")}


def load_latest(kernel: Operator, venture_id: str) -> dict | None:
    """Read the newest canonical snapshot; None if never materialized."""
    row = kernel.db.execute(
        "SELECT id FROM ventures WHERE name=?", (venture_id,)).fetchone()
    if row is None:
        return None
    prefix = f"{LOCATOR_PREFIX}{venture_id}:v%"
    rows = kernel.db.execute(
        "SELECT locator, excerpt FROM artifacts WHERE venture_id=? AND "
        "locator LIKE ? ORDER BY id", (row["id"], prefix)).fetchall()
    best, best_v = None, 0
    for loc, content in rows:
        try:
            v = int(loc.rsplit("v", 1)[1])
        except (ValueError, IndexError):
            continue
        if v > best_v:
            best_v, best = v, content
    return json.loads(best) if best else None
