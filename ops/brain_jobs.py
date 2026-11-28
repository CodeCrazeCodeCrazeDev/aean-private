"""Async brain jobs (brain-jobs-v1): the console enqueues a job and
gets an id; scripts/brain_worker.py runs it. A 0.5B CPU generation
never blocks an HTTP request.
"""
from __future__ import annotations

import json
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS brain_jobs(
  id INTEGER PRIMARY KEY,
  venture_id INTEGER,
  purpose TEXT NOT NULL, prompt TEXT NOT NULL,
  backend TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued',
  result_json TEXT, created_at REAL NOT NULL, done_at REAL);
"""


def init(op):
    op.db.executescript(SCHEMA)
    op.db.commit()


def enqueue(op, purpose: str, prompt: str, backend: str = "local",
            venture_id: int | None = None) -> int:
    init(op)
    with op._tx("brain_job_queued", "brain_job", None, "cockpit",
                purpose=purpose, backend=backend):
        cur = op.db.execute(
            "INSERT INTO brain_jobs(venture_id,purpose,prompt,"
            "backend,created_at) VALUES(?,?,?,?,?)",
            (venture_id, purpose, prompt, backend, time.time()))
    return cur.lastrowid


def run_pending(op, brain, limit: int = 10) -> list[int]:
    """brain: a BrainClient. Executes queued jobs in order; results
    (status + text + cost, never the raw prompt back) land in
    result_json inside the same _tx event."""
    init(op)
    rows = op.db.execute(
        "SELECT id,venture_id,purpose,prompt,backend FROM brain_jobs "
        "WHERE status='queued' ORDER BY id LIMIT ?",
        (limit,)).fetchall()
    done = []
    for r in rows:
        res = brain.complete(r["purpose"], r["prompt"],
                             backend=r["backend"],
                             venture_id=r["venture_id"])
        payload = {"status": res.status, "text": res.text,
                   "model": res.model, "in_tokens": res.in_tokens,
                   "out_tokens": res.out_tokens,
                   "cost_usd": res.cost_usd,
                   "redacted_n": res.redacted_n,
                   "detail": res.detail}
        with op._tx("brain_job_done", "brain_job", r["id"], "brain",
                    status=res.status):
            op.db.execute(
                "UPDATE brain_jobs SET status=?, result_json=?, "
                "done_at=? WHERE id=?",
                ("done" if res.status == "completed" else res.status,
                 json.dumps(payload), time.time(), r["id"]))
        done.append(r["id"])
    return done


def get(op, job_id: int) -> dict | None:
    init(op)
    r = op.db.execute("SELECT * FROM brain_jobs WHERE id=?",
                      (job_id,)).fetchone()
    return dict(r) if r else None
