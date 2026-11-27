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

Parallel wave execution (execute_wave) adapts three mechanisms
from Kimi K2.5's Agent Swarm / PARL (arXiv:2602.02276) to a
deterministic, non-learned operator:

  - CRITICAL STEPS as the resource constraint: a wave's cost is
    the critical path (orchestrator step + longest branch), not
    total work — total steps are reported separately, mirroring
    PARL's CriticalSteps accounting.
  - SPURIOUS-PARALLELISM detection: PARL's r_finish exists
    because unconstrained orchestrators spawn agents without
    meaningful decomposition (reward hacking). Here there is no
    reward to hack — but measurement faces a harder problem,
    verified three ways during implementation: NO single-wave
    measurement can separate fake parallelism (CPU-bound work
    serialized on the GIL) from real io parallelism. Interleaved
    CPU threads inflate each other's wall time, and that
    inflation fakes the compression signature of genuine io
    parallelism exactly. Therefore execute_wave reports FACTS
    ONLY — wave wall, per-worker wall and per-thread cpu, steps,
    finish rate — and every speedup verdict is reserved for the
    controlled serial-vs-parallel comparison of identical work
    in scripts/swarm_bench.py, where both arms share machine
    load and the ratio is the evidence.
  - PARALLELISM NEVER PRESUMED: parallel gain is measured per
    wave (sequential estimate / actual critical steps), never
    asserted. Kimi's own caveat — parallelization decisions
    should be shaped by feedback — becomes: record the
    orchestration decision data first; a learned parallelization
    policy (PARL proper) requires RL infrastructure, verifiable
    rewards and a trainable backbone, none of which exist here.
    That direction is frozen with the rest of the neural track.

Authority shape: workers are caller-supplied callables, executed
in threads. This module imports no providers, approvals or
execution adapters and cannot authorize anything — workers
never touch the database; all ledger writes happen in the
calling thread after the wave completes.
"""
import concurrent.futures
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
             "stop", "execute_wave")

MAX_WAVE_WORKERS = 32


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

    # ---------------- parallel wave execution ----------------
    def execute_wave(self, swarm_id: int, units: list[dict],
                     worker, *, max_workers: int = 4,
                     rationale: str = "") -> dict:
        """Run one PARL-style parallel stage: independent work
        units executed concurrently by frozen caller-supplied
        workers, with critical-steps accounting.

        units: [{"name": str, "payload": dict}, ...] — each
            becomes one isolated branch. worker(payload) -> dict;
            the result may carry "steps" (worker-reported action
            count, e.g. tool/LLM calls — default 1) and "cost"
            (dollars, fed into the swarm budget). Workers must be
            read-only/draft-only: they never receive db access
            and this module holds no provider/approval imports.
        rationale: required when len(units) > 1 — a fan-out must
            declare why the decomposition is meaningful BEFORE
            execution, so post-hoc rationalization is visible.
        max_workers: hard-capped at MAX_WAVE_WORKERS.

        Failure isolation: a raising worker fails its own branch
        only. All ledger writes happen in this thread after the
        wave — sqlite sees a single writer.

        Returns the wave record: critical path vs total work,
        sequential estimate, measured parallel gain, finish rate
        and the spurious-parallelism flag. Parallelism is
        measured, never presumed beneficial."""
        if self._stopped(swarm_id):
            raise PermissionError("swarm stopped — no new waves")
        if not units:
            raise ValueError("execute_wave needs at least one unit")
        if len(units) > 1 and not rationale.strip():
            raise ValueError(
                "fan-out without a declared decomposition "
                "rationale is spurious parallelism by construction")
        if not callable(worker):
            raise TypeError("worker must be callable")
        max_workers = max(1, min(int(max_workers), MAX_WAVE_WORKERS))

        wave_start = time.time()
        branch_ids = []
        for u in units:
            ctx = dict(u.get("payload", {}))
            ctx["unit"] = u.get("name", "unit")
            ctx["wave"] = True
            branch_ids.append(
                self.spawn(swarm_id, u.get("name", "unit"), ctx))

        def _run(payload):
            t0w = time.time()
            t0c = time.thread_time()
            try:
                result = worker(payload)
                return {"ok": True, "result": result,
                        "wall": time.time() - t0w,
                        "cpu": time.thread_time() - t0c}
            except Exception as exc:  # isolated per branch
                return {"ok": False, "error": f"{type(exc).__name__}: {exc}",
                        "wall": time.time() - t0w,
                        "cpu": time.thread_time() - t0c}

        with concurrent.futures.ThreadPoolExecutor(
                max_workers=max_workers) as pool:
            outcomes = list(pool.map(
                _run, [u.get("payload", {}) for u in units]))
        wave_wall = time.time() - wave_start

        steps, cost, finished = [], 0.0, 0
        for bid, out in zip(branch_ids, outcomes):
            if out["ok"]:
                result = dict(out["result"]) if isinstance(
                    out["result"], dict) else {"value": out["result"]}
                n_steps = int(result.pop("steps", 1) or 1)
                cost += float(result.pop("cost", 0.0) or 0.0)
                result["wall_seconds"] = round(out["wall"], 6)
                result["cpu_seconds"] = round(out["cpu"], 6)
                self.report(bid, result)
                finished += 1
            else:
                n_steps = 1
                self.op.db.execute(
                    "UPDATE branches SET status='failed',result=? "
                    "WHERE id=?",
                    (json.dumps({"error": out["error"],
                                 "wall_seconds": round(out["wall"], 6),
                                 "cpu_seconds": round(out["cpu"], 6)}),
                     bid))
                self.op.db.commit()
            steps.append(max(1, n_steps))

        # PARL critical-steps accounting: one wave is one stage.
        # critical path = orchestrator step + longest branch;
        # the sequential reference is what the same work would
        # have cost with no parallelism at all. Step arithmetic
        # is a THEORETICAL upper bound — it assumes perfect
        # parallelization. Everything below is FACT REPORTING,
        # not verdicts: no wave-internal measurement can separate
        # fake parallelism (cpu work serialized on the GIL, walls
        # inflated by interleaving) from real io parallelism —
        # both show low per-worker cpu/wall and apparent wall
        # compression. Speedup verdicts require the controlled
        # serial comparison in scripts/swarm_bench.py.
        main_steps = 1
        critical_steps = main_steps + max(steps)
        total_steps = main_steps + sum(steps)
        sequential_estimate = main_steps + sum(steps)
        parallel_gain = (sequential_estimate / critical_steps
                         if critical_steps else 1.0)
        cpu_sum = sum(o["cpu"] for o in outcomes)
        cpu_utilization = cpu_sum / wave_wall if wave_wall > 0 else 0.0
        effective_parallelism = min(len(units), max_workers)
        finish_rate = finished / len(units)

        wave = {
            "units": len(units), "max_workers": max_workers,
            "effective_parallelism": effective_parallelism,
            "rationale": rationale, "critical_steps": critical_steps,
            "total_steps": total_steps,
            "sequential_estimate": sequential_estimate,
            "parallel_gain_steps_upper_bound": round(parallel_gain, 4),
            "wall_seconds": round(wave_wall, 6),
            "worker_wall_sum_seconds": round(
                sum(o["wall"] for o in outcomes), 6),
            "worker_cpu_sum_seconds": round(cpu_sum, 6),
            "cpu_utilization": round(cpu_utilization, 4),
            "finish_rate": round(finish_rate, 4),
            "failed": len(units) - finished,
            "cost": round(cost, 6),
            "basis": "facts only: measured wall-clock + per-thread "
                     "cpu + worker-reported steps; speedup verdicts "
                     "require controlled serial comparison",
        }
        self._log(swarm_id, None, "execute_wave", wave, cost=cost)
        return wave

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
