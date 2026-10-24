"""Research engine — the layer beneath the AI entrepreneur.

Turns an ambiguous question into a contract, maintains a hypothesis
board with competing explanations, links claims to evidence with
DIRECTION (supports/opposes — the graph, not the transcript), cascades
staleness when a premise report is rejected, and produces a structured
deliverable whose honest answer may be "cannot determine yet."

A hypothesis's status is COMPUTED from the pool, never asserted:
- supported   = >=1 verified/committed supporting claim, none opposing
- refuted     = >=1 verified/committed opposing claim, none supporting
- contested   = verified evidence on both sides
- unresolved  = no verified evidence either way — a valid outcome
"""
from __future__ import annotations

import json
import time

RESEARCH_SCHEMA = """
CREATE TABLE IF NOT EXISTS research_contracts(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
  question TEXT NOT NULL, decision TEXT NOT NULL,
  scope TEXT DEFAULT '', falsifiers TEXT DEFAULT '',
  allowed_sources TEXT DEFAULT '', stop_rule TEXT DEFAULT '',
  budget_cap REAL DEFAULT 0, status TEXT DEFAULT 'open',
  task_id INTEGER, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS hypotheses(
  id INTEGER PRIMARY KEY, contract_id INTEGER NOT NULL,
  statement TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS claim_links(
  id INTEGER PRIMARY KEY, hypothesis_id INTEGER NOT NULL,
  report_id INTEGER NOT NULL, direction TEXT NOT NULL,
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS deliverables(
  id INTEGER PRIMARY KEY, contract_id INTEGER NOT NULL,
  content TEXT NOT NULL, snapshot TEXT NOT NULL,
  created_at REAL NOT NULL);
"""


class ResearchEngine:
    def __init__(self, op, venture_id: int):
        self.op, self.vid = op, venture_id
        op.db.executescript(RESEARCH_SCHEMA)
        op.db.commit()

    # ---------- A. research contract ----------

    def open_contract(self, question: str, decision: str, scope: str = "",
                      falsifiers: str = "", allowed_sources: str = "",
                      budget_cap: float = 0.0,
                      stop_rule: str = "") -> int:
        """The contract comes first: what decision this informs, what
        would falsify the hypotheses, what may be spent, when to stop."""
        tid = self.op.spawn_task(
            self.vid, "research",
            payload={"question": question, "stop_rule": stop_rule},
            budget_cap=budget_cap)
        cur = self.op.db.execute(
            "INSERT INTO research_contracts(venture_id,question,"
            "decision,scope,falsifiers,allowed_sources,stop_rule,"
            "budget_cap,task_id,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (self.vid, question, decision, scope, falsifiers,
             allowed_sources, stop_rule, budget_cap, tid, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    # ---------- C. hypothesis board + claim-evidence graph ----------

    def add_hypothesis(self, contract_id: int, statement: str) -> int:
        cur = self.op.db.execute(
            "INSERT INTO hypotheses(contract_id,statement,created_at)"
            " VALUES(?,?,?)", (contract_id, statement, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def link_evidence(self, hypothesis_id: int, report_id: int,
                      direction: str) -> int:
        """A claim links to a hypothesis as SUPPORT or OPPOSITION.
        Counterevidence is first-class — hunting it is the job."""
        if direction not in ("supports", "opposes"):
            raise ValueError("direction must be supports|opposes")
        cur = self.op.db.execute(
            "INSERT INTO claim_links(hypothesis_id,report_id,direction,"
            "created_at) VALUES(?,?,?,?)",
            (hypothesis_id, report_id, direction, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def _linked(self, hypothesis_id: int, direction: str) -> list:
        return self.op.db.execute(
            "SELECT r.status FROM claim_links c JOIN reports r ON "
            "c.report_id=r.id WHERE c.hypothesis_id=? AND c.direction=?",
            (hypothesis_id, direction)).fetchall()

    def evaluate_hypothesis(self, hypothesis_id: int) -> str:
        """Status from VERIFIED evidence only — drafts don't count."""
        good = ("verified", "committed")
        sup = [l for l in self._linked(hypothesis_id, "supports")
               if l["status"] in good]
        opp = [l for l in self._linked(hypothesis_id, "opposes")
               if l["status"] in good]
        if sup and opp:
            return "contested"
        if sup:
            return "supported"
        if opp:
            return "refuted"
        return "unresolved"

    def board(self, contract_id: int) -> list[dict]:
        return [{"id": h["id"], "statement": h["statement"],
                 "status": self.evaluate_hypothesis(h["id"]),
                 "supports": len(self._linked(h["id"], "supports")),
                 "opposes": len(self._linked(h["id"], "opposes"))}
                for h in self.op.db.execute(
                    "SELECT * FROM hypotheses WHERE contract_id=?",
                    (contract_id,))]

    # ---------- staleness cascade ----------

    def invalidate(self, report_id: int) -> list[int]:
        """A premise report was rejected/superseded. Every hypothesis
        it fed must be re-evaluated — dependents go stale, they do
        NOT keep their old status. Returns affected hypothesis ids."""
        rows = self.op.db.execute(
            "SELECT DISTINCT hypothesis_id FROM claim_links "
            "WHERE report_id=?", (report_id,)).fetchall()
        affected = [r["hypothesis_id"] for r in rows]
        for did, in self.op.db.execute(
                "SELECT id FROM deliverables"):
            snap = json.loads(self.op.db.execute(
                "SELECT snapshot FROM deliverables WHERE id=?",
                (did,)).fetchone()["snapshot"])
            if any(h["id"] in affected for h in snap["hypotheses"]):
                self.op.db.execute(
                    "UPDATE deliverables SET content=json_replace("
                    "content,'$.stale',1) WHERE id=?", (did,))
        self.op.db.commit()
        return affected

    # ---------- 3. research prioritization (explicit estimates) ----------

    @staticmethod
    def priority(decision_importance: float, change_likelihood: float,
                 cost: float) -> float:
        """ESTIMATED ranking only — the three inputs are judgments,
        not calibrated probabilities. Order, don't trust, the number."""
        return decision_importance * change_likelihood / max(cost, 1e-9)

    def next_investigations(self, contract_id: int,
                            estimates: dict) -> list[dict]:
        """estimates: {hypothesis_id: (importance, change_lik, cost)}.
        Unresolved and contested hypotheses are the candidates — they
        are where an investigation can still move the decision."""
        out = []
        for h in self.board(contract_id):
            if h["status"] in ("supported", "refuted"):
                continue
            i, c, k = estimates.get(h["id"], (0.5, 0.5, 1.0))
            out.append({**h, "est_priority": self.priority(i, c, k)})
        return sorted(out, key=lambda x: -x["est_priority"])

    # ---------- 4. structured deliverable ----------

    def synthesize(self, contract_id: int) -> dict:
        """Build the deliverable from the pool + board — sections are
        mandatory even when empty. 'Cannot determine' is a success."""
        c = self.op.db.execute(
            "SELECT * FROM research_contracts WHERE id=?",
            (contract_id,)).fetchone()
        board = self.board(contract_id)
        findings = self.op.evidence_bundle(self.vid)
        cost = self.op.db.execute(
            "SELECT COALESCE(SUM(cost_incurred),0) AS c FROM tasks "
            "WHERE venture_id=?", (self.vid,)).fetchone()["c"]

        supported = [h for h in board if h["status"] == "supported"]
        refuted = [h for h in board if h["status"] == "refuted"]
        contested = [h for h in board if h["status"] == "contested"]
        unresolved = [h for h in board if h["status"] == "unresolved"]

        if supported and not (contested or unresolved):
            answer = "evidence supports: " + "; ".join(
                h["statement"] for h in supported)
        elif not supported and not refuted:
            answer = ("CANNOT DETERMINE — no hypothesis has verified "
                      "support; that is a valid research outcome")
        else:
            answer = ("mixed evidence — supported: " +
                      str(len(supported)) + ", refuted: " +
                      str(len(refuted)) + ", unresolved: " +
                      str(len(unresolved)))

        content = {
            "stale": 0,
            "question": c["question"], "decision": c["decision"],
            "answer": answer,
            "supported_findings": [
                f for f in findings if f["verification"] == "supported"],
            "inferences": [f["claim"] for f in findings
                           if f["provenance"] == "inferred"],
            "counterevidence": [h["statement"] for h in
                                contested + refuted],
            "unknowns": [h["statement"] for h in unresolved],
            "what_would_change": [h["statement"] for h in contested],
            "next_investigation": (
                self.next_investigations(contract_id, {})[:1]),
            "cost": cost, "scope": c["scope"],
            "falsifiers": c["falsifiers"],
        }
        snapshot = {"hypotheses": board,
                    "report_statuses": {
                        str(r.id): r.status for r in
                        self.op.read_pool(self.vid)}}
        self.op.db.execute(
            "INSERT INTO deliverables(contract_id,content,snapshot,"
            "created_at) VALUES(?,?,?,?)",
            (contract_id, json.dumps(content),
             json.dumps(snapshot), time.time()))
        self.op.db.commit()
        return content

    def is_stale(self, deliverable_id: int) -> bool:
        """Compare the stored snapshot to live state — a deliverable
        goes stale when any hypothesis re-evaluates differently."""
        row = self.op.db.execute(
            "SELECT contract_id,snapshot FROM deliverables WHERE id=?",
            (deliverable_id,)).fetchone()
        snap = json.loads(row["snapshot"])
        for h in snap["hypotheses"]:
            if self.evaluate_hypothesis(h["id"]) != h["status"]:
                return True
        return False
