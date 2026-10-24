"""Self-improvement loop — capability discovery -> scientific
experimentation -> verified improvement -> deployment -> outcome
learning -> improvement-process learning.

Distinct from the research engine: research produces KNOWLEDGE; this
loop decides whether knowledge should CHANGE THE SYSTEM, and learns
from every experiment — including the ones that get rejected.

Key principles enforced in code:
- Capability gaps are first-class objects (observed vs target +
  failure mechanism), not just "last bug fixed"
- Candidates ranked by info-per-cost before any code changes
- Evaluation contracts are IMMUTABLE once locked — you cannot
  rewrite the test after seeing the result
- Capability Delta is a VECTOR — +reasoning -latency -safety is
  not automatically a win
- Collateral damage is measured: what did the change break that
  we weren't trying to fix?
- DO NOTHING is a first-class decision — a system compelled to
  change itself is dangerous
- Rejected experiments still teach: outcome recorded regardless
- Deployment is staged: candidate -> shadow/canary -> promote OR
  rollback — never straight to production
- The immutable control plane stays perpendicular: this module can
  never grant permissions
"""
from __future__ import annotations

import json
import time

SI_SCHEMA = """
CREATE TABLE IF NOT EXISTS capabilities(
  name TEXT PRIMARY KEY, target REAL NOT NULL, current REAL,
  measured_at REAL);
CREATE TABLE IF NOT EXISTS capability_gaps(
  id INTEGER PRIMARY KEY, capability TEXT NOT NULL,
  observed REAL, target REAL, gap REAL, mechanism TEXT DEFAULT '',
  status TEXT DEFAULT 'open', created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS improvement_candidates(
  id INTEGER PRIMARY KEY, gap_id INTEGER NOT NULL,
  hypothesis TEXT NOT NULL, expected_gain REAL DEFAULT 0,
  confidence REAL DEFAULT 0.5, cost REAL DEFAULT 1.0,
  risk REAL DEFAULT 0.5, info_gain REAL DEFAULT 0.5,
  falsifiers TEXT DEFAULT '',
  status TEXT DEFAULT 'proposed', created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS eval_contracts(
  id INTEGER PRIMARY KEY, candidate_id INTEGER NOT NULL,
  capability TEXT NOT NULL, primary_metric TEXT NOT NULL,
  secondary TEXT DEFAULT '[]', regression_set TEXT DEFAULT '[]',
  budget REAL DEFAULT 0, locked INTEGER DEFAULT 0,
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS delta_reports(
  id INTEGER PRIMARY KEY, candidate_id INTEGER NOT NULL,
  deltas TEXT NOT NULL, collateral TEXT NOT NULL,
  decision TEXT, notes TEXT, created_at REAL NOT NULL);
"""

CANDIDATE_STATES = ("proposed", "contracted", "experimenting",
                    "evaluated", "rejected", "canary", "promoted",
                    "rolled_back")


class SelfImproveLoop:
    def __init__(self, op, venture_id: int | None = None):
        self.op, self.vid = op, venture_id
        op.db.executescript(SI_SCHEMA)
        op.db.commit()

    # ---------- 1-2. capability sensing -> gaps ----------

    def record_capability(self, name: str, current: float,
                          target: float) -> int | None:
        """Sense a capability; a shortfall opens a gap object with the
        failure mechanism field empty until diagnosed."""
        self.op.db.execute(
            "INSERT OR REPLACE INTO capabilities(name,target,current,"
            "measured_at) VALUES(?,?,?,?)",
            (name, target, current, time.time()))
        gap = target - current
        gid = None
        if gap > 0:
            cur = self.op.db.execute(
                "INSERT INTO capability_gaps(capability,observed,"
                "target,gap,created_at) VALUES(?,?,?,?,?)",
                (name, current, target, gap, time.time()))
            gid = cur.lastrowid
        self.op.db.commit()
        return gid

    def triage_gaps(self, consequence: dict | None = None) -> list[dict]:
        """Rank open gaps by size x consequence [EST] — triage is
        impact-aware, not just 'latest failure'."""
        consequence = consequence or {}
        rows = self.op.db.execute(
            "SELECT * FROM capability_gaps WHERE status='open'").fetchall()
        return sorted(
            (dict(r) | {"triage": r["gap"] *
                        consequence.get(r["capability"], 0.5)}
             for r in rows),
            key=lambda r: -r["triage"])

    def diagnose(self, gap_id: int, mechanism: str) -> None:
        self.op.db.execute(
            "UPDATE capability_gaps SET mechanism=? WHERE id=?",
            (mechanism, gap_id))
        self.op.db.commit()

    # ---------- 3-5. competing hypotheses + info-gain gate ----------

    def propose(self, gap_id: int, hypothesis: str,
                expected_gain: float = 0.0, confidence: float = 0.5,
                cost: float = 1.0, risk: float = 0.5,
                info_gain: float = 0.5,
                falsifiers: str = "") -> int:
        cur = self.op.db.execute(
            "INSERT INTO improvement_candidates(gap_id,hypothesis,"
            "expected_gain,confidence,cost,risk,info_gain,falsifiers,"
            "created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (gap_id, hypothesis, expected_gain, confidence, cost,
             risk, info_gain, falsifiers, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    @staticmethod
    def experiment_value(expected_decision_gain: float,
                         info_gain: float, cost: float,
                         risk: float) -> float:
        """The Information-Gain gate: B(100, 0.9) is not better than
        A(10, 0.8) by default — value scales with what we'd learn and
        what it decides, divided by what it costs and risks."""
        return expected_decision_gain * info_gain / (cost + risk)

    def rank_candidates(self, gap_id: int) -> list[dict]:
        rows = self.op.db.execute(
            "SELECT * FROM improvement_candidates WHERE gap_id=? AND "
            "status='proposed'", (gap_id,)).fetchall()
        return sorted(
            (dict(r) | {"value": self.experiment_value(
                r["expected_gain"], r["info_gain"],
                r["cost"], r["risk"])} for r in rows),
            key=lambda r: -r["value"])

    # ---------- 7. immutable evaluation contract ----------

    def lock_eval_contract(self, candidate_id: int, capability: str,
                           primary_metric: str,
                           secondary: list | None = None,
                           regression_set: list | None = None,
                           budget: float = 0.0) -> int:
        """The eval contract is written ONCE, then locked — changing
        the metric after seeing the result is how self-improvement
        lies to itself."""
        cur = self.op.db.execute(
            "INSERT INTO eval_contracts(candidate_id,capability,"
            "primary_metric,secondary,regression_set,budget,locked,"
            "created_at) VALUES(?,?,?,?,?,?,1,?)",
            (candidate_id, capability, primary_metric,
             json.dumps(secondary or []),
             json.dumps(regression_set or []), budget, time.time()))
        self.op.db.execute(
            "UPDATE improvement_candidates SET status='contracted' "
            "WHERE id=?", (candidate_id,))
        self.op.db.commit()
        return cur.lastrowid

    def amend_eval_contract(self, contract_id: int, **fields) -> None:
        r = self.op.db.execute(
            "SELECT locked FROM eval_contracts WHERE id=?",
            (contract_id,)).fetchone()
        if r["locked"]:
            raise PermissionError(
                f"eval contract {contract_id} is locked")
        allowed = {"capability", "primary_metric", "secondary",
                   "regression_set", "budget"}
        for k, v in fields.items():
            if k not in allowed:
                raise ValueError(f"cannot amend {k}")
            self.op.db.execute(
                f"UPDATE eval_contracts SET {k}=? WHERE id=?",
                (json.dumps(v) if isinstance(v, list) else v,
                 contract_id))
        self.op.db.commit()

    # ---------- 7-8. capability delta + collateral damage ----------

    def report_delta(self, candidate_id: int, deltas: dict,
                     collateral: dict, notes: str = "") -> dict:
        """deltas: {capability: change} on the target capabilities.
        collateral: {capability: change} measured on everything else —
        a +12% target win that costs -8% memory is NOT a clean win.
        Decision rule is mechanical, not vibes."""
        primary_gain = max(deltas.values(), default=0.0)
        regression = any(v < 0 for v in collateral.values())
        if regression:
            decision = "mixed" if primary_gain > 0 else "reject"
        elif primary_gain > 0:
            decision = "success"
        elif any(v > 0 for v in deltas.values()):
            decision = "inconclusive"
        else:
            decision = "reject"
        self.op.db.execute(
            "INSERT INTO delta_reports(candidate_id,deltas,collateral,"
            "decision,notes,created_at) VALUES(?,?,?,?,?,?)",
            (candidate_id, json.dumps(deltas), json.dumps(collateral),
             decision, notes, time.time()))
        status = {"success": "evaluated", "mixed": "evaluated",
                  "inconclusive": "evaluated",
                  "reject": "rejected"}[decision]
        self.op.db.execute(
            "UPDATE improvement_candidates SET status=? WHERE id=?",
            (status, candidate_id))
        self.op.db.commit()
        return {"decision": decision, "primary_gain": primary_gain,
                "regression": regression}

    # ---------- 11-14. do-nothing + staged deployment ----------

    def decide(self, candidate_id: int) -> str:
        """Evidence -> action: reject/inconclusive(gather)/success ->
        CANARY, never straight to promoted. No meaningful gain IS a
        decision — 'no_change' keeps the system stable."""
        r = self.op.db.execute(
            "SELECT decision FROM delta_reports WHERE candidate_id=? "
            "ORDER BY id DESC LIMIT 1", (candidate_id,)).fetchone()
        if r is None:
            return "insufficient_evidence"
        if r["decision"] == "success":
            self.op.db.execute(
                "UPDATE improvement_candidates SET status='canary' "
                "WHERE id=?", (candidate_id,))
            self.op.db.commit()
            return "canary"
        return r["decision"]          # reject | mixed | inconclusive

    def promote(self, candidate_id: int) -> None:
        """Only a canary may promote — no skipping shadow stage."""
        r = self.op.db.execute(
            "SELECT status FROM improvement_candidates WHERE id=?",
            (candidate_id,)).fetchone()
        if r["status"] != "canary":
            raise PermissionError(
                f"candidate {candidate_id} is {r['status']}, "
                f"must pass through canary first")
        self.op.db.execute(
            "UPDATE improvement_candidates SET status='promoted' "
            "WHERE id=?", (candidate_id,))
        self.op.db.commit()

    def rollback(self, candidate_id: int, reason: str = "") -> None:
        self.op.db.execute(
            "UPDATE improvement_candidates SET status='rolled_back' "
            "WHERE id=?", (candidate_id,))
        self.op.db.commit()

    # ---------- 9-12. research debt + meta-improvement ----------

    def research_debt(self) -> dict:
        """Unresolved uncertainty the system is carrying — counts,
        not vibes. Tables owned by other layers (research engine)
        are counted when present, absent otherwise."""
        tables = {r["name"] for r in self.op.db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        def n(q):
            try:
                return self.op.db.execute(q).fetchone()["n"]
            except Exception:
                return 0
        return {"hypotheses_total": n(
                    "SELECT COUNT(*) AS n FROM hypotheses"),
                "unverified_reports": n(
                    "SELECT COUNT(*) AS n FROM reports WHERE "
                    "status='draft'"),
                "open_gaps": n(
                    "SELECT COUNT(*) AS n FROM capability_gaps WHERE "
                    "status='open'"),
                "unresolved_attacks": n(
                    "SELECT COUNT(*) AS n FROM attacks WHERE "
                    "status='unresolved'")}

    def improvement_policy(self) -> dict:
        """Meta-improvement: which kinds of candidates promote vs
        reject — the seed for improving the improvement process."""
        rows = self.op.db.execute(
            "SELECT status,risk,cost FROM improvement_candidates"
            ).fetchall()
        out = {"promoted": 0, "rejected": 0, "rolled_back": 0,
               "total": len(rows),
               "mean_risk_of_rejected": None}
        risks = [r["risk"] for r in rows if r["status"] == "rejected"]
        for r in rows:
            if r["status"] in out:
                out[r["status"]] += 1
        if risks:
            out["mean_risk_of_rejected"] = sum(risks) / len(risks)
        return out
