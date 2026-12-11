"""AgentOS coordination layer (Apodex 1.1, arXiv:2608.23283 — concepts
only, no code parity claimed).

The kernel owns authority: scheduling, tool routing, budgets,
permissions, receipts. This module adds the two pieces it lacked to
support long-running verified work ("heavy-duty" mode):

- checkpoints: a named snapshot of a run's task/budget/report state so
  a long job can be resumed and audited mid-flight — not just replayed
  from events at the end.
- monitor_tick: the watcher loop that activates the surface-only
  checks built into the subsystem (stalled tasks, unchallenged
  hypotheses, stale sources, burn gates, improvement debt) and returns
  them as one operator-visible report.

Coordination scaling here means: the orchestrator decomposes a job into
kernel tasks (spawn_task/depends_on), delegates via claim/complete,
and replans from monitor output — it does NOT mean the sub-agents are
trusted; every step still passes the kernel's permission and budget
gates.
"""

import json
import time

from .kernel import Operator, BudgetExceeded, PermissionDenied


class AgentOS:
    """Task-agnostic run supervisor over Operator.

    A 'run' is a named job context: checkpoint points let a long run
    resume from a verified mid-state, and monitor_tick() makes the
    surface-only watchers do work on a schedule instead of waiting to
    be called.
    """

    def __init__(self, op: Operator, venture_id: int | None = None,
                 principal_id: str | None = None):
        self.op = op
        self.vid = venture_id
        self.principal_id = principal_id
        op.db.executescript("""
        CREATE TABLE IF NOT EXISTS checkpoints(
          id INTEGER PRIMARY KEY, run_id TEXT NOT NULL, name TEXT,
          state_json TEXT NOT NULL, created_at REAL);
        CREATE TABLE IF NOT EXISTS run_traces(
          id INTEGER PRIMARY KEY, run_id TEXT NOT NULL, step INTEGER,
          kind TEXT, detail TEXT, created_at REAL);
        """)
        op.db.commit()

    # ---------- checkpoints ----------

    def _vscope(self) -> tuple[str, tuple]:
        """venture-bound runs scope to their venture; an unbound run
        (vid=None) is the global supervisor and sees everything."""
        return ((" AND venture_id IS ?", (self.vid,))
                if self.vid is not None else ("", ()))

    def _snapshot(self, run_id: str) -> dict:
        """The resumable state of a run: tasks, open reports, spend."""
        if self.vid is not None:
            self.op.require_tenant_read(
                self.vid, self.principal_id, "process")
        scope, args = self._vscope()
        tasks = [dict(r) for r in self.op.db.execute(
            "SELECT id,kind,status,budget_cap,cost_incurred,"
            "budget_reserved FROM tasks WHERE 1=1" + scope,
            args).fetchall()]
        reports = [dict(r) for r in self.op.db.execute(
            "SELECT id,status,provenance FROM reports "
            "WHERE 1=1" + scope, args).fetchall()]
        spend = self.op.db.execute(
            "SELECT COALESCE(SUM(actual_cost),0) s FROM tool_receipts "
            "WHERE 1=1" + scope, args).fetchone()["s"]
        return {"run_id": run_id, "venture_id": self.vid,
                "tasks": tasks, "reports": reports,
                "total_spend": spend, "ts": time.time()}

    def checkpoint(self, run_id: str, name: str = "") -> dict:
        """Write a named resume point. The state is a JSON snapshot —
        restoring means *reconciling* against it, not rewinding the DB
        (the ledger stays append-only)."""
        state = self._snapshot(run_id)
        cur = self.op.db.execute(
            "INSERT INTO checkpoints(run_id,name,state_json,created_at)"
            " VALUES(?,?,?,?)",
            (run_id, name, json.dumps(state), time.time()))
        self.op.db.commit()
        return {"id": cur.lastrowid, "run_id": run_id, "name": name,
                "tasks": len(state["tasks"]),
                "open_reports": sum(1 for r in state["reports"]
                                    if r["status"] == "open")}

    def reconcile(self, checkpoint_id: int) -> dict:
        """Diff a checkpoint against the live state — what changed
        since the snapshot. Resuming is the caller's job; this tells
        them exactly what moved."""
        row = self.op.db.execute(
            "SELECT * FROM checkpoints WHERE id=?",
            (checkpoint_id,)).fetchone()
        if not row:
            raise KeyError(checkpoint_id)
        snap = json.loads(row["state_json"])
        live = self._snapshot(snap["run_id"])
        snap_tasks = {t["id"]: t for t in snap["tasks"]}
        changes = []
        for t in live["tasks"]:
            old = snap_tasks.get(t["id"])
            if old is None:
                changes.append(f"task {t['id']} new")
            elif old["status"] != t["status"]:
                changes.append(f"task {t['id']} {old['status']}->"
                               f"{t['status']}")
        return {"checkpoint": checkpoint_id, "run_id": snap["run_id"],
                "changes": changes,
                "spend_delta": live["total_spend"]
                - snap["total_spend"],
                "report_delta": len(live["reports"])
                - len(snap["reports"])}

    # ---------- trace ----------

    def trace(self, run_id: str, step: int, kind: str,
              detail: str) -> None:
        self.op.db.execute(
            "INSERT INTO run_traces(run_id,step,kind,detail,created_at)"
            " VALUES(?,?,?,?,?)",
            (run_id, step, kind, detail, time.time()))
        self.op.db.commit()

    def get_trace(self, run_id: str) -> list[dict]:
        return [dict(r) for r in self.op.db.execute(
            "SELECT * FROM run_traces WHERE run_id=? ORDER BY step,id",
            (run_id,)).fetchall()]

    # ---------- heavy-duty monitor tick ----------

    def monitor_tick(self, run_id: str = "",
                     max_claim_age: float = 86400.0,
                     source_age: float = 7 * 86400.0) -> dict:
        """One scheduled pass over the surface-only watchers. Returns
        what needs attention; the orchestrator (or operator) decides
        what to do — this reports, it does not act."""
        if self.vid is not None:
            self.op.require_tenant_read(
                self.vid, self.principal_id, "process")
        report = {"run_id": run_id, "ts": time.time(), "alerts": []}

        vscope, vargs = self._vscope()

        # 1. stalled kernel tasks (claimed, never completed)
        stale = [dict(r) for r in self.op.db.execute(
            "SELECT id,kind,assignee FROM tasks WHERE status='claimed'"
            " AND updated_at<?" + vscope,
            (time.time() - max_claim_age,) + vargs).fetchall()]
        if stale:
            report["alerts"].append(
                {"kind": "stalled_tasks", "tasks": stale})

        # 2. budget saturation on open tasks
        over = [dict(r) for r in self.op.db.execute(
            "SELECT id,kind,budget_cap,cost_incurred FROM tasks "
            "WHERE budget_cap IS NOT NULL AND cost_incurred>=budget_cap"
            " AND status NOT IN ('done','failed','resolved')" + vscope,
            vargs).fetchall()]
        if over:
            report["alerts"].append(
                {"kind": "budget_saturated", "tasks": over})

        # 3. unverified report backlog aging
        backlog = self.op.db.execute(
            "SELECT COUNT(*) c FROM reports WHERE status='open' AND "
            "created_at<?" + vscope,
            (time.time() - 2 * max_claim_age,) + vargs).fetchone()["c"]
        if backlog:
            report["alerts"].append(
                {"kind": "verify_backlog", "count": backlog})

        # 4. subsystem watchers that exist and can run against this db.
        # A subsystem that is not deployed (missing module/table) is an
        # honest skip; one that IS deployed but errors must surface as
        # unreadable — a silently missing alert fabricates a clean
        # report.
        def _watcher_error(name, e):
            msg = str(e)[:160]
            if "no such table" in msg.lower():
                return
            report["alerts"].append(
                {"kind": "watcher_error", "watcher": name,
                 "error": msg})

        try:
            from .hive import Hive
            blocked = Hive(self.op, self.vid,
                           principal_id=self.principal_id).blocked_tasks()
            if blocked:
                report["alerts"].append(
                    {"kind": "hive_blocked", "count": len(blocked)})
        except ImportError:
            pass
        except Exception as e:
            _watcher_error("hive_blocked", e)
        try:
            from .web_research import stale_sources
            stale_src = stale_sources(self.op, source_age)
            if stale_src:
                report["alerts"].append(
                    {"kind": "stale_sources",
                     "count": len(stale_src)})
        except ImportError:
            pass
        except Exception as e:
            _watcher_error("stale_sources", e)
        try:
            debt = self.op.db.execute(
                "SELECT COUNT(*) c FROM improvement_candidates WHERE "
                "status IN ('proposed','contracted','canary')"
                ).fetchone()["c"]
            from .self_improve import SelfImproveLoop
            if debt >= SelfImproveLoop.MAX_PENDING:
                report["alerts"].append(
                    {"kind": "improvement_debt", "count": debt})
        except ImportError:
            pass
        except Exception as e:
            _watcher_error("improvement_debt", e)

        if run_id:
            self.trace(run_id, len(self.get_trace(run_id)),
                       "monitor_tick",
                       json.dumps([a["kind"]
                                   for a in report["alerts"]]))
        return report

    def evaluate_task(self, task_id: int,
                      required_outcomes: list[str] | None = None
                      ) -> dict:
        """Task-specific evaluation: a completed task is judged by
        its receipts, budget discipline and declared required
        outcomes — not by 'it ran'. Returns pass/fail with reasons
        so a bad task can't quietly count as done."""
        task = self.op.db.execute(
            "SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if task is None:
            raise KeyError(task_id)
        receipts = self.op.db.execute(
            "SELECT * FROM tool_receipts WHERE task_id=?",
            (task_id,)).fetchall()
        checks = {}
        checks["all_receipts_terminal"] = all(
            r["status"] in ("completed", "failed", "budget_breached",
                            "completed_after_cancellation", "denied",
                            "interrupted")
            for r in receipts)
        checks["no_interrupted"] = not any(
            r["status"] == "interrupted" for r in receipts)
        checks["within_budget"] = (
            task["budget_cap"] is None
            or task["cost_incurred"] <= task["budget_cap"])
        checks["status_done"] = task["status"] in ("done", "resolved")
        produced = {r["tool"] for r in receipts}
        checks["required_outcomes"] = (True if required_outcomes is None
            else all(o in produced for o in required_outcomes))
        fails = [n for n, ok in checks.items() if not ok]
        return {"task_id": task_id,
                "verdict": "pass" if not fails else "fail",
                "checks": checks, "failures": fails,
                "receipts": len(receipts)}

    # ---------- heavy-duty mode ----------

    def heavy_duty_step(self, run_id: str, task_id: int,
                        venture_id: int, agent_id: str,
                        tool_name: str, args: dict, fn,
                        est_cost: float = 0.0,
                        idempotency_key: str | None = None) -> dict:
        """Heavy-duty mode: every step in a long-running verified job
        is checkpoint-before / receipt-during / monitor-after. The
        kernel still owns the permission and budget gates — this adds
        the resumability + watcher discipline around them so a run can
        be interrupted, resumed and audited at ANY step, not just at
        the end."""
        step = len(self.get_trace(run_id))
        cp = self.checkpoint(run_id, f"pre-step-{step}")
        self.trace(run_id, step, "checkpoint",
                   f"checkpoint:{cp['id']}")
        try:
            result = self.op.execute_tool(
                task_id, venture_id, agent_id, tool_name, args, fn,
                est_cost=est_cost, idempotency_key=idempotency_key)
            self.trace(run_id, step + 1, "tool_result",
                       json.dumps({"tool": tool_name,
                                   "cost": result.get("cost")}))
            status = "completed"
        except (BudgetExceeded, PermissionDenied) as exc:
            self.trace(run_id, step + 1, "tool_denied", str(exc))
            status = "denied"
            result = {"error": str(exc)}
        monitor = self.monitor_tick(run_id)
        return {"step": step, "status": status, "result": result,
                "checkpoint": cp["id"], "alerts": monitor["alerts"]}
