"""Tranche 97-98: conditional status transitions — the pre-check
reads sit outside the mutation, so the UPDATE itself must carry the
expected-state clause. These tests exercise claim-before-spend on
brain_jobs (two workers must never pay for the same job) and the
hive assign/complete windows."""
from __future__ import annotations

import json
import threading
import time

import pytest

from ops.kernel import Operator
from ops.brain_jobs import enqueue, run_pending, STALE_RUNNING_SECONDS
from ops.brain import BrainClient
from ops.hive import Hive


class _StaleDB:
    """Wraps a real connection: SELECTs on hive_tasks see a stale
    'open'/'assigned' status (the raced read), while UPDATEs run
    against real rows so the conditional transition decides."""
    def __init__(self, db, stale_status):
        self._db = db
        self._stale = stale_status

    def execute(self, sql, params=()):
        cur = self._db.execute(sql, params)
        if "FROM hive_tasks" in sql and sql.lstrip().upper().startswith(
                "SELECT"):
            return _StaleRow(cur, self._stale)
        return cur

    def __getattr__(self, name):
        return getattr(self._db, name)


class _StaleRow:
    def __init__(self, cur, stale_status):
        self._c = cur
        self._stale = stale_status

    def _stale_row(self, r):
        if r is not None and "status" in r.keys():
            d = dict(r)
            d["status"] = self._stale
            return d
        return r

    def fetchone(self):
        return self._stale_row(self._c.fetchone())

    def fetchall(self):
        return [self._stale_row(r) for r in self._c.fetchall()]

    def __iter__(self):
        return (self._stale_row(r) for r in self._c)

    def __getattr__(self, name):
        return getattr(self._c, name)



def test_two_workers_claim_each_job_once(tmp_path):
    """Two connections draining one queued job: exactly one
    brain.complete call — the spend happens under the claim, never
    twice."""
    kdb = str(tmp_path / "k.sqlite")
    op = Operator(kdb)
    jid = enqueue(op, "draft", "write something", backend="scripted",
                  venture_id=None, actor="operator")
    calls = []
    barrier, results, errors = threading.Barrier(2), [], []

    def worker():
        opw = Operator(kdb)
        try:
            brain = BrainClient(opw, scripts={"draft": "reply"})
            real = brain.complete

            def counting(*a, **kw):
                calls.append(1)
                return real(*a, **kw)
            brain.complete = counting
            barrier.wait()
            results.append(run_pending(opw, brain))
        except Exception as e:
            errors.append(e)
        finally:
            opw.db.close()

    t = threading.Thread(target=worker)
    t.start()
    worker()
    t.join()
    assert not errors, errors
    assert sum(len(r) for r in results) == 1
    assert len(calls) == 1, "job ran under two workers — double spend"
    assert op.db.execute(
        "SELECT status FROM brain_jobs WHERE id=?",
        (jid,)).fetchone()["status"] == "done"
    assert op.db.execute(
        "SELECT COUNT(*) c FROM events WHERE kind='brain_job_done'"
        " AND entity_id=?", (jid,)).fetchone()["c"] == 1
    op.db.close()


def test_stale_running_job_is_reclaimed(tmp_path):
    """A claimant that died mid-call leaves 'running' — the next
    drain re-queues it after the stale window."""
    op = Operator(":memory:")
    jid = enqueue(op, "draft", "x", backend="scripted",
                  venture_id=None, actor="operator")
    op.db.execute(
        "UPDATE brain_jobs SET status='running', done_at=? WHERE id=?",
        (time.time() - STALE_RUNNING_SECONDS - 1, jid))
    op.db.commit()
    brain = BrainClient(op, scripts={"draft": "reply"})
    assert run_pending(op, brain) == [jid]
    assert op.db.execute(
        "SELECT status FROM brain_jobs WHERE id=?",
        (jid,)).fetchone()["status"] == "done"
    op.db.close()


def test_live_running_job_is_not_reclaimed(tmp_path):
    """A job claimed within the stale window is still being worked —
    another drain must leave it alone."""
    op = Operator(":memory:")
    jid = enqueue(op, "draft", "x", backend="scripted",
                  venture_id=None, actor="operator")
    op.db.execute(
        "UPDATE brain_jobs SET status='running', done_at=? WHERE id=?",
        (time.time(), jid))
    op.db.commit()
    brain = BrainClient(op, scripts={"draft": "reply"})
    assert run_pending(op, brain) == []
    assert op.db.execute(
        "SELECT status FROM brain_jobs WHERE id=?",
        (jid,)).fetchone()["status"] == "running"
    op.db.close()


def test_hive_assign_refuses_stale_open_view(tmp_path):
    """A task assigned between the open-check and the UPDATE must not
    be silently reassigned to the second agent."""
    op = Operator(":memory:")
    h = Hive(op)
    tid = h.add_task("work")
    a1 = h.spawn("w1", ["research"])
    a2 = h.spawn("w2", ["research"])
    h.assign(tid, a1)
    real_db = op.db
    h.op.db = _StaleDB(real_db, "open")
    with pytest.raises(PermissionError, match="not available"):
        h.assign(tid, a2)
    h.op.db = real_db
    row = op.db.execute(
        "SELECT agent_id,status FROM hive_tasks WHERE id=?",
        (tid,)).fetchone()
    assert row["agent_id"] == a1 and row["status"] == "assigned"
    op.db.close()


def test_hive_complete_refuses_terminal_overwrite(tmp_path):
    """A completion racing a terminal transition must refuse — a done
    task's result/cost is never overwritten."""
    op = Operator(":memory:")
    h = Hive(op)
    tid = h.add_task("work")
    h.complete_task(tid, result="first")
    row = op.db.execute(
        "SELECT status FROM hive_tasks WHERE id=?", (tid,)).fetchone()
    assert row["status"] == "done"
    real_db = op.db
    h.op.db = _StaleDB(real_db, "assigned")
    with pytest.raises(PermissionError, match="terminal"):
        h.complete_task(tid, result="second")
    h.op.db = real_db
    row = op.db.execute(
        "SELECT result,status FROM hive_tasks WHERE id=?",
        (tid,)).fetchone()
    assert row["status"] == "done" and row["result"] == "first"
    op.db.close()


def test_kernel_complete_refuses_terminal_overwrite(tmp_path):
    """complete_task on an already-terminal task must refuse — a
    racing cancel is never overwritten by a late completion."""
    op = Operator(":memory:")
    vid = op.create_venture("v")
    tid = op.spawn_task(vid, "work", actor="operator")
    op.db.execute(
        "UPDATE tasks SET status='cancelled' WHERE id=?", (tid,))
    op.db.commit()
    with pytest.raises(ValueError, match="terminal"):
        op.complete_task(tid, "operator")
    assert op.db.execute(
        "SELECT status FROM tasks WHERE id=?",
        (tid,)).fetchone()["status"] == "cancelled"
    op.db.close()


def test_entitlement_transition_refuses_stale_status(tmp_path):
    """TRANSITIONS validated a stale read — the conditional UPDATE
    must refuse when the row already moved to a different status."""
    from ops.entitlements import EntitlementService
    from ops.authorization import AuthorizationLedger

    op = Operator(":memory:")
    vid = op.create_venture("v")
    ent = EntitlementService(op, AuthorizationLedger(op))
    op.db.execute(
        "INSERT INTO marketplace_entitlements(entitlement_id,"
        "venture_id,order_id,package_id,package_version,customer_id,"
        "product_type,provider_id,status,terms_json,terms_hash,"
        "starts_at,ends_at,seats,idempotency_key,request_hash,"
        "created_at,updated_at) "
        "VALUES('e1',?,'o1','p1',1,'c1','saas','prov',"
        "'pending_authorization','{}','h',0,0,1,'k','h',0,0)",
        (vid,))
    op.db.commit()
    stale = dict(op.db.execute(
        "SELECT * FROM marketplace_entitlements WHERE "
        "entitlement_id='e1'").fetchone())
    stale["status"] = "active"  # the raced read
    with pytest.raises(ValueError, match="concurrently"):
        ent._transition(stale, "suspension_pending", "r", "operator",
                        "ik-1", {})
    real = dict(op.db.execute(
        "SELECT * FROM marketplace_entitlements WHERE "
        "entitlement_id='e1'").fetchone())
    assert real["status"] == "pending_authorization"
    # and a consistent transition still lands
    ent._transition(real, "cancelled", "r", "operator", "ik-2", {})
    assert op.db.execute(
        "SELECT status FROM marketplace_entitlements WHERE "
        "entitlement_id='e1'").fetchone()["status"] == "cancelled"
    op.db.close()
