"""Executive Core — the conductor of AOS-X.

Every subsystem already exists underneath:
  Sensor / HypothesisEngine / ResearchEngine / AgentLoop /
  SelfImproveLoop / Venture / kernel

What was missing is the thing that answers "what should the agent
be doing right now?" and the machinery around it that the spec
requires:

  - GOAL COMPILER: natural-language objective -> measurable goals,
    constraints, non-goals, eval criteria, budget, authority level.
    Goal drift is a first-class failure mode.
  - CONSTRAINT ENGINE: hard/soft/safety/resource/temporal/security
    constraints as objects. Hard constraints are never traded for
    performance.
  - ADAPTIVE COMPUTE: reasoning depth = f(risk, uncertainty,
    irreversibility, impact). 2+2 doesn't get 30 minutes; patching a
    critical component does.
  - ADVERSARIAL CORTEX: independent plan critique — its objective is
    "find how this fails", never "agree with the planner".
  - CAPABILITY REGISTRY: what can the system actually do —
    reliability/latency/cost/failure modes per capability, so the
    executive selects resources instead of assuming them.
  - BELIEF LEDGER: auditable beliefs — claim, evidence,
    contradictions, last_verified, origin.
  - OUTCOME ATTRIBUTION: predicted vs observed -> why the
    difference (plan quality vs luck vs environment vs
    interference vs measurement) — wrong attribution teaches the
    wrong lesson.
  - THE MASTER LOOP: tick() runs the full cognition path and
    returns the next operator-visible move.

The trust plane stays perpendicular: this module has no grant(),
no execute_tool shortcut, no deployment authority. It *recommends*
execution through the kernel; it never *performs* it.
"""
import json
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS objectives(
  id INTEGER PRIMARY KEY, venture_id INTEGER, text TEXT NOT NULL,
  outcome TEXT, metrics TEXT, constraints TEXT, non_goals TEXT,
  eval_criteria TEXT, budget REAL DEFAULT 0,
  authority_level INTEGER DEFAULT 0,
  status TEXT DEFAULT 'active', created_at REAL);
CREATE TABLE IF NOT EXISTS constraints(
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, rule TEXT NOT NULL,
  hard INTEGER DEFAULT 0, scope TEXT DEFAULT 'global',
  created_at REAL);
CREATE TABLE IF NOT EXISTS capability_registry(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, kind TEXT,
  reliability REAL DEFAULT 0.5, latency REAL DEFAULT 0,
  cost REAL DEFAULT 0, failure_modes TEXT DEFAULT '[]',
  permissions TEXT DEFAULT '[]', best_use TEXT,
  updated_at REAL);
CREATE TABLE IF NOT EXISTS belief_ledger(
  id INTEGER PRIMARY KEY, venture_id INTEGER, claim TEXT NOT NULL,
  confidence REAL DEFAULT 0.5, evidence TEXT DEFAULT '[]',
  samples INTEGER DEFAULT 0, successes INTEGER DEFAULT 0,
  contradictions TEXT DEFAULT '[]', assumptions TEXT DEFAULT '[]',
  origin TEXT, last_verified REAL, status TEXT DEFAULT 'open');
CREATE TABLE IF NOT EXISTS outcome_attributions(
  id INTEGER PRIMARY KEY, prediction_id INTEGER,
  predicted TEXT, observed TEXT, deviation REAL,
  cause_class TEXT, confidence REAL, note TEXT, created_at REAL);
"""

CONSTRAINT_KINDS = {"hard", "soft", "safety", "resource",
                    "temporal", "security", "user", "environmental"}

# causal classes for "why was the prediction wrong" — never collapse
# to 'we got lucky/unlucky'
ATTRIBUTION_CLASSES = ["plan_quality", "luck", "env_change",
                       "interference", "measurement_error",
                       "model_error", "mixed"]


class ExecutiveCore:
    def __init__(self, op, venture_id: int | None = None,
                 principal_id: str | None = None):
        self.op = op
        self.venture_id = venture_id
        self.principal_id = principal_id
        op.db.executescript(SCHEMA)
        for table in ("objectives", "belief_ledger"):
            cols = {r["name"] for r in op.db.execute(
                f"PRAGMA table_info({table})")}
            if "venture_id" not in cols:
                op.db.execute(
                    f"ALTER TABLE {table} ADD COLUMN venture_id INTEGER")
        op.db.commit()

    def _scope_venture_id(self) -> int:
        if self.venture_id is None:
            raise PermissionError("venture-scoped executive state requires a venture context")
        return int(self.venture_id)

    # ---------------- goal compiler ----------------
    def compile_goal(self, text: str, outcome: str = "",
                     metrics: list | None = None,
                     constraints: list | None = None,
                     non_goals: list | None = None,
                     eval_criteria: list | None = None,
                     budget: float = 0.0,
                     authority_level: int = 0) -> int:
        """NL objective -> typed objective. Ambiguity is the failure
        this prevents: 'make it better' becomes measurable."""
        self.op.require_tenant_access(
            self._scope_venture_id(), self.principal_id, "exec:goal", 1)
        if not metrics:
            raise ValueError("objective requires >=1 measurable "
                             "metric — drift prevention")
        cur = self.op.db.execute(
            "INSERT INTO objectives(venture_id,text,outcome,metrics,constraints,"
            "non_goals,eval_criteria,budget,authority_level,status,"
            "created_at) VALUES(?,?,?,?,?,?,?,?,?,'active',?)",
            (self._scope_venture_id(), text, outcome, json.dumps(metrics),
             json.dumps(constraints or []),
             json.dumps(non_goals or []),
             json.dumps(eval_criteria or []), budget,
             authority_level, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def goal(self, oid: int) -> dict:
        self.op.require_tenant_read(
            self._scope_venture_id(), self.principal_id, "goal")
        r = self.op.db.execute(
            "SELECT * FROM objectives WHERE id=? AND venture_id=?",
            (oid, self._scope_venture_id())).fetchone()
        if not r:
            raise KeyError(oid)
        d = dict(r)
        for k in ("metrics", "constraints", "non_goals",
                  "eval_criteria"):
            d[k] = json.loads(d[k])
        return d

    # ---------------- constraint engine ----------------
    def add_constraint(self, kind: str, rule: str,
                       hard: bool = False, scope: str = "global") -> int:
        if kind not in CONSTRAINT_KINDS:
            raise ValueError(f"kind must be one of {CONSTRAINT_KINDS}")
        cur = self.op.db.execute(
            "INSERT INTO constraints(kind,rule,hard,scope,created_at)"
            " VALUES(?,?,?,?,?)",
            (kind, rule, int(hard), scope, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def check_constraints(self, proposal: dict) -> dict:
        """A proposal is checked against every constraint in scope.
        Hard violations are never waivable — no score can buy them."""
        rows = self.op.db.execute(
            "SELECT * FROM constraints").fetchall()
        violations, notes = [], []
        for c in rows:
            v = self._violates(c, proposal)
            if v:
                (violations if c["hard"] else notes).append(
                    {"id": c["id"], "kind": c["kind"],
                     "rule": c["rule"], "why": v})
        return {"allowed": not violations, "hard_violations":
                violations, "soft_notes": notes}

    @staticmethod
    def _violates(constraint: dict, proposal: dict) -> str | None:
        """Honest, checkable constraint forms — keyword-substring
        rules for now; a rule like 'spend<=50' or
        'forbid:external_send' is interpreted, not vibes. Unsupported
        hard rules fail closed: an unrecognized safety sentence is not
        evidence that the proposal satisfies it."""
        rule = constraint["rule"]
        p = proposal.get("payload", {})
        supported = False
        if rule.startswith("forbid:"):
            supported = True
            target = rule[7:]
            if proposal.get("action") == target or \
                    p.get("action") == target:
                return f"action '{target}' is forbidden"
        elif "<=" in rule:
            supported = True
            field, _, lim = rule.partition("<=")
            val = p.get(field.strip())
            import math
            if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val):
                return f'{field.strip()} must be an explicit finite number'
            if float(val) > float(lim):
                return f"{field.strip()}={val} exceeds {lim}"
        if not supported:
            level = "hard constraint fails closed" \
                if constraint["hard"] else "advisory only"
            return f"unsupported constraint format ({level})"
        return None

    # ---------------- adaptive compute ----------------
    @staticmethod
    def compute_budget(task: dict) -> dict:
        """Reasoning depth is cost-aware, but severe single-factor risk
        cannot be suppressed by multiplying it by a low unrelated factor.
        The product remains the ordinary stakes measure; a factor >=0.8
        is a mandatory escalation threshold."""
        factors = {k: task.get(k, 0.3) for k in
                   ("risk", "uncertainty", "irreversibility", "impact")}
        import math
        for k, v in factors.items():
            if isinstance(v, bool) or not isinstance(v, (int, float)) \
                    or not math.isfinite(v):
                raise ValueError(f"{k} must be a finite number")
        w = (factors["risk"] * factors["uncertainty"]
             * factors["irreversibility"] * factors["impact"])
        severe, severe_value = max(factors.items(), key=lambda kv: kv[1])
        escalated = severe_value >= 0.8
        depth = ("deep" if escalated or w > 0.02 else
                 "medium" if w > 0.005 else "shallow")
        return {"weight": round(w, 4), "depth": depth,
                "escalated_by": severe if escalated else None,
                "n_sims": {"shallow": 4, "medium": 16,
                           "deep": 48}[depth]}

    # ---------------- adversarial cortex ----------------
    def adversarial_review(self, plan: dict) -> dict:
        """Independent critique — its objective is 'find how this
        fails', and it is NOT rewarded for agreeing with the plan."""
        attacks = []
        for a in plan.get("assumptions", []):
            attacks.append({"type": "assumption", "detail":
                            f"unverified assumption: {a}"})
        if plan.get("irreversible"):
            attacks.append({"type": "irreversibility", "detail":
                            "no rollback path declared"})
        if plan.get("cost", 0) > plan.get("budget", float("inf")):
            attacks.append({"type": "resource", "detail":
                            "cost exceeds declared budget"})
        if not plan.get("predictions"):
            attacks.append({"type": "falsifiability", "detail":
                            "plan makes no observable prediction"})
        for dep in plan.get("dependencies", []):
            attacks.append({"type": "interaction", "detail":
                            f"uncontrolled dependency: {dep}"})
        return {"attacks": attacks, "survives": not attacks,
                "severity": "high" if len(attacks) >= 3 else
                            "medium" if attacks else "low"}

    # ---------------- capability registry ----------------
    def register_capability(self, name: str, kind: str = "tool",
                            reliability: float = 0.5,
                            latency: float = 0.0, cost: float = 0.0,
                            failure_modes: list | None = None,
                            permissions: list | None = None,
                            best_use: str = "") -> int:
        cur = self.op.db.execute(
            "INSERT INTO capability_registry(name,kind,reliability,"
            "latency,cost,failure_modes,permissions,best_use,"
            "updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (name, kind, reliability, latency, cost,
             json.dumps(failure_modes or []),
             json.dumps(permissions or []), best_use, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    PRIOR_SAMPLES = 5

    def record_capability_outcome(self, capability_id: int,
                                  success: bool) -> dict:
        """Confidence is earned: each observed outcome nudges the
        effective reliability toward the measured rate. Declared
        reliability is a prior, not a credential."""
        cols = {r['name'] for r in self.op.db.execute(
            'PRAGMA table_info(capability_registry)')}
        for col in ('samples INTEGER DEFAULT 0',
                    'successes INTEGER DEFAULT 0'):
            if col.split()[0] not in cols:
                self.op.db.execute(
                    f'ALTER TABLE capability_registry ADD COLUMN {col}')
        self.op.db.execute(
            "UPDATE capability_registry SET samples=samples+1,"
            "successes=successes+? WHERE id=?",
            (1 if success else 0, capability_id))
        self.op.db.commit()
        return self.capability_view(capability_id)

    def capability_view(self, capability_id: int) -> dict:
        r = self.op.db.execute(
            "SELECT * FROM capability_registry WHERE id=?",
            (capability_id,)).fetchone()
        d = dict(r)
        n, s = d.get('samples') or 0, d.get('successes') or 0
        # shrink: declared prior weighted PRIOR_SAMPLES vs measured
        d['effective_reliability'] = round(
            (d['reliability'] * self.PRIOR_SAMPLES + s)
            / (self.PRIOR_SAMPLES + n), 4)
        return d

    def select_capability(self, kind: str = "tool") -> list[dict]:
        """Resource selection by MEASURED reliability × cost — declared
        reliability counts only as much as the samples behind it."""
        rows = self.op.db.execute(
            "SELECT * FROM capability_registry WHERE kind=?",
            (kind,)).fetchall()
        out = [self.capability_view(r["id"]) for r in rows]
        out.sort(key=lambda d:
                 d['effective_reliability'] / (d['cost'] + 0.01),
                 reverse=True)
        return out

    # ---------------- belief ledger ----------------
    def record_belief(self, claim: str, confidence: float,
                      evidence: list | None = None,
                      contradictions: list | None = None,
                      assumptions: list | None = None,
                      origin: str = "") -> int:
        self.op.require_tenant_access(
            self._scope_venture_id(), self.principal_id, "exec:belief", 1)
        cur = self.op.db.execute(
            "INSERT INTO belief_ledger(venture_id,claim,confidence,evidence,"
            "contradictions,assumptions,origin,last_verified,status)"
            " VALUES(?,?,?,?,?,?,?,?,'open')",
            (self._scope_venture_id(), claim, confidence, json.dumps(evidence or []),
             json.dumps(contradictions or []),
             json.dumps(assumptions or []), origin, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def stale_beliefs(self, older_than: float = 86400.0) -> list[dict]:
        self.op.require_tenant_read(
            self._scope_venture_id(), self.principal_id, "exec")
        rows = self.op.db.execute(
            "SELECT * FROM belief_ledger WHERE status='open' AND "
            "venture_id=? AND last_verified<?",
            (self._scope_venture_id(), time.time() - older_than)).fetchall()
        return [dict(r) for r in rows]

    # ---------------- outcome attribution ----------------
    def attribute(self, prediction_id: int, predicted: float,
                  observed: float, predicted_unc: float,
                  note: str = "") -> dict:
        """Prediction vs reality -> cause class. |dev| within
        predicted_unc → luck/noise; beyond → model/plan/env error.
        The agent's lesson depends on WHICH."""
        dev = observed - predicted
        if abs(dev) <= predicted_unc:
            cause = "luck"
            conf = 0.7
        else:
            cause = "model_error"
            conf = min(0.95, abs(dev) / max(predicted_unc, 1e-6) / 5)
        self.op.db.execute(
            "INSERT INTO outcome_attributions(prediction_id,predicted,"
            "observed,deviation,cause_class,confidence,note,"
            "created_at) VALUES(?,?,?,?,?,?,?,?)",
            (prediction_id, str(predicted), str(observed), dev, cause,
             conf, note, time.time()))
        self.op.db.commit()
        return {"deviation": dev, "cause": cause,
                "confidence": round(conf, 3),
                "lesson": ("within predicted uncertainty — update "
                           "nothing structural" if cause == "luck"
                           else "beyond prediction bands — the model "
                           "or its assumptions need review")}

    # ---------------- the master loop ----------------
    @staticmethod
    def _finalize_decision(out: dict) -> dict:
        """Attach the common fail-closed envelope to every exit path."""
        if "decision_envelope" not in out:
            from .decision_envelope import normalize_decision
            out["decision_envelope"] = normalize_decision(
                "executive_core", out)
        out["action_authorized"] = False
        return out

    def tick(self, state: dict) -> dict:
        """One cognition cycle: perceive -> ground -> hypothesize ->
        search -> adversarial -> verify -> decide -> progressive
        execute -> attribute. The executive doesn't perform each —
        it routes to the owning subsystem and keeps the contract."""
        if self.venture_id is not None:
            self.op.require_tenant_access(
                self.venture_id, self.principal_id, "exec:tick", 1)
        from .agent_loop import AgentLoop
        al = AgentLoop(self.op, venture_id=self.venture_id or 0,
                       principal_id=self.principal_id)
        out = {"stages": []}

        # 1. goal state
        goals = self.op.db.execute(
            "SELECT id,text,status FROM objectives WHERE status="
            "'active' AND venture_id=?",
            (self.venture_id if self.venture_id is not None else -1,)).fetchall()
        out["stages"].append({"stage": "goals",
                              "active": [dict(g) for g in goals]})

        # 2. constraint check on anything about to happen
        proposal = state.get("proposal", {})
        cc = self.check_constraints(proposal)
        out["stages"].append({"stage": "constraints", **cc})
        if not cc["allowed"]:
            out["verdict"] = "blocked"
            out["reason"] = "hard constraint violation"
            return self._finalize_decision(out)

        # 3. adversarial pass before decide — never after
        adv = self.adversarial_review(state.get("plan", {}))
        out["stages"].append({"stage": "adversarial", **adv})

        # Existing domain engines retain their own logic and complete output.
        # The Executive only normalizes that output for orchestration; it does
        # not certify evidence or turn a recommendation into authority.
        if "source_decision" in state:
            source = state["source_decision"]
            if not isinstance(source, dict):
                raise ValueError("source_decision must be an object")
            kind, result = source.get("kind"), source.get("result")
            if not isinstance(result, dict):
                raise ValueError("source_decision.result must be an object")
            from .decision_envelope import normalize_decision
            envelope = normalize_decision(
                kind, result, evidence_refs=source.get("evidence_refs"))
            out["stages"].append({
                "stage": "decision_envelope",
                "source_kind": kind,
                "disposition": envelope["disposition"],
            })
            out["decision_envelope"] = envelope
            out["verdict"] = envelope["disposition"]
            return self._finalize_decision(out)

        # 4. compute budget by stakes
        if 'commercial_case_id' in state:
            if self.venture_id is None:
                raise PermissionError('commercial decisions require an owned venture context')
            from .commercial import CommercialCycle
            report = CommercialCycle(self.op, self.venture_id,
                                     principal_id=self.principal_id).report(state['commercial_case_id'])
            out['stages'].append({'stage':'commercial','report':report})
            out['verdict'] = report['next_decision']
            out['action_authorized'] = False
            return self._finalize_decision(out)

        cb = self.compute_budget(state.get("task", {}))
        out["stages"].append({"stage": "compute", **cb})

        # 5. agent-loop decide over candidate actions. The pre-pass above
        # reviews the supplied plan; the exact selected candidate gets its
        # own adversarial receipt too. This remains advisory evidence, not
        # execution authority.
        cands = state.get("candidates", [])
        if cands:
            choice = al.choose(cands)
            out["stages"].append({"stage": "decide", **choice})
            if (choice.get("kind") or choice.get("action")) != "abstain":
                selected_adv = self.adversarial_review(choice)
                out["stages"].append({"stage": "selected_adversarial",
                                      **selected_adv})
            out["verdict"] = choice.get("kind") or \
                choice.get("action")
        else:
            out["verdict"] = "no_candidates"
        return self._finalize_decision(out)
