"""operator-time-v1 — append-only recording of operator minutes per
venture and activity class.

economic-evidence-v1 found the gap: acquisition/delivery minute inputs
of the economic model had NO measurement feed — owner_minutes exists
only on completed outcomes, nothing records time spent on acquisition
work (coding replies, reviewing approvals, contact research) or
in-flight delivery work. Without this feed, per-customer minute inputs
could never become evidentiary even after customers arrive.

Honesty rules enforced here:
- rows are operator self-reports: basis `reported_by_source`, never
  upgraded silently — a measured timer would be a different basis and
  a different recording path
- append-only: corrections are new rows, never edits
- minutes must be positive and finite; activity classes are a fixed
  vocabulary so aggregation stays meaningful
- recording time authorizes nothing and is not evidence of work quality
"""

from __future__ import annotations

import math
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS operator_time(
  id INTEGER PRIMARY KEY,
  venture_id INTEGER,
  activity_class TEXT NOT NULL,
  minutes REAL NOT NULL,
  basis TEXT NOT NULL,
  note TEXT DEFAULT '',
  recorded_by TEXT NOT NULL,
  created_at REAL NOT NULL);
"""

ACTIVITY_CLASSES = (
    "acquisition",   # outreach, contact research, reply coding, approvals
    "delivery",      # doing the customer-facing work
    "review",        # quality review of deliverables
    "support",       # post-delivery customer support
    "rework",        # fixing defects/disputes
    "operations",    # everything else: admin, tooling, bookkeeping
)

BASIS = "reported_by_source"
MAX_NOTE = 200


def init(op):
    op.db.executescript(SCHEMA)
    op.db.commit()


def record(op, venture_id, activity_class: str, minutes: float,
           *, note: str = "", recorded_by: str = "operator") -> int:
    """Append one self-reported time row inside a kernel event. Returns
    the row id. Raises on invalid input — a bad time row is worse than
    no row."""
    init(op)
    if activity_class not in ACTIVITY_CLASSES:
        raise ValueError(
            f"activity_class must be one of {ACTIVITY_CLASSES}")
    if isinstance(minutes, bool) or not isinstance(minutes, (int, float)) \
            or not math.isfinite(minutes) or minutes <= 0:
        raise ValueError("minutes must be a positive finite number")
    if venture_id is not None and (
            isinstance(venture_id, bool)
            or not isinstance(venture_id, int) or venture_id < 0):
        raise ValueError("venture_id must be a non-negative int or None")
    note = (note or "")[:MAX_NOTE]
    if not recorded_by or not isinstance(recorded_by, str):
        raise ValueError("recorded_by is required")
    with op._tx("operator_time_recorded", "operator_time", None,
                recorded_by, venture_id=venture_id,
                activity_class=activity_class, minutes=minutes):
        cur = op.db.execute(
            "INSERT INTO operator_time(venture_id,activity_class,"
            "minutes,basis,note,recorded_by,created_at) "
            "VALUES(?,?,?,?,?,?,?)",
            (venture_id, activity_class, float(minutes), BASIS,
             note, recorded_by, time.time()))
    return cur.lastrowid


def totals(op, venture_id=None) -> dict:
    """Read-only aggregation: minutes by activity class. Absent table
    reports empty, never invented zeros."""
    tables = {r[0] for r in op.db.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    if "operator_time" not in tables:
        return {"available": False, "by_activity": {}, "total_minutes": 0}
    if venture_id is None:
        rows = op.db.execute(
            "SELECT activity_class, SUM(minutes) m, COUNT(*) n "
            "FROM operator_time GROUP BY activity_class").fetchall()
    else:
        rows = op.db.execute(
            "SELECT activity_class, SUM(minutes) m, COUNT(*) n "
            "FROM operator_time WHERE venture_id=? "
            "GROUP BY activity_class", (venture_id,)).fetchall()
    by = {r[0]: {"minutes": r[1], "entries": r[2]} for r in rows}
    return {"available": True,
            "by_activity": by,
            "total_minutes": sum(v["minutes"] for v in by.values()),
            "basis": BASIS,
            "note": "operator self-reports — not measured time"}
