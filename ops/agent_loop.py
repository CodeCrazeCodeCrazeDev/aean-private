"""Adaptive agent loop — the six-loop architecture beneath the AI
entrepreneur, on top of kernel + research engine + venture layer.

Loop map:
  perception   -> Sensor.poll()           (exists)
  cognition    -> uncertainty_map()       (exists)
  SEARCH       -> candidates scored by the action-value equation
  EXECUTION    -> progressive commitment ladder + permission gate
  LEARNING     -> predictions vs outcomes -> calibration (self-model)
  META-CONTROL -> continue / re-plan / ask / stop, with explicit reasons

The agent's real capability is choosing the best next EPISTEMIC or
OPERATIONAL move — act, investigate, ask, wait, delegate, abstain —
not always acting. Abstention is a feature, not a failure.

Safety/governance is PERPENDICULAR, not a loop stage: agents can
never reach grant(); only execute_tool() sees the outside world.
"""
from __future__ import annotations

import json
import time

LOOP_SCHEMA = """
CREATE TABLE IF NOT EXISTS action_stages(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
  description TEXT NOT NULL, action_kind TEXT NOT NULL,
  stage TEXT NOT NULL DEFAULT 'intent',
  scores TEXT DEFAULT '{}', result TEXT, agent_id TEXT,
  created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS predictions(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
  action_id INTEGER, domain TEXT NOT NULL,
  expected TEXT NOT NULL, confidence REAL DEFAULT 0.5,
  realized TEXT, error REAL, agent_id TEXT,
  created_at REAL NOT NULL, resolved_at REAL);
"""


# the commitment ladder — you may not skip stages; each advance has
# a gate the runtime checks, not the agent
STAGES = ("intent", "plan", "simulate", "verify", "dry_run",
          "limited", "observe", "expand")

# actions the agent may choose — ASK and ABSTAIN are first-class
ACTIONS = ("act", "investigate", "ask", "wait", "delegate", "abstain")


class AgentLoop:
    def __init__(self, op, venture_id: int, sensor=None,
                 research=None, venture=None, principal_id=None):
        self.op, self.vid = op, venture_id
        self.principal_id = principal_id
        self.sensor, self.research, self.venture = (sensor, research,
                                                    venture)
        op.db.executescript(LOOP_SCHEMA)
        op.db.commit()

    # ---------- the decision equation ----------

    def score_action(self, c: dict) -> float:
        """Expected progress + info + option + learning
              - cost - risk - irreversibility - uncertainty.
        All inputs are explicit [EST] fields on the candidate —
        the equation ranks, it does not certify. Missing terms retain
        the legacy zero default at this low-level API; the UCR boundary
        requires completeness. Present-but-corrupt numeric terms are
        rejected because NaN/inf is not a measurable estimate."""
        import math
        fields = ("goal_progress", "info_gain", "option_value",
                  "learning_value", "cost", "risk", "irreversibility")
        for field in fields:
            if field in c and (isinstance(c[field], bool)
                               or not isinstance(c[field], (int, float))
                               or not math.isfinite(c[field])):
                raise ValueError(f"{field} must be finite when supplied")
        pen = self._uncertainty_penalty(c.get("domain", "general"))
        if not math.isfinite(pen):
            raise ValueError("uncertainty penalty is corrupt; resolve "
                             "prediction errors before ranking")
        return (c.get("goal_progress", 0.0)
                + c.get("info_gain", 0.0)
                + c.get("option_value", 0.0)
                + c.get("learning_value", 0.0)
                - c.get("cost", 0.0)
                - c.get("risk", 0.0)
                - c.get("irreversibility", 0.0)
                - pen)

    def _uncertainty_penalty(self, domain: str) -> float:
        """Self-model feeds the decision: domains where our
        predictions have been badly calibrated get a bigger penalty
        — we trust ourselves less where we've been wrong."""
        r = self.op.db.execute(
            "SELECT AVG(ABS(error)) AS e, COUNT(*) AS n FROM "
            "predictions WHERE venture_id=? AND domain=? AND "
            "realized IS NOT NULL AND error IS NOT NULL",
            (self.vid, domain)).fetchone()
        if not r["n"]:
            return 0.2                # unproven domain: mild penalty
        return min(1.0, (r["e"] or 0.0) * 2.0)

    # ---------- search loop ----------

    def choose(self, candidates: list[dict]) -> dict:
        """Score every candidate; the winner may be ABSTAIN — a
        negative best score means no action is worth taking."""
        scored = sorted(
            ({**c, "value": self.score_action(c)} for c in candidates),
            key=lambda c: -c["value"])
        if not scored:
            return {"kind": "abstain", "reason": "no candidates"}
        best = scored[0]
        # candidates are described by "kind" (canonical) or the older
        # "action" field — either names the chosen move
        kind = best.get("kind") or best.get("action")
        if best["value"] <= 0 and kind not in ("ask", "wait"):
            return {"kind": "abstain",
                    "reason": f"best value {best['value']:.2f} <= 0",
                    "ranked": scored}
        return {**best, "ranked": scored}

    # ---------- execution loop: progressive commitment ----------

    def begin_action(self, description: str, action_kind: str,
                     agent_id: str, scores: dict | None = None) -> int:
        if action_kind not in ACTIONS:
            raise ValueError(f"action_kind must be one of {ACTIONS}")
        cur = self.op.db.execute(
            "INSERT INTO action_stages(venture_id,description,"
            "action_kind,scores,agent_id,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (self.vid, description, action_kind,
             json.dumps(scores or {}), agent_id,
             time.time(), time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def advance(self, action_id: int, agent_id: str,
                result: str | None = None) -> str:
        """Move exactly one stage up the ladder. Stages may not be
        skipped — 'thought -> full execution' is structurally denied."""
        r = self.op.db.execute(
            "SELECT stage FROM action_stages WHERE id=? AND "
            "venture_id=?",
            (action_id, self.vid)).fetchone()
        if r is None:
            raise KeyError(f"action {action_id} is not a "
                           f"venture {self.vid} action")
        i = STAGES.index(r["stage"])
        if i >= len(STAGES) - 1:
            raise RuntimeError(f"action {action_id} already at "
                               f"'{STAGES[-1]}'")
        nxt = STAGES[i + 1]
        self.op.db.execute(
            "UPDATE action_stages SET stage=?,result=COALESCE(?,result),"
            "updated_at=? WHERE id=? AND venture_id=?",
            (nxt, result, time.time(), action_id, self.vid))
        self.op.db.commit()
        return nxt

    def stage_of(self, action_id: int) -> str:
        r = self.op.db.execute(
            "SELECT stage FROM action_stages WHERE id=? AND "
            "venture_id=?",
            (action_id, self.vid)).fetchone()
        if r is None:
            raise KeyError(f"action {action_id} is not a "
                           f"venture {self.vid} action")
        return r["stage"]

    # ---------- learning loop: predictions -> calibration ----------

    def predict(self, domain: str, expected: str, confidence: float,
                agent_id: str, action_id: int | None = None,
                expected_value: float | None = None) -> int:
        import math
        if (isinstance(confidence, bool)
                or not isinstance(confidence, (int, float))
                or not math.isfinite(confidence)
                or not 0 <= confidence <= 1):
            raise ValueError("confidence must be a finite probability")
        if expected_value is not None and (
                isinstance(expected_value, bool)
                or not isinstance(expected_value, (int, float))
                or not math.isfinite(expected_value)):
            raise ValueError("expected_value must be finite when supplied")
        cur = self.op.db.execute(
            "INSERT INTO predictions(venture_id,action_id,domain,"
            "expected,confidence,agent_id,created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (self.vid, action_id, domain, expected, confidence,
             agent_id, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def observe_result(self, prediction_id: int, realized: str,
                       realized_value: float | None = None,
                       expected_value: float | None = None) -> dict:
        """Close the prediction -> reality loop. The error becomes
        self-model data: where we're miscalibrated, future decisions
        get a bigger uncertainty penalty. Null means unmeasured; NaN or
        infinity is corrupted measurement and must not enter calibration."""
        import math
        for name, value in (("realized_value", realized_value),
                            ("expected_value", expected_value)):
            if value is not None and (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)):
                raise ValueError(f"{name} must be finite when supplied")
        err = (abs(realized_value - expected_value)
               if realized_value is not None and
               expected_value is not None else None)
        cur = self.op.db.execute(
            "UPDATE predictions SET realized=?,error=?,resolved_at=?"
            " WHERE id=? AND venture_id=?",
            (realized, err, time.time(), prediction_id, self.vid))
        self.op.db.commit()
        return {"error": err, "resolved": cur.rowcount > 0}

    def self_model(self, domain: str | None = None) -> dict:
        """How reliable are our predictions, per domain. This is the
        SECOND model — the world model says what will happen, this
        says how much to trust it."""
        q = ("SELECT domain,AVG(ABS(error)) AS e,COUNT(*) AS n,"
             "AVG(confidence) AS c FROM predictions WHERE venture_id=? "
             "AND realized IS NOT NULL")
        rows = self.op.db.execute(
            q + (" AND domain=?" if domain else " GROUP BY domain"),
            (self.vid, domain) if domain else (self.vid,)).fetchall()
        return {r["domain"]: {"mean_abs_error": r["e"], "n": r["n"],
                              "mean_confidence": r["c"],
                              "calibration": (1.0 - min(1.0, r["e"])
                                              if r["e"] is not None
                                              else None)}
                for r in rows}

    # ---------- memory: three tiers, one view ----------

    def memory(self) -> dict:
        """Episodic = event log; semantic = committed pool;
        procedural = winning patterns. Unified but never flattened —
        each entry keeps its provenance."""
        episodic = self.op.events_for_venture(self.vid)[-20:]
        semantic = [{"claim": r.claim, "prov": r.provenance,
                     "status": r.status}
                    for r in self.op.read_pool(
                        self.vid, principal_id=self.principal_id)]
        procedural = []
        if self.venture:
            procedural = [dict(r) for r in self.op.db.execute(
                "SELECT pattern_type,segment,channel,outcome_metric,"
                "sample_size FROM winning_patterns WHERE venture_id=?",
                (self.vid,))]
        return {"episodic": episodic, "semantic": semantic,
                "procedural": procedural}

    # ---------- meta-control: the stop mechanism ----------

    def meta_control(self, context: dict) -> dict:
        """Should the loop continue, re-plan, ask, or STOP? Explicit
        reasons — abstention is a capability."""
        if context.get("goal_achieved"):
            return {"decision": "stop", "reason": "goal achieved"}
        if context.get("constraint_conflict"):
            return {"decision": "stop",
                    "reason": "constraints conflict"}
        unc = context.get("uncertainty", 0.0)
        if unc >= 0.8:
            return {"decision": "ask",
                    "reason": f"uncertainty {unc:.0%} too high to act"}
        if context.get("best_value", 1.0) <= 0:
            return {"decision": "stop",
                    "reason": "no action has positive expected value"}
        return {"decision": "continue",
                "reason": "positive-value action available"}

    # ---------- one full tick ----------

    def tick(self, candidates: list[dict],
             context: dict | None = None) -> dict:
        """One cycle: perceive -> cognition -> search -> decide ->
        meta-control. Execution is the operator's call on the chosen
        action's ladder — the loop proposes, never leaps."""
        ctx = context or {}
        sigs = self.sensor.poll() if self.sensor else []
        umap = (self.research.uncertainty_map(ctx["contract_id"])
                if self.research and ctx.get("contract_id") else {})
        choice = self.choose(candidates)
        meta = self.meta_control(
            {"uncertainty": ctx.get("uncertainty", 0.0),
             "best_value": choice.get("value", 0.0),
             **ctx})
        return {"signals": sigs, "uncertainty": umap,
                "choice": choice, "meta": meta}
