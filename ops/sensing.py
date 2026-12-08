"""Sensing layer — continuous observation via a drop directory.

The operator (or any approved producer) drops files into a watched
folder; poll() diffs the filesystem against the last snapshot in the
DB and emits typed SIGNALS: new / changed / removed. Each signal
carries provenance + known_at and lands as a `missing`-class report
draft — it is a gap/anomaly flag, NOT a claim. The operator promotes
signals into research contracts; the engine never auto-opens them.
"""
from __future__ import annotations

import hashlib
import json
import os
import time

SENSING_SCHEMA = """
CREATE TABLE IF NOT EXISTS signals(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
  kind TEXT NOT NULL, source TEXT NOT NULL, detail TEXT,
  content_hash TEXT, known_at REAL NOT NULL,
  status TEXT DEFAULT 'pending', created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sense_state(
  source TEXT PRIMARY KEY, content_hash TEXT NOT NULL,
  size INTEGER, seen_at REAL NOT NULL);
"""


def _hash_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:24]


class Sensor:
    def __init__(self, op, venture_id: int, watch_dir: str,
                 principal_id: str | None = None):
        self.op, self.vid, self.dir = op, venture_id, watch_dir
        self.principal_id = principal_id
        op.db.executescript(SENSING_SCHEMA)
        op.db.commit()
        os.makedirs(watch_dir, exist_ok=True)

    def poll(self) -> list[dict]:
        """Diff the directory against stored state; emit signals for
        new/changed/removed sources. Idempotent per filesystem state."""
        current = {}
        for name in sorted(os.listdir(self.dir)):
            p = os.path.join(self.dir, name)
            if os.path.isfile(p):
                current[name] = (_hash_file(p), os.path.getsize(p))
        known = {r["source"]: (r["content_hash"], r["size"])
                 for r in self.op.db.execute("SELECT * FROM sense_state")}

        signals = []
        for name, (h, size) in current.items():
            prev = known.get(name)
            if prev is None:
                kind, detail = "new_source", f"{name} appeared"
            elif prev[0] != h:
                kind, detail = "source_changed", \
                    f"{name} content changed ({prev[0]} -> {h})"
            else:
                continue
            sid = self._signal(kind, name, detail, h)
            signals.append({"id": sid, "kind": kind, "source": name})
            self.op.db.execute(
                "INSERT OR REPLACE INTO sense_state(source,content_hash,"
                "size,seen_at) VALUES(?,?,?,?)",
                (name, h, size, time.time()))
        for name in set(known) - set(current):
            sid = self._signal("source_removed", name,
                               f"{name} disappeared", None)
            signals.append({"id": sid, "kind": "source_removed",
                            "source": name})
            self.op.db.execute(
                "DELETE FROM sense_state WHERE source=?", (name,))
        self.op.db.commit()
        return signals

    def _signal(self, kind: str, source: str, detail: str,
                ch: str | None) -> int:
        self.op.require_tenant_access(
            self.vid, self.principal_id, "sense:emit", 1)
        cur = self.op.db.execute(
            "INSERT INTO signals(venture_id,kind,source,detail,"
            "content_hash,known_at,created_at) VALUES(?,?,?,?,?,?,?)",
            (self.vid, kind, source, detail, ch, time.time(),
             time.time()))
        return cur.lastrowid

    def pending(self) -> list[dict]:
        self.op.require_tenant_read(
            self.vid, self.principal_id, "signal")
        return [dict(r) for r in self.op.db.execute(
            "SELECT * FROM signals WHERE venture_id=? AND "
            "status='pending' ORDER BY created_at", (self.vid,))]

    def resolve_signal(self, signal_id: int,
                       status: str = "triaged") -> None:
        """Operator triage: signal -> reviewed (promote manually to a
        research contract) or -> noise."""
        if status not in ("triaged", "noise", "promoted"):
            raise ValueError("status must be triaged|noise|promoted")
        self.op.require_tenant_access(
            self.vid, self.principal_id, "sense:resolve", 1)
        owner = self.op.db.execute(
            "SELECT venture_id FROM signals WHERE id=?",
            (signal_id,)).fetchone()
        if owner is None:
            raise ValueError("unknown signal")
        if owner["venture_id"] != self.vid:
            raise PermissionError("signal belongs to another venture")
        self.op.db.execute(
            "UPDATE signals SET status=? WHERE id=? AND status!=?",
            (status, signal_id, status))
        self.op.db.commit()
