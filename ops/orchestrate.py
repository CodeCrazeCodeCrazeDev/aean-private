"""Orchestration layer (research Section C / spec 'L2.5').

Coordination is an ARCHITECTURAL layer, not a feature — the
literature's finding: production multi-agent failures are
41-87% coordination defects, not model capability. The five
learnable sub-decisions, made first-class:

  spawn / delegate / communicate / aggregate / STOP

  - spawn: create an isolated branch (Shepherd/Search split —
    each explorer gets local context, shepherd keeps global)
  - delegate: route to the MINIMUM sufficient set (Uno-Orchestra
    principle — fan-out is spend, not intelligence)
  - communicate: typed messages between branches, logged
  - aggregate: shepherd merges branches' findings without
    contaminating their context
  - STOP: the literature's open problem, made a mechanism —
    stop conditions are declared up front (budget, horizon,
    diminishing returns) and evaluated every cycle

Every decision is attributed — when a swarm run fails, the
question 'which sub-decision failed' has an answer.
"""
import json
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS swarms(
  id INTEGER PRIMARY KEY, task TEXT, status TEXT,
  budget REAL, spent REAL DEFAULT 0, horizon INTEGER,
  created_at REAL);
CREATE TABLE IF NOT EXISTS branches(
  id INTEGER PRIMARY KEY, swarm_id INTEGER, name TEXT,
  context TEXT, status TEXT DEFAULT 'open',
  result TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS orchestration_log(
  id INTEGER PRIMARY KEY, swarm_id INTEGER, branch_id INTEGER,
  decision TEXT, detail TEXT, cost REAL, created_at REAL);
"""

DECISIONS = ("spawn", "delegate", "communicate", "aggregate",
             "stop")


class Orchestrator:
    """Shepherd = global context; branches = isolated search.
    Branch results never contaminate sibling context."""

    def __init__(self, op):
        self.op = op
        self._last = 0.0
        op.db.executescript(SCHEMA)
        op.db.commit()

    def _now(self) -> float:
        t = max(time.time(), self._last + 0.001)
        self._last = t
        return t

    def _log(self, sid: int, bid: int | None, decision: str,
             detail: dict, cost: float = 0.0) -> None:
        self.op.db.execute(
            "INSERT INTO orchestration_log(swarm_id,branch_id,"
            "decision,detail,cost,created_at) VALUES(?,?,?,?,?,?)",
            (sid, bid, decision, json.dumps(detail), cost,
             self._now()))
        if cost:
            self.op.db.execute(
                "UPDATE swarms SET spent = spent + ? WHERE id=?",
                (cost, sid))
        self.op.db.commit()

    # ---------------- swarm lifecycle ----------------
    def swarm(self, task: str, budget: float,
              horizon: int) -> int:
        """Stop conditions declared UP FRONT: budget and horizon
        are committed before any branch runs."""
        cur = self.op.db.execute(
            "INSERT INTO swarms(task,status,budget,horizon,"
            "created_at) VALUES(?,?,?,?,?)",
            (task, "running", budget, horizon, self._now()))
        self.op.db.commit()
        return cur.lastrowid

    def spawn(self, swarm_id: int, name: str,
              context: dict) -> int:
        """A search branch gets LOCAL context only — premature
        convergence is a contamination failure."""
        if self._stopped(swarm_id):
            raise PermissionError("swarm stopped — no new spawns")
        cur = self.op.db.execute(
            "INSERT INTO branches(swarm_id,name,context,"
            "created_at) VALUES(?,?,?,?)",
            (swarm_id, name, json.dumps(context), self._now()))
        self._log(swarm_id, cur.lastrowid, "spawn",
                  {"branch": name})
        return cur.lastrowid

    def delegate(self, swarm_id: int, work: str,
                 candidates: list[str]) -> dict:
        """Minimum sufficient set — pick ONE branch whose context
        best covers the work (cheap heuristic: keyword overlap),
        not all of them."""
        branches = self.op.db.execute(
            "SELECT * FROM branches WHERE swarm_id=? AND "
            "status='open'", (swarm_id,)).fetchall()
        if not branches:
            return {"routed": None, "reason": "no open branches"}
        words = set(work.lower().split())
        scored = [(len(words & set(
                      json.loads(b["context"]).get(
                          "keywords", []))), b)
                  for b in branches]
        scored.sort(key=lambda x: -x[0])
        best = scored[0][1]
        self._log(swarm_id, best["id"], "delegate",
                  {"work": work, "overlap": scored[0][0],
                   "skipped": [b["name"] for _, b in scored[1:]]})
        return {"routed": best["id"], "branch": best["name"],
                "principle": "minimum sufficient set"}

    def communicate(self, swarm_id: int, from_id: int,
                    to_id: int, message: dict) -> None:
        """Branch->branch or branch->shepherd, logged — message
        traffic is auditable."""
        self._log(swarm_id, from_id, "communicate",
                  {"to": to_id, "message": message})

    def report(self, branch_id: int, result: dict) -> None:
        self.op.db.execute(
            "UPDATE branches SET status='done',result=? WHERE "
            "id=?", (json.dumps(result), branch_id))
        self.op.db.commit()

    def aggregate(self, swarm_id: int) -> dict:
        """Shepherd merges results — branch CONTEXTS stay
        isolated; only the RESULTS cross."""
        rows = self.op.db.execute(
            "SELECT name,result FROM branches WHERE swarm_id=? "
            "AND status='done'", (swarm_id,)).fetchall()
        self._log(swarm_id, None, "aggregate",
                  {"merged": len(rows)})
        return {"merged": len(rows),
                "results": [{"branch": r["name"],
                             "result": json.loads(r["result"])}
                            for r in rows]}

    # ---------------- the stop decision ----------------
    def should_stop(self, swarm_id: int,
                    marginal_gain: float = 0.0) -> dict:
        """The literature's open sub-decision, made a mechanism.
        Stop when: budget spent, horizon reached, or the last
        cycle's marginal gain fell below threshold — declared
        conditions, evaluated every cycle."""
        s = self.op.db.execute(
            "SELECT * FROM swarms WHERE id=?",
            (swarm_id,)).fetchone()
        if s["status"] != "running":
            return {"stop": True, "reason": s["status"]}
        n_cycles = self.op.db.execute(
            "SELECT COUNT(*) c FROM orchestration_log WHERE "
            "swarm_id=?", (swarm_id,)).fetchone()["c"]
        reasons = []
        if s["spent"] >= s["budget"]:
            reasons.append(f"budget ${s['spent']} >= cap "
                           f"${s['budget']}")
        if n_cycles >= s["horizon"]:
            reasons.append(f"horizon {n_cycles} >= {s['horizon']}")
        if marginal_gain > 0 and marginal_gain < 0.02:
            reasons.append("marginal gain below threshold — "
                           "diminishing returns")
        stop = bool(reasons)
        if stop:
            self.op.db.execute(
                "UPDATE swarms SET status='stopped' WHERE id=?",
                (swarm_id,))
            self.op.db.commit()
            self._log(swarm_id, None, "stop",
                      {"reasons": reasons})
        return {"stop": stop, "reasons": reasons,
                "cycles": n_cycles, "spent": s["spent"]}

    def _stopped(self, swarm_id: int) -> bool:
        return self.op.db.execute(
            "SELECT status FROM swarms WHERE id=?",
            (swarm_id,)).fetchone()["status"] != "running"

    # ---------------- failure attribution ----------------
    def attribute_failure(self, swarm_id: int) -> dict:
        """Which sub-decision failed? Walk the log: last decision
        before a stuck/dead swarm is the prime suspect."""
        rows = self.op.db.execute(
            "SELECT * FROM orchestration_log WHERE swarm_id=? "
            "ORDER BY created_at DESC LIMIT 5",
            (swarm_id,)).fetchall()
        if not rows:
            return {"suspect": "no decisions logged"}
        last = rows[0]
        return {"suspect": last["decision"],
                "detail": json.loads(last["detail"]),
                "total_decisions": self.op.db.execute(
                    "SELECT COUNT(*) c FROM orchestration_log "
                    "WHERE swarm_id=?",
                    (swarm_id,)).fetchone()["c"]}
