"""SELF-X — Predictive Self-Model & Metacognitive Control.

The spec's distinction, enforced: self-description says what the
system *thinks* it is; the self-model *predicts how it will behave*
— and then measures whether the prediction was right.

What exists already: agent_loop tracks per-domain prediction error;
executive has a capability registry; hive has agent calibration.
This module is the deep version:

  - CAPABILITY AS DISTRIBUTION: P(success | capability, difficulty,
    context) estimated from outcomes — not 'I am good at X' but a
    binned performance profile with sample size, OOD reliability,
    and trend.
  - CONFIDENCE IN ESTIMATE: separate epistemic ('I don't know how
    good I am') from aleatoric ('the task is noisy'). Low evidence
    confidence -> measure, not self-improve.
  - OPERATING ENVELOPE: the reliability boundary over
    (complexity, uncertainty) — outside it, the honest answer is
    decompose/delegate/refuse.
  - FAILURE MODEL: structured failure catalog — trigger,
    probability, severity, mitigation — queried BEFORE acting.
  - DELEGATION MATRIX: self vs registered agents/tools by
    P(success); 'don't do this myself' is an output, not an
    admission.
  - SELF-PREDICTION: before acting — predicted success/time/
    regression/OOD risk; after — prediction_error_self updates the
    model. A wrong self-prediction is a Self Model failure, not
    just a task failure.
  - COUNTERFACTUAL SELF: 'would another strategy have worked' —
    distinguishes impossible-task failure from bad-strategy
    failure.
  - CAPABILITY GRAPH: edges encode 'improving retrieval improves
    research' — self-improvement targets capabilities, not parts.
"""
import json
import math
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS capability_perf(
  id INTEGER PRIMARY KEY, capability TEXT NOT NULL,
  difficulty TEXT DEFAULT 'medium', context TEXT DEFAULT '',
  predicted_p REAL, outcome INTEGER, ood INTEGER DEFAULT 0,
  created_at REAL);
CREATE TABLE IF NOT EXISTS capability_edges(
  id INTEGER PRIMARY KEY, parent TEXT, child TEXT,
  created_at REAL);
CREATE TABLE IF NOT EXISTS limitations(
  id INTEGER PRIMARY KEY, capability TEXT, trigger_desc TEXT,
  probability REAL, severity REAL, evidence_n INTEGER DEFAULT 0,
  mitigation TEXT, prevention TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS failure_modes(
  id INTEGER PRIMARY KEY, capability TEXT, symptom TEXT,
  root_cause TEXT, trigger_desc TEXT, probability REAL,
  severity REAL, detectability TEXT, mitigation TEXT,
  prevention TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS self_predictions(
  id INTEGER PRIMARY KEY, task TEXT, capability TEXT,
  predicted_p REAL, predicted_time REAL, predicted_regr REAL,
  predicted_ood REAL, realized_success INTEGER,
  realized_time REAL, realized_regr INTEGER, realized_ood INTEGER,
  error_self REAL, created_at REAL);
CREATE TABLE IF NOT EXISTS counterfactuals_self(
  id INTEGER PRIMARY KEY, prediction_id INTEGER, alt_strategy TEXT,
  est_outcome REAL, uncertainty REAL, created_at REAL);
"""

DIFF_ORDER = {"simple": 0, "medium": 1, "complex": 2}
STRATEGY_HINTS = ["act", "delegate", "decompose", "measure", "ask",
                  "refuse"]


class SelfModel:
    def __init__(self, op):
        self.op = op
        self._last = 0.0
        op.db.executescript(SCHEMA)
        op.db.commit()

    def _now(self) -> float:
        t = max(time.time(), self._last + 0.001)
        self._last = t
        return t

    # ---------------- capability model ----------------
    def record_performance(self, capability: str, success: bool,
                           difficulty: str = "medium",
                           context: str = "",
                           predicted_p: float | None = None,
                           ood: bool = False) -> None:
        self.op.db.execute(
            "INSERT INTO capability_perf(capability,difficulty,"
            "context,predicted_p,outcome,ood,created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (capability, difficulty, context, predicted_p,
             int(success), int(ood), self._now()))
        self.op.db.commit()

    def capability(self, name: str, difficulty: str | None = None,
                   context: str | None = None) -> dict:
        """The measurable object: P(success) + n + confidence-in-
        estimate + OOD reliability + trend. 'I am probably ok at
        this, but I've only measured it 4 times' is a state the
        model can actually express."""
        q = ("SELECT outcome,ood,created_at FROM capability_perf "
             "WHERE capability=?")
        args = [name]
        if difficulty:
            q += " AND difficulty=?"; args.append(difficulty)
        if context:
            q += " AND context=?"; args.append(context)
        rows = self.op.db.execute(q + " ORDER BY created_at",
                                args).fetchall()
        n = len(rows)
        if not n:
            return {"capability": name, "p_success": None, "n": 0,
                    "conf_in_estimate": 0.0,
                    "verdict": "unmeasured"}
        p = sum(r["outcome"] for r in rows) / n
        ood_rows = [r for r in rows if r["ood"]]
        ood_p = (sum(r["outcome"] for r in ood_rows) / len(ood_rows)
                 if ood_rows else None)
        # trend: last third vs first third
        trend = None
        if n >= 6:
            k = n // 3
            trend = (sum(r["outcome"] for r in rows[-k:]) / k
                     - sum(r["outcome"] for r in rows[:k]) / k)
        # confidence in the estimate ~ sqrt(n) — epistemic, not
        # aleatoric: thin evidence is an information problem
        conf = min(0.95, math.sqrt(n) / math.sqrt(30))
        verdict = ("reliable" if p > 0.75 and conf >= 0.5
                   else "unreliable" if p < 0.4 and conf >= 0.5
                   else "uncertain")
        return {"capability": name, "p_success": round(p, 3),
                "n": n, "conf_in_estimate": round(conf, 3),
                "ood_reliability": ood_p, "trend": trend,
                "verdict": verdict}

    # ---------------- calibration ----------------
    def calibration_curve(self, capability: str,
                          bins: int = 5) -> list[dict]:
        """said-confidence vs actual-accuracy, binned — the honest
        measure of whether the system's confidence means anything."""
        rows = self.op.db.execute(
            "SELECT predicted_p,outcome FROM capability_perf WHERE "
            "capability=? AND predicted_p IS NOT NULL",
            (capability,)).fetchall()
        out = []
        for i in range(bins):
            lo, hi = i / bins, (i + 1) / bins
            cell = [r for r in rows if lo <= r["predicted_p"] < hi]
            if cell:
                out.append({
                    "bin": f"{lo:.1f}-{hi:.1f}", "n": len(cell),
                    "said": round(sum(r["predicted_p"]
                                      for r in cell) / len(cell), 3),
                    "actual": round(sum(r["outcome"] for r in cell)
                                    / len(cell), 3),
                    "gap": round(sum(r["predicted_p"] for r in cell)
                                 / len(cell)
                                 - sum(r["outcome"] for r in cell)
                                 / len(cell), 3)})
        return out

    # ---------------- cognitive load ----------------
    def estimate_load(self, task: dict) -> dict:
        """Load = complexity + context + depth + coordination +
        uncertainty + tool demand. High load -> reliability decays
        -> the honest move is decompose, not heroics."""
        load = min(1.0, sum([
            task.get("complexity", 0.3) * 0.25,
            task.get("context_size", 0.3) * 0.2,
            task.get("reasoning_depth", 0.3) * 0.2,
            task.get("coordination", 0.0) * 0.15,
            task.get("uncertainty", 0.3) * 0.2]))
        expected_rel = max(0.05, 1.0 - load * 1.1)
        rec = ("decompose" if load > 0.7 else
               "careful" if load > 0.45 else "act")
        return {"load": round(load, 3),
                "expected_reliability": round(expected_rel, 3),
                "recommendation": rec}

    # ---------------- operating envelope ----------------
    def operating_envelope(self, capability: str) -> dict:
        """Where am I reliable? Empirically: success rates per
        difficulty tier. The envelope is measured, not asserted."""
        rows = self.op.db.execute(
            "SELECT difficulty, AVG(outcome) p, COUNT(*) n FROM "
            "capability_perf WHERE capability=? GROUP BY difficulty",
            (capability,)).fetchall()
        env = {r["difficulty"]: {"p": round(r["p"], 3), "n": r["n"]}
               for r in rows}
        reliable = [d for d, v in env.items()
                    if v["p"] >= 0.7 and v["n"] >= 3]
        return {"capability": capability, "tiers": env,
                "reliable_in": reliable,
                "outside": [d for d in DIFF_ORDER
                            if d not in reliable and d in env]}

    # ---------------- failure model ----------------
    def add_failure_mode(self, capability: str, symptom: str,
                         root_cause: str, trigger: str,
                         probability: float, severity: float,
                         mitigation: str = "",
                         prevention: str = "") -> int:
        cur = self.op.db.execute(
            "INSERT INTO failure_modes(capability,symptom,"
            "root_cause,trigger_desc,probability,severity,"
            "detectability,mitigation,prevention,created_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)",
            (capability, symptom, root_cause, trigger, probability,
             severity, "unknown", mitigation, prevention,
             self._now()))
        self.op.db.commit()
        return cur.lastrowid

    def failure_risk(self, capability: str) -> dict:
        """Before acting: which known failure modes could fire?"""
        rows = self.op.db.execute(
            "SELECT * FROM failure_modes WHERE capability=?",
            (capability,)).fetchall()
        exp = sum(r["probability"] * r["severity"] for r in rows)
        return {"capability": capability,
                "modes": [dict(r) for r in rows],
                "expected_failure_cost": round(exp, 3)}

    # ---------------- self-prediction loop ----------------
    def self_predict(self, task: str, capability: str,
                     predicted_p: float,
                     predicted_time: float | None = None,
                     predicted_regr: float | None = None,
                     predicted_ood: float | None = None) -> int:
        cur = self.op.db.execute(
            "INSERT INTO self_predictions(task,capability,"
            "predicted_p,predicted_time,predicted_regr,"
            "predicted_ood,created_at) VALUES(?,?,?,?,?,?,?)",
            (task, capability, predicted_p, predicted_time,
             predicted_regr, predicted_ood, self._now()))
        self.op.db.commit()
        return cur.lastrowid

    def realize(self, pred_id: int, success: bool,
                time_taken: float | None = None,
                regression: bool | None = None,
                ood_issue: bool | None = None) -> dict:
        """Compare self-prediction to reality. The error is stored
        AND fed back into the capability record — 'my model of
        myself was wrong' is a first-class event."""
        r = self.op.db.execute(
            "SELECT * FROM self_predictions WHERE id=?",
            (pred_id,)).fetchone()
        err = int(success) - r["predicted_p"]
        self.op.db.execute(
            "UPDATE self_predictions SET realized_success=?,"
            "realized_time=?,realized_regr=?,realized_ood=?,"
            "error_self=? WHERE id=?",
            (int(success), time_taken,
             None if regression is None else int(regression),
             None if ood_issue is None else int(ood_issue),
             err, pred_id))
        self.record_performance(r["capability"], success,
                                predicted_p=r["predicted_p"],
                                ood=bool(ood_issue))
        self.op.db.commit()
        return {"error_self": round(err, 3),
                "lesson": "self-model accurate" if abs(err) < 0.25
                else "self-model miscalibrated — investigate"}

    # ---------------- counterfactual self ----------------
    def counterfactual(self, pred_id: int, alt_strategy: str,
                       est_outcome: float, uncertainty: float) -> int:
        """'Would strategy B have worked?' — separates task-
        impossible from strategy-wrong."""
        cur = self.op.db.execute(
            "INSERT INTO counterfactuals_self(prediction_id,"
            "alt_strategy,est_outcome,uncertainty,created_at)"
            " VALUES(?,?,?,?,?)",
            (pred_id, alt_strategy, est_outcome, uncertainty,
             self._now()))
        self.op.db.commit()
        return cur.lastrowid

    # ---------------- delegation ----------------
    def choose_executor(self, capability: str,
                        candidates: list[dict] | None = None) -> dict:
        """'Don't do this myself' is an output. Compares self's
        measured P(success) against registered agents/tools —
        highest calibrated capability wins."""
        me = self.capability(capability)
        opts = [{"executor": "self",
                 "p": me["p_success"] if me["p_success"] is not None
                 else 0.5,
                 "conf": me["conf_in_estimate"]}]
        for c in (candidates or []):
            opts.append({"executor": c.get("name", "agent"),
                         "p": c.get("reliability", 0.5),
                         "conf": c.get("confidence", 0.5)})
        best = max(opts, key=lambda o: o["p"] * o["conf"])
        return {"executor": best["executor"],
                "options": opts,
                "reason": ("self is best measured" if
                           best["executor"] == "self"
                           else f"delegate: {best['executor']} "
                                f"has higher calibrated capability")}

    # ---------------- capability graph ----------------
    def link_capabilities(self, parent: str, child: str) -> None:
        """'Improving retrieval improves research' — edges make
        self-improvement target capabilities, not components."""
        self.op.db.execute(
            "INSERT INTO capability_edges(parent,child,created_at)"
            " VALUES(?,?,?)", (parent, child, self._now()))
        self.op.db.commit()

    def capability_children(self, parent: str) -> list[str]:
        return [r["child"] for r in self.op.db.execute(
            "SELECT child FROM capability_edges WHERE parent=?",
            (parent,))]

    # ---------------- known unknowns ----------------
    def known_unknowns(self) -> list[dict]:
        """Capabilities we can't rate — thin evidence is a call to
        MEASURE, not to improve."""
        rows = self.op.db.execute(
            "SELECT DISTINCT capability FROM capability_perf"
        ).fetchall()
        out = []
        for r in rows:
            c = self.capability(r["capability"])
            if c["n"] < 8 or c["conf_in_estimate"] < 0.5:
                out.append({"capability": r["capability"],
                            "n": c["n"],
                            "action": "measure_first"})
        return out

    # ---------------- self-improvement interface ----------------
    def improvement_targets(self) -> list[dict]:
        """Feed SelfImproveLoop: weakest *measured* capabilities
        first; unmeasured ones go to 'measure', not 'improve'."""
        rows = self.op.db.execute(
            "SELECT DISTINCT capability FROM capability_perf"
        ).fetchall()
        out = []
        for r in rows:
            c = self.capability(r["capability"])
            if c["p_success"] is not None:
                out.append({"capability": r["capability"], **c})
        out.sort(key=lambda x: (x["p_success"],
                                -x["conf_in_estimate"]))
        return out
