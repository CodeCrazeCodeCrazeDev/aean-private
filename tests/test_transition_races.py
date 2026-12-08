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

from ops.kernel import Operator, PermissionDenied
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


def _delayed_request(access, started, done):
    """Delay the idempotency-request step until `done` is set — this
    parks the caller in the window between its stale pre-reads and
    BEGIN IMMEDIATE, exactly where the race lives."""
    real = access._request

    def delayed(org_id, key, payload):
        started.set()
        done.wait(10)
        return real(org_id, key, payload)

    access._request = delayed


def test_concurrent_owner_revokes_keep_last_owner(tmp_path):
    """Two owners, two racing revokes: checks ran on stale reads, so
    the in-transaction recount must refuse the second — an org is
    never left ownerless."""
    from ops.tenant_access import TenantAccess
    kdb = str(tmp_path / "k.sqlite")
    op1 = Operator(kdb)
    a1 = TenantAccess(op1)
    a1.create_organization(
        "acme", "Acme", "operator", idempotency_key="org-acme")
    a1.add_member("acme", "alice", "owner", expires_at=None,
                  idempotency_key="alice")
    started, done, errors = threading.Event(), threading.Event(), []

    def second():
        op2 = Operator(kdb)
        a2 = TenantAccess(op2)
        _delayed_request(a2, started, done)
        try:
            a2.revoke_member("acme", "alice", idempotency_key="rev-alice")
        except Exception as e:
            errors.append(e)
        finally:
            op2.db.close()

    t = threading.Thread(target=second)
    t.start()
    assert started.wait(10)
    a1.revoke_member("acme", "operator", idempotency_key="rev-operator")
    done.set()
    t.join()
    assert len(errors) == 1
    assert isinstance(errors[0], ValueError) and \
        "last active owner" in str(errors[0])
    owners = op1.db.execute(
        "SELECT COUNT(*) c FROM tenant_memberships WHERE org_id='acme' "
        "AND role='owner' AND status='active'").fetchone()["c"]
    assert owners == 1
    events = op1.db.execute(
        "SELECT COUNT(*) c FROM events WHERE kind='tenant_member_revoked'"
        ).fetchone()["c"]
    assert events == 1
    op1.db.close()


def test_concurrent_add_member_refuses_second(tmp_path):
    """Two racing adds for one principal on a revoked/absent row:
    the loser's in-tx recheck sees the winner's active row and
    refuses instead of overwriting it."""
    from ops.tenant_access import TenantAccess
    kdb = str(tmp_path / "k.sqlite")
    op1 = Operator(kdb)
    a1 = TenantAccess(op1)
    a1.create_organization(
        "acme", "Acme", "operator", idempotency_key="org-acme")
    started, done, errors = threading.Event(), threading.Event(), []

    def second():
        op2 = Operator(kdb)
        a2 = TenantAccess(op2)
        _delayed_request(a2, started, done)
        try:
            a2.add_member("acme", "bob", "admin", expires_at=None,
                          idempotency_key="bob-2")
        except Exception as e:
            errors.append(e)
        finally:
            op2.db.close()

    t = threading.Thread(target=second)
    t.start()
    assert started.wait(10)
    a1.add_member("acme", "bob", "member", expires_at=None,
                  idempotency_key="bob-1")
    done.set()
    t.join()
    assert len(errors) == 1
    assert isinstance(errors[0], ValueError) and \
        "active membership" in str(errors[0])
    row = op1.db.execute(
        "SELECT role,status FROM tenant_memberships WHERE org_id='acme' "
        "AND principal_id='bob'").fetchone()
    assert row["status"] == "active" and row["role"] == "member"
    events = op1.db.execute(
        "SELECT COUNT(*) c FROM events WHERE kind='tenant_member_added'"
        ).fetchone()["c"]
    assert events == 1
    op1.db.close()


def test_release_venture_refuses_stale_active(tmp_path):
    """A release racing a release: the second caller's stale 'active'
    read must fail the conditional UPDATE — no double release event."""
    from ops.tenant_access import TenantAccess
    kdb = str(tmp_path / "k.sqlite")
    op1 = Operator(kdb)
    a1 = TenantAccess(op1)
    a1.create_organization(
        "acme", "Acme", "operator", idempotency_key="org-acme")
    a1.set_policy("acme", "tenant:venture:bind", 3,
                  data_class="tenant_ownership",
                  idempotency_key="p-bind")
    a1.set_policy("acme", "tenant:venture:release", 3,
                  data_class="tenant_ownership",
                  idempotency_key="p-release")
    vid = op1.create_venture("v")
    a1.bind_venture("acme", vid, idempotency_key="bind")
    started, done, errors = threading.Event(), threading.Event(), []

    def second():
        op2 = Operator(kdb)
        a2 = TenantAccess(op2)
        _delayed_request(a2, started, done)
        try:
            a2.release_venture("acme", vid, idempotency_key="rel-2")
        except Exception as e:
            errors.append(e)
        finally:
            op2.db.close()

    t = threading.Thread(target=second)
    t.start()
    assert started.wait(10)
    a1.release_venture("acme", vid, idempotency_key="rel-1")
    done.set()
    t.join()
    assert len(errors) == 1
    assert isinstance(errors[0], PermissionDenied)
    row = op1.db.execute(
        "SELECT status FROM tenant_venture_ownership WHERE venture_id=?",
        (vid,)).fetchone()
    assert row["status"] == "released"
    events = op1.db.execute(
        "SELECT COUNT(*) c FROM events WHERE "
        "kind='tenant_venture_released'").fetchone()["c"]
    assert events == 1
    op1.db.close()


def test_set_organization_status_refuses_concurrent(tmp_path):
    """Two racing suspends on one org: the loser's UPDATE predicate
    fails on the moved row — one event, not two."""
    from ops.tenant_access import TenantAccess
    kdb = str(tmp_path / "k.sqlite")
    op1 = Operator(kdb)
    a1 = TenantAccess(op1)
    a1.create_organization(
        "acme", "Acme", "operator", idempotency_key="org-acme")
    started, done, errors = threading.Event(), threading.Event(), []

    def second():
        op2 = Operator(kdb)
        a2 = TenantAccess(op2)
        _delayed_request(a2, started, done)
        try:
            a2.set_organization_status(
                "acme", "suspended", idempotency_key="sus-2")
        except Exception as e:
            errors.append(e)
        finally:
            op2.db.close()

    t = threading.Thread(target=second)
    t.start()
    assert started.wait(10)
    a1.set_organization_status(
        "acme", "suspended", idempotency_key="sus-1")
    done.set()
    t.join()
    assert len(errors) == 1
    assert isinstance(errors[0], PermissionDenied)
    assert op1.db.execute(
        "SELECT status FROM tenant_organizations WHERE org_id='acme'"
        ).fetchone()["status"] == "suspended"
    events = op1.db.execute(
        "SELECT COUNT(*) c FROM events WHERE "
        "kind='tenant_organization_status_changed'").fetchone()["c"]
    assert events == 1
    op1.db.close()


def test_authorization_revoke_is_single(tmp_path):
    """Two racing revokes on one receipt: the loser's conditional
    UPDATE changes nothing and refuses before the audit event — no
    double authorization_revoked."""
    from ops.authorization import AuthorizationLedger
    kdb = str(tmp_path / "k.sqlite")
    op1 = Operator(kdb)
    vid = op1.create_venture("v")
    receipt = AuthorizationLedger(op1).issue(
        vid, "tool:demo", by="operator")
    rid = receipt["id"]
    started, done, errors = threading.Event(), threading.Event(), []

    def second():
        op2 = Operator(kdb)
        real = op2.require_tenant_access

        def delayed(venture_id, by, action_class, needed):
            started.set()
            done.wait(10)
            return real(venture_id, by, action_class, needed)

        op2.require_tenant_access = delayed
        try:
            AuthorizationLedger(op2).revoke(rid, by="operator")
        except Exception as e:
            errors.append(e)
        finally:
            op2.db.close()

    t = threading.Thread(target=second)
    t.start()
    assert started.wait(10)
    AuthorizationLedger(op1).revoke(rid, by="operator")
    done.set()
    t.join()
    assert len(errors) == 1
    assert isinstance(errors[0], ValueError) and \
        "already revoked" in str(errors[0])
    row = op1.db.execute(
        "SELECT status FROM authorization_receipts WHERE id=?",
        (rid,)).fetchone()
    assert row["status"] == "revoked"
    events = op1.db.execute(
        "SELECT COUNT(*) c FROM events WHERE kind='authorization_revoked'"
        ).fetchone()["c"]
    assert events == 1
    op1.db.close()


def test_cancel_refuses_completed_task(tmp_path):
    """A cancel landing after completion must refuse — the terminal
    row is never overwritten and no false task_cancelled event lands."""
    op = Operator(":memory:")
    vid = op.create_venture("v")
    tid = op.spawn_task(vid, "work", actor="operator")
    op.complete_task(tid, "operator")
    with pytest.raises(ValueError, match="already terminal"):
        op.cancel_task(tid)
    row = op.db.execute(
        "SELECT status FROM tasks WHERE id=?", (tid,)).fetchone()
    assert row["status"] == "done"
    assert op.db.execute(
        "SELECT COUNT(*) c FROM events WHERE kind='task_cancelled'"
        ).fetchone()["c"] == 0
    op.db.close()


def test_cancel_racing_complete_refused(tmp_path):
    """Real two-connection race: the cancel is parked inside its tx
    until the complete commits — the conditional UPDATE sees the
    terminal row and refuses."""
    import contextlib
    kdb = str(tmp_path / "k.sqlite")
    op1 = Operator(kdb)
    vid = op1.create_venture("v")
    tid = op1.spawn_task(vid, "work", actor="operator")
    started, done, errors = threading.Event(), threading.Event(), []

    def second():
        op2 = Operator(kdb)
        real_tx = op2._tx

        @contextlib.contextmanager
        def delayed_tx(*a, **kw):
            with real_tx(*a, **kw):
                started.set()
                done.wait(10)
                yield

        op2._tx = delayed_tx
        try:
            op2.cancel_task(tid)
        except Exception as e:
            errors.append(e)
        finally:
            op2.db.close()

    t = threading.Thread(target=second)
    t.start()
    assert started.wait(10)
    op1.complete_task(tid, "operator")
    done.set()
    t.join()
    assert len(errors) == 1
    assert isinstance(errors[0], ValueError) and \
        "already terminal" in str(errors[0])
    assert op1.db.execute(
        "SELECT status FROM tasks WHERE id=?", (tid,)
        ).fetchone()["status"] == "done"
    assert op1.db.execute(
        "SELECT COUNT(*) c FROM events WHERE kind='task_cancelled'"
        ).fetchone()["c"] == 0
    op1.db.close()


def test_fail_task_refuses_terminal(tmp_path):
    """failing an already-done task must refuse, not overwrite."""
    op = Operator(":memory:")
    vid = op.create_venture("v")
    tid = op.spawn_task(vid, "work", actor="operator")
    op.complete_task(tid, "operator")
    with pytest.raises(ValueError, match="already terminal"):
        op.fail_task(tid, "operator")
    assert op.db.execute(
        "SELECT status FROM tasks WHERE id=?", (tid,)
        ).fetchone()["status"] == "done"
    op.db.close()


def test_fail_cascade_skips_terminal_dependents(tmp_path):
    """A completed dependent is never 'cancelled' by a parent's
    failure — the cascade predicate treats terminal as untouchable."""
    op = Operator(":memory:")
    vid = op.create_venture("v")
    a = op.spawn_task(vid, "work", actor="operator")
    b = op.spawn_task(vid, "work", actor="operator", depends_on=[a])
    op.complete_task(b, "operator")
    cancelled = op.fail_task(a, "operator")
    assert b not in cancelled
    assert op.db.execute(
        "SELECT status FROM tasks WHERE id=?", (b,)
        ).fetchone()["status"] == "done"
    assert op.db.execute(
        "SELECT COUNT(*) c FROM events WHERE kind='task_cancelled' "
        "AND entity_id=?", (b,)).fetchone()["c"] == 0
    op.db.close()


def test_verify_refuses_committed_report(tmp_path):
    """A verify landing after commit must refuse — committed evidence
    is never re-signed; re-verifying a rejected report still works."""
    from ops.kernel import VerificationError
    op = Operator(":memory:")
    vid = op.create_venture("v")
    op.register_agent("author")
    op.register_agent("reviewer")
    rid = op.submit_report(vid, "author", "claim", "simulated")
    op.verify_report(rid, "reviewer", "supported")
    op.commit_report(rid)
    with pytest.raises(VerificationError, match="committed"):
        op.verify_report(rid, "reviewer", "contradicted")
    rid2 = op.submit_report(vid, "author", "claim2", "simulated")
    op.verify_report(rid2, "reviewer", "contradicted")
    op.verify_report(rid2, "reviewer", "supported")
    assert op.db.execute(
        "SELECT status FROM reports WHERE id=?", (rid2,)
        ).fetchone()["status"] == "verified"
    op.db.close()


def test_commit_refuses_stale_report_status(tmp_path):
    """A commit whose validating read said 'draft' must refuse when a
    racing verify already moved the row — no report_committed event."""
    import contextlib
    from ops.kernel import VerificationError
    kdb = str(tmp_path / "k.sqlite")
    op1 = Operator(kdb)
    vid = op1.create_venture("v")
    op1.register_agent("author")
    op1.register_agent("reviewer")
    rid = op1.submit_report(vid, "author", "claim", "simulated")
    started, done, errors = threading.Event(), threading.Event(), []

    def second():
        op2 = Operator(kdb)
        real_tx = op2._tx

        @contextlib.contextmanager
        def delayed_tx(*a, **kw):
            with real_tx(*a, **kw):
                started.set()
                done.wait(10)
                yield

        op2._tx = delayed_tx
        try:
            op2.commit_report(rid)
        except Exception as e:
            errors.append(e)
        finally:
            op2.db.close()

    t = threading.Thread(target=second)
    t.start()
    assert started.wait(10)
    op1.verify_report(rid, "reviewer", "contradicted")
    done.set()
    t.join()
    assert len(errors) == 1
    assert isinstance(errors[0], VerificationError)
    assert op1.db.execute(
        "SELECT status FROM reports WHERE id=?", (rid,)
        ).fetchone()["status"] == "rejected"
    assert op1.db.execute(
        "SELECT COUNT(*) c FROM events WHERE kind='report_committed'"
        ).fetchone()["c"] == 0
    op1.db.close()


def test_reaper_skips_terminal_and_preserves_done(tmp_path):
    """The reaper only interrupts receipts still running — a second
    sweep is a no-op, and a 'done' task is never flipped to failed."""
    op = Operator(":memory:")
    vid = op.create_venture("v")
    tid = op.spawn_task(vid, "work", actor="operator")
    op.db.execute(
        "INSERT INTO tool_receipts(task_id,venture_id,tool,"
        "estimated_cost,status,started_at) VALUES(?,?,?,?,?,?)",
        (tid, vid, "local", 0, "started", time.time() - 7200))
    rid = op.db.execute("SELECT last_insert_rowid()").fetchone()[0]
    op.complete_task(tid, "operator")
    reaped = op.reconcile_receipts(max_age=900)
    assert reaped == [rid]
    assert op.db.execute(
        "SELECT status FROM tool_receipts WHERE id=?", (rid,)
        ).fetchone()["status"] == "interrupted"
    assert op.db.execute(
        "SELECT status FROM tasks WHERE id=?", (tid,)
        ).fetchone()["status"] == "done"
    assert op.reconcile_receipts(max_age=900) == []
    assert op.db.execute(
        "SELECT COUNT(*) c FROM events WHERE kind='receipt_interrupted'"
        ).fetchone()["c"] == 1
    op.db.close()


def test_decide_refuses_promoted_candidate(tmp_path):
    """decide is a lazy transition — a candidate already promoted by
    a racing promote must not be demoted back to canary."""
    from ops.self_improve import SelfImproveLoop
    op = Operator(":memory:")
    vid = op.create_venture("v")
    si = SelfImproveLoop(op, vid)
    gid = si.record_capability("x", 0.5, 0.9)
    cid = si.propose(gid, "h")
    d = si.report_delta(cid, {"x": 0.12}, {})
    assert d["decision"] == "success" and si.decide(cid) == "canary"
    op.db.execute(
        "UPDATE improvement_candidates SET status='promoted' WHERE id=?",
        (cid,))
    op.db.commit()
    with pytest.raises(PermissionError, match="not evaluated"):
        si.decide(cid)
    assert op.db.execute(
        "SELECT status FROM improvement_candidates WHERE id=?", (cid,)
        ).fetchone()["status"] == "promoted"
    op.db.close()


def test_lock_contract_refuses_moved_candidate(tmp_path):
    """A contract locking onto a candidate whose status moved must
    roll back the contract row too — no orphan contract."""
    from ops.self_improve import SelfImproveLoop
    op = Operator(":memory:")
    vid = op.create_venture("v")
    si = SelfImproveLoop(op, vid)
    gid = si.record_capability("x", 0.5, 0.9)
    cid = si.propose(gid, "h")
    op.db.execute(
        "UPDATE improvement_candidates SET status='rolled_back' WHERE id=?",
        (cid,))
    op.db.commit()
    with pytest.raises(PermissionError, match="no longer proposed"):
        si.lock_eval_contract(cid, "x", "completion_rate")
    assert op.db.execute(
        "SELECT COUNT(*) c FROM eval_contracts WHERE candidate_id=?",
        (cid,)).fetchone()["c"] == 0
    assert op.db.execute(
        "SELECT status FROM improvement_candidates WHERE id=?", (cid,)
        ).fetchone()["status"] == "rolled_back"
    op.db.close()


def test_rollback_refuses_non_canary(tmp_path):
    """rollback on a proposed/evaluated candidate must refuse — only
    canary/promoted rows have a release to unwind."""
    from ops.self_improve import SelfImproveLoop
    op = Operator(":memory:")
    vid = op.create_venture("v")
    si = SelfImproveLoop(op, vid)
    gid = si.record_capability("x", 0.5, 0.9)
    cid = si.propose(gid, "h")
    with pytest.raises(PermissionError, match="not canary"):
        si.rollback(cid)
    assert op.db.execute(
        "SELECT status FROM improvement_candidates WHERE id=?", (cid,)
        ).fetchone()["status"] == "proposed"
    op.db.close()


def test_software_review_refuses_racing_review(tmp_path):
    """Two reviews on one pending_review result: the loser's
    conditional UPDATE changes nothing — one review row, one event."""
    import contextlib, time as _time
    from ops.software_selection import SoftwareSelectionService
    kdb = str(tmp_path / "k.sqlite")
    op1 = Operator(kdb)
    vid = op1.create_venture("v")
    for p in ("software:selection", "software:review"):
        op1.grant(vid, p, 1, "operator")
    svc1 = SoftwareSelectionService(op1)
    req = {
        "goal": "select invoicing software",
        "required_capabilities": ["invoicing"],
        "required_integrations": [], "preferred_capabilities": [],
        "excluded_vendors": [], "non_goals": [],
        "budget_minor": 3000, "currency": "KES",
        "billing_period": "month", "consent_ref": "c1",
        "consent_status": "active",
        "consent_expires_at": _time.time() + 3600,
    }
    case_id = svc1.open_case(vid, "alias-1", req,
                             idempotency_key="case-1")["case_id"]
    rid = "selr-race1"
    op1.db.execute(
        "INSERT INTO software_selection_results VALUES(?,?,?,?,?,?,?,?,?,?)",
        (rid, case_id, vid, "ik-1", "h",
         "recommend_for_human_purchase_decision", "{}", "dh",
         "pending_review", _time.time()))
    op1.db.commit()
    started, done, errors = threading.Event(), threading.Event(), []

    def second():
        op2 = Operator(kdb)
        svc2 = SoftwareSelectionService(op2)
        real_tx = op2._tx

        @contextlib.contextmanager
        def delayed_tx(*a, **kw):
            with real_tx(*a, **kw):
                started.set()
                done.wait(10)
                yield

        op2._tx = delayed_tx
        try:
            svc2.review(rid, case_id, vid, decision="reject",
                        notes="racing review")
        except Exception as e:
            errors.append(e)
        finally:
            op2.db.close()

    t = threading.Thread(target=second)
    t.start()
    assert started.wait(10)
    svc1.review(rid, case_id, vid, decision="approve",
                notes="checked sources")
    done.set()
    t.join()
    assert len(errors) == 1
    assert isinstance(errors[0], PermissionDenied)
    assert op1.db.execute(
        "SELECT status FROM software_selection_results WHERE result_id=?",
        (rid,)).fetchone()["status"] == "reviewed"
    assert op1.db.execute(
        "SELECT COUNT(*) c FROM software_selection_reviews WHERE "
        "result_id=?", (rid,)).fetchone()["c"] == 1
    assert op1.db.execute(
        "SELECT COUNT(*) c FROM events WHERE "
        "kind='software_selection_reviewed'").fetchone()["c"] == 1
    op1.db.close()


def test_branch_report_is_single_shot(tmp_path):
    """A second report on a done branch refuses — the raced
    UPDATE must not overwrite the recorded result."""
    from ops.orchestrate import Orchestrator
    op = Operator(str(tmp_path / "k.sqlite"))
    orch = Orchestrator(op)
    sid = orch.swarm("t", 1.0, 10)
    bid = orch.spawn(sid, "b", {})
    orch.report(bid, {"ok": 1})
    with pytest.raises(PermissionError):
        orch.report(bid, {"ok": 2})
    row = op.db.execute(
        "SELECT status,result FROM branches WHERE id=?",
        (bid,)).fetchone()
    assert row["status"] == "done"
    assert json.loads(row["result"])["ok"] == 1


def test_concurrent_branch_reports_one_wins(tmp_path):
    """Two connections reporting one branch: exactly one lands,
    the loser gets a refusal — not a silent overwrite."""
    from ops.orchestrate import Orchestrator
    kdb = str(tmp_path / "k.sqlite")
    op = Operator(kdb)
    orch = Orchestrator(op)
    sid = orch.swarm("t", 1.0, 10)
    bid = orch.spawn(sid, "b", {})
    barrier, results, errors = threading.Barrier(2), [], []

    def reporter(tag):
        opw = Operator(kdb)
        try:
            barrier.wait()
            Orchestrator(opw).report(bid, {"who": tag})
            results.append(tag)
        except Exception as e:
            errors.append(e)
        finally:
            opw.db.close()

    t = threading.Thread(target=reporter, args=("b",))
    t.start()
    reporter("a")
    t.join()
    assert len(results) == 1, f"both reports landed: {results}"
    assert len(errors) == 1 and isinstance(errors[0], PermissionError)


def test_goal_transition_race_one_wins(tmp_path):
    """Two connections approving one proposed goal: TRANSITIONS
    passed on the same stale 'proposed' read — the conditional
    UPDATE must refuse the loser, not compound the state."""
    from ops.goals import GoalEngine
    kdb = str(tmp_path / "k.sqlite")
    op = Operator(kdb)
    gid = GoalEngine(op).propose("ship v1")
    barrier, results, errors = threading.Barrier(2), [], []

    def mover():
        opw = Operator(kdb)
        try:
            barrier.wait()
            results.append(GoalEngine(opw)._set_status(gid, "evaluated"))
        except Exception as e:
            errors.append(e)
        finally:
            opw.db.close()

    t = threading.Thread(target=mover)
    t.start()
    mover()
    t.join()
    assert len(results) == 1, f"both transitions landed: {results}"
    assert len(errors) == 1 and isinstance(errors[0], PermissionError)
    row = op.db.execute(
        "SELECT status FROM goals WHERE id=?", (gid,)).fetchone()
    assert row["status"] == "evaluated"


def test_primitive_verify_is_single_shot(tmp_path):
    """Re-verifying a primitive would silently overwrite its
    evidence — the second promote must refuse."""
    from ops.eos import EOSSubstrate
    op = Operator(str(tmp_path / "k.sqlite"))
    eos = EOSSubstrate(op)
    pid = eos.register_primitive("lagged_flow", {"f": ["x"]})
    eos.promote_primitive(pid, {"source": "m1"})
    with pytest.raises(PermissionError):
        eos.promote_primitive(pid, {"source": "m2"})
    row = op.db.execute(
        "SELECT status,evidence FROM primitives WHERE id=?",
        (pid,)).fetchone()
    assert row["status"] == "verified"
    assert json.loads(row["evidence"])["source"] == "m1"


def test_mark_insufficient_is_terminal(tmp_path):
    """A question already marked insufficient must not be
    re-marked — the second call refuses instead of double-writing."""
    from ops.discovery import DiscoveryEngine
    op = Operator(str(tmp_path / "k.sqlite"))
    de = DiscoveryEngine(op)
    qid = de.decompose("why churn?", unknowns=["segment"])
    de.mark_insufficient(qid)
    with pytest.raises(PermissionError):
        de.mark_insufficient(qid)
    row = op.db.execute(
        "SELECT status FROM research_questions WHERE id=?",
        (qid,)).fetchone()
    assert row["status"] == "insufficient"


def test_venture_kill_is_terminal(tmp_path):
    """A killed venture stays killed — a second kill refuses
    rather than overwriting the kill reason."""
    from ops.entrepreneur import EntrepreneurEngine
    op = Operator(str(tmp_path / "k.sqlite"))
    ee = EntrepreneurEngine(op)
    vid = ee.propose_solution("pain", "fix")
    ee.kill(vid, "death criteria fired")
    with pytest.raises(PermissionError):
        ee.kill(vid, "different reason")
    row = op.db.execute(
        "SELECT status,kill_reason FROM venture_graph WHERE id=?",
        (vid,)).fetchone()
    assert row["status"] == "killed"
    assert row["kill_reason"] == "death criteria fired"


def test_prediction_resolve_single_shot(tmp_path):
    """A recorded outcome is evidence — a second resolve must not
    overwrite realized/error; it reports resolved=False."""
    from ops.agent_loop import AgentLoop
    op = Operator(str(tmp_path / "k.sqlite"))
    vid = op.create_venture("pred-fixture")
    al = AgentLoop(op, vid)
    pid = al.predict("sales", "10 leads", 0.5, agent_id="a",
                     expected_value=10.0)
    first = al.observe_result(pid, "8 leads", realized_value=8.0)
    assert first["resolved"] is True
    second = al.observe_result(pid, "99 leads", realized_value=99.0)
    assert second["resolved"] is False
    row = op.db.execute(
        "SELECT realized,realized_value FROM "
        "(SELECT realized,realized AS rv, error, resolved_at, "
        "CAST(? AS REAL) AS realized_value FROM predictions) "
        "LIMIT 0", (0,)).fetchone()  # placeholder no-op
    row = op.db.execute(
        "SELECT realized,error FROM predictions WHERE id=?",
        (pid,)).fetchone()
    assert row["realized"] == "8 leads"


def test_concurrent_autonomy_revokes_one_event(tmp_path):
    """Two connections revoking one grant: the stale revoked_at
    pre-check passes for both — the conditional UPDATE + sentinel
    must give exactly one 'revoked', one 'already_revoked', one
    audit event."""
    from ops.autonomy import AutonomyPolicy
    kdb = str(tmp_path / "k.sqlite")
    op = Operator(kdb)
    vid = op.create_venture("auto-race")
    grant = AutonomyPolicy(op).grant(vid, "research", "L1")
    gid = grant["grant_id"]
    barrier, results, errors = threading.Barrier(2), [], []

    def revoker():
        opw = Operator(kdb)
        try:
            barrier.wait()
            results.append(AutonomyPolicy(opw).revoke(
                gid, reason="test")["status"])
        except Exception as e:
            errors.append(e)
        finally:
            opw.db.close()

    t = threading.Thread(target=revoker)
    t.start()
    revoker()
    t.join()
    assert not errors, errors
    assert sorted(results) == ["already_revoked", "revoked"], results
    n = op.db.execute(
        "SELECT COUNT(*) c FROM events WHERE kind='autonomy_revoked'"
    ).fetchone()["c"]
    assert n == 1


def test_goal_abandon_requires_live_goal(tmp_path):
    """Abandoning an abandoned goal must refuse via TRANSITIONS —
    and the field write must not land on the dead row."""
    from ops.goals import GoalEngine
    op = Operator(str(tmp_path / "k.sqlite"))
    ge = GoalEngine(op)
    gid = ge.propose("first")
    ge.abandon(gid, "not worth it")
    with pytest.raises(PermissionError):
        ge.abandon(gid, "different reason")
    row = op.db.execute(
        "SELECT status,abandon_reason FROM goals WHERE id=?",
        (gid,)).fetchone()
    assert row["status"] == "abandoned"
    assert row["abandon_reason"] == "not worth it"


def test_refused_close_leaves_no_second_event(tmp_path):
    """A closed job's second close refuses AND rolls back the
    event — state and audit stay coupled (one 'closed' event)."""
    from ops.research_system import ResearchSystem
    op = Operator(str(tmp_path / "k.sqlite"))
    vid = op.create_venture("rs-fixture")
    rs = ResearchSystem(op, vid)
    jid = rs.open("Q?", "D", metric="m",
                  unknowns=["u"], falsifiers=["f"])
    rs.close(jid, "done")
    with pytest.raises(PermissionError):
        rs.close(jid, "again")
    n = op.db.execute(
        "SELECT COUNT(*) c FROM research_system_events "
        "WHERE job_id=? AND kind='closed'", (jid,)).fetchone()["c"]
    assert n == 1
