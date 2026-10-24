"""Deterministic operator kernel — the AgentOS of AEAN.

SQLite-backed, task-agnostic, zero learned components. Owns authority:
tasks, budgets, permissions, the report pool, the evidence-artifact
store, agent identities, and the event log. Every model or agent that
wants a fact committed to evidence goes through
submit_report -> verify -> commit.

Hardened invariants:
- Verification is version-bound: the verifier signs the content hash
  of the report it saw, and must be a runtime-registered agent whose
  id differs from the author. Identity is a registry lookup, not a
  caller-supplied string.
- Every state mutation and its event-log entry commit in ONE
  transaction — an interruption cannot leave a state change without
  its audit event.
- All tool execution goes through execute_tool(): permission check,
  budget reservation, the callable, cost receipt — in that order.
- Evidence lives in the artifacts table (source_id, locator, hash,
  observed_at); reports REFERENCE artifacts, so a verifier can reach
  the underlying material rather than trusting the claim text.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass

PROVENANCE = ("observed", "reported_by_source", "inferred", "simulated",
              "counterfactual", "proxy", "missing")
NEEDS_VERIFIER = ("observed", "reported_by_source")
REPORT_STATUS = ("draft", "verified", "rejected", "committed")
TASK_STATUS = ("queued", "claimed", "running", "done", "failed",
               "cancelled")
VERIFICATION_OUTCOMES = ("supported", "contradicted",
                         "insufficient_evidence")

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
CREATE TABLE IF NOT EXISTS agents(
  id TEXT PRIMARY KEY, role TEXT NOT NULL, registered_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS artifacts(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
  source_id TEXT NOT NULL, locator TEXT, content_hash TEXT,
  excerpt TEXT, observed_at REAL, stored_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS reports(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL, task_id INTEGER,
  agent_id TEXT NOT NULL, claim TEXT NOT NULL, provenance TEXT NOT NULL,
  confidence REAL DEFAULT 0.5, evidence TEXT DEFAULT '[]',
  content_hash TEXT NOT NULL, known_at REAL,
  status TEXT NOT NULL DEFAULT 'draft',
  verifier_id TEXT, verified_at REAL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS verifications(
  id INTEGER PRIMARY KEY, report_id INTEGER NOT NULL,
  verifier_id TEXT NOT NULL, outcome TEXT NOT NULL,
  report_hash TEXT NOT NULL, notes TEXT, created_at REAL NOT NULL);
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

    @contextmanager
    def _tx(self, kind: str, entity: str | None = None,
            entity_id=None, agent_id: str | None = None, **data):
        """Run a state mutation and its event-log insert in ONE
        transaction. An exception rolls back both — a state change can
        never land without its audit event."""
        try:
            yield
            self.db.execute(
                "INSERT INTO events(ts,kind,entity,entity_id,agent_id,data)"
                " VALUES(?,?,?,?,?,?)",
                (time.time(), kind, entity, entity_id, agent_id,
                 json.dumps(data)))
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def _log_only(self, kind: str, entity: str | None = None,
                  entity_id=None, agent_id: str | None = None, **data):
        """For denial/diagnostic events with no accompanying mutation."""
        self.db.execute(
            "INSERT INTO events(ts,kind,entity,entity_id,agent_id,data)"
            " VALUES(?,?,?,?,?,?)",
            (time.time(), kind, entity, entity_id, agent_id,
             json.dumps(data)))
        self.db.commit()

    def event_log(self) -> list[dict]:
        return [dict(r) for r in self.db.execute(
            "SELECT * FROM events ORDER BY id")]

    @staticmethod
    def _hash(*parts) -> str:
        return hashlib.sha256(
            "|".join(str(p) for p in parts).encode()).hexdigest()[:24]

    # ---------- agent registry (runtime-owned identity) ----------

    def register_agent(self, agent_id: str, role: str = "worker") -> None:
        with self._tx("agent_registered", "agent", None, agent_id,
                      role=role):
            self.db.execute(
                "INSERT OR IGNORE INTO agents(id,role,registered_at)"
                " VALUES(?,?,?)", (agent_id, role, time.time()))

    def agent_role(self, agent_id: str) -> str | None:
        r = self.db.execute("SELECT role FROM agents WHERE id=?",
                            (agent_id,)).fetchone()
        return r["role"] if r else None

    # ---------- evidence artifacts ----------

    def store_artifact(self, venture_id: int, source_id: str,
                       locator: str | None = None, content: str | None = None,
                       excerpt: str | None = None,
                       observed_at: float | None = None,
                       agent_id: str | None = None) -> int:
        """Store the underlying material a report cites. The verifier
        reaches THIS, not the claim text."""
        ch = self._hash(content) if content is not None else None
        with self._tx("artifact_stored", "artifact", None, agent_id,
                      source_id=source_id):
            cur = self.db.execute(
                "INSERT INTO artifacts(venture_id,source_id,locator,"
                "content_hash,excerpt,observed_at,stored_at)"
                " VALUES(?,?,?,?,?,?,?)",
                (venture_id, source_id, locator, ch, excerpt,
                 observed_at, time.time()))
            aid = cur.lastrowid
        return aid

    def get_artifacts(self, artifact_ids: list[int]) -> list[dict]:
        if not artifact_ids:
            return []
        marks = ",".join("?" * len(artifact_ids))
        return [dict(r) for r in self.db.execute(
            f"SELECT * FROM artifacts WHERE id IN ({marks})",
            artifact_ids)]

    # ---------- ventures & tasks ----------

    def create_venture(self, name: str) -> int:
        with self._tx("venture_created", "venture", None, name=name):
            cur = self.db.execute(
                "INSERT INTO ventures(name,created_at) VALUES(?,?)",
                (name, time.time()))
            vid = cur.lastrowid
        return vid

    def spawn_task(self, venture_id: int, kind: str,
                   payload: dict | None = None, budget_cap: float = 0.0,
                   parent_id: int | None = None) -> int:
        now = time.time()
        with self._tx("task_spawned", "task", None,
                      task_kind=kind, budget_cap=budget_cap,
                      parent_id=parent_id):
            cur = self.db.execute(
                "INSERT INTO tasks(venture_id,kind,payload,budget_cap,"
                "parent_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                (venture_id, kind, json.dumps(payload or {}), budget_cap,
                 parent_id, now, now))
            tid = cur.lastrowid
        return tid

    def claim_task(self, task_id: int, agent_id: str) -> bool:
        cur = self.db.execute(
            "UPDATE tasks SET status='claimed',assignee=?,updated_at=?"
            " WHERE id=? AND status='queued'",
            (agent_id, time.time(), task_id))
        if cur.rowcount:
            self.db.execute(
                "INSERT INTO events(ts,kind,entity,entity_id,agent_id,data)"
                " VALUES(?,?,?,?,?,?)",
                (time.time(), "task_claimed", "task", task_id, agent_id,
                 "{}"))
            self.db.commit()
            return True
        self.db.rollback()
        return False

    def complete_task(self, task_id: int, agent_id: str,
                      ok: bool = True) -> None:
        with self._tx("task_completed", "task", task_id, agent_id, ok=ok):
            self.db.execute(
                "UPDATE tasks SET status=?,updated_at=? WHERE id=?",
                ("done" if ok else "failed", time.time(), task_id))

    def record_cost(self, task_id: int, amount: float,
                    kind: str = "compute",
                    agent_id: str | None = None) -> None:
        row = self.db.execute(
            "SELECT budget_cap,cost_incurred FROM tasks WHERE id=?",
            (task_id,)).fetchone()
        new = row["cost_incurred"] + amount
        if row["budget_cap"] and new > row["budget_cap"]:
            self._log_only("budget_denied", "task", task_id, agent_id,
                           amount=amount, cap=row["budget_cap"])
            raise BudgetExceeded(
                f"task {task_id}: {new} would exceed cap {row['budget_cap']}")
        with self._tx("cost_recorded", "task", task_id, agent_id,
                      amount=amount, cost_kind=kind):
            self.db.execute("UPDATE tasks SET cost_incurred=? WHERE id=?",
                            (new, task_id))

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
                      evidence: list[int] | None = None,
                      known_at: float | None = None,
                      task_id: int | None = None) -> int:
        if provenance not in PROVENANCE:
            raise ValueError(f"provenance must be one of {PROVENANCE}")
        ch = self._hash(claim, provenance, evidence, known_at)
        with self._tx("report_submitted", "report", None, agent_id,
                      provenance=provenance):
            cur = self.db.execute(
                "INSERT INTO reports(venture_id,task_id,agent_id,claim,"
                "provenance,confidence,evidence,content_hash,known_at,"
                "created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (venture_id, task_id, agent_id, claim, provenance,
                 confidence, json.dumps(evidence or []), ch, known_at,
                 time.time()))
            rid = cur.lastrowid
        return rid

    def verify_report(self, report_id: int, verifier_id: str,
                      outcome: str, notes: str = "") -> None:
        """External-verifier rule, hardened: verifier must be a
        REGISTERED agent, must differ from the author, and signs the
        report's content hash — verifying exactly this version."""
        if outcome not in VERIFICATION_OUTCOMES:
            raise ValueError(f"outcome must be one of "
                             f"{VERIFICATION_OUTCOMES}")
        r = self.db.execute(
            "SELECT agent_id,provenance,content_hash FROM reports "
            "WHERE id=?", (report_id,)).fetchone()
        if self.agent_role(verifier_id) is None:
            self._log_only("unregistered_verifier_denied", "report",
                           report_id, verifier_id)
            raise VerificationError(
                f"'{verifier_id}' is not a registered agent")
        if r["provenance"] in NEEDS_VERIFIER \
                and verifier_id == r["agent_id"]:
            self._log_only("self_verify_denied", "report", report_id,
                           verifier_id)
            raise VerificationError(
                f"agent '{verifier_id}' cannot self-verify an "
                f"{r['provenance']} claim")
        ok = outcome == "supported" or \
            (r["provenance"] not in NEEDS_VERIFIER)
        with self._tx("report_verified", "report", report_id, verifier_id,
                      outcome=outcome):
            self.db.execute(
                "INSERT INTO verifications(report_id,verifier_id,outcome,"
                "report_hash,notes,created_at) VALUES(?,?,?,?,?,?)",
                (report_id, verifier_id, outcome, r["content_hash"],
                 notes, time.time()))
            self.db.execute(
                "UPDATE reports SET status=?,verifier_id=?,verified_at=?"
                " WHERE id=?",
                ("verified" if ok else "rejected", verifier_id,
                 time.time(), report_id))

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
        with self._tx("report_committed", "report", report_id, by):
            self.db.execute(
                "UPDATE reports SET status='committed' WHERE id=?",
                (report_id,))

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

    def evidence_bundle(self, venture_id: int) -> list[dict]:
        """Structured input for synthesis: every verified/committed
        report WITH its provenance, artifact refs, and the verification
        outcome it received. Never reduces evidence to bare strings."""
        rows = self.db.execute(
            "SELECT r.*, v.outcome FROM reports r LEFT JOIN "
            "verifications v ON v.report_id=r.id WHERE r.venture_id=? "
            "AND r.status IN ('verified','committed')",
            (venture_id,))
        return [{"claim": r["claim"], "provenance": r["provenance"],
                 "confidence": r["confidence"],
                 "evidence": json.loads(r["evidence"]),
                 "known_at": r["known_at"],
                 "verification": r["outcome"],
                 "agent_id": r["agent_id"]} for r in rows]

    # ---------- tool gateway ----------

    def execute_tool(self, task_id: int, venture_id: int, agent_id: str,
                     tool_name: str, args: dict, fn,
                     est_cost: float = 0.0) -> dict:
        """The ONLY path a tool runs through: validate -> permission ->
        budget reservation -> execute -> record receipt. A callable
        smuggled in here cannot bypass the permission table."""
        self.require(venture_id, f"tool:{tool_name}", 1, agent_id)
        task = self.db.execute(
            "SELECT budget_cap,cost_incurred FROM tasks WHERE id=?",
            (task_id,)).fetchone()
        if task["budget_cap"] and \
                task["cost_incurred"] + est_cost > task["budget_cap"]:
            self._log_only("budget_denied", "task", task_id, agent_id,
                           est_cost=est_cost, cap=task["budget_cap"])
            raise BudgetExceeded(
                f"tool {tool_name}: est {est_cost} exceeds remaining "
                f"budget on task {task_id}")
        with self._tx("tool_called", "task", task_id, agent_id,
                      tool=tool_name):
            result = fn(args)
        actual = result.get("cost", est_cost)
        self.record_cost(task_id, actual, kind=tool_name,
                         agent_id=agent_id)
        return result

    # ---------- permissions (L0-L3 per action class) ----------

    def grant(self, venture_id: int, action_class: str, level: int,
              granted_by: str) -> None:
        with self._tx("permission_granted", "venture", venture_id,
                      granted_by, action_class=action_class, level=level):
            self.db.execute(
                "INSERT OR REPLACE INTO permissions(venture_id,"
                "action_class,level,granted_by,granted_at)"
                " VALUES(?,?,?,?,?)",
                (venture_id, action_class, level, granted_by,
                 time.time()))

    def check(self, venture_id: int, action_class: str,
              needed: int) -> bool:
        r = self.db.execute(
            "SELECT level FROM permissions WHERE venture_id=? AND "
            "action_class=?", (venture_id, action_class)).fetchone()
        return bool(r and r["level"] >= needed)

    def require(self, venture_id: int, action_class: str,
                needed: int, agent_id: str | None = None) -> None:
        if not self.check(venture_id, action_class, needed):
            self._log_only("permission_denied", "venture", venture_id,
                           agent_id, action_class=action_class,
                           needed=needed)
            raise PermissionDenied(
                f"{action_class}: needs L{needed}, not granted")
