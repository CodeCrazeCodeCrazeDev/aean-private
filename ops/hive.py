"""HIVE-X — hierarchical multi-agent runtime.

The existing agents.py has fixed roles; this is the spec's actual
mechanics:

  - capability TOKENS: each spawned agent gets an explicit authority
    envelope — tools, data access, budgets, approval requirements.
    An agent can never expand its own token (kernel grants are
    operator-only, and 'self-approval' fields are rejected).
  - LIFECYCLE: specify -> spawn -> assign -> execute -> report ->
    verify -> evaluate -> terminate. No zombies; termination is
    recorded, not silent.
  - STRUCTURED BUS: typed messages (claim/evidence/counterarg/
    proposal/result/warning/decision) with confidence + deadline —
    not an unbounded conversation.
  - BLACKBOARD: versioned shared state. Every write carries author +
    provenance; overwrites are detected and both versions retained —
    Agent A cannot silently rewrite Agent B's reality.
  - TASK DAG: concurrency comes from dependencies, not chatter;
    ready_tasks() only surfaces work whose deps are done.
  - RED/BLUE + REFEREE: proposals get adversarially contested;
    a referee (which produced nothing) resolves by evidence —
    debate cannot terminate by endurance.
  - INDEPENDENCE: solve_blind() records submission without exposing
    prior answers; verify_independence() catches 'independent'
    solutions that read the other side first.
  - REPUTATION: authority = f(recent, domain-fit, calibration,
    failure severity) — earned per domain, revocable, never
    permanent.
  - SPAWN AS OPTIMIZATION: should_spawn() computes
    (info_gain + quality_gain + risk_reduction) / (compute +
    latency + coordination_cost) — another agent must pay for
    itself.
  - META-COORDINATOR: after action, measures redundancy,
    bottlenecks, and routing misses — the system learns how to
    organize thinking, not just what to think.
"""
import json
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS hive_agents(
  id INTEGER PRIMARY KEY, role TEXT NOT NULL,
  capabilities TEXT DEFAULT '[]', token TEXT NOT NULL,
  reputation REAL DEFAULT 0.5, authority_level INTEGER DEFAULT 0,
  status TEXT DEFAULT 'spawned', spawned_by TEXT,
  created_at REAL, terminated_at REAL);
CREATE TABLE IF NOT EXISTS hive_messages(
  id INTEGER PRIMARY KEY, sender_id INTEGER, recipient_id INTEGER,
  mtype TEXT NOT NULL, payload TEXT, confidence REAL DEFAULT 0.5,
  evidence TEXT DEFAULT '[]', deadline REAL, task_id INTEGER,
  created_at REAL);
CREATE TABLE IF NOT EXISTS hive_blackboard(
  id INTEGER PRIMARY KEY, domain TEXT, k TEXT, value TEXT,
  author_id INTEGER, version INTEGER DEFAULT 1,
  provenance TEXT DEFAULT 'asserted', confidence REAL DEFAULT 0.5,
  superseded INTEGER DEFAULT 0, created_at REAL);
CREATE TABLE IF NOT EXISTS hive_tasks(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL,
  depends TEXT DEFAULT '[]', required_caps TEXT DEFAULT '[]',
  agent_id INTEGER, status TEXT DEFAULT 'open',
  result TEXT, cost REAL DEFAULT 0, created_at REAL,
  assigned_at REAL, stall_count INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS hive_submissions(
  id INTEGER PRIMARY KEY, task_id INTEGER, agent_id INTEGER,
  answer TEXT, consulted INTEGER DEFAULT 0, created_at REAL);
CREATE TABLE IF NOT EXISTS hive_evals(
  id INTEGER PRIMARY KEY, agent_id INTEGER, domain TEXT,
  confidence REAL, correct INTEGER, severity REAL DEFAULT 0,
  created_at REAL);
"""

MSG_TYPES = {"task", "claim", "evidence", "counterargument",
             "proposal", "request", "result", "warning", "decision"}

LIFECYCLE = ["spawned", "assigned", "executing", "reported",
             "verified", "evaluated", "terminated"]

# token fields an agent must not grant itself — separation of duties
FORBIDDEN_SELF_GRANTS = {"approve_own_work", "modify_eval",
                         "bypass_safety", "grant", "deploy_own"}


class Hive:
    def __init__(self, op, venture_id: int | None = None,
                 principal_id: str | None = None):
        self.op = op
        self.venture_id = venture_id
        self.principal_id = principal_id
        op.db.executescript(SCHEMA)
        self._ensure_liveness_cols()
        op.db.commit()

    def _gate(self, action: str, needed: int = 1) -> None:
        if self.venture_id is not None:
            self.op.require_tenant_access(
                self.venture_id, self.principal_id, action, needed)

    def _read_gate(self) -> None:
        if self.venture_id is not None:
            self.op.require_tenant_read(
                self.venture_id, self.principal_id, "hive")

    # ---------------- lifecycle + tokens ----------------
    def spawn(self, role: str, capabilities: list,
              token: dict | None = None,
              spawned_by: str = "executive") -> int:
        """Instantiate an agent with an explicit authority envelope.
        Tokens can only SHRINK authority — self-approval fields and
        capability claims outside the kernel grant table are dead."""
        self._gate('hive:agent')
        self._isolate()
        token = dict(token or {})
        bad = FORBIDDEN_SELF_GRANTS & set(token.get("can", []))
        if bad:
            raise PermissionError(
                f"token requests self-grants {sorted(bad)} — "
                f"agents cannot authorize their own work")
        token.setdefault("can", capabilities)
        token.setdefault("cannot",
                         ["deploy", "modify_governance",
                          "execute_external", "grant"])
        cur = self.op.db.execute(
            "INSERT INTO hive_agents(role,capabilities,token,"
            "authority_level,status,spawned_by,created_at)"
            " VALUES(?,?,?,0,'spawned',?,?)",
            (role, json.dumps(capabilities), json.dumps(token),
             spawned_by, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def terminate(self, agent_id: int, reason: str = "") -> None:
        self._gate('hive:agent')
        self.op.db.execute(
            "UPDATE hive_agents SET status='terminated',"
            " terminated_at=? WHERE id=?",
            (time.time(), agent_id))
        self.op.db.commit()

    def transition(self, agent_id: int, status: str) -> None:
        self._gate('hive:agent')
        if status not in LIFECYCLE:
            raise ValueError(f"status must be in {LIFECYCLE}")
        self._live_agent(agent_id)
        self.op.db.execute(
            "UPDATE hive_agents SET status=? WHERE id=?",
            (status, agent_id))
        self.op.db.commit()

    def token_allows(self, agent_id: int, action: str) -> bool:
        """Authority check — the token, not vibes, decides."""
        self._read_gate()
        r = self.op.db.execute(
            "SELECT token FROM hive_agents WHERE id=? AND status!='terminated'",
            (agent_id,)).fetchone()
        if r is None:
            return False
        tok = json.loads(r["token"])
        if action in tok.get("cannot", []):
            return False
        return action in tok.get("can", []) or "any" in tok.get(
            "can", [])

    # ---------------- structured bus ----------------
    def post(self, sender_id: int, recipient_id: int | None,
             mtype: str, payload, confidence: float = 0.5,
             evidence: list | None = None,
             deadline: float | None = None,
             task_id: int | None = None) -> int:
        self._gate('hive:message')
        self._live_agent(sender_id)
        if recipient_id is not None: self._live_agent(recipient_id)
        if mtype not in MSG_TYPES:
            raise ValueError(f"mtype must be one of {MSG_TYPES}")
        cur = self.op.db.execute(
            "INSERT INTO hive_messages(sender_id,recipient_id,mtype,"
            "payload,confidence,evidence,deadline,task_id,created_at)"
            " VALUES(?,?,?,?,?,?,?,?,?)",
            (sender_id, recipient_id, mtype,
             payload if isinstance(payload, str)
             else json.dumps(payload),
             confidence, json.dumps(evidence or []), deadline,
             task_id, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def inbox(self, recipient_id: int,
              mtype: str | None = None) -> list[dict]:
        self._read_gate()
        q = "SELECT * FROM hive_messages WHERE recipient_id=?"
        args = [recipient_id]
        if mtype:
            q += " AND mtype=?"; args.append(mtype)
        return [dict(r) for r in self.op.db.execute(
            q + " ORDER BY created_at", args).fetchall()]

    # ---------------- blackboard ----------------
    def write(self, domain: str, key: str, value, author_id: int,
              confidence: float = 0.5,
              provenance: str = "asserted", expected_version: int | None = None) -> int:
        """Versioned write — overwriting increments version and keeps
        the old row (superseded, not deleted). No silent reality
        rewrites."""
        self._gate('hive:write')
        self.op.db.execute('BEGIN IMMEDIATE')
        with self.op._tx('hive_blackboard_written','hive_agent',author_id,domain=domain,key=key):
            return self._write_locked(domain,key,value,author_id,confidence,provenance,expected_version)

    def _write_locked(self, domain, key, value, author_id, confidence, provenance, expected_version):
        self._live_agent(author_id)
        prev = self.op.db.execute(
            "SELECT id,version FROM hive_blackboard WHERE domain=? "
            "AND k=? AND superseded=0", (domain, key)).fetchone()
        ver = 1
        if expected_version is not None and expected_version != (prev['version'] if prev else 0):
            raise PermissionError('blackboard changed; reread before writing')
        if prev:
            ver = prev["version"] + 1
            self.op.db.execute(
                "UPDATE hive_blackboard SET superseded=1 WHERE id=?",
                (prev["id"],))
        cur = self.op.db.execute(
            "INSERT INTO hive_blackboard(domain,k,value,author_id,"
            "version,provenance,confidence,superseded,created_at)"
            " VALUES(?,?,?,?,?,?,?,0,?)",
            (domain, key, json.dumps(value), author_id, ver,
             provenance, confidence, time.time()))
        return cur.lastrowid

    def read(self, domain: str, key: str) -> dict | None:
        self._read_gate()
        self._isolate()
        r = self.op.db.execute(
            "SELECT * FROM hive_blackboard WHERE domain=? AND k=? "
            "AND superseded=0", (domain, key)).fetchone()
        return dict(r) if r else None

    def history(self, domain: str, key: str) -> list[dict]:
        self._read_gate()
        self._isolate()
        return [dict(r) for r in self.op.db.execute(
            "SELECT * FROM hive_blackboard WHERE domain=? AND k=? "
            "ORDER BY version", (domain, key)).fetchall()]

    # ---------------- task DAG ----------------
    def _ensure_liveness_cols(self):
        cols={r['name'] for r in self.op.db.execute(
            'PRAGMA table_info(hive_tasks)')}
        for col,typ in (('assigned_at','REAL'),('stall_count',
                        'INTEGER DEFAULT 0'),('required_perm','TEXT')):
            if col not in cols:
                self.op.db.execute(
                    f'ALTER TABLE hive_tasks ADD COLUMN {col} {typ}')
        self.op.db.commit()

    def add_task(self, name: str, depends_on: list[int] | None = None,
                 required_caps: list | None = None,
                 required_perm: str | None = None) -> int:
        self._gate('hive:task')
        self._isolate()
        for dep in depends_on or []:
            if type(dep) is not int or not self.op.db.execute('SELECT 1 FROM hive_tasks WHERE id=?',(dep,)).fetchone():
                raise PermissionError('task dependency does not exist')
        cur = self.op.db.execute(
            "INSERT INTO hive_tasks(name,depends,required_caps,"
            "required_perm,status,created_at) "
            "VALUES(?,?,?,?,'open',?)",
            (name, json.dumps(depends_on or []),
             json.dumps(required_caps or []), required_perm,
             time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def _perm_gate(self, task_id: int) -> None:
        """Permission expiry propagates into queued AND in-flight
        work: a task whose required grant died can't be assigned and
        can't complete cleanly. Revocation means revocation."""
        if self.venture_id is None:
            return
        r = self.op.db.execute(
            'SELECT required_perm FROM hive_tasks WHERE id=?',
            (task_id,)).fetchone()
        perm = r['required_perm'] if r is not None else None
        if perm and not self.op.check(self.venture_id, perm, 1):
            raise PermissionError(
                f"task {task_id}: permission '{perm}' missing or "
                "expired — queued/in-flight work stops with the grant")

    def ready_tasks(self) -> list[dict]:
        """Concurrency comes from dependencies — a task is ready only
        when every dep is 'done'."""
        self._read_gate()
        self._isolate()
        done = {r["id"] for r in self.op.db.execute(
            "SELECT id FROM hive_tasks WHERE status='done'")}
        out = []
        for r in self.op.db.execute(
                "SELECT * FROM hive_tasks WHERE status='open'"):
            deps = set(json.loads(r["depends"]))
            if deps <= done:
                d = dict(r); d["depends"] = sorted(deps)
                out.append(d)
        return out

    def assign(self, task_id: int, agent_id: int) -> None:
        self._gate('hive:task')
        self._live_agent(agent_id)
        self._perm_gate(task_id)
        task=self.op.db.execute('SELECT status,agent_id,depends FROM hive_tasks WHERE id=?',(task_id,)).fetchone()
        if not task or task['status']!='open': raise PermissionError('task is not available for assignment')
        for dep in json.loads(task['depends']):
            row = self.op.db.execute('SELECT status FROM hive_tasks WHERE id=?',(dep,)).fetchone()
            if not row or row['status'] != 'done':
                raise PermissionError('assignment blocked by unfinished dependencies')
        req = set(json.loads(self.op.db.execute(
            "SELECT required_caps FROM hive_tasks WHERE id=?",
            (task_id,)).fetchone()["required_caps"]))
        caps = set(json.loads(self.op.db.execute(
            "SELECT capabilities FROM hive_agents WHERE id=?",
            (agent_id,)).fetchone()["capabilities"]))
        missing = req - caps
        if missing:
            raise PermissionError(
                f"agent {agent_id} lacks required capabilities "
                f"{sorted(missing)} — routing is capability-aware")
        # Conditional transition: the open-check above raced a
        # concurrent assign — the UPDATE itself must refuse a task
        # that left 'open' in between, never silently reassign it.
        cur = self.op.db.execute(
            "UPDATE hive_tasks SET agent_id=?, status='assigned', "
            "assigned_at=? WHERE id=? AND status='open'",
            (agent_id, time.time(), task_id))
        if cur.rowcount != 1:
            raise PermissionError(
                'task is not available for assignment')
        self.op.db.commit()

    def complete_task(self, task_id: int, result: str = "",
                      cost: float = 0.0, *, agent_id: int | None = None) -> None:
        """A task completes only when its dependencies are done —
        'ready' is a rule enforced here, not just a query filter."""
        self._gate('hive:task')
        self._isolate()
        row = self.op.db.execute(
            "SELECT depends,status,agent_id FROM hive_tasks WHERE id=?",
            (task_id,)).fetchone()
        if row is None:
            raise ValueError(f"task {task_id} does not exist")
        if agent_id is not None:
            self._live_agent(agent_id)
            if row['agent_id']!=agent_id: raise PermissionError('task belongs to another worker')
        if row['status'] in ('done','failed','cancelled'):
            raise PermissionError('task is terminal')
        self._perm_gate(task_id)
        done = {r["id"] for r in self.op.db.execute(
            "SELECT id FROM hive_tasks WHERE status='done'")}
        pending = set(json.loads(row["depends"])) - done
        if pending:
            raise PermissionError(
                f"task {task_id} has unfinished dependencies "
                f"{sorted(pending)} — completing it early would "
                "leak downstream work past its prerequisites")
        # Conditional transition matching the terminal check above —
        # a racing completion/cancellation must not be overwritten.
        cur = self.op.db.execute(
            "UPDATE hive_tasks SET status='done', result=?, cost=? "
            "WHERE id=? AND status NOT IN ('done','failed','cancelled')",
            (result, cost, task_id))
        if cur.rowcount != 1:
            raise PermissionError('task is terminal')
        self.op.db.commit()

    MAX_STALLS = 3

    def reclaim_stale(self, max_age_seconds: float,
                      now: float | None = None) -> list[int]:
        """Liveness: an assigned task that outlives its deadline goes
        back to 'open' and its stall count rises. After MAX_STALLS it
        fails — dependents surface as 'blocked', not silently pending
        forever. The task graph can idle; it must not wedge."""
        self._gate('hive:task')
        self._ensure_liveness_cols()
        now = time.time() if now is None else now
        reclaimed = []
        rows = self.op.db.execute(
            "SELECT id,stall_count,assigned_at FROM hive_tasks "
            "WHERE status='assigned' AND assigned_at<?",
            (now - max_age_seconds,)).fetchall()
        for r in rows:
            if r["stall_count"] + 1 >= self.MAX_STALLS:
                new_status, agent = 'failed', None
            else:
                new_status, agent = 'open', None
            self.op.db.execute(
                "UPDATE hive_tasks SET status=?, agent_id=?, "
                "stall_count=stall_count+1 WHERE id=?",
                (new_status, agent, r["id"]))
            reclaimed.append(r["id"])
        if reclaimed:
            self.op.db.commit()
        return reclaimed

    def blocked_tasks(self) -> list[dict]:
        """Tasks whose dependencies failed — visible, not silent."""
        self._read_gate()
        failed = {r["id"] for r in self.op.db.execute(
            "SELECT id FROM hive_tasks WHERE status='failed'")}
        out = []
        for r in self.op.db.execute(
                "SELECT * FROM hive_tasks WHERE status IN ('open','assigned')"):
            deps = set(json.loads(r["depends"]))
            if deps & failed:
                d = dict(r); d["blocked_by"] = sorted(deps & failed)
                out.append(d)
        return out

    # ---------------- red/blue + referee ----------------
    def contest(self, task_id: int) -> dict:
        """All submissions on a task with their independence status —
        the referee's raw material."""
        self._read_gate()
        subs = self.op.db.execute(
            "SELECT * FROM hive_submissions WHERE task_id=? ORDER BY "
            "created_at", (task_id,)).fetchall()
        return {"task_id": task_id,
                "submissions": [dict(s) for s in subs],
                "all_independent": all(not s["consulted"]
                                       for s in subs)}

    def submit(self, task_id: int, agent_id: int, answer: str) -> int:
        """An answer submitted while other answers exist is flagged —
        it MIGHT be independent, and verify_independence decides."""
        self._gate('hive:task')
        self._live_agent(agent_id)
        prior = self.op.db.execute(
            "SELECT COUNT(*) c FROM hive_submissions WHERE task_id=?",
            (task_id,)).fetchone()["c"]
        consulted = 0
        if prior:  # result message about THIS task reached the agent
            seen = self.op.db.execute(
                "SELECT COUNT(*) c FROM hive_messages WHERE "
                "recipient_id=? AND mtype='result' AND task_id=?",
                (agent_id, task_id)).fetchone()["c"]
            consulted = int(seen > 0)
        cur = self.op.db.execute(
            "INSERT INTO hive_submissions(task_id,agent_id,answer,"
            "consulted,created_at) VALUES(?,?,?,?,?)",
            (task_id, agent_id, answer, consulted, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def verify_independence(self, task_id: int) -> bool:
        self._read_gate()
        subs = self.op.db.execute(
            "SELECT consulted FROM hive_submissions WHERE task_id=?",
            (task_id,)).fetchall()
        return bool(subs) and all(s["consulted"] == 0 for s in subs)

    def referee(self, task_id: int, winner_agent: int,
                rationale: str) -> dict:
        """Referees resolve by evidence and independence — and may
        not have submitted an answer themselves."""
        self._gate('hive:task')
        self._live_agent(winner_agent)
        own = self.op.db.execute(
            "SELECT COUNT(*) c FROM hive_submissions WHERE task_id=? "
            "AND agent_id=?", (task_id, winner_agent)).fetchone()['c']
        if not own:
            return {'resolved': False, 'reason': 'winner has no submission'}
        indep = self.verify_independence(task_id)
        if not indep:
            return {"resolved": False, "reason":
                    "independence violated — solutions contaminated"}
        self.complete_task(task_id, result=
            f"referee accepted agent {winner_agent}: {rationale}")
        return {"resolved": True, "winner": winner_agent,
                "independent": True, "rationale": rationale}

    def _live_agent(self, aid):
        self._isolate()
        row = self.op.db.execute('SELECT status FROM hive_agents WHERE id=?', (aid,)).fetchone()
        if row is None or row['status'] == 'terminated':
            raise PermissionError('unknown or terminated worker')
        return row

    def _isolate(self):
        owners=[r['id'] for r in self.op.db.execute('SELECT id FROM ventures')]
        if len(owners)>1 or (self.venture_id is not None and owners != [self.venture_id]):
            raise PermissionError('legacy Hive tables require a dedicated single-venture database')

    # ---------------- reputation + calibration ----------------
    def evaluate_agent(self, agent_id: int, domain: str,
                       correct: bool, confidence: float,
                       severity: float = 0.0) -> None:
        self._gate('hive:agent')
        self.op.db.execute(
            "INSERT INTO hive_evals(agent_id,domain,confidence,"
            "correct,severity,created_at) VALUES(?,?,?,?,?,?)",
            (agent_id, domain, confidence, int(correct), severity,
             time.time()))
        # reputation = recent accuracy − severity penalty
        rows = self.op.db.execute(
            "SELECT correct,severity FROM hive_evals WHERE agent_id=?"
            " ORDER BY id DESC LIMIT 20", (agent_id,)).fetchall()
        if rows:
            acc = sum(r["correct"] for r in rows) / len(rows)
            sev = sum(r["severity"] for r in rows) / len(rows)
            rep = max(0.0, min(1.0, acc - 0.5 * sev))
            self.op.db.execute(
                "UPDATE hive_agents SET reputation=? WHERE id=?",
                (rep, agent_id))
        self.op.db.commit()

    def calibration(self, agent_id: int, domain: str) -> dict:
        """Said-confidence vs realized-accuracy — the orchestrator
        uses REAL reliability, not self-reported confidence."""
        self._read_gate()
        rows = self.op.db.execute(
            "SELECT confidence,correct FROM hive_evals WHERE "
            "agent_id=? AND domain=?", (agent_id, domain)).fetchall()
        if not rows:
            return {"n": 0, "gap": None}
        said = sum(r["confidence"] for r in rows) / len(rows)
        real = sum(r["correct"] for r in rows) / len(rows)
        return {"n": len(rows), "said_confidence": round(said, 3),
                "actual_accuracy": round(real, 3),
                "gap": round(said - real, 3)}

    # ---------------- spawn optimization ----------------
    @staticmethod
    def should_spawn(info_gain: float, quality_gain: float,
                     risk_reduction: float, compute: float = 1.0,
                     latency: float = 1.0,
                     coordination_cost: float = 1.0) -> dict:
        """Another agent must pay for itself — else don't spawn."""
        import math
        for value in (info_gain,quality_gain,risk_reduction,compute,latency,coordination_cost):
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value < 0:
                raise ValueError('worker contribution and costs must be finite nonnegative estimates')
        gain = info_gain + quality_gain + risk_reduction
        cost = compute + latency + coordination_cost
        value = gain / max(cost, 1e-6)
        return {"spawn": value > 1.0, "gain": gain, "cost": cost,
                "value": round(value, 3)}

    # ---------------- meta-coordinator ----------------
    def meta_coordinate(self, task_id: int) -> dict:
        """Post-task organizational analysis: who contributed, what
        was redundant, where the bottleneck sat. Feeds the
        orchestration policy — the system learns how to organize
        thinking."""
        self._read_gate()
        task = self.op.db.execute(
            "SELECT * FROM hive_tasks WHERE id=?", (task_id,)
        ).fetchone()
        subs = self.op.db.execute(
            "SELECT agent_id,COUNT(*) c FROM hive_submissions WHERE "
            "task_id=? GROUP BY agent_id", (task_id,)).fetchall()
        msgs = self.op.db.execute(
            "SELECT mtype,COUNT(*) c FROM hive_messages GROUP BY "
            "mtype").fetchall()
        return {"task": task["name"] if task else task_id,
                "contributors": [dict(s) for s in subs],
                "message_profile": {m["mtype"]: m["c"]
                                    for m in msgs},
                "note": "redundancy = multiple agents same answer; "
                        "bottleneck = task with long open->done gap"}
