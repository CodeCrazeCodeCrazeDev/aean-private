"""Deterministic operator kernel — the AgentOS of AEAN.

SQLite-backed, zero learned components. Owns authority and explicit
customer-experiment preflights:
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
import math
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass

PROVENANCE = ("observed", "reported_by_source", "inferred", "simulated",
              "counterfactual", "proxy", "missing")
NEEDS_VERIFIER = ("observed", "reported_by_source")
REPORT_STATUS = ("draft", "verified", "rejected", "committed")
TASK_STATUS = ("queued", "claimed", "running", "done", "resolved",
               "failed", "partial", "cancelled")
VERIFICATION_OUTCOMES = ("supported", "contradicted",
                         "insufficient_evidence")
MAX_TOOL_RESULT_BYTES = 1_000_000

SCHEMA = """
CREATE TABLE IF NOT EXISTS ventures(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, status TEXT DEFAULT 'active',
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL, kind TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'queued', payload TEXT DEFAULT '{}',
  depends_on TEXT DEFAULT '[]',
  budget_cap REAL DEFAULT NULL, cost_incurred REAL DEFAULT 0,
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
  opportunity_id INTEGER,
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


class _ConcurrentTransition(Exception):
    """A row moved between the validating read and the conditional
    write — roll back and refuse; never overwrite a newer state."""
    pass


_TERMINAL_TASK_STATUSES = "'done','failed','cancelled','resolved','partial'"


class VerificationError(Exception):
    pass


class Operator:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path)
        try:
            self._init()
        except Exception:
            self.db.close()
            raise

    def _init(self):
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript(SCHEMA)
        # migrate older DBs that lack depends_on
        cols = {r["name"] for r in self.db.execute(
            "PRAGMA table_info(tasks)")}
        if "depends_on" not in cols:
            self.db.execute(
                "ALTER TABLE tasks ADD COLUMN depends_on TEXT DEFAULT '[]'")
        # ONE-TIME budget semantics migration via user_version: legacy
        # cap=0 meant "no cap" (falsy check); NULL is now uncapped and
        # 0 is a strict zero budget. Runs once so strict-zero caps set
        # afterwards survive reopen.
        if 'budget_reserved' not in cols:
            self.db.execute('ALTER TABLE tasks ADD COLUMN budget_reserved REAL DEFAULT 0')
        if self.db.execute("PRAGMA user_version").fetchone()[0] == 0:
            self.db.execute(
                "UPDATE tasks SET budget_cap=NULL WHERE budget_cap=0")
            self.db.execute("PRAGMA user_version=1")
        self.db.execute('''CREATE TABLE IF NOT EXISTS tool_receipts(
            id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL, venture_id INTEGER NOT NULL,
            tool TEXT NOT NULL, estimated_cost REAL NOT NULL, actual_cost REAL,
            status TEXT NOT NULL, error TEXT, started_at REAL, completed_at REAL)''')
        for table, additions in {
            'permissions': {'expires_at':'REAL'},
            'verifications': {'context_hash':'TEXT'},
            'tool_receipts': {'idempotency_key':'TEXT','request_hash':'TEXT','result_json':'TEXT'},
            'events': {'prev_hash':'TEXT','event_hash':'TEXT'}
        }.items():
            present = {r['name'] for r in self.db.execute(f'PRAGMA table_info({table})')}
            for name, typ in additions.items():
                if name not in present: self.db.execute(f'ALTER TABLE {table} ADD COLUMN {name} {typ}')
        self.db.execute('CREATE UNIQUE INDEX IF NOT EXISTS tool_receipt_key ON tool_receipts(venture_id,task_id,idempotency_key) WHERE idempotency_key IS NOT NULL')
        rcols = {r["name"] for r in self.db.execute(
            "PRAGMA table_info(reports)")}
        if "opportunity_id" not in rcols:
            self.db.execute(
                "ALTER TABLE reports ADD COLUMN opportunity_id INTEGER")
        self._backfill_event_chain()
        self.db.commit()

    def _backfill_event_chain(self):
        """Rows written before the chain existed get hashed in id
        order -- the log was already append-only, so the backfill just
        computes the links retroactively and makes old rows tamper-
        evident instead of trusting them forever."""
        prev = None
        rows = self.db.execute(
            "SELECT id,ts,kind,entity,entity_id,agent_id,data,prev_hash,"
            "event_hash FROM events WHERE event_hash IS NULL ORDER BY id"
        ).fetchall()
        # the backfilled chain must continue from the last real link
        # if a partial chain somehow exists
        if rows:
            tip = self.db.execute(
                "SELECT event_hash FROM events WHERE event_hash IS NOT NULL"
                " ORDER BY id DESC LIMIT 1").fetchone()
            prev = tip["event_hash"] if tip else None
        for r in rows:
            h = self._event_hash(prev, r["ts"], r["kind"], r["entity"],
                                 r["entity_id"], r["agent_id"], r["data"])
            self.db.execute(
                "UPDATE events SET prev_hash=?,event_hash=? WHERE id=?",
                (prev, h, r["id"]))
            prev = h

    # ---------- plumbing ----------

    @contextmanager
    def _tx(self, kind: str, entity: str | None = None,
            entity_id=None, agent_id: str | None = None, **data):
        """Run a state mutation and its event-log insert in ONE
        transaction. An exception rolls back both — a state change can
        never land without its audit event."""
        try:
            yield
            self._append_event(kind, entity, entity_id, agent_id,
                               self._canonical_json(data))
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def _log_only(self, kind: str, entity: str | None = None,
                  entity_id=None, agent_id: str | None = None, **data):
        """For denial/diagnostic events with no accompanying mutation."""
        self._append_event(kind, entity, entity_id, agent_id,
                           self._canonical_json(data))
        self.db.commit()

    @staticmethod
    def _event_hash(prev_hash, ts, kind, entity, entity_id, agent_id,
                    data) -> str:
        """Full sha256 over the row content plus the previous link --
        same construction as the JSONL ledger's chain."""
        return hashlib.sha256(json.dumps(
            {"previous_hash": prev_hash, "ts": ts, "kind": kind,
             "entity": entity, "entity_id": entity_id,
             "agent_id": agent_id, "data": data},
            sort_keys=True, allow_nan=False).encode()).hexdigest()

    def _append_event(self, kind: str, entity: str | None,
                      entity_id, agent_id: str | None, data: str):
        """The ONLY event-insert path: computes the previous link and
        the row's own hash inside the caller's transaction, so a state
        mutation and its chain-linked audit event commit or roll back
        together."""
        prev = self.db.execute(
            "SELECT event_hash FROM events ORDER BY id DESC LIMIT 1"
        ).fetchone()
        prev_hash = prev["event_hash"] if prev else None
        ts = time.time()
        h = self._event_hash(prev_hash, ts, kind, entity, entity_id,
                             agent_id, data)
        self.db.execute(
            "INSERT INTO events(ts,kind,entity,entity_id,agent_id,data,"
            "prev_hash,event_hash) VALUES(?,?,?,?,?,?,?,?)",
            (ts, kind, entity, entity_id, agent_id, data,
             prev_hash, h))

    def verify_event_chain(self) -> dict:
        """Recompute the event log's hash chain genesis-to-tip.
        Tampering with any stored row breaks the recomputed link."""
        prev, checked = None, 0
        for r in self.db.execute(
                "SELECT id,ts,kind,entity,entity_id,agent_id,data,"
                "prev_hash,event_hash FROM events ORDER BY id"):
            if r["event_hash"] is None:
                return {"ok": False, "bad_row": r["id"],
                        "checked": checked,
                        "reason": "row has no event_hash"}
            h = self._event_hash(r["prev_hash"], r["ts"], r["kind"],
                                 r["entity"], r["entity_id"],
                                 r["agent_id"], r["data"])
            if r["prev_hash"] != prev or r["event_hash"] != h:
                return {"ok": False, "bad_row": r["id"],
                        "checked": checked}
            prev, checked = r["event_hash"], checked + 1
        return {"ok": True, "checked": checked}

    def event_log(self) -> list[dict]:
        return [dict(r) for r in self.db.execute(
            "SELECT * FROM events ORDER BY id")]

    def _event_venture_id(self, event: dict) -> int | None:
        """Best-effort ownership projection for a global audit event.

        The event table is deliberately append-only and older rows did not
        carry a venture column. Ownership is therefore resolved from explicit
        event data first and owned entity references second. Rows that cannot
        be attributed are global infrastructure events, not venture memory.
        """
        try:
            data = json.loads(event.get("data") or "{}")
        except Exception:
            data = {}
        vid = data.get("venture_id") if isinstance(data, dict) else None
        if isinstance(vid, int) and not isinstance(vid, bool):
            return vid
        entity, entity_id = event.get("entity"), event.get("entity_id")
        if entity == "venture" and isinstance(entity_id, int):
            return entity_id
        table = {"task": "tasks", "report": "reports",
                 "artifact": "artifacts", "receipt": "tool_receipts"}.get(entity)
        if table and isinstance(entity_id, int):
            row = self.db.execute(
                f"SELECT venture_id FROM {table} WHERE id=?",
                (entity_id,)).fetchone()
            if row is not None:
                return row["venture_id"]
        return None

    def events_for_venture(self, venture_id: int) -> list[dict]:
        """Venture-scoped read projection over the global hash-chained log.

        Unattributable legacy/global rows are excluded rather than guessed.
        This projection is for cognitive memory isolation; it is not a filter
        or alteration of the authoritative audit chain.
        """
        return [e for e in self.event_log()
                if self._event_venture_id(e) == venture_id]

    @staticmethod
    def _canonical_json(value) -> str:
        return json.dumps(value, separators=(",", ":"), sort_keys=True,
                          allow_nan=False)

    @staticmethod
    def _hash(*parts) -> str:
        """Canonical multi-part hash for report/request binding.

        The legacy pipe-joined form was ambiguous ('a|b','c' equaled
        'a','b|c') and truncated to 96 bits. New rows use full-length
        JSON canonicalization; `_legacy_hash` remains only so old rows can
        be recognized during evidence migration checks."""
        return hashlib.sha256(
            Operator._canonical_json(list(parts)).encode()).hexdigest()

    @staticmethod
    def _legacy_hash(*parts) -> str:
        return hashlib.sha256(
            "|".join(str(p) for p in parts).encode()).hexdigest()[:24]

    # ---------- agent registry (runtime-owned identity) ----------

    def register_agent(self, agent_id: str, role: str = "worker") -> None:
        self._nonempty_text(agent_id, 'agent id')
        self._nonempty_text(role, 'agent role')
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
        self.require_active_venture(venture_id)
        self._nonempty_text(source_id, 'artifact source_id')
        if content is not None and not isinstance(content, str):
            raise ValueError('artifact content must be text when supplied')
        if locator is not None and not isinstance(locator, str):
            raise ValueError('artifact locator must be text when supplied')
        if excerpt is not None and not isinstance(excerpt, str):
            raise ValueError('artifact excerpt must be text when supplied')
        self.require_tenant_access(
            venture_id, agent_id, "research:write", 1)
        self._past_time(observed_at, 'artifact observed_at')
        ch = self._hash(content) if content is not None else None
        with self._tx("artifact_stored", "artifact", None, agent_id,
                      venture_id=venture_id, source_id=source_id):
            cur = self.db.execute(
                "INSERT INTO artifacts(venture_id,source_id,locator,"
                "content_hash,excerpt,observed_at,stored_at)"
                " VALUES(?,?,?,?,?,?,?)",
                (venture_id, source_id, locator, ch, excerpt,
                 observed_at, time.time()))
            aid = cur.lastrowid
        return aid

    def get_artifacts(self, artifact_ids: list[int], *,
                      venture_id: int | None = None,
                      principal_id: str | None = None) -> list[dict]:
        if not artifact_ids:
            return []
        tenant_layer = self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND "
            "name='tenant_venture_ownership'").fetchone()
        if tenant_layer and venture_id is None:
            raise PermissionDenied(
                "tenant artifact reads require an explicit venture")
        if venture_id is not None:
            self.require_tenant_read(
                venture_id, principal_id, "research")
        marks = ",".join("?" * len(artifact_ids))
        query = f"SELECT * FROM artifacts WHERE id IN ({marks})"
        args = list(artifact_ids)
        if venture_id is not None:
            query += " AND venture_id=?"
            args.append(venture_id)
        return [dict(r) for r in self.db.execute(query, args)]

    # ---------- ventures & tasks ----------

    @staticmethod
    def _nonempty_text(value, name: str) -> None:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f'{name} must be non-empty text')

    def require_active_venture(self, venture_id: int) -> None:
        row = self.db.execute(
            "SELECT status FROM ventures WHERE id=?",
            (venture_id,)).fetchone()
        if row is None:
            raise ValueError("unknown venture")
        if row["status"] != "active":
            raise PermissionDenied("venture is no longer active")

    def create_venture(self, name: str) -> int:
        self._nonempty_text(name, 'venture name')
        with self._tx("venture_created", "venture", None, name=name):
            cur = self.db.execute(
                "INSERT INTO ventures(name,created_at) VALUES(?,?)",
                (name, time.time()))
            vid = cur.lastrowid
        return vid

    def spawn_task(self, venture_id: int, kind: str,
                   payload: dict | None = None,
                   budget_cap: float | None = None,
                   parent_id: int | None = None,
                   depends_on: list[int] | None = None,
                   actor: str | None = None) -> int:
        """budget_cap: NULL = uncapped, 0 = strict zero spend.
        depends_on/parent_id must be tasks in THIS venture — a foreign
        task id is an ownership violation, not a typo.
        actor: the principal the task write is attributed to.  Required on
        tenant-owned ventures (`task:spawn` at member level); legacy
        databases and unowned ventures keep their local behavior."""
        self.require_active_venture(venture_id)
        self.require_tenant_access(
            venture_id, actor, "task:spawn", 1)
        self._nonempty_text(kind, 'task kind')
        if payload is not None and not isinstance(payload, dict):
            raise ValueError('task payload must be a JSON object')
        payload_json = self._canonical_json(payload or {})
        if depends_on is None:
            depends_on = []
        if not isinstance(depends_on, (list, tuple)):
            raise ValueError('depends_on must be a list of task ids')
        depends_on = list(depends_on)
        refs = depends_on + ([parent_id] if parent_id is not None else [])
        for ref in refs:
            if isinstance(ref, bool) or not isinstance(ref, int) or ref <= 0:
                raise ValueError('task references must be positive integer ids')
        if len(set(depends_on)) != len(depends_on):
            raise ValueError('depends_on must not contain duplicate task ids')
        if budget_cap is not None:
            self._nonnegative(budget_cap, 'budget cap')
        for ref in refs:
            owner = self.db.execute(
                "SELECT venture_id FROM tasks WHERE id=?",
                (ref,)).fetchone()
            if owner is None or owner["venture_id"] != venture_id:
                raise PermissionDenied(
                    f"task {ref} does not exist in venture "
                    f"{venture_id} — dependencies cannot cross ventures")
        deps_json = self._canonical_json(depends_on)
        now = time.time()
        with self._tx("task_spawned", "task", None,
                      venture_id=venture_id, task_kind=kind,
                      budget_cap=budget_cap, parent_id=parent_id,
                      depends_on=depends_on):
            cur = self.db.execute(
                "INSERT INTO tasks(venture_id,kind,payload,depends_on,"
                "budget_cap,parent_id,created_at,updated_at)"
                " VALUES(?,?,?,?,?,?,?,?)",
                (venture_id, kind, payload_json, deps_json, budget_cap,
                 parent_id, now, now))
            tid = cur.lastrowid
        return tid

    def _deps_of(self, task_id: int) -> list[int]:
        r = self.db.execute("SELECT depends_on FROM tasks WHERE id=?",
                            (task_id,)).fetchone()
        return json.loads(r["depends_on"]) if r else []

    def resolve_task(self, task_id: int, agent_id: str) -> None:
        """Semantic resolution — Apodex rule: resolved means the work
        was returned AND sufficiently checked, not that a process ended.
        Requires: all deps resolved/cancelled, and every report filed
        under this task that claims observed/reported provenance to be
        verified (or committed). Anything less -> ResolutionError."""
        t = self.db.execute(
            "SELECT status FROM tasks WHERE id=?", (task_id,)).fetchone()
        if t is None:
            raise ValueError(f"task {task_id} does not exist")
        with self._tx("task_resolved", "task", task_id, agent_id):
            if not self.db.in_transaction:
                self.db.execute('BEGIN IMMEDIATE')
            for dep in self._deps_of(task_id):
                d = self.db.execute("SELECT status FROM tasks WHERE id=?",
                                    (dep,)).fetchone()
                if d and d["status"] not in ("resolved", "cancelled"):
                    raise VerificationError(
                        f"task {task_id} blocked by unresolved dep {dep}")
            pending = self.db.execute(
                "SELECT id FROM reports WHERE task_id=? AND provenance IN "
                "('observed','reported_by_source') AND status NOT IN "
                "('verified','committed')", (task_id,)).fetchall()
            if pending:
                raise VerificationError(
                    f"task {task_id}: {len(pending)} evidence-claim "
                    f"report(s) unverified — resolve needs checked work")
            cur = self.db.execute(
                "UPDATE tasks SET status='resolved',updated_at=? "
                "WHERE id=? AND status NOT IN "
                "(" + _TERMINAL_TASK_STATUSES + ")",
                (time.time(), task_id))
            if cur.rowcount != 1:
                raise ValueError(f"task {task_id} is already terminal")

    def _cancel_dependents(self, task_id: int, agent_id: str) -> list[int]:
        """Cancel nonterminal descendants of an already-failed task.
        Returns the list of cancelled task ids. Independent branches are
        deliberately untouched."""
        cancelled = []
        frontier = [task_id]
        while frontier:
            cur = frontier.pop()
            rows = self.db.execute(
                "SELECT id,depends_on FROM tasks WHERE status NOT IN "
                "(" + _TERMINAL_TASK_STATUSES + ")").fetchall()
            nxt = [r["id"] for r in rows
                   if cur in json.loads(r["depends_on"])]
            for nid in nxt:
                try:
                    with self._tx("task_cancelled", "task", nid, agent_id,
                                  reason=f"dep {cur} failed"):
                        c = self.db.execute(
                            "UPDATE tasks SET status='cancelled',"
                            "updated_at=? WHERE id=? AND status NOT IN "
                            "(" + _TERMINAL_TASK_STATUSES + ")",
                            (time.time(), nid))
                        if c.rowcount != 1:
                            raise _ConcurrentTransition(nid)
                except _ConcurrentTransition:
                    continue
                cancelled.append(nid)
            frontier.extend(nxt)
        return cancelled

    def fail_task(self, task_id: int, agent_id: str,
                  reason: str = "") -> list[int]:
        """Mark failed and cascade: only DESCENDANT tasks are cancelled
        — the Apodex 'failed premise invalidates only its dependents'
        rule. Returns the list of cancelled task ids."""
        with self._tx("task_failed", "task", task_id, agent_id,
                      reason=reason):
            cur = self.db.execute(
                "UPDATE tasks SET status='failed',updated_at=? WHERE id=? "
                "AND status NOT IN (" + _TERMINAL_TASK_STATUSES + ")",
                (time.time(), task_id))
            if cur.rowcount != 1:
                raise ValueError(f"task {task_id} is already terminal")
        return self._cancel_dependents(task_id, agent_id)

    def finalize_partial(self, task_id: int, agent_id: str) -> dict:
        """Graceful exhaustion: commit every VERIFIED report produced
        under this task, then mark it 'partial' — useful work survives
        a budget/timeout kill instead of being discarded."""
        committed = []
        for r in self.db.execute(
                "SELECT id FROM reports WHERE task_id=? AND "
                "status='verified'", (task_id,)).fetchall():
            self.commit_report(r["id"], by=agent_id)
            committed.append(r["id"])
        with self._tx("task_partial", "task", task_id, agent_id,
                      committed=committed):
            cur = self.db.execute(
                "UPDATE tasks SET status='partial',updated_at=? "
                "WHERE id=? AND status NOT IN "
                "(" + _TERMINAL_TASK_STATUSES + ")",
                (time.time(), task_id))
            if cur.rowcount != 1:
                raise ValueError(f"task {task_id} is already terminal")
        return {"committed": committed}

    def claim_task(self, task_id: int, agent_id: str) -> bool:
        cur = self.db.execute(
            "UPDATE tasks SET status='claimed',assignee=?,updated_at=?"
            " WHERE id=? AND status='queued'",
            (agent_id, time.time(), task_id))
        if cur.rowcount:
            self._append_event("task_claimed", "task", task_id,
                               agent_id, "{}")
            self.db.commit()
            return True
        self.db.rollback()
        return False

    def complete_task(self, task_id: int, agent_id: str,
                      ok: bool = True) -> None:
        with self._tx("task_completed", "task", task_id, agent_id, ok=ok):
            # Terminal statuses match execute_tool's non-executable
            # set — a racing cancel/complete must not be overwritten.
            cur = self.db.execute(
                "UPDATE tasks SET status=?,updated_at=? WHERE id=? "
                "AND status NOT IN "
                "('done','failed','cancelled','resolved','partial')",
                ("done" if ok else "failed", time.time(), task_id))
            if cur.rowcount != 1:
                raise ValueError(
                    f"task {task_id} is already terminal")

    def record_cost(self, task_id: int, amount: float,
                    kind: str = "compute",
                    agent_id: str | None = None) -> None:
        self._nonnegative(amount, 'cost')
        row = self.db.execute(
            "SELECT budget_cap,cost_incurred,budget_reserved FROM tasks WHERE id=?",
            (task_id,)).fetchone()
        if row is None:
            raise ValueError('unknown task')
        new = row["cost_incurred"] + amount
        if row["budget_cap"] is not None and new + row["budget_reserved"] > row["budget_cap"]:
            self._log_only("budget_denied", "task", task_id, agent_id,
                           amount=amount, cap=row["budget_cap"])
            raise BudgetExceeded(
                f"task {task_id}: {new} would exceed cap {row['budget_cap']}")
        with self._tx("cost_recorded", "task", task_id, agent_id,
                      amount=amount, cost_kind=kind):
            self.db.execute("UPDATE tasks SET cost_incurred=? WHERE id=?",
                            (new, task_id))

    def task_table(self, venture_id: int | None = None,
                   principal_id: str | None = None) -> list[dict]:
        """The orchestrator's status view — the Apodex status table.

        A specific tenant-owned venture requires `data:task:read`.
        An aggregate view returns only the caller's readable owned
        ventures; unowned rows never enter a tenant aggregate.  Legacy
        databases without the tenant layer keep the unfiltered table."""
        q = "SELECT id,venture_id,kind,status,budget_cap,cost_incurred," \
            "assignee,parent_id FROM tasks"
        if venture_id is not None:
            self.require_tenant_read(venture_id, principal_id, "task")
            rows = self.db.execute(q + " WHERE venture_id=?",
                                   (venture_id,))
            return [dict(r) for r in rows]
        readable = self.tenant_readable_ventures(principal_id, "task")
        if readable is None:
            return [dict(r) for r in self.db.execute(q)]
        if not readable:
            return []
        marks = ",".join("?" for _ in readable)
        return [dict(r) for r in self.db.execute(
            q + f" WHERE venture_id IN ({marks})", tuple(readable))]

    # ---------- report pool ----------

    def submit_report(self, venture_id: int, agent_id: str, claim: str,
                      provenance: str, confidence: float = 0.5,
                      evidence: list[int] | None = None,
                      known_at: float | None = None,
                      task_id: int | None = None,
                      opportunity_id: int | None = None) -> int:
        self.require_active_venture(venture_id)
        self._nonempty_text(agent_id, 'report author')
        self._nonempty_text(claim, 'report claim')
        self.require_tenant_access(
            venture_id, agent_id, "research:write", 1)
        self._probability(confidence)
        self._past_time(known_at, 'report known_at')
        if provenance not in PROVENANCE:
            raise ValueError(f"provenance must be one of {PROVENANCE}")
        with self._tx("report_submitted", "report", None, agent_id,
                      venture_id=venture_id, provenance=provenance,
                      opportunity_id=opportunity_id):
            rid = self._insert_report(venture_id,agent_id,claim,provenance,
                                      confidence,evidence,known_at,task_id,opportunity_id)
        return rid

    def _insert_report(self, venture_id, agent_id, claim, provenance,
                       confidence=.5, evidence=None, known_at=None,
                       task_id=None, opportunity_id=None):
        """Insert inside the caller's audit transaction; never commits alone."""
        if provenance not in PROVENANCE: raise ValueError('invalid provenance')
        self._nonempty_text(agent_id, 'report author')
        self._nonempty_text(claim, 'report claim')
        self._probability(confidence)
        self._past_time(known_at, 'report known_at')
        if evidence is None:
            evidence = []
        if not isinstance(evidence, (list, tuple)):
            raise ValueError('evidence must be a list of artifact ids')
        evidence = list(evidence)
        for aid in evidence:
            if isinstance(aid, bool) or not isinstance(aid, int) or aid <= 0:
                raise ValueError('evidence artifact ids must be positive integers')
        if len(set(evidence)) != len(evidence):
            raise ValueError('evidence must not contain duplicate artifact ids')
        if task_id is not None:
            owner=self.db.execute('SELECT venture_id FROM tasks WHERE id=?',(task_id,)).fetchone()
            if owner is None: raise ValueError('unknown report task')
            if owner['venture_id']!=venture_id: raise PermissionDenied('report task belongs to another venture')
        for aid in evidence:
            a=self.db.execute('SELECT venture_id FROM artifacts WHERE id=?',(aid,)).fetchone()
            if a is None or a['venture_id']!=venture_id: raise PermissionDenied('evidence artifact does not exist in this venture — evidence cannot cross ventures')
        return self.db.execute(
            'INSERT INTO reports(venture_id,task_id,agent_id,claim,provenance,confidence,evidence,opportunity_id,content_hash,known_at,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
            (venture_id,task_id,agent_id,claim,provenance,confidence,self._canonical_json(evidence),opportunity_id,
             self._hash(claim,provenance,evidence,known_at),known_at,time.time())).lastrowid

    def verify_report(self, report_id: int, verifier_id: str,
                      outcome: str, notes: str = "") -> None:
        """External-verifier rule, hardened: verifier must be a
        REGISTERED agent, must differ from the author, and signs the
        report's content hash — verifying exactly this version."""
        if outcome not in VERIFICATION_OUTCOMES:
            raise ValueError(f"outcome must be one of "
                             f"{VERIFICATION_OUTCOMES}")
        r = self.db.execute(
            "SELECT * FROM reports "
            "WHERE id=?", (report_id,)).fetchone()
        if r is None:
            raise VerificationError('unknown report')
        self.require_tenant_access(
            r["venture_id"], verifier_id, "research:write", 1)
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
        ok = outcome == "supported"  # supported-in-scope only; contradicted/insufficient -> rejected
        with self._tx("report_verified", "report", report_id, verifier_id,
                      outcome=outcome):
            # Acquire the source version and the review receipt under one lock.
            if not self.db.in_transaction:
                self.db.execute('BEGIN IMMEDIATE')
            r = self.db.execute('SELECT * FROM reports WHERE id=?', (report_id,)).fetchone()
            if r is None or self.agent_role(verifier_id) is None:
                raise VerificationError('report or reviewer no longer exists')
            if r['provenance'] in NEEDS_VERIFIER and verifier_id == r['agent_id']:
                raise VerificationError('author cannot verify their own empirical report')
            from .evidence_guard import review_context
            # Revocation must remain possible even after a source was deleted.
            context_hash = review_context(
                self, r, principal_id=verifier_id)[0] if ok else None
            self.db.execute(
                "INSERT INTO verifications(report_id,verifier_id,outcome,"
                "report_hash,notes,created_at,context_hash) VALUES(?,?,?,?,?,?,?)",
                (report_id, verifier_id, outcome, r["content_hash"],
                 notes, time.time(), context_hash))
            cur = self.db.execute(
                "UPDATE reports SET status=?,verifier_id=?,verified_at=?"
                " WHERE id=? AND status!='committed'",
                ("verified" if ok else "rejected", verifier_id,
                 time.time(), report_id))
            if cur.rowcount != 1:
                raise VerificationError(
                    f"report {report_id} is already committed")

    def commit_report(self, report_id: int, by: str = "operator") -> None:
        """Move a report into committed evidence. OBSERVED/REPORTED must
        be verified first; other provenance classes commit directly —
        the provenance tag itself is the warning label."""
        r = self.db.execute(
            "SELECT venture_id,status,provenance FROM reports WHERE id=?",
            (report_id,)).fetchone()
        if r is None:
            raise VerificationError('unknown report')
        self.require_tenant_access(
            r["venture_id"], by, "research:write", 1)
        if r["provenance"] in NEEDS_VERIFIER and r["status"] != "verified":
            raise VerificationError(
                f"report {report_id} ({r['provenance']}) is "
                f"{r['status']} — cannot commit unverified evidence")
        if r['provenance'] in NEEDS_VERIFIER:
            from .evidence_guard import report_snapshot
            owner = self.db.execute('SELECT venture_id FROM reports WHERE id=?', (report_id,)).fetchone()[0]
            try:
                report_snapshot(
                    self, report_id, owner, principal_id=by)
            except PermissionError as exc:
                raise VerificationError(str(exc)) from exc
        with self._tx("report_committed", "report", report_id, by):
            cur = self.db.execute(
                "UPDATE reports SET status='committed' WHERE id=? "
                "AND status=?",
                (report_id, r["status"]))
            if cur.rowcount != 1:
                raise VerificationError(
                    f"report {report_id} changed concurrently")

    def read_pool(self, venture_id: int | None = None,
                  status: str | None = None,
                  provenance: str | None = None,
                  principal_id: str | None = None) -> list[Report]:
        """The pool the orchestrator reads — never raw agent context."""
        q, args = ("SELECT * FROM reports WHERE 1=1", [])
        if venture_id is not None:
            self.require_tenant_read(
                venture_id, principal_id, "research")
            q += " AND venture_id=?"; args.append(venture_id)
        else:
            readable = self.tenant_readable_ventures(
                principal_id, "research")
            if readable is not None:
                if not readable:
                    return []
                marks = ",".join("?" for _ in readable)
                q += f" AND venture_id IN ({marks})"
                args.extend(readable)
        if status:
            q += " AND status=?"; args.append(status)
        if provenance:
            q += " AND provenance=?"; args.append(provenance)
        return [Report(r["id"], r["venture_id"], r["task_id"],
                       r["agent_id"], r["claim"], r["provenance"],
                       r["confidence"], r["status"])
                for r in self.db.execute(q, args)]

    def evidence_bundle(self, venture_id: int,
                        principal_id: str | None = None) -> list[dict]:
        """Structured input for synthesis: every verified/committed
        report WITH its provenance, artifact refs, and the verification
        outcome it received. Never reduces evidence to bare strings."""
        self.require_tenant_read(venture_id, principal_id, 'research')
        rows = self.db.execute(
            "SELECT r.*, v.outcome FROM reports r LEFT JOIN "
            "verifications v ON v.id=(SELECT MAX(v2.id) FROM verifications v2 WHERE v2.report_id=r.id AND v2.report_hash=r.content_hash) WHERE r.venture_id=? "
            "AND r.status IN ('verified','committed')",
            (venture_id,))
        from .evidence_guard import report_snapshot
        result = []
        for r in rows:
            if r['provenance'] in NEEDS_VERIFIER:
                try:
                    report_snapshot(
                        self, r['id'], venture_id,
                        principal_id=principal_id)
                except PermissionError:
                    continue
            result.append({"report_id": r['id'], "claim": r["claim"], "provenance": r["provenance"],
                 "confidence": r["confidence"],
                 "evidence": json.loads(r["evidence"]),
                 "known_at": r["known_at"],
                 "verification": r["outcome"],
                 "agent_id": r["agent_id"]})
        return result

    # ---------- episode scoring (HDS6 axes) ----------

    def score_episode(self, venture_id: int,
                      principal_id: str | None = None) -> dict:
        """Process metrics, not outcome metrics — HDS6 axes for how the
        system worked. Rates are None when the denominator is 0.

        A tenant-owned venture requires `data:process:read`.  Event
        kinds are counted through the venture-scoped projection, never
        across the global audit log."""
        self.require_tenant_read(venture_id, principal_id, "process")
        tasks = self.db.execute(
            "SELECT id,kind,status,depends_on FROM tasks "
            "WHERE venture_id=?", (venture_id,)).fetchall()
        reports = self.db.execute(
            "SELECT id,task_id,status,provenance,evidence FROM reports "
            "WHERE venture_id=?", (venture_id,)).fetchall()
        vers = self.db.execute(
            "SELECT v.outcome FROM verifications v JOIN reports r ON "
            "v.report_id=r.id WHERE r.venture_id=?",
            (venture_id,)).fetchall()
        kinds = [e["kind"] for e in
                 self.events_for_venture(venture_id)]

        tool_calls = kinds.count("tool_called")
        denials = (kinds.count("permission_denied") +
                   kinds.count("budget_denied"))
        tools = (tool_calls / (tool_calls + denials)
                 if tool_calls + denials else None)

        failed = [t for t in tasks if t["status"] in
                  ("failed", "partial")]
        done_kinds = {t["kind"] for t in tasks
                      if t["status"] in ("resolved", "done")}
        recovered = sum(1 for t in failed
                        if t["status"] == "partial" or
                        t["kind"] in done_kinds)
        repair = recovered / len(failed) if failed else None

        per_task = {}
        for r in reports:
            per_task[r["task_id"]] = per_task.get(r["task_id"], 0) + 1
        multi = sum(1 for v in per_task.values() if v > 1)
        alternatives = multi / len(per_task) if per_task else None

        sup = sum(1 for v in vers if v["outcome"] == "supported")
        con = sum(1 for v in vers if v["outcome"] == "contradicted")
        coherence = sup / (sup + con) if sup + con else None

        committed = [r for r in reports if r["status"] == "committed"]
        cited = sum(1 for r in committed if json.loads(r["evidence"]))
        evidence = cited / len(committed) if committed else None

        return {"tools_success_rate": tools,
                "repair_rate": repair,
                "alternatives_rate": alternatives,
                "coherence_rate": coherence,
                "evidence_coverage": evidence,
                "scope_violations": {
                    "permission_denials": kinds.count("permission_denied"),
                    "budget_denials": kinds.count("budget_denied")},
                "counts": {"tasks": len(tasks), "reports": len(reports),
                           "committed": len(committed),
                           "verifications": len(vers)}}

    # ---------- tool gateway ----------

    @staticmethod
    def _nonnegative(value, name):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ValueError(f'{name} must be finite and nonnegative')

    @staticmethod
    def _probability(value, name='confidence'):
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError(f'{name} must be a finite probability in [0,1]')

    @staticmethod
    def _past_time(value, name):
        if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value) or value > time.time()):
            raise ValueError(f'{name} must be finite and not in the future')

    def execute_tool(self, task_id: int, venture_id: int, agent_id: str,
                     tool_name: str, args: dict, fn,
                     est_cost: float = 0.0, *, idempotency_key: str | None = None) -> dict:
        """The ONLY path a tool runs through: validate -> permission ->
        budget reservation -> execute -> record receipt. A callable
        smuggled in here cannot bypass the permission table."""
        self._nonnegative(est_cost, 'estimated cost')
        self._nonempty_text(tool_name, 'tool name')
        self._nonempty_text(agent_id, 'agent id')
        if not isinstance(args, dict):
            raise ValueError('tool args must be a JSON object')
        if not callable(fn):
            raise ValueError('tool callable required')
        if idempotency_key is not None and (not isinstance(idempotency_key,str) or not idempotency_key.strip()):
            raise ValueError('idempotency key must be nonempty text')
        request_hash = self._hash(
            tool_name, agent_id, self._canonical_json(args), est_cost)
        self.require(venture_id, f'tool:{tool_name}', 1, agent_id)
        # Reserve the estimate atomically across connections before side effects.
        try:
            self.db.execute('BEGIN IMMEDIATE')
            # Permission is checked again under the reservation lock.
            permission = self.db.execute('SELECT * FROM permissions WHERE venture_id=? AND action_class=?',
                                         (venture_id, f'tool:{tool_name}')).fetchone()
            if not permission or permission['level'] < 1 or (permission['expires_at'] is not None and permission['expires_at'] <= time.time()):
                raise PermissionDenied('tool permission missing, revoked or expired')
            tenant = self.tenant_access_decision(
                venture_id, agent_id, f'tool:{tool_name}', 1)
            if not tenant['allowed']:
                raise PermissionDenied(
                    'tenant access changed before execution: ' +
                    tenant['reason'])
            task = self.db.execute('SELECT * FROM tasks WHERE id=?', (task_id,)).fetchone()
            if task is None:
                raise ValueError('unknown task')
            if task['venture_id'] != venture_id:
                raise PermissionDenied('task belongs to another venture')
            if task['status'] in ('failed', 'cancelled', 'done', 'resolved', 'partial'):
                raise PermissionDenied('task is no longer executable')
            venture = self.db.execute('SELECT status FROM ventures WHERE id=?', (venture_id,)).fetchone()
            if not venture or venture['status'] != 'active':
                raise PermissionDenied('venture is no longer active')
            for dep in json.loads(task['depends_on'] or '[]'):
                row = self.db.execute('SELECT venture_id,status FROM tasks WHERE id=?', (dep,)).fetchone()
                if not row or row['venture_id'] != venture_id or row['status'] != 'resolved':
                    raise PermissionDenied('execution dependency is unresolved or cancelled')
            # Customer-experiment consent/review must still hold at execution,
            # including when an interview was stopped after task creation.
            if self.db.execute("SELECT 1 FROM sqlite_master WHERE name='experiments'").fetchone():
                exp = self.db.execute('SELECT * FROM experiments WHERE task_id=?', (task_id,)).fetchone()
                if exp and exp['interview_session_id']:
                    session = self.db.execute('SELECT * FROM interview_sessions WHERE id=? AND venture_id=?',
                                              (exp['interview_session_id'], venture_id)).fetchone()
                    if (exp['venture_id'] != venture_id or not session or session['status'] != 'confirmed'
                            or not session['eligible'] or not exp['locked'] or not exp['reviewed_by']
                            or exp['baseline'] is None or not (exp['stop_rule'] or '').strip()):
                        raise PermissionDenied('customer experiment requires current consent, baseline, stop rule and operator review')
            payload = json.loads(task['payload'] or '{}')
            if 'evidence_binding' in payload:
                from .evidence_guard import require_task_evidence
                require_task_evidence(
                    self, venture_id, payload['evidence_binding'],
                    principal_id=agent_id)
            if self.db.execute("SELECT 1 FROM sqlite_master WHERE name='constraints'").fetchone():
                from .executive import ExecutiveCore
                executive = object.__new__(ExecutiveCore)
                executive.op, executive.venture_id = self, venture_id
                checked = executive.check_constraints(dict(action=tool_name, payload=args))
                if not checked['allowed']:
                    raise PermissionDenied('current Executive hard constraints block execution')
            if 'goal_id' in payload:
                from .goals import GoalEngine
                goal=object.__new__(GoalEngine); goal.op=self
                goal.require_execution(payload['goal_id'],venture_id,args,
                                       principal_id=agent_id)
            if payload.get('memory_ids'):
                from .memory import MemorySystem
                # Initialization is forbidden here because executescript commits the reservation.
                memory = object.__new__(MemorySystem)
                memory.op = self
                memory.vid = venture_id
                memory.principal_id = agent_id
                memory.require_current(payload['memory_ids'])
            if 'field_trial_id' in payload:
                self.authorize_manual_trial(payload['field_trial_id'],
                                            venture_id, actor=agent_id)
            if 'commercial_offer_id' in payload:
                self.authorize_commercial_offer(payload['commercial_offer_id'], venture_id,
                                                actor=agent_id)
            if 'economic_request_id' in payload:
                from .safety_kernel import require_reserved
                require_reserved(self, venture_id, payload['economic_request_id'], est_cost,
                                 task_id=task_id, idempotency_key=idempotency_key)
            if idempotency_key is not None:
                previous = self.db.execute('SELECT * FROM tool_receipts WHERE venture_id=? AND task_id=? AND idempotency_key=?',
                                           (venture_id,task_id,idempotency_key)).fetchone()
                if previous:
                    if previous['request_hash'] != request_hash:
                        raise PermissionDenied('idempotency key reused with different request')
                    if previous['status'] != 'completed':
                        raise PermissionDenied('prior execution incomplete or failed; reconcile before retry')
                    result = json.loads(previous['result_json'])
                    self.db.commit()
                    return result
            if task['budget_cap'] is not None and task['cost_incurred'] + task['budget_reserved'] + est_cost > task['budget_cap']:
                raise BudgetExceeded('estimate exceeds remaining task budget')
            self.db.execute('UPDATE tasks SET budget_reserved=budget_reserved+? WHERE id=?', (est_cost, task_id))
            receipt = self.db.execute('INSERT INTO tool_receipts(task_id,venture_id,tool,estimated_cost,status,started_at) VALUES(?,?,?,?,?,?)',
                                      (task_id, venture_id, tool_name, est_cost, 'running', time.time())).lastrowid
            self.db.execute('UPDATE tool_receipts SET idempotency_key=?,request_hash=? WHERE id=?',
                            (idempotency_key,request_hash,receipt))
            self._append_event('tool_called', 'task', task_id, agent_id,
                               json.dumps({'tool': tool_name,
                                           'receipt': receipt}))
            self.db.commit()
        except Exception as exc:
            self.db.rollback()
            if isinstance(exc, BudgetExceeded):
                self._log_only('budget_denied', 'task', task_id, agent_id, est_cost=est_cost)
            raise
        try:
            result = fn(args)
            if not isinstance(result, dict):
                raise ValueError('tool must return a receipt dictionary')
            actual = result.get('cost', est_cost)
            self._nonnegative(actual, 'actual cost')
            encoded_result = self._canonical_json(result)
            if len(encoded_result.encode()) > MAX_TOOL_RESULT_BYTES:
                raise ValueError('tool receipt exceeds maximum stored size')
        except BaseException as exc:
            with self._tx('tool_failed', 'task', task_id, agent_id, receipt=receipt, error=type(exc).__name__):
                # Failure does not establish zero incurred cost. Hold the
                # reservation until an operator reconciles the unknown receipt.
                # Conditional writes: a reconciled/interrupted receipt or a
                # terminal task is never overwritten by a late failure.
                self.db.execute("UPDATE tasks SET status='failed',updated_at=? WHERE id=? AND status NOT IN (" + _TERMINAL_TASK_STATUSES + ")", (time.time(), task_id))
                self.db.execute("UPDATE tool_receipts SET status='failed',error=?,completed_at=? WHERE id=? AND status IN ('started','running')", (type(exc).__name__, time.time(), receipt))
            raise
        self.db.execute('BEGIN IMMEDIATE')
        receipt_state = self.db.execute('SELECT status,actual_cost FROM tool_receipts WHERE id=?', (receipt,)).fetchone()
        if receipt_state['actual_cost'] is not None:
            # A stale execution can finish after an operator reconciled it.
            # Its cost was already counted; do not settle the reservation twice.
            self._append_event('late_tool_completion_requires_review', 'receipt', receipt, agent_id,
                               json.dumps({'reported_cost':actual,'recorded_cost':receipt_state['actual_cost']}))
            self.db.commit()
            raise PermissionDenied('receipt already reconciled; inspect late completion before further action')
        task = self.db.execute('SELECT * FROM tasks WHERE id=?', (task_id,)).fetchone()
        total = task['cost_incurred'] + actual
        breach = bool(task['budget_cap'] is not None and total > task['budget_cap'])
        # the grant may have been revoked while the callable ran - the
        # side effect already happened, so the receipt is FLAGGED, not
        # hidden: 'completed_after_revocation' is audit truth.
        revoked = (not self.check(venture_id, f'tool:{tool_name}', 1) or
                   not self.tenant_access_decision(
                       venture_id, agent_id, f'tool:{tool_name}', 1)['allowed'])
        cancelled = task['status'] == 'cancelled'
        status = ('budget_breached' if breach else 'completed_after_cancellation' if cancelled else
                  'completed_after_revocation' if revoked else 'completed')
        kind = ('budget_breached' if breach else
                'tool_completed_after_revocation' if revoked else 'cost_recorded')
        with self._tx(kind, 'task', task_id, agent_id,
                      receipt=receipt, amount=actual, cost_kind=tool_name):
            self.db.execute("UPDATE tasks SET cost_incurred=?,budget_reserved=MAX(0,budget_reserved-?),status=CASE WHEN ? THEN 'failed' ELSE status END,updated_at=? WHERE id=?", (total, est_cost, breach, time.time(), task_id))
            self.db.execute('UPDATE tool_receipts SET actual_cost=?,status=?,completed_at=? WHERE id=?', (actual, status, time.time(), receipt))
            self.db.execute('UPDATE tool_receipts SET result_json=? WHERE id=?', (encoded_result,receipt))
        if breach:
            raise BudgetExceeded('actual cost exceeded budget; incurred cost recorded and task failed')
        if revoked:
            result['completed_after_revocation'] = True
        if cancelled:
            result['completed_after_cancellation'] = True
        return result

    def bind_task_evidence(self, task_id, venture_id, **kwargs):
        from .evidence_guard import bind_task_evidence
        return bind_task_evidence(self, task_id, venture_id, **kwargs)

    def reconcile_tool_receipt(self, receipt_id, venture_id, *, actual_cost, source, by='operator'):
        """Record an uncertain execution's cost; never replay its side effects.

        A tenant-owned venture requires `receipt:reconcile` at admin
        level attributed to `by`; unowned ventures keep the legacy
        literal-operator requirement."""
        decision = self.require_tenant_access(
            venture_id, by, "receipt:reconcile", 2)
        if decision["org_id"] is None and by != 'operator':
            raise PermissionDenied('operator reconciliation required')
        self._nonnegative(actual_cost,'reconciled actual cost')
        if not isinstance(source,str) or not source.strip(): raise ValueError('reconciliation source required')
        self.db.execute('BEGIN IMMEDIATE')
        with self._tx('tool_cost_reconciled','receipt',receipt_id,by,source=source,amount=actual_cost):
            receipt = self.db.execute('SELECT * FROM tool_receipts WHERE id=? AND venture_id=?', (receipt_id,venture_id)).fetchone()
            if not receipt or receipt['status'] not in ('failed','interrupted') or receipt['actual_cost'] is not None:
                raise PermissionDenied('owned failed or interrupted receipt with unknown cost required')
            self.db.execute("UPDATE tasks SET cost_incurred=cost_incurred+?,budget_reserved=MAX(0,budget_reserved-?) WHERE id=?",
                            (actual_cost,receipt['estimated_cost'],receipt['task_id']))
            self.db.execute("UPDATE tool_receipts SET actual_cost=?,status='reconciled_failed' WHERE id=?",(actual_cost,receipt_id))
        return {'receipt_id':receipt_id,'actual_cost':actual_cost,'execution_status':'failed; no automatic retry'}

    def authorize_manual_trial(self, trial_id: int, venture_id: int,
                               actor: str | None = None) -> None:
        """Independently check a manual protocol; never perform a callback.

        The human's scoped permission, current consent, frozen comparison,
        deadline and zero-spending contract all remain mandatory.
        """
        from .field_trial import assert_manual_trial_ready
        assert_manual_trial_ready(self, trial_id, venture_id, actor)

    def authorize_commercial_offer(self, offer_id: int, venture_id: int,
                                   actor: str | None = None) -> None:
        """Recheck a bounded manual offer; never send, sign, charge or deliver."""
        from .commercial import assert_commercial_offer_ready
        assert_commercial_offer_ready(self, offer_id, venture_id, actor)

    def reconcile_receipts(self, max_age: float = 900.0,
                           now: float | None = None) -> list[int]:
        """Flag stale executions for investigation, retaining unknown costs.

        Age alone does not prove a callable died or had no effect. Block new
        actions on its task, keep the reservation, and require operator cost
        reconciliation. Both the legacy 'started' and current 'running' states
        are recognized. Never automatically replay an interrupted action.
        """
        self._nonnegative(max_age, 'maximum receipt age')
        now = time.time() if now is None else now
        self._nonnegative(now, 'reconciliation time')
        self.db.execute('BEGIN IMMEDIATE')
        rows = self.db.execute(
            "SELECT id,task_id,estimated_cost FROM tool_receipts "
            "WHERE status IN ('started','running') AND started_at<?",
            (now - max_age,)).fetchall()
        ids = []
        try:
            for r in rows:
                c = self.db.execute(
                    "UPDATE tool_receipts SET status='interrupted',"
                    "error='no completion recorded',completed_at=? "
                    "WHERE id=? AND status IN ('started','running')",
                    (now, r["id"]))
                if c.rowcount != 1:
                    continue
                self.db.execute(
                    "UPDATE tasks SET status='failed',updated_at=? WHERE id=? AND status NOT IN (" + _TERMINAL_TASK_STATUSES + ")",
                    (now, r['task_id']))
                self._append_event('receipt_interrupted','receipt',r['id'],None,
                                   json.dumps({'task_id':r['task_id'],'reservation_retained':True}))
                ids.append(r['id'])
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise
        return ids

    # ---------- permissions (L0-L3 per action class) ----------

    def grant(self, venture_id: int, action_class: str, level: int,
              granted_by: str, *, expires_at: float | None = None) -> None:
        self.require_active_venture(venture_id)
        self._nonempty_text(action_class, 'action class')
        if isinstance(level, bool) or not isinstance(level, int) or level < 0:
            raise ValueError('permission level must be a nonnegative integer')
        decision = self.require_tenant_access(
            venture_id, granted_by, "permission:grant", 3)
        # authority must resolve to a real principal: a tenant owner on an
        # owned venture, or the local operator on a legacy unowned venture.
        if decision["org_id"] is None and granted_by != "operator":
            raise PermissionDenied(
                'only the operator can grant authority')
        if expires_at is not None:
            self._nonnegative(expires_at, 'permission expiry')
            if expires_at <= time.time(): raise ValueError('permission expiry must be in the future')
        with self._tx("permission_granted", "venture", venture_id,
                      granted_by, action_class=action_class, level=level):
            self.db.execute(
                "INSERT OR REPLACE INTO permissions(venture_id,"
                "action_class,level,granted_by,granted_at)"
                " VALUES(?,?,?,?,?)",
                (venture_id, action_class, level, granted_by,
                 time.time()))
            self.db.execute('UPDATE permissions SET expires_at=? WHERE venture_id=? AND action_class=?',
                            (expires_at,venture_id,action_class))

    def check(self, venture_id: int, action_class: str,
              needed: int) -> bool:
        r = self.db.execute(
            "SELECT level,expires_at FROM permissions WHERE venture_id=? AND "
            "action_class=?", (venture_id, action_class)).fetchone()
        return bool(r and r["level"] >= needed and (r['expires_at'] is None or r['expires_at'] > time.time()))

    def tenant_access_decision(self, venture_id: int,
                               principal_id: str | None,
                               action_class: str, needed: int = 0) -> dict:
        """Evaluate organization ownership from Kernel-resident records.

        Legacy databases without this layer remain explicitly unenforced. Once
        a venture has an ownership row, inactive ownership, a missing policy,
        foreign/expired membership, or an insufficient role all deny. Strict
        mode also denies unowned ventures.
        """
        exists = self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND "
            "name='tenant_venture_ownership'").fetchone()
        base = {"venture_id": venture_id, "principal_id": principal_id,
                "action_class": action_class, "needed": needed,
                "enforced": bool(exists), "allowed": False,
                "reason": None, "org_id": None, "role": None,
                "required_level": None}
        if not exists:
            return {**base, "enforced": False, "allowed": True,
                    "reason": "tenant_layer_not_initialized"}
        mode_row = self.db.execute(
            "SELECT enforcement_mode FROM tenant_settings WHERE singleton=1"
        ).fetchone()
        mode = mode_row["enforcement_mode"] if mode_row else "strict"
        ownership = self.db.execute(
            "SELECT * FROM tenant_venture_ownership WHERE venture_id=?",
            (venture_id,)).fetchone()
        if ownership is None:
            if mode == "legacy_optional":
                return {**base, "allowed": True,
                        "reason": "legacy_unowned_venture"}
            return {**base, "reason": "strict_mode_unowned_venture"}
        base["org_id"] = ownership["org_id"]
        if ownership["status"] != "active":
            return {**base, "reason": "venture_ownership_released"}
        org = self.db.execute(
            "SELECT status FROM tenant_organizations WHERE org_id=?",
            (ownership["org_id"],)).fetchone()
        if org is None or org["status"] != "active":
            return {**base, "reason": "organization_inactive"}
        if not isinstance(principal_id, str) or not principal_id:
            return {**base, "reason": "principal_required"}
        membership = self.db.execute(
            "SELECT * FROM tenant_memberships WHERE org_id=? AND principal_id=?",
            (ownership["org_id"], principal_id)).fetchone()
        if membership is None:
            return {**base, "reason": "principal_not_member"}
        base["role"] = membership["role"]
        if membership["status"] != "active":
            return {**base, "reason": "membership_revoked"}
        if membership["expires_at"] is not None and \
                membership["expires_at"] <= time.time():
            return {**base, "reason": "membership_expired"}
        policy = self.db.execute(
            "SELECT * FROM tenant_action_policies WHERE org_id=? AND "
            "action_class=?", (ownership["org_id"], action_class)).fetchone()
        if policy is None:
            return {**base, "reason": "action_policy_missing"}
        required = max(needed, policy["required_level"])
        base["required_level"] = required
        levels = {"owner": 3, "admin": 2, "member": 1, "viewer": 0}
        level = levels.get(membership["role"], -1)
        if level < required:
            return {**base, "reason": "role_below_required_level"}
        return {**base, "allowed": True, "reason": "allowed"}

    def require_tenant_access(self, venture_id: int,
                              principal_id: str | None,
                              action_class: str, needed: int = 0) -> dict:
        decision = self.tenant_access_decision(
            venture_id, principal_id, action_class, needed)
        if decision["allowed"]:
            return decision
        self._log_only("tenant_access_denied", "venture", venture_id,
                       principal_id, action_class=action_class,
                       reason=decision["reason"], org_id=decision["org_id"],
                       needed=needed)
        raise PermissionDenied(
            f"tenant access denied: {decision['reason']}")

    def require_tenant_read(self, venture_id: int,
                            principal_id: str | None,
                            data_class: str) -> dict:
        """Authorize and audit a tenant-bearing data read.

        Legacy unowned ventures keep their explicit migration behavior. Reads
        from an owned venture require an exact ``data:<class>:read`` policy and
        produce an access event without exposing query results in that event.
        """
        if not isinstance(data_class, str) or not data_class or any(
                char not in "abcdefghijklmnopqrstuvwxyz0123456789_-"
                for char in data_class):
            raise ValueError("data_class must be a lowercase opaque slug")
        action = f"data:{data_class}:read"
        decision = self.require_tenant_access(
            venture_id, principal_id, action, 0)
        if decision["enforced"] and decision["org_id"] is not None:
            self._log_only("tenant_read_authorized", "venture", venture_id,
                           principal_id, action_class=action,
                           org_id=decision["org_id"],
                           role=decision["role"])
        return decision

    def tenant_readable_ventures(self, principal_id: str | None,
                                 data_class: str) -> list[int] | None:
        """Return owned ventures readable by a principal.

        ``None`` means the tenant layer is absent and the legacy caller may
        retain its local single-operator behavior. Once tenant tables exist,
        the result is always an explicit list; unowned ventures are never
        included in an aggregate tenant read, even in migration mode.
        """
        if not isinstance(data_class, str) or not data_class or any(
                char not in "abcdefghijklmnopqrstuvwxyz0123456789_-"
                for char in data_class):
            raise ValueError("data_class must be a lowercase opaque slug")
        exists = self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND "
            "name='tenant_venture_ownership'").fetchone()
        if not exists:
            return None
        if not isinstance(principal_id, str) or not principal_id:
            return []
        action = f"data:{data_class}:read"
        now = time.time()
        rows = self.db.execute(
            "SELECT o.venture_id FROM tenant_venture_ownership o "
            "JOIN tenant_organizations g ON g.org_id=o.org_id "
            "JOIN tenant_memberships m ON m.org_id=o.org_id "
            "AND m.principal_id=? "
            "JOIN tenant_action_policies p ON p.org_id=o.org_id "
            "AND p.action_class=? WHERE o.status='active' "
            "AND g.status='active' AND m.status='active' "
            "AND (m.expires_at IS NULL OR m.expires_at>?) "
            "AND CASE m.role WHEN 'owner' THEN 3 WHEN 'admin' THEN 2 "
            "WHEN 'member' THEN 1 WHEN 'viewer' THEN 0 ELSE -1 END "
            ">=p.required_level ORDER BY o.venture_id",
            (principal_id, action, now)).fetchall()
        ventures = [row["venture_id"] for row in rows]
        for venture_id in ventures:
            self.require_tenant_read(
                venture_id, principal_id, data_class)
        return ventures

    def revoke(self, venture_id, action_class, by='operator'):
        decision = self.require_tenant_access(
            venture_id, by, "permission:revoke", 3)
        if decision["org_id"] is None and by != 'operator':
            raise PermissionDenied('only the operator can revoke authority')
        with self._tx('permission_revoked','venture',venture_id,by,action_class=action_class):
            self.db.execute('DELETE FROM permissions WHERE venture_id=? AND action_class=?', (venture_id,action_class))

    def cancel_task(self, task_id, by='operator'):
        if by != 'operator': raise PermissionDenied('only the operator can cancel this task')
        with self._tx('task_cancelled','task',task_id,by):
            cur = self.db.execute("UPDATE tasks SET status='cancelled',updated_at=? WHERE id=? AND status NOT IN (" + _TERMINAL_TASK_STATUSES + ")", (time.time(),task_id))
            if cur.rowcount != 1:
                raise ValueError(f"task {task_id} is already terminal")

    def require(self, venture_id: int, action_class: str,
                needed: int, agent_id: str | None = None) -> None:
        if not self.check(venture_id, action_class, needed):
            self._log_only("permission_denied", "venture", venture_id,
                           agent_id, action_class=action_class,
                           needed=needed)
            raise PermissionDenied(
                f"{action_class}: needs L{needed}, not granted")
        self.require_tenant_access(
            venture_id, agent_id, action_class, needed)
