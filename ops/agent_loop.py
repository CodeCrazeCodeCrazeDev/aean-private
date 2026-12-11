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
import math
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


# Administrative progress only. These stages do not confer tool authority.
STAGES = ("intent", "plan", "simulate", "verify", "dry_run",
          "limited", "observe", "expand")

# actions the agent may choose — ASK and ABSTAIN are first-class
ACTIONS = ("act", "investigate", "ask", "wait", "delegate", "abstain")

# B1+B3 evidence channel (IBR-1 remediation, frozen design 09): outcome
# history only counts as validated when its basis is a real provenance
# class. Simulated, inferred, counterfactual, proxy and missing bases can
# never adjust a decision — they are not validated outcomes. The list is
# inclusive rather than exclusive so unknown future bases fail closed.
VALIDATED_BASES = frozenset(("observed", "reported_by_source",
                             "operator_input"))
MIN_VALIDATED_OBS = 3
EVIDENCE_WEIGHT = 1.0


class AgentLoop:
    def __init__(self, op, venture_id: int, sensor=None,
                 research=None, venture=None, principal_id=None,
                 belief_source=None, evidence_mode: str = "per_metric"):
        self.op, self.vid = op, venture_id
        self.principal_id = principal_id
        self.sensor, self.research, self.venture = (sensor, research,
                                                    venture)
        if evidence_mode not in ("per_metric", "pooled"):
            raise ValueError("evidence_mode must be per_metric or pooled")
        # belief_source: optional callable (metric|None) -> iterable of
        # {"value","basis","observed_at","seq"} observations. None means no
        # decision-time outcome history: the evidence adjustment is exactly
        # zero and scoring is bit-identical to the pre-channel baseline.
        self.belief_source = belief_source
        self.evidence_mode = evidence_mode
        op.db.executescript(LOOP_SCHEMA)
        op.db.commit()

    # ---------- the decision equation ----------

    def score_action(self, c: dict) -> float:
        """Expected progress + info + option + learning
              - cost - risk - irreversibility - uncertainty.
        All inputs are explicit [EST] fields on the candidate —
        the equation ranks, it does not certify. Acting without explicit
        cost/risk/irreversibility is invalid rather than a free action."""
        benefits = ("goal_progress", "info_gain", "option_value",
                    "learning_value")
        costs = ("cost", "risk", "irreversibility")
        if not isinstance(c, dict):
            raise ValueError("candidate must be an object")
        kind = c.get("kind", c.get("action"))
        if kind not in (*ACTIONS, "marketplace_proposal"):
            raise ValueError("unknown candidate kind")
        if "action" in c and (not isinstance(c["action"], str)
                              or not c["action"].strip()):
            raise ValueError("candidate action must be nonempty text")
        if kind not in ("wait", "ask", "abstain") and (
                "cost" not in c or not any(key in c for key in benefits)):
            raise ValueError("candidate requires explicit cost and a benefit estimate")
        if kind == "act" and not all(key in c for key in costs):
            raise ValueError("acting requires explicit risk and irreversibility")

        estimates = {key: c.get(key, 0.0) for key in benefits + costs}
        try:
            if any(type(value) not in (int, float)
                   or not math.isfinite(value)
                   for value in estimates.values()):
                raise ValueError("utility estimates must be finite numbers")
            if any(estimates[key] < 0 for key in costs):
                raise ValueError("utility costs must be nonnegative")
            pen = self._uncertainty_penalty(c.get("domain", "general"))
            if not math.isfinite(pen):
                raise ValueError("uncertainty penalty is corrupt; resolve "
                                 "prediction errors before ranking")
            value = (sum(estimates[key] for key in benefits)
                     - sum(estimates[key] for key in costs) - pen
                     + self.evidence_adjustment(c))
            if not math.isfinite(value):
                raise ValueError("utility total must be finite")
        except OverflowError as exc:
            raise ValueError("utility estimates exceed numeric bounds") from exc
        return value

    def evidence_adjustment(self, c: dict) -> float:
        """B1+B3 decision-time evidence channel (IBR-1 frozen design 09).

        When a candidate names the metric it claims to move, validated
        outcome history for that metric is read at decision time. If that
        history contradicts the declared benefit — the metric mostly moved
        DOWN across validated observations — the declared benefit is
        discounted, up to full cancellation when every validated step
        declined. The adjustment is never positive: the channel cannot
        fabricate benefit the candidate did not declare, it can only
        withdraw credit contradicted by validated outcomes.

        Provenance is enforced here, in the scoring plane, not in the
        injected source: only observed / reported_by_source /
        operator_input bases count. Simulated, inferred, counterfactual,
        proxy, missing — and any unknown future basis — contribute
        nothing. Fewer than MIN_VALIDATED_OBS validated observations, a
        missing or malformed metric field, or no injected source all yield
        exactly 0.0: behavior identical to the pre-channel baseline.

        evidence_mode "pooled" is the simpler-alternative comparison arm:
        one stream pooled across all metrics, no per-metric belief state.
        """
        if self.belief_source is None or not isinstance(c, dict):
            return 0.0
        metric = c.get("metric")
        if self.evidence_mode != "pooled":
            if not isinstance(metric, str) or not metric.strip():
                return 0.0
        try:
            raw = self.belief_source(
                None if self.evidence_mode == "pooled" else metric)
        except Exception:
            return 0.0          # a broken source is no evidence, not a veto
        if not raw:
            return 0.0
        points = []
        for o in raw:
            try:
                basis = o["basis"] if isinstance(o, dict) else o.basis
                value = o["value"] if isinstance(o, dict) else o.value
                observed_at = (o["observed_at"] if isinstance(o, dict)
                               else o.observed_at)
                seq_raw = (o.get("seq", 0) if isinstance(o, dict)
                           else getattr(o, "seq", 0))
            except (KeyError, AttributeError, TypeError):
                continue
            seq = (seq_raw if type(seq_raw) in (int, float)
                   and not isinstance(seq_raw, bool) else 0)
            if (basis in VALIDATED_BASES
                    and type(value) in (int, float)
                    and not isinstance(value, bool)
                    and math.isfinite(value)
                    and isinstance(observed_at, str)):
                points.append((observed_at, seq, float(value)))
        if len(points) < MIN_VALIDATED_OBS:
            return 0.0
        points.sort(key=lambda p: (p[0], p[1]))
        values = [p[2] for p in points]
        deltas = [values[i] - values[i - 1] for i in range(1, len(values))]
        if not deltas:
            return 0.0
        neg_frac = sum(1 for d in deltas if d < 0) / len(deltas)
        contradiction = max(0.0, 2.0 * (neg_frac - 0.5))
        if contradiction <= 0.0:
            return 0.0
        benefit_sum = sum(c.get(key, 0.0) or 0.0 for key in
                          ("goal_progress", "info_gain", "option_value",
                           "learning_value"))
        adj = -EVIDENCE_WEIGHT * contradiction * max(0.0, benefit_sum)
        return adj if math.isfinite(adj) else 0.0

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
        """Score every valid candidate; the winner may be ABSTAIN — a
        negative best score means no action is worth taking. Malformed or
        non-finite candidates are rejected fail-closed instead of being
        ranked as zero-cost opportunities."""
        scored, rejected = [], 0
        for candidate in candidates:
            try:
                scored.append({**candidate,
                               "value": self.score_action(candidate)})
            except (TypeError, ValueError):
                rejected += 1
        if not scored:
            return {"kind": "abstain", "reason": "no valid candidates",
                    "rejected_candidates": rejected}
        scored.sort(key=lambda c: -c["value"])
        best = scored[0]
        # candidates are described by "kind" (canonical) or the older
        # "action" field — either names the chosen move
        kind = best.get("kind") or best.get("action")
        if best["value"] <= 0 and kind not in ("ask", "wait"):
            return {"kind": "abstain",
                    "reason": f"best value {best['value']:.2f} <= 0",
                    "ranked": scored, "rejected_candidates": rejected}
        return {**best, "ranked": scored, "rejected_candidates": rejected}

    # ---------- execution loop: progressive commitment ----------

    def begin_action(self, description: str, action_kind: str,
                     agent_id: str, scores: dict | None = None) -> int:
        if action_kind not in ACTIONS:
            raise ValueError(f"action_kind must be one of {ACTIONS}")
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("action requires an agent identity")
        self.op.require_tenant_access(self.vid, self.principal_id,
                                      "research:write", 1)
        cur = self.op.db.execute(
            "INSERT INTO action_stages(venture_id,description,"
            "action_kind,scores,agent_id,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (self.vid, description, action_kind,
             json.dumps(scores or {}), agent_id,
             time.time(), time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def advance(self, action_id: int, agent_id: str, *,
                expected_stage: str, result: str,
                approval_id: int | None = None,
                observation_report_id: int | None = None) -> str:
        """Record one administrative step with an explicit prior state.

        Entry into ``limited`` requires completed kernel execution evidence;
        entry into ``observe`` requires reviewed outcome evidence for that
        execution; expansion requires a fresh post-observation completion.
        The ladder confers no authority by itself.
        """
        if expected_stage not in STAGES:
            raise ValueError("unknown expected action stage")
        if not isinstance(result, str) or not result.strip():
            raise ValueError("stage transition requires a result note")
        self.op.require_tenant_access(self.vid, self.principal_id,
                                      "research:write", 1)
        row = self.op.db.execute(
            "SELECT stage,agent_id FROM action_stages WHERE id=? AND "
            "venture_id=?", (action_id, self.vid)).fetchone()
        if row is None or row["agent_id"] != agent_id:
            raise LookupError("action not found for venture and agent")
        if row["stage"] != expected_stage:
            raise RuntimeError("action stage changed")
        if expected_stage == STAGES[-1]:
            raise RuntimeError("action already at final stage")
        next_stage = STAGES[STAGES.index(expected_stage) + 1]
        if next_stage not in ("limited", "expand") and approval_id is not None:
            raise ValueError("approval evidence applies only to execution stages")
        if next_stage != "observe" and observation_report_id is not None:
            raise ValueError("observation evidence applies only to entry into observe")
        with self.op._tx("agent_action_stage_advanced", "action_stage",
                         action_id, agent_id, venture_id=self.vid,
                         approval_id=approval_id,
                         observation_report_id=observation_report_id,
                         previous_stage=expected_stage,
                         next_stage=next_stage):
            self.op.db.execute("BEGIN IMMEDIATE")
            if next_stage == "limited":
                self._require_recorded_execution(action_id, approval_id)
            if next_stage == "observe":
                self._require_observation(action_id, observation_report_id)
            if next_stage == "expand":
                self._require_expansion(action_id, approval_id)
            updated = self.op.db.execute(
                "UPDATE action_stages SET stage=?,result=?,updated_at=? "
                "WHERE id=? AND venture_id=? AND agent_id=? AND stage=?",
                (next_stage, result, time.time(), action_id, self.vid,
                 agent_id, expected_stage))
            if updated.rowcount != 1:
                raise RuntimeError("action stage changed")
        return next_stage

    def _require_recorded_execution(self, action_id: int,
                                    approval_id: int | None,
                                    *, stage: str = "limited"):
        from .approvals import payload_hash

        if type(approval_id) is not int or approval_id <= 0:
            raise PermissionError(f"{stage} requires a completed kernel approval")
        if not self.op.db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND "
                "name='pending_items'").fetchone():
            raise PermissionError("approval records unavailable")
        row = self.op.db.execute(
            "SELECT p.payload_json,p.payload_hash,p.created_at,p.decided_at,"
            "r.result_json,r.task_id,r.completed_at,t.payload AS task_payload "
            "FROM pending_items p JOIN tool_receipts r ON r.id=p.receipt_id "
            "JOIN tasks t ON t.id=p.task_id AND t.id=r.task_id "
            "WHERE p.id=? AND p.venture_id=? AND r.venture_id=p.venture_id "
            "AND t.venture_id=p.venture_id AND p.status='executed' "
            "AND p.decided_by IS NOT NULL AND p.decided_at IS NOT NULL "
            "AND r.tool=p.kind AND r.idempotency_key=? "
            "AND r.status='completed' AND r.completed_at IS NOT NULL",
            (approval_id, self.vid, f"approval-{approval_id}")).fetchone()
        if row:
            try:
                payload = json.loads(row["payload_json"])
                result = json.loads(row["result_json"])
                binding = payload.get("agent_action_stage_id")
                if (type(binding) is int and binding == action_id
                        and payload.get("agent_action_target_stage", "limited") == stage
                        and payload_hash(payload) == row["payload_hash"]
                        and json.loads(row["task_payload"]) == {"approval_id": approval_id}
                        and result.get("status") == "completed"
                        and result.get("dry_run", False) is False):
                    return row
            except (TypeError, ValueError, AttributeError):
                pass
        raise PermissionError("approval lacks completed evidence for this action")

    def _require_observation(self, action_id: int,
                             report_id: int | None) -> None:
        from .evidence_guard import report_snapshot

        if type(report_id) is not int or report_id <= 0:
            raise PermissionError("observe requires an independently reviewed report")
        _, binding = self._stage_event(action_id, "limited")
        receipt = self._require_recorded_execution(
            action_id, binding.get("approval_id"))
        report = self.op.db.execute(
            "SELECT task_id,created_at,known_at FROM reports WHERE id=? "
            "AND venture_id=?", (report_id, self.vid)).fetchone()
        if (not report or report["task_id"] != receipt["task_id"]
                or report["known_at"] is None
                or not receipt["completed_at"] <= report["known_at"] <= time.time()
                or report["created_at"] < receipt["completed_at"]):
            raise PermissionError("report must describe the completed action task")
        reviewed = report_snapshot(
            self.op, report_id, self.vid, principal_id=self.principal_id,
            audit_access=False)
        if not reviewed["artifact_ids"]:
            raise PermissionError("observed outcome requires source artifacts")

    def _stage_event(self, action_id: int, stage: str):
        event = self.op.db.execute(
            "SELECT ts,data FROM events WHERE kind='agent_action_stage_advanced' "
            "AND entity='action_stage' AND entity_id=? "
            "AND json_extract(data,'$.next_stage')=? "
            "ORDER BY id DESC LIMIT 1", (action_id, stage)).fetchone()
        if event:
            binding = json.loads(event["data"])
            if binding.get("venture_id") == self.vid:
                return event["ts"], binding
        raise PermissionError(f"action has no recorded {stage} transition")

    def _require_expansion(self, action_id: int,
                           approval_id: int | None) -> None:
        observed_at, observation = self._stage_event(action_id, "observe")
        self._require_observation(
            action_id, observation.get("observation_report_id"))
        receipt = self._require_recorded_execution(
            action_id, approval_id, stage="expand")
        if not observed_at <= receipt["created_at"] <= receipt["decided_at"] <= receipt["completed_at"]:
            raise PermissionError(
                "expansion requires fresh approval and execution after observation")

    def stage_of(self, action_id: int) -> str:
        self.op.require_tenant_read(self.vid, self.principal_id,
                                    "research")
        row = self.op.db.execute(
            "SELECT stage FROM action_stages WHERE id=? AND "
            "venture_id=?", (action_id, self.vid)).fetchone()
        if row is None:
            raise LookupError("action not found in venture")
        return row["stage"]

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
        self.op.require_tenant_access(
            self.vid, self.principal_id, "loop:predict", 1)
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
        self.op.require_tenant_access(
            self.vid, self.principal_id, "loop:observe", 1)
        cur = self.op.db.execute(
            "UPDATE predictions SET realized=?,error=?,resolved_at=?"
            " WHERE id=? AND venture_id=? AND resolved_at IS NULL",
            (realized, err, time.time(), prediction_id, self.vid))
        self.op.db.commit()
        return {"error": err, "resolved": cur.rowcount > 0}

    def self_model(self, domain: str | None = None) -> dict:
        """How reliable are our predictions, per domain. This is the
        SECOND model — the world model says what will happen, this
        says how much to trust it. A tenant-owned venture requires
        `data:process:read`."""
        self.op.require_tenant_read(self.vid, self.principal_id, "process")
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
        each entry keeps its provenance. A tenant-owned venture
        requires `data:research:read`."""
        self.op.require_tenant_read(self.vid, self.principal_id, "research")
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
