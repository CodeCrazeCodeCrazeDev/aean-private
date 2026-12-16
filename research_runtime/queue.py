"""SQLite WAL queue with atomic claims, leases, retries and pause control."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
import time
import uuid
from pathlib import Path
from typing import Any

from .contracts import Task


class ResearchQueue:
    def __init__(self, path: str | os.PathLike[str], lease_seconds: int = 120):
        if not 10 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be between 10 and 3600")
        self.path = str(Path(path))
        self.lease_seconds = lease_seconds
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    project TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    payload_json TEXT NOT NULL,
                    input_hash TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('queued','running','succeeded','failed','dead')),
                    attempts INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL,
                    available_at REAL NOT NULL,
                    lease_token TEXT,
                    lease_until REAL,
                    result_json TEXT,
                    error TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS jobs_ready_idx ON jobs(state, available_at, created_at);
                CREATE TABLE IF NOT EXISTS runtime_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                INSERT OR IGNORE INTO runtime_meta(key, value) VALUES ('paused', '0');
                CREATE TABLE IF NOT EXISTS events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    event_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
            """)

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA busy_timeout=10000")
            yield db
        finally:
            db.close()

    @staticmethod
    def _event(db: sqlite3.Connection, job_id: str, event_type: str, data: dict[str, Any]) -> None:
        db.execute(
            "INSERT INTO events(job_id,event_type,event_json,created_at) VALUES(?,?,?,?)",
            (job_id, event_type, json.dumps(data, sort_keys=True), time.time()),
        )

    def submit(self, task: Task) -> str:
        task.validate()
        now = time.time()
        job_id = str(uuid.uuid4())
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT job_id,input_hash FROM jobs WHERE idempotency_key=?",
                (task.idempotency_key,),
            ).fetchone()
            if row:
                if row["input_hash"] != task.input_hash():
                    db.rollback()
                    raise ValueError("idempotency key already used with different task input")
                db.commit()
                return str(row["job_id"])
            db.execute(
                """INSERT INTO jobs(job_id,project,kind,idempotency_key,payload_json,input_hash,
                   state,max_attempts,available_at,created_at,updated_at)
                   VALUES(?,?,?,?,?,?,'queued',?,?,?,?)""",
                (job_id, task.project, task.kind, task.idempotency_key,
                 json.dumps(task.payload, sort_keys=True), task.input_hash(),
                 task.max_attempts, now, now, now),
            )
            self._event(db, job_id, "submitted", {"project": task.project, "kind": task.kind})
            db.commit()
        return job_id

    def pause(self) -> None:
        with self._connect() as db:
            db.execute("INSERT OR REPLACE INTO runtime_meta(key,value) VALUES('paused','1')")

    def resume(self) -> None:
        with self._connect() as db:
            db.execute("INSERT OR REPLACE INTO runtime_meta(key,value) VALUES('paused','0')")

    def is_paused(self) -> bool:
        with self._connect() as db:
            row = db.execute("SELECT value FROM runtime_meta WHERE key='paused'").fetchone()
            return bool(row and row["value"] == "1")

    def recover_expired(self, now: float | None = None) -> int:
        now = time.time() if now is None else now
        changed = 0
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            expired = db.execute(
                "SELECT job_id,attempts,max_attempts FROM jobs WHERE state='running' AND lease_until < ?",
                (now,),
            ).fetchall()
            for row in expired:
                state = "queued" if row["attempts"] < row["max_attempts"] else "dead"
                db.execute(
                    """UPDATE jobs SET state=?,lease_token=NULL,lease_until=NULL,
                       available_at=?,updated_at=? WHERE job_id=? AND state='running'""",
                    (state, now, now, row["job_id"]),
                )
                self._event(db, row["job_id"], "lease_expired", {"new_state": state})
                changed += 1
            db.commit()
        return changed

    def claim(self, worker_id: str) -> dict[str, Any] | None:
        if not worker_id or len(worker_id) > 128:
            raise ValueError("invalid worker_id")
        if self.is_paused():
            return None
        now = time.time()
        self.recover_expired(now)
        token = str(uuid.uuid4())
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            paused = db.execute("SELECT value FROM runtime_meta WHERE key='paused'").fetchone()
            if paused and paused["value"] == "1":
                db.rollback()
                return None
            row = db.execute(
                "SELECT * FROM jobs WHERE state='queued' AND available_at<=? ORDER BY created_at LIMIT 1",
                (now,),
            ).fetchone()
            if not row:
                db.commit()
                return None
            updated = db.execute(
                """UPDATE jobs SET state='running',attempts=attempts+1,lease_token=?,
                   lease_until=?,updated_at=? WHERE job_id=? AND state='queued'""",
                (token, now + self.lease_seconds, now, row["job_id"]),
            ).rowcount
            if updated != 1:
                db.rollback()
                return None
            self._event(db, row["job_id"], "claimed", {"worker_id": worker_id, "attempt": row["attempts"] + 1})
            db.commit()
            return {"job_id": row["job_id"], "project": row["project"], "kind": row["kind"],
                    "payload": json.loads(row["payload_json"]), "lease_token": token,
                    "attempt": row["attempts"] + 1}

    def heartbeat(self, job_id: str, lease_token: str) -> bool:
        now = time.time()
        with self._connect() as db:
            changed = db.execute(
                """UPDATE jobs SET lease_until=?,updated_at=? WHERE job_id=? AND state='running'
                   AND lease_token=? AND lease_until>=?""",
                (now + self.lease_seconds, now, job_id, lease_token, now),
            ).rowcount
        return changed == 1

    def complete(self, job_id: str, lease_token: str, result: dict[str, Any] | None = None) -> bool:
        encoded = json.dumps(result or {}, sort_keys=True, allow_nan=False)
        now = time.time()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            changed = db.execute(
                """UPDATE jobs SET state='succeeded',result_json=?,lease_token=NULL,lease_until=NULL,
                   updated_at=? WHERE job_id=? AND state='running' AND lease_token=? AND lease_until>=?""",
                (encoded, now, job_id, lease_token, now),
            ).rowcount
            if changed:
                self._event(db, job_id, "succeeded", {})
            db.commit()
        return changed == 1

    def fail(self, job_id: str, lease_token: str, error: str, retry_delay: int = 5) -> bool:
        if not 0 <= retry_delay <= 3600:
            raise ValueError("retry_delay must be between 0 and 3600")
        now = time.time()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT attempts,max_attempts FROM jobs WHERE job_id=? AND state='running' AND lease_token=? AND lease_until>=?",
                (job_id, lease_token, now),
            ).fetchone()
            if not row:
                db.rollback()
                return False
            state = "queued" if row["attempts"] < row["max_attempts"] else "dead"
            db.execute(
                """UPDATE jobs SET state=?,error=?,available_at=?,lease_token=NULL,lease_until=NULL,
                   updated_at=? WHERE job_id=?""",
                (state, str(error)[:2000], now + retry_delay, now, job_id),
            )
            self._event(db, job_id, "failed", {"new_state": state, "error": str(error)[:500]})
            db.commit()
        return True

    def status(self) -> dict[str, Any]:
        with self._connect() as db:
            rows = db.execute("SELECT state,COUNT(*) AS n FROM jobs GROUP BY state").fetchall()
            total = {row["state"]: row["n"] for row in rows}
            events = db.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        return {"paused": self.is_paused(), "jobs": total, "events": events}
