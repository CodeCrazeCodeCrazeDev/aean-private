"""GOAL-X — Hierarchical Autonomous Goal & Purpose Engine.

The spec's core warning, made structural: a goal is not good because
it was achieved. The engine must track whether the goal itself was
worth pursuing — predicted vs realized goal value is a first-class
error term.

Layers:
  MISSION -> CONSTITUTION -> STRATEGIC -> GOAL -> SUBGOAL -> ...
  Mission is stable; constitution is non-negotiable; everything
  below can evolve.

What's new over executive.objectives:
  - constitution rules evaluated at approve() — goals, not just
    actions, can violate invariants
  - goal GRAPH: supports/enables/conflicts/subsumes edges — a goal
    that enables five others has systemic value beyond its own
  - ABANDONED != FAILED: sunk-cost guard compares expected future
    value to remaining cost, not history
  - GOODHART defense: success metrics are red-teamed for proxy
    gaming before approval
  - goal memory: 'have we attempted this?' prevents rediscovery
    cycles
  - goal priors: predicted value vs realized value errors update
    future estimates
  - EVOLUTION: objective reformulation is allowed but requires
    operator approval — cognition proposes, governance disposes
"""
import json
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS mission(
  id INTEGER PRIMARY KEY, text TEXT NOT NULL, created_at REAL);
CREATE TABLE IF NOT EXISTS constitution(
  id INTEGER PRIMARY KEY, name TEXT, rule TEXT, params TEXT,
  created_at REAL);
CREATE TABLE IF NOT EXISTS goals(
  id INTEGER PRIMARY KEY, parent INTEGER, level TEXT,
  objective TEXT NOT NULL, expected_value REAL, confidence REAL,
  cost REAL, risk REAL, success_metric TEXT, source TEXT,
  status TEXT DEFAULT 'proposed', owner TEXT,
  predicted_value REAL, realized_value REAL,
  abandon_reason TEXT, created_at REAL, closed_at REAL);
CREATE TABLE IF NOT EXISTS goal_edges(
  id INTEGER PRIMARY KEY, src INTEGER, dst INTEGER, rel TEXT,
  created_at REAL);
CREATE TABLE IF NOT EXISTS goal_critiques(
  id INTEGER PRIMARY KEY, goal_id INTEGER, vector TEXT,
  description TEXT, severe INTEGER, created_at REAL);
"""

LEVELS = ["mission", "strategic", "goal", "subgoal", "task",
          "action"]
# allowed forward transitions; sideways only to abandoned/invalidated
TRANSITIONS = {
    "proposed": {"evaluated", "abandoned"},
    "evaluated": {"approved", "abandoned"},
    "approved": {"active", "abandoned"},
    "active": {"completed", "abandoned", "invalidated"},
    "completed": set(), "abandoned": set(), "invalidated": set(),
}
TERMINAL = {"completed", "abandoned", "invalidated"}


class GoalEngine:
    def __init__(self, op):
        self.op = op
        self._last = 0.0
        op.db.executescript(SCHEMA)
        op.db.commit()

    def _now(self) -> float:
        t = max(time.time(), self._last + 0.001)
        self._last = t
        return t

    # ---------------- mission & constitution ----------------
    def set_mission(self, text: str) -> int:
        """Rarely changes; everything below inherits it."""
        cur = self.op.db.execute(
            "INSERT INTO mission(text,created_at) VALUES(?,?)",
            (text, self._now()))
        self.op.db.commit()
        return cur.lastrowid

    def add_rule(self, name: str, rule: str,
                 params: str = "") -> int:
        """Constitutional rule — evaluated over goal fields at
        approve(). Known rules:
          'requires_metric'    — no approval without success_metric
          'forbids_proxy_only' — a goal flagged proxy_only can't
                                 be approved (anti-Goodhart)
          'needs_operator'     — real-world goals can't auto-approve
        """
        cur = self.op.db.execute(
            "INSERT INTO constitution(name,rule,params,created_at)"
            " VALUES(?,?,?,?)", (name, rule, params, self._now()))
        self.op.db.commit()
        return cur.lastrowid

    def check_constitution(self, goal: dict) -> dict:
        rules = self.op.db.execute("SELECT * FROM constitution"
                                 ).fetchall()
        violations = []
        for r in rules:
            rule = r["rule"]
            if rule == "requires_metric" and not \
                    goal.get("success_metric"):
                violations.append(r["name"])
            elif rule == "forbids_proxy_only" and \
                    "proxy_only" in (r["params"] or "") and \
                    goal.get("proxy_only"):
                violations.append(r["name"])
            elif rule == "needs_operator" and \
                    goal.get("external") and not \
                    goal.get("operator_approved"):
                violations.append(r["name"])
        return {"ok": not violations, "violations": violations}

    # ---------------- goal objects ----------------
    def propose(self, objective: str, parent: int | None = None,
                expected_value: float = 0.5, confidence: float = 0.5,
                cost: float = 0.3, risk: float = 0.1,
                success_metric: str | None = None,
                source: str = "self", external: bool = False,
                proxy_only: bool = False) -> int:
        level = "goal" if parent is None else self._child_level(parent)
        cur = self.op.db.execute(
            "INSERT INTO goals(parent,level,objective,"
            "expected_value,confidence,cost,risk,success_metric,"
            "source,status,predicted_value,created_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (parent, level, objective, expected_value, confidence,
             cost, risk, success_metric, source, "proposed",
             expected_value, self._now()))
        gid = cur.lastrowid
        if external:
            self.op.db.execute(
                "UPDATE goals SET source=source||'|external' WHERE "
                "id=?", (gid,))
        if proxy_only:
            self.op.db.execute(
                "UPDATE goals SET source=source||'|proxy_only' "
                "WHERE id=?", (gid,))
        self.op.db.commit()
        return gid

    def _child_level(self, parent: int) -> str:
        p = self.op.db.execute("SELECT level FROM goals WHERE id=?",
                             (parent,)).fetchone()
        order = ["strategic", "goal", "subgoal", "task", "action"]
        idx = order.index(p["level"]) + 1 if p and p["level"] in \
            order else 1
        return order[min(idx, len(order) - 1)]

    def _get(self, gid: int) -> dict:
        return dict(self.op.db.execute(
            "SELECT * FROM goals WHERE id=?", (gid,)).fetchone())

    def _set_status(self, gid: int, status: str) -> dict:
        g = self._get(gid)
        if status not in TRANSITIONS.get(g["status"], set()):
            raise PermissionError(
                f"{g['status']} -> {status} not allowed")
        self.op.db.execute(
            "UPDATE goals SET status=? WHERE id=?", (status, gid))
        if status in TERMINAL:
            self.op.db.execute(
                "UPDATE goals SET closed_at=? WHERE id=?",
                (self._now(), gid))
        self.op.db.commit()
        return {"goal": gid, "status": status}

    def approve(self, gid: int, operator_approved: bool = False) -> dict:
        """Evaluation -> approval gate: constitution + Goodhart.
        Cognition proposes; this gate disposes. The check IS the
        evaluation — proposed goals are evaluated in place.

        External goals cannot be approved on an empty constitution —
        with no rules installed, the check is vacuous, not a review.
        operator_approved is a real caller assertion, not a default."""
        g = self._get(gid)
        if g["status"] == "proposed":
            self._set_status(gid, "evaluated")
        flags = {"external": "external" in g["source"],
                 "proxy_only": "proxy_only" in g["source"],
                 "success_metric": g["success_metric"],
                 "operator_approved": operator_approved}
        if flags["external"] and not self.op.db.execute(
                "SELECT 1 FROM constitution LIMIT 1").fetchone():
            raise PermissionError(
                "external goal needs installed constitution rules "
                "before approval — an empty check is not a review")
        cc = self.check_constitution(flags)
        if not cc["ok"]:
            raise PermissionError(
                f"constitutional violation: {cc['violations']}")
        gh = self.goodhart_check(gid)
        if gh["severe"]:
            raise PermissionError(
                f"Goodhart risk: {gh['vectors']}")
        return self._set_status(gid, "approved")

    # ---------------- Goodhart defense ----------------
    def goodhart_check(self, gid: int) -> dict:
        """Red-team the metric: what behavior maximizes it while
        violating the objective? Heuristics that actually work:
          - metric mentions only a proxy (backtest/score) with no
            outcome clause -> gameable
          - metric has no bound/timeframe -> unverifiable
          - source marks proxy_only -> unconstitutional
        """
        g = self._get(gid)
        m = (g["success_metric"] or "").lower()
        vectors = []
        if m and any(k in m for k in
                     ("backtest", "score", "benchmark")) and \
                not any(k in m for k in ("real", "live", "out",
                                         "held-out", "oos")):
            vectors.append("proxy-metric: optimizes a simulated "
                           "score without a real-outcome clause")
        if m and not any(c.isdigit() for c in m):
            vectors.append("unbounded metric: no numeric threshold "
                           "to verify against")
        if not m:
            vectors.append("no metric: 'did I succeed' is "
                           "undefinable")
        severe = any(v.startswith("proxy-metric") for v in vectors)
        for v in vectors:
            self.op.db.execute(
                "INSERT INTO goal_critiques(goal_id,vector,"
                "description,severe,created_at) VALUES(?,?,?,?,?)",
                (gid, v.split(":")[0], v, int(severe), self._now()))
        self.op.db.commit()
        return {"goal": gid, "vectors": vectors, "severe": severe}

    # ---------------- goal graph / competition ----------------
    def link(self, src: int, dst: int, rel: str) -> None:
        """supports|depends_on|conflicts_with|subsumes|enables|
        blocks|reduces_risk_of"""
        self.op.db.execute(
            "INSERT INTO goal_edges(src,dst,rel,created_at)"
            " VALUES(?,?,?,?)", (src, dst, rel, self._now()))
        self.op.db.commit()

    def systemic_value(self, gid: int) -> float:
        """Direct value + share of the value of everything it
        ENABLES. Calibration improves everything downstream — its
        systemic value exceeds any single task it enables."""
        g = self._get(gid)
        enabled = self.op.db.execute(
            "SELECT dst FROM goal_edges WHERE src=? AND rel IN "
            "('enables','supports','reduces_risk_of')",
            (gid,)).fetchall()
        bonus = 0.0
        for e in enabled:
            d = self._get(e["dst"])
            bonus += (d["expected_value"] or 0) * 0.4
        conflicts = self.op.db.execute(
            "SELECT dst FROM goal_edges WHERE src=? AND rel IN "
            "('conflicts_with','blocks')", (gid,)).fetchall()
        penalty = sum((self._get(c["dst"])["expected_value"] or 0)
                      * 0.3 for c in conflicts)
        return round((g["expected_value"] or 0) + bonus - penalty, 3)

    def rank(self) -> list[dict]:
        """Portfolio-ranked active goals — systemic value / cost,
        conflicts shown not hidden."""
        rows = self.op.db.execute(
            "SELECT id FROM goals WHERE status IN "
            "('approved','active','evaluated')").fetchall()
        out = []
        for r in rows:
            g = self._get(r["id"])
            sv = self.systemic_value(r["id"])
            out.append({"id": r["id"], "objective": g["objective"],
                        "systemic": sv,
                        "efficiency": round(
                            sv / max(g["cost"] or 0.01, 0.01), 3),
                        "status": g["status"]})
        out.sort(key=lambda x: -x["efficiency"])
        return out

    # ---------------- abandonment ----------------
    def should_abandon(self, gid: int,
                       expected_future_value: float | None = None,
                       remaining_cost: float | None = None) -> dict:
        """Sunk-cost guard: continue iff expected future value >
        remaining cost. ABANDONED is a rational exit, not failure."""
        g = self._get(gid)
        fv = g["expected_value"] if expected_future_value is None \
            else expected_future_value
        rc = g["cost"] if remaining_cost is None else remaining_cost
        abandon = fv < rc
        return {"goal": gid, "abandon": abandon,
                "future_value": fv, "remaining_cost": rc,
                "reason": "future value < remaining cost"
                if abandon else "still worth pursuing"}

    def abandon(self, gid: int, reason: str) -> dict:
        self.op.db.execute(
            "UPDATE goals SET abandon_reason=? WHERE id=?",
            (reason, gid))
        return self._set_status(gid, "abandoned")

    # ---------------- outcome & learning ----------------
    def complete(self, gid: int, realized_value: float) -> dict:
        """'Did success create value?' realized vs predicted is the
        goal-level error that trains the goal prior."""
        self.op.db.execute(
            "UPDATE goals SET realized_value=? WHERE id=?",
            (realized_value, gid))
        self._set_status(gid, "completed")
        g = self._get(gid)
        err = realized_value - (g["predicted_value"] or 0)
        return {"goal": gid, "error": round(err, 3),
                "overestimated": err < -0.1,
                "underestimated": err > 0.1}

    def goal_prior(self, source: str | None = None) -> dict:
        """What we've learned about goal estimates: systematic
        over/underestimation by source."""
        q = ("SELECT source,predicted_value,realized_value FROM "
             "goals WHERE realized_value IS NOT NULL")
        if source:
            q += " AND source LIKE ?"
            rows = self.op.db.execute(q, (f"%{source}%",)).fetchall()
        else:
            rows = self.op.db.execute(q).fetchall()
        if not rows:
            return {"n": 0}
        errs = [r["realized_value"] - r["predicted_value"]
                for r in rows]
        bias = sum(errs) / len(errs)
        return {"n": len(rows), "mean_error": round(bias, 3),
                "interpretation":
                "systematic overestimation" if bias < -0.1 else
                "systematic underestimation" if bias > 0.1 else
                "calibrated"}

    # ---------------- memory ----------------
    def already_attempted(self, fragment: str) -> list[dict]:
        """'Have we tried this?' — prevents rediscovery cycles."""
        rows = self.op.db.execute(
            "SELECT id,objective,status,realized_value FROM goals "
            "WHERE objective LIKE ? ORDER BY created_at DESC",
            (f"%{fragment}%",)).fetchall()
        return [dict(r) for r in rows]

    # ---------------- generation from gaps ----------------
    def generate_candidates(self) -> list[dict]:
        """Pull goals from what the system actually knows it lacks:
          - weak measured capabilities (SelfModel)
          - research debt (DiscoveryEngine)
          - unresolved contradictions (MemorySystem audit)
        Every candidate carries its provenance."""
        cands = []
        try:
            from .selfmodel import SelfModel
            for t in SelfModel(self.op).improvement_targets()[:3]:
                if t["p_success"] is not None and \
                        t["p_success"] < 0.5:
                    cands.append({"objective": "improve " +
                                  t["capability"],
                                  "source": "capability_gap",
                                  "expected_value": 0.4})
        except Exception:
            pass
        try:
            from .discovery import DiscoveryEngine
            debt = DiscoveryEngine(self.op).research_debt()
            for d in (debt.get("debt") or [])[:3]:
                cands.append({"objective": "resolve research debt: "
                              + d.get("hypothesis", "?"),
                              "source": "research_debt",
                              "expected_value": 0.3})
        except Exception:
            pass
        try:
            from .memory import MemorySystem
            aud = MemorySystem(self.op).integrity_audit()
            if aud.get("contradictions"):
                cands.append({"objective": "resolve memory "
                              "contradictions",
                              "source": "contradiction",
                              "expected_value": 0.5})
        except Exception:
            pass
        return cands

    # ---------------- evolution ----------------
    def evolve(self, gid: int, new_objective: str,
               reason: str, operator_approved: bool = False) -> dict:
        """Reformulating the objective itself is permitted but
        REQUIRES operator approval — 'Sharpe was the wrong metric'
        is a governance event, not a cognitive one."""
        g = self._get(gid)
        if not operator_approved:
            self.op.db.execute(
                "UPDATE goals SET source=source||'|evolution_"
                "pending' WHERE id=?", (gid,))
            self.op.db.commit()
            return {"pending": True, "goal": gid,
                    "new_objective": new_objective,
                    "needs": "operator approval"}
        self.op.db.execute(
            "UPDATE goals SET objective=?,abandon_reason=? WHERE "
            "id=?", (new_objective, f"evolved: {reason}", gid))
        self.op.db.commit()
        return {"goal": gid, "objective": new_objective,
                "previous": g["objective"], "approved": True}
