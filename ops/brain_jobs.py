"""Async brain jobs (brain-jobs-v1): the console enqueues a job and
gets an id; scripts/brain_worker.py runs it. A 0.5B CPU generation
never blocks an HTTP request.
"""
from __future__ import annotations

import json
import time

from .kernel import PermissionDenied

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


def _tenant_initialized(op) -> bool:
    return op.db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND "
        "name='tenant_venture_ownership'").fetchone() is not None


def _venture_exists(op, venture_id: int) -> bool:
    return op.db.execute(
        "SELECT 1 FROM ventures WHERE id=?",
        (venture_id,)).fetchone() is not None


def _deny(op, venture_id: int | None, actor: str | None,
          action: str, reason: str) -> PermissionDenied:
    op._log_only("tenant_access_denied", "venture", venture_id, actor,
                 action_class=action, reason=reason)
    return PermissionDenied(f"tenant access denied: {reason}")


def enqueue(op, purpose: str, prompt: str, backend: str = "local",
            venture_id: int | None = None,
            actor: str | None = "operator") -> int:
    if _tenant_initialized(op):
        if venture_id is None:
            raise _deny(op, None, actor, "brain:enqueue",
                        "venture_attribution_required")
        if not _venture_exists(op, venture_id):
            raise ValueError("unknown venture")
        op.require_tenant_access(
            venture_id, actor, "brain:enqueue", 1)
    if not actor or not isinstance(actor, str):
        raise ValueError("actor is required")
    init(op)
    with op._tx("brain_job_queued", "brain_job", None, actor,
                purpose=purpose, backend=backend):
        cur = op.db.execute(
            "INSERT INTO brain_jobs(venture_id,purpose,prompt,"
            "backend,created_at) VALUES(?,?,?,?,?)",
            (venture_id, purpose, prompt, backend, time.time()))
    return cur.lastrowid


def run_pending(op, brain, limit: int = 10,
                venture_id: int | None = None,
                actor: str | None = "operator") -> list[int]:
    """brain: a BrainClient. Executes queued jobs in order; results
    (status + text + cost, never the raw prompt back) land in
    result_json inside the same _tx event."""
    tenant_on = _tenant_initialized(op)
    if tenant_on:
        if venture_id is None:
            raise _deny(op, None, actor, "brain:execute",
                        "venture_attribution_required")
        if not _venture_exists(op, venture_id):
            raise ValueError("unknown venture")
        op.require_tenant_access(
            venture_id, actor, "brain:execute", 2)
    if not actor or not isinstance(actor, str):
        raise ValueError("actor is required")
    init(op)
    if tenant_on or venture_id is not None:
        rows = op.db.execute(
            "SELECT id,venture_id,purpose,prompt,backend FROM brain_jobs "
            "WHERE status='queued' AND venture_id=? ORDER BY id LIMIT ?",
            (venture_id, limit)).fetchall()
    else:
        rows = op.db.execute(
            "SELECT id,venture_id,purpose,prompt,backend FROM brain_jobs "
            "WHERE status='queued' ORDER BY id LIMIT ?",
            (limit,)).fetchall()
    done = []
    for r in rows:
        res = brain.complete(r["purpose"], r["prompt"],
                             backend=r["backend"],
                             venture_id=r["venture_id"], actor=actor)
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


def get(op, job_id: int,
        principal_id: str | None = None) -> dict | None:
    init(op)
    r = op.db.execute("SELECT * FROM brain_jobs WHERE id=?",
                      (job_id,)).fetchone()
    if r is None:
        return None
    if _tenant_initialized(op):
        if r["venture_id"] is None:
            raise _deny(op, None, principal_id, "data:model_job:read",
                        "venture_attribution_required")
        op.require_tenant_read(
            r["venture_id"], principal_id, "model_job")
    return dict(r)
