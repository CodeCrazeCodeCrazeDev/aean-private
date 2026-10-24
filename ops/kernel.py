"""Deterministic operator kernel — the AgentOS of AEAN.

SQLite-backed, task-agnostic, zero learned components. Owns authority:
tasks, budgets, permissions, the report pool, and the event log. Every
model or agent that wants a fact committed to evidence goes through
submit_report -> verify -> commit. The verifier-pass rule is enforced
here, not by convention: provenance classes OBSERVED and REPORTED
require a verification event from a DIFFERENT agent id than the author
(the Apodex external-verifier rule — the reasoner never audits itself).
INFERRED / SIMULATED / COUNTERFACTUAL / PROXY entries never need a
verifier but are permanently marked as such.

No external actions live here. Execution tools are registered per
action class and gated on granted permission levels — L0-L3 are the
same autonomy ladder as .devin/rules/ai-entrepreneur-direction.md.
"""
from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass

PROVENANCE = ("observed", "reported_by_source", "inferred", "simulated",
              "counterfactual", "proxy", "missing")
NEEDS_VERIFIER = ("observed", "reported_by_source")
REPORT_STATUS = ("draft", "verified", "rejected", "committed")
TASK_STATUS = ("queued", "claimed", "running", "done", "failed",
               "cancelled")

SCHEMA = """
CREATE TABLE IF NOT EXISTS ventures(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, status TEXT DEFAULT 'active',
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL, kind TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'queued', payload TEXT DEFAULT '{}',
  budget_cap REAL DEFAULT 0, cost_incurred REAL DEFAULT 0,
  assignee TEXT, parent_id INTEGER, created_at REAL NOT NULL,
  updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS reports(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL, task_id INTEGER,
  agent_id TEXT NOT NULL, claim TEXT NOT NULL, provenance TEXT NOT NULL,
  confidence REAL DEFAULT 0.5, evidence TEXT DEFAULT '[]',
  known_at REAL, status TEXT NOT NULL DEFAULT 'draft',
  verifier_id TEXT, verified_at REAL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS verifications(
  id INTEGER PRIMARY KEY, report_id INTEGER NOT NULL,
  verifier_id TEXT NOT NULL, ok INTEGER NOT NULL, notes TEXT,
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS permissions(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
  action_class TEXT NOT NULL, level INTEGER NOT NULL,
  granted_by TEXT NOT NULL, granted_at REAL NOT NULL,
  UNIQUE(venture_id, action_class));
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY, ts REAL NOT NULL, kind TEXT NOT NULL,
  entity TEXT, entity_id INTEGER, agent_id TEXT, data TEXT);
"""


@dataclass
class Report:
    id: int
    venture_id: int
    task_id: int | None
    agent_id: str
    claim: str
    provenance: str
    confidence: float
    status: str


class BudgetExceeded(Exception):
    pass


class PermissionDenied(Exception):
    pass


class VerificationError(Exception):
    pass


class Operator:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.db.commit()

    # ---------- plumbing ----------

    def _log(self, kind: str, entity: str | None = None,
             entity_id: int | None = None, agent_id: str | None = None,
             **data):
        self.db.execute(
            "INSERT INTO events(ts,kind,entity,entity_id,agent_id,data)"
            " VALUES(?,?,?,?,?,?)",
            (time.time(), kind, entity, entity_id, agent_id,
             json.dumps(data)))
        self.db.commit()

    def event_log(self) -> list[dict]:
        return [dict(r) for r in self.db.execute(
            "SELECT * FROM events ORDER BY id")]

    # ---------- ventures & tasks ----------

    def create_venture(self, name: str) -> int:
        cur = self.db.execute(
            "INSERT INTO ventures(name,created_at) VALUES(?,?)",
            (name, time.time()))
        self.db.commit()
        vid = cur.lastrowid
        self._log("venture_created", "venture", vid, name=name)
        return vid

    def spawn_task(self, venture_id: int, kind: str, payload: dict | None = None,
                   budget_cap: float = 0.0,
                   parent_id: int | None = None) -> int:
        now = time.time()
        cur = self.db.execute(
            "INSERT INTO tasks(venture_id,kind,payload,budget_cap,parent_id,"
            "created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
            (venture_id, kind, json.dumps(payload or {}), budget_cap,
             parent_id, now, now))
        self.db.commit()
        tid = cur.lastrowid
        self._log("task_spawned", "task", tid, task_kind=kind,
                  budget_cap=budget_cap, parent_id=parent_id)
        return tid

    def claim_task(self, task_id: int, agent_id: str) -> bool:
        cur = self.db.execute(
            "UPDATE tasks SET status='claimed',assignee=?,updated_at=?"
            " WHERE id=? AND status='queued'",
            (agent_id, time.time(), task_id))
        self.db.commit()
        if cur.rowcount:
            self._log("task_claimed", "task", task_id, agent_id)
            return True
        return False

    def complete_task(self, task_id: int, agent_id: str,
                      ok: bool = True) -> None:
        self.db.execute(
            "UPDATE tasks SET status=?,updated_at=? WHERE id=?",
            ("done" if ok else "failed", time.time(), task_id))
        self.db.commit()
        self._log("task_completed", "task", task_id, agent_id, ok=ok)

    def record_cost(self, task_id: int, amount: float, kind: str = "compute",
                    agent_id: str | None = None) -> None:
        row = self.db.execute(
            "SELECT budget_cap,cost_incurred FROM tasks WHERE id=?",
            (task_id,)).fetchone()
        new = row["cost_incurred"] + amount
        if row["budget_cap"] and new > row["budget_cap"]:
            self._log("budget_denied", "task", task_id, agent_id,
                      amount=amount, cap=row["budget_cap"])
            raise BudgetExceeded(
                f"task {task_id}: {new} would exceed cap {row['budget_cap']}")
        self.db.execute("UPDATE tasks SET cost_incurred=? WHERE id=?",
                        (new, task_id))
        self.db.commit()
        self._log("cost_recorded", "task", task_id, agent_id,
                  amount=amount, cost_kind=kind)

    def task_table(self, venture_id: int | None = None) -> list[dict]:
        """The orchestrator's status view — the Apodex status table."""
        q = "SELECT id,venture_id,kind,status,budget_cap,cost_incurred," \
            "assignee,parent_id FROM tasks"
        rows = (self.db.execute(q + " WHERE venture_id=?",
                                (venture_id,)) if venture_id is not None
                else self.db.execute(q))
        return [dict(r) for r in rows]

    # ---------- report pool ----------

    def submit_report(self, venture_id: int, agent_id: str, claim: str,
                      provenance: str, confidence: float = 0.5,
                      evidence: list | None = None,
                      known_at: float | None = None,
                      task_id: int | None = None) -> int:
        if provenance not in PROVENANCE:
            raise ValueError(f"provenance must be one of {PROVENANCE}")
        cur = self.db.execute(
            "INSERT INTO reports(venture_id,task_id,agent_id,claim,"
            "provenance,confidence,evidence,known_at,created_at)"
            " VALUES(?,?,?,?,?,?,?,?,?)",
            (venture_id, task_id, agent_id, claim, provenance,
             confidence, json.dumps(evidence or []), known_at, time.time()))
        self.db.commit()
        rid = cur.lastrowid
        self._log("report_submitted", "report", rid, agent_id,
                  provenance=provenance)
        return rid

    def verify_report(self, report_id: int, verifier_id: str, ok: bool,
                      notes: str = "") -> None:
        """Apodex external-verifier rule, enforced: for OBSERVED /
        REPORTED claims the verifier must be a different agent than the
        author. Unverifiable provenance classes pass through — they are
        marked for what they are and verified status is meaningless."""
        r = self.db.execute(
            "SELECT agent_id,provenance FROM reports WHERE id=?",
            (report_id,)).fetchone()
        if r["provenance"] in NEEDS_VERIFIER \
                and verifier_id == r["agent_id"]:
            self._log("self_verify_denied", "report", report_id, verifier_id)
            raise VerificationError(
                f"agent '{verifier_id}' cannot self-verify an "
                f"{r['provenance']} claim")
        self.db.execute(
            "INSERT INTO verifications(report_id,verifier_id,ok,notes,"
            "created_at) VALUES(?,?,?,?,?)",
            (report_id, verifier_id, int(ok), notes, time.time()))
        self.db.execute(
            "UPDATE reports SET status=?,verifier_id=?,verified_at=?"
            " WHERE id=?",
            ("verified" if ok else "rejected", verifier_id, time.time(),
             report_id))
        self.db.commit()
        self._log("report_verified", "report", report_id, verifier_id,
                  ok=ok)

    def commit_report(self, report_id: int, by: str = "operator") -> None:
        """Move a report into committed evidence. OBSERVED/REPORTED must
        be verified first; other provenance classes commit directly —
        the provenance tag itself is the warning label."""
        r = self.db.execute(
            "SELECT status,provenance FROM reports WHERE id=?",
            (report_id,)).fetchone()
        if r["provenance"] in NEEDS_VERIFIER and r["status"] != "verified":
            raise VerificationError(
                f"report {report_id} ({r['provenance']}) is "
                f"{r['status']} — cannot commit unverified evidence")
        self.db.execute("UPDATE reports SET status='committed' WHERE id=?",
                        (report_id,))
        self.db.commit()
        self._log("report_committed", "report", report_id, by)

    def read_pool(self, venture_id: int | None = None,
                  status: str | None = None,
                  provenance: str | None = None) -> list[Report]:
        """The pool the orchestrator reads — never raw agent context."""
        q, args = ("SELECT * FROM reports WHERE 1=1", [])
        if venture_id is not None:
            q += " AND venture_id=?"; args.append(venture_id)
        if status:
            q += " AND status=?"; args.append(status)
        if provenance:
            q += " AND provenance=?"; args.append(provenance)
        return [Report(r["id"], r["venture_id"], r["task_id"],
                       r["agent_id"], r["claim"], r["provenance"],
                       r["confidence"], r["status"])
                for r in self.db.execute(q, args)]

    # ---------- permissions (L0-L3 per action class) ----------

    def grant(self, venture_id: int, action_class: str, level: int,
              granted_by: str) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO permissions(venture_id,action_class,"
            "level,granted_by,granted_at) VALUES(?,?,?,?,?)",
            (venture_id, action_class, level, granted_by, time.time()))
        self.db.commit()
        self._log("permission_granted", "venture", venture_id, granted_by,
                  action_class=action_class, level=level)

    def check(self, venture_id: int, action_class: str,
              needed: int) -> bool:
        r = self.db.execute(
            "SELECT level FROM permissions WHERE venture_id=? AND "
            "action_class=?", (venture_id, action_class)).fetchone()
        return bool(r and r["level"] >= needed)

    def require(self, venture_id: int, action_class: str,
                needed: int, agent_id: str | None = None) -> None:
        if not self.check(venture_id, action_class, needed):
            self._log("permission_denied", "venture", venture_id, agent_id,
                      action_class=action_class, needed=needed)
            raise PermissionDenied(
                f"{action_class}: needs L{needed}, not granted")
