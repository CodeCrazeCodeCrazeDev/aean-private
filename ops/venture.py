"""Venture domain layer on the operator kernel — the founder
workspace. The kernel stays task-agnostic (AgentOS); these tables are
where entrepreneur WORK happens:

contacts    — consented people, never scraped
offers      — falsifiable value props with predicted metric + deadline
experiments — preregistered: hypothesis, action, cost cap, stop rule
outcomes    — realized results with observed_at, linked to predictions
cash_ledger — every real spend/earn; balances reconcile to reality

record_outcome() files an OBSERVED report into the evidence pool —
it passes through the same external-verifier gate as any claim. The
operator's keyboard is a source; it is not exempt from verification.
"""
from __future__ import annotations

import json
import time

VENTURE_SCHEMA = """
CREATE TABLE IF NOT EXISTS contacts(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL, name TEXT,
  channel TEXT, consent_source TEXT, status TEXT DEFAULT 'prospect',
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS offers(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL, statement TEXT,
  predicted_metric REAL, deadline REAL, status TEXT DEFAULT 'draft',
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS experiments(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL, offer_id INTEGER,
  task_id INTEGER, hypothesis TEXT NOT NULL, action TEXT NOT NULL,
  cost_cap REAL DEFAULT 0, baseline REAL, stop_rule TEXT,
  status TEXT DEFAULT 'preregistered', created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS outcomes(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
  experiment_id INTEGER, metric TEXT NOT NULL, value REAL NOT NULL,
  observed_at REAL NOT NULL, source TEXT, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS cash_ledger(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
  amount REAL NOT NULL, reason TEXT, experiment_id INTEGER,
  recorded_by TEXT NOT NULL, created_at REAL NOT NULL);
"""


class Venture:
    def __init__(self, op, venture_id: int):
        self.op, self.vid = op, venture_id
        op.db.executescript(VENTURE_SCHEMA)
        op.db.commit()

    # ---------- contacts / offers / experiments ----------

    def add_contact(self, name: str, channel: str,
                    consent_source: str) -> int:
        cur = self.op.db.execute(
            "INSERT INTO contacts(venture_id,name,channel,"
            "consent_source,created_at) VALUES(?,?,?,?,?)",
            (self.vid, name, channel, consent_source, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def add_offer(self, statement: str, predicted_metric: float,
                  deadline: float) -> int:
        cur = self.op.db.execute(
            "INSERT INTO offers(venture_id,statement,predicted_metric,"
            "deadline,created_at) VALUES(?,?,?,?,?)",
            (self.vid, statement, predicted_metric, deadline,
             time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def open_experiment(self, hypothesis: str, action: str,
                        cost_cap: float = 0.0, baseline: float = None,
                        stop_rule: str = "",
                        offer_id: int | None = None) -> int:
        """Preregister an experiment AND its task in one step — the
        task carries the hypothesis so the audit trail links them."""
        tid = self.op.spawn_task(
            self.vid, f"experiment:{action}",
            payload={"hypothesis": hypothesis, "stop_rule": stop_rule},
            budget_cap=cost_cap)
        cur = self.op.db.execute(
            "INSERT INTO experiments(venture_id,offer_id,task_id,"
            "hypothesis,action,cost_cap,baseline,stop_rule,created_at)"
            " VALUES(?,?,?,?,?,?,?,?,?)",
            (self.vid, offer_id, tid, hypothesis, action, cost_cap,
             baseline, stop_rule, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    # ---------- outcomes: the prediction -> realized loop ----------

    def record_outcome(self, experiment_id: int, metric: str,
                       value: float, observed_at: float,
                       source: str, by: str = "operator") -> dict:
        """Log a REAL result and file it as observed evidence. Returns
        the outcome id, the report id, and the delta vs the
        experiment's baseline (None if no baseline was preregistered)."""
        cur = self.op.db.execute(
            "INSERT INTO outcomes(venture_id,experiment_id,metric,"
            "value,observed_at,source,created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (self.vid, experiment_id, metric, value, observed_at,
             source, time.time()))
        oid = cur.lastrowid
        exp = self.op.db.execute(
            "SELECT task_id,baseline,hypothesis FROM experiments "
            "WHERE id=?", (experiment_id,)).fetchone()
        rid = self.op.submit_report(
            self.vid, by,
            f"{metric} = {value} (source: {source})",
            provenance="observed", known_at=observed_at,
            task_id=exp["task_id"] if exp else None)
        self.op.db.commit()
        delta = (value - exp["baseline"]
                 if exp and exp["baseline"] is not None else None)
        return {"outcome_id": oid, "report_id": rid, "delta": delta}

    # ---------- cash ----------

    def cash(self, amount: float, reason: str, by: str,
             experiment_id: int | None = None) -> int:
        cur = self.op.db.execute(
            "INSERT INTO cash_ledger(venture_id,amount,reason,"
            "experiment_id,recorded_by,created_at)"
            " VALUES(?,?,?,?,?,?)",
            (self.vid, amount, reason, experiment_id, by, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def balance(self) -> float:
        r = self.op.db.execute(
            "SELECT COALESCE(SUM(amount),0) AS b FROM cash_ledger "
            "WHERE venture_id=?", (self.vid,)).fetchone()
        return r["b"]

    # ---------- status board ----------

    def board(self) -> dict:
        q = lambda t: [dict(r) for r in self.op.db.execute(
            f"SELECT * FROM {t} WHERE venture_id=?", (self.vid,))]
        return {"contacts": q("contacts"), "offers": q("offers"),
                "experiments": q("experiments"),
                "outcomes": q("outcomes"),
                "cash_balance": self.balance()}
