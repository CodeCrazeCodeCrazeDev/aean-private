"""execution-fabric-v1 — permissioned durable workflows (upgrade 04).

Coordinates financial, engineering, commercial and operational steps as a
dependency graph of Operator kernel tasks. The fabric holds no authority of
its own: every step runs through ``Operator.execute_tool`` (permission,
tenant, budget, dependency and idempotency checks + receipts), and
financial or commercial steps additionally need a valid operator
authorization receipt for ``fabric:<tool>``.

Invariants:
- Only the operator defines a workflow; dependencies must name earlier
  steps (acyclic by construction) and map onto kernel task dependencies.
- State lives in SQLite tables plus the kernel's tasks/receipts, so a
  workflow resumes after the process restarts; a completed step replays its
  stored result instead of re-executing its side effect.
- A failed step fails its kernel task and cancels only its dependents.
"""
from __future__ import annotations

import hashlib
import json
import time

from .authorization import AuthorizationLedger

PROTOCOL = "execution-fabric-v1"
DOMAINS = ("financial", "engineering", "commercial", "operational")
AUTHORIZED_DOMAINS = ("financial", "commercial")

SCHEMA = """
CREATE TABLE IF NOT EXISTS fabric_workflows(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL, name TEXT NOT NULL,
  spec_hash TEXT NOT NULL, created_by TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS fabric_steps(
  workflow_id INTEGER NOT NULL, step_id TEXT NOT NULL, domain TEXT NOT NULL,
  tool TEXT NOT NULL, task_id INTEGER NOT NULL, args_json TEXT NOT NULL,
  est_cost REAL NOT NULL, depends_on TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending', result_json TEXT,
  error TEXT, updated_at REAL NOT NULL, PRIMARY KEY(workflow_id, step_id));
"""


class ExecutionFabric:
    def __init__(self, op, venture_id: int, *,
                 principal_id: str | None = None):
        self.op, self.vid, self.pid = op, venture_id, principal_id
        op.db.executescript(SCHEMA)
        op.db.commit()
        self.auth = AuthorizationLedger(op)

    def define(self, name: str, steps: list[dict], *,
               by: str = "operator") -> int:
        self.op.require_tenant_access(self.vid, self.pid,
                                      "workflow:write", 1)
        if by != "operator":
            raise PermissionError("only the operator defines workflows")
        if not isinstance(name, str) or not name.strip() or not steps:
            raise ValueError("named workflow with at least one step required")
        seen: list[str] = []
        for s in steps:
            sid = s.get("id")
            if not isinstance(sid, str) or not sid or sid in seen:
                raise ValueError("step ids must be unique nonempty text")
            if s.get("domain") not in DOMAINS:
                raise ValueError(f"{sid}: domain must be one of {DOMAINS}")
            if not isinstance(s.get("tool"), str) or not s["tool"]:
                raise ValueError(f"{sid}: tool required")
            for d in s.get("depends_on", []):
                if d not in seen:
                    raise ValueError(f"{sid}: dependency {d} must be an "
                                     "earlier step (no cycles)")
            seen.append(sid)
        spec_hash = hashlib.sha256(json.dumps(
            steps, sort_keys=True, allow_nan=False).encode()).hexdigest()
        task_of: dict[str, int] = {}
        with self.op._tx("fabric_workflow_defined", "venture", self.vid, by,
                         name=name, spec_hash=spec_hash):
            wf = self.op.db.execute(
                "INSERT INTO fabric_workflows(venture_id,name,spec_hash,"
                "created_by,created_at) VALUES(?,?,?,?,?)",
                (self.vid, name, spec_hash, by, time.time())).lastrowid
        for s in steps:
            est = float(s.get("est_cost", 0.0))
            tid = self.op.spawn_task(
                self.vid, f"fabric:{s['domain']}:{s['tool']}",
                payload={"fabric_workflow": wf, "fabric_step": s["id"],
                         **(s.get("payload") or {})},
                budget_cap=est,
                depends_on=[task_of[d] for d in s.get("depends_on", [])])
            task_of[s["id"]] = tid
            self.op.db.execute(
                "INSERT INTO fabric_steps(workflow_id,step_id,domain,tool,"
                "task_id,args_json,est_cost,depends_on,updated_at)"
                " VALUES(?,?,?,?,?,?,?,?,?)",
                (wf, s["id"], s["domain"], s["tool"], tid,
                 json.dumps(s.get("args") or {}, sort_keys=True), est,
                 json.dumps(s.get("depends_on", [])), time.time()))
        self.op.db.commit()
        return wf

    def _step(self, wf, step_id):
        r = self.op.db.execute(
            "SELECT s.* FROM fabric_steps s JOIN fabric_workflows w ON "
            "w.id=s.workflow_id WHERE s.workflow_id=? AND s.step_id=? AND "
            "w.venture_id=?", (wf, step_id, self.vid)).fetchone()
        if r is None:
            raise KeyError(f"unknown step {wf}/{step_id} in this venture")
        return r

    def run_step(self, wf: int, step_id: str, agent_id: str, fn, *,
                 authorization_id: int | None = None) -> dict:
        self.op.require_tenant_access(self.vid, self.pid,
                                      "workflow:write", 1)
        s = self._step(wf, step_id)
        if s["status"] == "done":
            return {**json.loads(s["result_json"]), "replayed": True}
        if s["status"] in ("failed", "cancelled"):
            raise PermissionError(f"step {step_id} is {s['status']}")
        key = f"fabric:{wf}:{step_id}"
        task = self.op.db.execute("SELECT status FROM tasks WHERE id=?",
                                  (s["task_id"],)).fetchone()
        if task["status"] == "resolved":
            rec = self.op.db.execute(
                "SELECT result_json FROM tool_receipts WHERE task_id=? AND "
                "idempotency_key=? AND status='completed'",
                (s["task_id"], key)).fetchone()
            if rec is not None:
                result = json.loads(rec["result_json"])
                self._set(wf, step_id, "done", result=result)
                return {**result, "replayed": True}
        if s["domain"] in AUTHORIZED_DOMAINS:
            verdict = self.auth._verify_for_enforcement(
                authorization_id, self.vid, f"fabric:{s['tool']}") \
                if type(authorization_id) is int else \
                {"valid": False, "reason": "authorization_missing"}
            if verdict["valid"]:
                scope = verdict["receipt"]["scope"] or {}
                if scope.get("workflow_id") != wf or \
                        scope.get("step_id") != step_id:
                    verdict = {"valid": False, "reason": "scope_mismatch"}
            if not verdict["valid"]:
                self.op._log_only("fabric_step_denied", "task", s["task_id"],
                                  agent_id, reason=verdict["reason"])
                raise PermissionError(f"{s['domain']} step needs a valid "
                                      f"operator authorization: "
                                      f"{verdict['reason']}")
        try:
            result = self.op.execute_tool(
                s["task_id"], self.vid, agent_id, s["tool"],
                json.loads(s["args_json"]), fn, s["est_cost"],
                idempotency_key=key)
        except Exception as exc:
            task = self.op.db.execute("SELECT status FROM tasks WHERE id=?",
                                      (s["task_id"],)).fetchone()
            if task["status"] == "failed":
                self.op.fail_task(s["task_id"], agent_id,
                                  reason=type(exc).__name__)
                self._set(wf, step_id, "failed", error=type(exc).__name__)
                self._sync_cancelled(wf)
            raise
        self.op.resolve_task(s["task_id"], agent_id)
        self._set(wf, step_id, "done", result=result)
        return result

    def _set(self, wf, step_id, status, *, result=None, error=None):
        self.op.db.execute(
            "UPDATE fabric_steps SET status=?,result_json=?,error=?,"
            "updated_at=? WHERE workflow_id=? AND step_id=?",
            (status, None if result is None else json.dumps(result),
             error, time.time(), wf, step_id))
        self.op.db.commit()

    def _sync_cancelled(self, wf):
        for r in self.op.db.execute(
                "SELECT s.step_id FROM fabric_steps s JOIN tasks t ON "
                "t.id=s.task_id WHERE s.workflow_id=? AND t.status="
                "'cancelled' AND s.status='pending'", (wf,)).fetchall():
            self._set(wf, r["step_id"], "cancelled")

    def status(self, wf: int) -> dict:
        self.op.require_tenant_read(self.vid, self.pid, "workflow")
        rows = self.op.db.execute(
            "SELECT s.*, t.status task_status FROM fabric_steps s JOIN "
            "tasks t ON t.id=s.task_id JOIN fabric_workflows w ON "
            "w.id=s.workflow_id WHERE s.workflow_id=? AND w.venture_id=? "
            "ORDER BY s.rowid", (wf, self.vid)).fetchall()
        if not rows:
            raise KeyError(f"unknown workflow {wf}")
        done = {r["step_id"] for r in rows if r["status"] == "done"}
        steps = [{"step_id": r["step_id"], "domain": r["domain"],
                  "tool": r["tool"], "status": r["status"],
                  "task_status": r["task_status"]} for r in rows]
        runnable = [r["step_id"] for r in rows if r["status"] == "pending"
                    and set(json.loads(r["depends_on"])) <= done]
        return {"protocol": PROTOCOL, "workflow_id": wf, "steps": steps,
                "runnable": runnable,
                "complete": len(done) == len(rows)}
