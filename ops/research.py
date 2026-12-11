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
import hashlib
import math
import time

RESEARCH_SCHEMA = """
CREATE TABLE IF NOT EXISTS research_contracts(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
  question TEXT NOT NULL, decision TEXT NOT NULL,
  scope TEXT DEFAULT '', falsifiers TEXT DEFAULT '',
  allowed_sources TEXT DEFAULT '', stop_rule TEXT DEFAULT '',
  budget_cap REAL DEFAULT 0, status TEXT DEFAULT 'open',
  task_id INTEGER, parent_id INTEGER,
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS hypotheses(
  id INTEGER PRIMARY KEY, contract_id INTEGER NOT NULL,
  statement TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS claim_links(
  id INTEGER PRIMARY KEY, hypothesis_id INTEGER NOT NULL,
  report_id INTEGER NOT NULL, direction TEXT NOT NULL,
  tier TEXT DEFAULT 'empirical', created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS attacks(
  id INTEGER PRIMARY KEY, hypothesis_id INTEGER NOT NULL,
  attack_type TEXT NOT NULL, description TEXT DEFAULT '',
  status TEXT DEFAULT 'unresolved', created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS boundary_conditions(
  id INTEGER PRIMARY KEY, hypothesis_id INTEGER NOT NULL,
  works_when TEXT DEFAULT '', fails_under TEXT DEFAULT '',
  limitations TEXT DEFAULT '', created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS replications(
  id INTEGER PRIMARY KEY, hypothesis_id INTEGER NOT NULL,
  level INTEGER NOT NULL, method TEXT DEFAULT '',
  dataset TEXT DEFAULT '', outcome TEXT NOT NULL,
  independent INTEGER DEFAULT 0, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS deliverables(
  id INTEGER PRIMARY KEY, contract_id INTEGER NOT NULL,
  content TEXT NOT NULL, snapshot TEXT NOT NULL,
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS research_decisions(
  id INTEGER PRIMARY KEY, contract_id INTEGER NOT NULL,
  hypothesis_id INTEGER, est_priority REAL,
  rationale TEXT, outcome TEXT, created_at REAL NOT NULL);
"""


class ResearchEngine:
    def __init__(self, op, venture_id: int,
                 principal_id: str | None = None):
        self.op, self.vid = op, venture_id
        self.principal_id = principal_id
        op.db.executescript(RESEARCH_SCHEMA)
        from .composition_schema import ensure_attack_schema
        ensure_attack_schema(op)
        # migrations for contracts/hypotheses created before the
        # research-OS extension
        for table, col, ddl in (
                ("research_contracts", "parent_id",
                 "ALTER TABLE research_contracts ADD COLUMN "
                 "parent_id INTEGER"),
                ("claim_links", "tier",
                 "ALTER TABLE claim_links ADD COLUMN tier TEXT "
                 "DEFAULT 'empirical'")):
            cols = {r["name"] for r in op.db.execute(
                f"PRAGMA table_info({table})")}
            if col not in cols:
                op.db.execute(ddl)
        op.db.commit()

    def _authorize_read(self) -> None:
        self.op.require_tenant_read(
            self.vid, self.principal_id, 'research')

    def _authorize_write(self, action: str = 'research:write',
                         needed: int = 1) -> None:
        self.op.require_tenant_access(
            self.vid, self.principal_id, action, needed)

    # ---------- A. research contract ----------

    def research_web(self, contract_id: int, **options) -> dict:
        """Retrieve public sources into this contract via the tool gateway.

        Requires tool:public_web permission; sources remain draft reports.
        See docs/PUBLIC_RESEARCH.md for limits and free search providers.
        """
        self._authorize_write()
        self._owned_contract(contract_id)
        from .web_research import run_research
        return run_research(self,contract_id,**options)

    def web_brief(self, contract_id: int, run_id: int | None = None):
        self._owned_contract(contract_id)
        from .web_research import web_brief
        return web_brief(self,contract_id,run_id)

    def observer(self):
        """Public target observation, design dossiers and untested inversions."""
        from .research_observer import ResearchObserver
        return ResearchObserver(self)

    def open_contract(self, question: str, decision: str, scope: str = "",
                      falsifiers: str = "", allowed_sources: str = "",
                      budget_cap: float = 0.0, stop_rule: str = "",
                      parent_id: int | None = None) -> int:
        """The contract comes first: what decision this informs, what
        would falsify the hypotheses, what may be spent, when to stop."""
        if not isinstance(question, str) or not question.strip():
            raise ValueError('research contract question must be non-empty text')
        if not isinstance(decision, str) or not decision.strip():
            raise ValueError('research contract decision must be non-empty text')
        self._authorize_write()
        tid = self.op.spawn_task(
            self.vid, "research",
            payload={"question": question, "stop_rule": stop_rule},
            budget_cap=budget_cap,
            parent_id=self._task_of(parent_id) if parent_id else None,
            actor=self.principal_id)
        cur = self.op.db.execute(
            "INSERT INTO research_contracts(venture_id,question,"
            "decision,scope,falsifiers,allowed_sources,stop_rule,"
            "budget_cap,task_id,parent_id,created_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (self.vid, question, decision, scope, falsifiers,
             allowed_sources, stop_rule, budget_cap, tid, parent_id,
             time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def _task_of(self, contract_id: int) -> int | None:
        return self._owned_contract(contract_id)['task_id']

    def _owned_contract(self, contract_id):
        self._authorize_read()
        r = self.op.db.execute(
            'SELECT * FROM research_contracts WHERE id=? AND venture_id=?',
            (contract_id,self.vid)).fetchone()
        if not r:
            raise PermissionError('unknown or foreign research contract')
        return r

    # ---------- C. hypothesis board + claim-evidence graph ----------

    def add_hypothesis(self, contract_id: int, statement: str) -> int:
        self._authorize_write()
        self._owned_contract(contract_id)
        cur = self.op.db.execute(
            "INSERT INTO hypotheses(contract_id,statement,created_at)"
            " VALUES(?,?,?)", (contract_id, statement, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    # evidence hierarchy — not all proof is equal; derived from the
    # report's provenance, overridable on the link
    EVIDENCE_TIER = {
        "inferred": "theoretical", "proxy": "theoretical",
        "missing": "theoretical",
        "simulated": "simulation", "counterfactual": "simulation",
        "reported_by_source": "empirical",
        "observed": "controlled",
    }
    TIER_RANK = {"theoretical": 0, "simulation": 1, "empirical": 2,
                 "controlled": 3, "replicated": 4, "ood": 5,
                 "real_world": 6}

    # the falsification checklist — every serious hypothesis gets
    # attacked on all of these before it may be trusted
    ATTACK_TYPES = (
        "alternative_explanation", "confounder", "measurement_artifact",
        "dataset_leakage", "selection_bias", "implementation_artifact",
        "statistical_coincidence", "regime_dependence",
        "adversarial_counterexample", "replication_failure")

    def unchallenged_hypotheses(self, contract_id: int) -> list[int]:
        """Adversary coverage: hypotheses that were never REALLY
        challenged — zero attacks at all, or every attack still
        'unresolved'. The untested ones are the dangerous ones."""
        self._owned_contract(contract_id)
        out = []
        for h in self.op.db.execute(
                "SELECT id FROM hypotheses WHERE contract_id=?",
                (contract_id,)).fetchall():
            rows = self.op.db.execute(
                "SELECT status FROM attacks WHERE hypothesis_id=?",
                (h["id"],)).fetchall()
            if not rows or all(r["status"] == "unresolved"
                               for r in rows):
                out.append(h["id"])
        return out

    def link_evidence(self, hypothesis_id: int, report_id: int,
                      direction: str, tier: str | None = None) -> int:
        """A claim links to a hypothesis as SUPPORT or OPPOSITION.
        Counterevidence is first-class — hunting it is the job.
        Tier comes from provenance unless explicitly set."""
        self._authorize_write()
        if direction not in ("supports", "opposes"):
            raise ValueError("direction must be supports|opposes")
        self._owned_hypothesis(hypothesis_id)
        report = self.op.db.execute('SELECT venture_id FROM reports WHERE id=?',(report_id,)).fetchone()
        if not report or report['venture_id'] != self.vid:
            raise PermissionError('unknown or foreign evidence report')
        if tier is None:
            prov = self.op.db.execute(
                "SELECT provenance FROM reports WHERE id=?",
                (report_id,)).fetchone()["provenance"]
            tier = self.EVIDENCE_TIER.get(prov, "empirical")
        if tier not in self.TIER_RANK:
            raise ValueError(f"tier must be one of {list(self.TIER_RANK)}")
        existing = self.op.db.execute(
            "SELECT id,tier FROM claim_links WHERE hypothesis_id=? "
            "AND report_id=? AND direction=?",
            (hypothesis_id, report_id, direction)).fetchone()
        if existing:
            if existing["tier"] != tier:
                raise ValueError(
                    "claim link already exists with a different evidence "
                    "tier; correct the edge instead of duplicating it")
            return existing["id"]
        opposite = "opposes" if direction == "supports" else "supports"
        if self.op.db.execute(
                "SELECT 1 FROM claim_links WHERE hypothesis_id=? "
                "AND report_id=? AND direction=?",
                (hypothesis_id, report_id, opposite)).fetchone():
            raise ValueError(
                "one report cannot both support and oppose the same "
                "hypothesis; record the distinction as separate evidence")
        cur = self.op.db.execute(
            "INSERT INTO claim_links(hypothesis_id,report_id,direction,"
            "tier,created_at) VALUES(?,?,?,?,?)",
            (hypothesis_id, report_id, direction, tier, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def _linked(self, hypothesis_id: int, direction: str) -> list:
        self._owned_hypothesis(hypothesis_id)
        return self.op.db.execute(
            "SELECT DISTINCT r.id,r.status,c.tier FROM claim_links c JOIN reports r ON "
            "c.report_id=r.id WHERE c.hypothesis_id=? AND c.direction=?",
            (hypothesis_id, direction)).fetchall()

    # tiers that can move a hypothesis to a confirmed status -
    # theoretical/simulated links inform the board but cannot
    # confirm or refute a claim about the world
    CONFIRMING_TIERS = {"empirical", "controlled", "replicated",
                      "ood", "real_world"}

    def _owned_hypothesis(self, hypothesis_id):
        self._authorize_read()
        row = self.op.db.execute('SELECT c.venture_id FROM hypotheses h JOIN research_contracts c ON c.id=h.contract_id WHERE h.id=?',
                                 (hypothesis_id,)).fetchone()
        if not row or row['venture_id'] != self.vid:
            raise PermissionError('unknown or foreign research hypothesis')

    def _owned_attack(self, attack_id: int):
        self._authorize_read()
        row = self.op.db.execute(
            'SELECT a.* FROM attacks a JOIN hypotheses h ON '
            'h.id=a.hypothesis_id JOIN research_contracts c ON '
            'c.id=h.contract_id WHERE a.id=? AND c.venture_id=?',
            (attack_id, self.vid)).fetchone()
        if row is None:
            raise PermissionError('unknown or foreign research attack')
        return row

    def _owned_decision(self, decision_id: int):
        self._authorize_read()
        row = self.op.db.execute(
            'SELECT d.* FROM research_decisions d JOIN research_contracts c '
            'ON c.id=d.contract_id WHERE d.id=? AND c.venture_id=?',
            (decision_id, self.vid)).fetchone()
        if row is None:
            raise PermissionError('unknown or foreign research decision')
        return row

    def record_source_origin(self, source_id, original_source, reviewer, notes):
        self._authorize_write()
        from .web_research import record_source_origin
        return record_source_origin(self,source_id,original_source,reviewer,notes)

    def evaluate_hypothesis(self, hypothesis_id: int) -> str:
        """Status from VERIFIED evidence at an empirical tier or
        higher — drafts don't count, and a committed inference,
        proxy or simulation still cannot confirm a real-world claim."""
        from .evidence_guard import report_snapshot
        def current(link):
            try:
                report_snapshot(
                    self.op, link['id'], self.vid,
                    principal_id=self.principal_id)
                return True
            except PermissionError:
                return False
        good = ("verified", "committed")
        sup = [l for l in self._linked(hypothesis_id, "supports")
               if l["status"] in good
               and l["tier"] in self.CONFIRMING_TIERS and current(l)]
        opp = [l for l in self._linked(hypothesis_id, "opposes")
               if l["status"] in good
               and l["tier"] in self.CONFIRMING_TIERS and current(l)]
        if sup and opp:
            return "contested"
        if sup:
            return "supported"
        if opp:
            return "refuted"
        return "unresolved"

    def board(self, contract_id: int) -> list[dict]:
        self._owned_contract(contract_id)
        return [{"id": h["id"], "statement": h["statement"],
                 "status": self.evaluate_hypothesis(h["id"]),
                 "supports": len(self._linked(h["id"], "supports")),
                 "opposes": len(self._linked(h["id"], "opposes"))}
                for h in self.op.db.execute(
                    "SELECT * FROM hypotheses WHERE contract_id=?",
                    (contract_id,))]

    # ---------- 5. falsification attacks ----------

    def generate_attacks(self, hypothesis_id: int) -> int:
        """Spawn the standard adversarial checklist — the engine must
        try to KILL the hypothesis, not confirm it. Returns attack ids."""
        self._authorize_write()
        self._owned_hypothesis(hypothesis_id)
        ids = []
        for t in self.ATTACK_TYPES:
            existing = self.op.db.execute(
                "SELECT id FROM attacks WHERE hypothesis_id=? "
                "AND attack_type=? AND status='unresolved' "
                "ORDER BY id LIMIT 1", (hypothesis_id, t)).fetchone()
            if existing:
                ids.append(existing["id"])
                continue
            cur = self.op.db.execute(
                "INSERT INTO attacks(hypothesis_id,attack_type,"
                "created_at) VALUES(?,?,?)",
                (hypothesis_id, t, time.time()))
            ids.append(cur.lastrowid)
        self.op.db.commit()
        return ids

    def resolve_attack(self, attack_id: int, status: str,
                       description: str = "") -> None:
        """survived | killed | unresolved — evidence decides, and a
        killed attack marks the hypothesis's weakness permanently."""
        self._authorize_write()
        self._owned_attack(attack_id)
        if status not in ("survived", "killed", "unresolved"):
            raise ValueError("status must be survived|killed|unresolved")
        changed = self.op.db.execute(
            "UPDATE attacks SET status=?,description=? WHERE id=? "
            "AND status!='killed' AND status!=?",
            (status, description, attack_id, status))
        self.op.db.commit()
        if changed.rowcount != 1:
            raise PermissionError(
                f"attack {attack_id} cannot move to {status}")

    def attack_board(self, hypothesis_id: int) -> list[dict]:
        self._owned_hypothesis(hypothesis_id)
        return [dict(r) for r in self.op.db.execute(
            "SELECT attack_type,status,description FROM attacks "
            "WHERE hypothesis_id=?", (hypothesis_id,))]

    # ---------- 8/10. replication ladder ----------

    def record_replication(self, hypothesis_id: int, level: int,
                           outcome: str, method: str = "",
                           dataset: str = "",
                           independent: bool = False) -> int:
        """Level 0-8 on the replication ladder; independent=1 means a
        DIFFERENT implementation/dataset — same-backbone reruns don't
        count as independent evidence."""
        self._authorize_write()
        self._owned_hypothesis(hypothesis_id)
        if isinstance(level, bool) or not isinstance(level, int) \
                or not 0 <= level <= 8:
            raise ValueError("replication level must be an integer 0-8")
        if outcome not in ("replicated", "failed", "partial"):
            raise ValueError("outcome must be replicated|failed|partial")
        cur = self.op.db.execute(
            "INSERT INTO replications(hypothesis_id,level,method,"
            "dataset,outcome,independent,created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (hypothesis_id, level, method, dataset, outcome,
             int(independent), time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def replication_level(self, hypothesis_id: int) -> dict:
        self._owned_hypothesis(hypothesis_id)
        rows = self.op.db.execute(
            "SELECT level,outcome,independent FROM replications "
            "WHERE hypothesis_id=?", (hypothesis_id,)).fetchall()
        ok = [r["level"] for r in rows if r["outcome"] == "replicated"]
        indep = [r["level"] for r in rows
                 if r["outcome"] == "replicated" and r["independent"]]
        return {"max_level": max(ok) if ok else -1,
                "max_independent": max(indep) if indep else -1,
                "attempts": len(rows),
                "successes": len(ok)}

    # ---------- 15. boundary conditions ----------

    def set_boundary(self, hypothesis_id: int, works_when: str = "",
                     fails_under: str = "", limitations: str = "") -> int:
        """A validated claim should say WHERE it works, not just that
        it works — X under A,B,C; stops under D; harmful under E."""
        self._authorize_write()
        self._owned_hypothesis(hypothesis_id)
        cur = self.op.db.execute(
            "INSERT INTO boundary_conditions(hypothesis_id,works_when,"
            "fails_under,limitations,created_at) VALUES(?,?,?,?,?)",
            (hypothesis_id, works_when, fails_under, limitations,
             time.time()))
        self.op.db.commit()
        return cur.lastrowid

    # ---------- 12. confidence profile ----------

    def confidence_profile(self, hypothesis_id: int) -> dict:
        """Not TRUE/FALSE — a profile: how much evidence, at what tier,
        how many independent replications, what attacks survived."""
        self._authorize_read()
        self._owned_hypothesis(hypothesis_id)
        links = self.op.db.execute(
            "SELECT DISTINCT c.direction,c.tier,r.id,r.status,r.provenance FROM claim_links c "
            "JOIN reports r ON c.report_id=r.id WHERE "
            "c.hypothesis_id=?", (hypothesis_id,)).fetchall()
        from .evidence_guard import report_snapshot
        verified=[]
        for link in links:
            try:
                report_snapshot(
                    self.op, link['id'], self.vid,
                    empirical_only=False,
                    principal_id=self.principal_id)
            except PermissionError: continue
            item=dict(link)
            if item['provenance'] not in ('observed','reported_by_source'):
                item['tier']=self.EVIDENCE_TIER.get(item['provenance'],'theoretical')
            verified.append(item)
        tiers = {}
        for l in verified:
            tiers[l["tier"]] = tiers.get(l["tier"], 0) + 1
        rep = self.replication_level(hypothesis_id)
        attacks = self.attack_board(hypothesis_id)
        survived = sum(1 for a in attacks if a["status"] == "survived")
        killed = sum(1 for a in attacks if a["status"] == "killed")
        max_tier = max((self.TIER_RANK[t] for t in tiers), default=-1)

        score = (max_tier >= 3) + (rep["max_independent"] >= 2) + \
            (survived >= len(self.ATTACK_TYPES) // 2) + (killed == 0)
        confidence = ("high" if score >= 3 else
                      "medium" if score >= 2 else
                      "low" if verified else "unestablished")
        return {"evidence_by_tier": tiers,
                "verified_links": len(verified),
                "replication": rep,
                "attacks": {"survived": survived, "killed": killed,
                            "open": len(attacks) - survived - killed},
                "confidence": confidence,
                "confidence_basis": 'heuristic coverage of reviewed records; repetition, citations and worker agreement do not establish truth'}

    # ---------- 1. uncertainty map ----------

    def uncertainty_map(self, contract_id: int,
                        consequence: dict | None = None) -> dict:
        """The research starts HERE — what do we believe, how certain,
        and where is the largest consequential gap. consequence:
        {hypothesis_id: 0..1} is the operator's stakes estimate."""
        consequence = consequence or {}
        for hid, stakes in consequence.items():
            if (isinstance(stakes, bool)
                    or not isinstance(stakes, (int, float))
                    or not math.isfinite(stakes)
                    or not 0 <= stakes <= 1):
                raise ValueError(
                    f"consequence for hypothesis {hid} must be in [0,1]")
        out = {"known_high": [], "known_low": [],
               "unknown_high_consequence": [],
               "unknown_low_consequence": [],
               "contradictory": [], "unestablished": []}
        for h in self.board(contract_id):
            prof = self.confidence_profile(h["id"])
            stakes = consequence.get(h["id"], 0.5)
            entry = {"id": h["id"], "statement": h["statement"],
                     "confidence": prof["confidence"]}
            if h["status"] == "contested":
                out["contradictory"].append(entry)
            elif h["status"] in ("supported", "refuted"):
                out["known_high" if prof["confidence"] == "high"
                    else "known_low"].append(entry)
            elif stakes >= 0.5:
                out["unknown_high_consequence"].append(entry)
            else:
                out["unknown_low_consequence"].append(entry)
        return out

    # ---------- 14. contradictions as research objects ----------

    def spawn_contradiction_questions(self, contract_id: int) -> list:
        """A contested hypothesis is not averaged away — it becomes a
        child research contract: WHY do the results disagree?"""
        children = []
        for h in self.board(contract_id):
            if h["status"] != "contested":
                continue
            links = self.op.db.execute(
                "SELECT direction,tier,report_id FROM claim_links "
                "WHERE hypothesis_id=?", (h["id"],)).fetchall()
            both = {l["direction"] for l in links}
            if len(both) < 2:
                continue
            question = f"why does evidence disagree on: {h['statement']}"
            existing = self.op.db.execute(
                "SELECT id FROM research_contracts WHERE parent_id=? "
                "AND question=? ORDER BY id LIMIT 1",
                (contract_id, question)).fetchone()
            cid = (existing["id"] if existing else self.open_contract(
                question,
                decision="resolve the contradiction",
                falsifiers="one side's evidence is unreliable",
                parent_id=contract_id))
            children.append({"hypothesis_id": h["id"],
                             "child_contract": cid,
                             "reused_existing": existing is not None})
        return children

    # ---------- staleness cascade ----------

    def invalidate(self, report_id: int) -> list[int]:
        """A premise report was rejected/superseded. Every hypothesis
        it fed must be re-evaluated — dependents go stale, they do
        NOT keep their old status. Returns affected hypothesis ids."""
        self._authorize_write('research:correct', 1)
        if not self.op.db.execute('SELECT 1 FROM reports WHERE id=? AND venture_id=?', (report_id,self.vid)).fetchone():
            raise PermissionError('unknown or foreign report')
        rows = self.op.db.execute(
            "SELECT DISTINCT hypothesis_id FROM claim_links "
            "WHERE report_id=?", (report_id,)).fetchall()
        affected = [r["hypothesis_id"] for r in rows]
        for did, in self.op.db.execute(
                "SELECT d.id FROM deliverables d JOIN research_contracts c "
                "ON c.id=d.contract_id WHERE c.venture_id=?", (self.vid,)):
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
        for name, value in (("decision_importance", decision_importance),
                            ("change_likelihood", change_likelihood),
                            ("cost", cost)):
            if (isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)):
                raise ValueError(f"{name} must be finite")
        if decision_importance < 0 or change_likelihood < 0 or cost < 0:
            raise ValueError("priority inputs must be nonnegative")
        return decision_importance * change_likelihood / max(cost, 1e-9)

    # status-derived change likelihood (explicit [EST] defaults):
    # unresolved hypotheses are where new evidence is most likely to
    # change the picture; contested ones less so; everything else is
    # already settled — matches the E4 info-per-cost principle
    _CHANGE_LIK = {"unresolved": 0.7, "contested": 0.4}

    def next_investigations(self, contract_id: int,
                            estimates: dict | None = None,
                            voi_fn=None) -> list[dict]:
        """Rank hypotheses by expected information-per-cost.
        estimates: {hypothesis_id: (importance, change_lik, cost)};
        missing values default to status-derived [EST] numbers.
        voi_fn(hypothesis_dict) -> score overrides the formula for
        callers that have a real VoI model (the E4 chooser's shape)."""
        self._authorize_write()
        self._owned_contract(contract_id)
        estimates = estimates or {}
        out = []
        for h in self.board(contract_id):
            if h["status"] in ("supported", "refuted"):
                continue
            i, c, k = estimates.get(
                h["id"], (0.5, self._CHANGE_LIK.get(h["status"], 0.5),
                          1.0))
            score = (voi_fn(h) if voi_fn else
                     self.priority(i, c, k))
            out.append({**h, "est_priority": score})
        ranked = sorted(out, key=lambda x: -x["est_priority"])
        for h in ranked:
            self.op.db.execute(
                "INSERT INTO research_decisions(contract_id,"
                "hypothesis_id,est_priority,rationale,created_at)"
                " VALUES(?,?,?,?,?)",
                (contract_id, h["id"], h["est_priority"],
                 f"status={h['status']}", time.time()))
        self.op.db.commit()
        return ranked

    # ---------- §17. policy instrumentation ----------

    def record_decision_outcome(self, decision_id: int,
                                outcome: str) -> None:
        """After an investigation completes, record what the
        prioritization actually yielded — the training data for
        evaluating the research policy itself."""
        self._authorize_write()
        self._owned_decision(decision_id)
        if outcome not in ("yielded_knowledge", "dead_end",
                           "inconclusive", "contradiction"):
            raise ValueError("outcome must be yielded_knowledge|"
                             "dead_end|inconclusive|contradiction")
        self.op.db.execute(
            "UPDATE research_decisions SET outcome=? WHERE id=?",
            (outcome, decision_id))
        self.op.db.commit()

    def evaluate_policy(self, contract_id: int | None = None) -> dict:
        """How good has the research policy been? Fraction of
        prioritized investigations that yielded knowledge, broken
        down by the priority tier that proposed them. Returns rates,
        not verdicts — tiny samples are honest as counts."""
        self._authorize_read()
        if contract_id is not None:
            self._owned_contract(contract_id)
        q = ("SELECT d.est_priority,d.outcome FROM research_decisions d "
             "JOIN research_contracts c ON c.id=d.contract_id "
             "WHERE c.venture_id=?")
        args = [self.vid]
        if contract_id is not None:
            q += " AND d.contract_id=?"
            args.append(contract_id)
        rows = self.op.db.execute(q, args).fetchall()
        done = [r for r in rows if r["outcome"]]
        buckets = {"high": [], "mid": [], "low": []}
        for r in done:
            b = ("high" if r["est_priority"] >= 0.4 else
                 "mid" if r["est_priority"] >= 0.1 else "low")
            buckets[b].append(r["outcome"])
        def rate(b):
            n = len(buckets[b])
            return (sum(1 for o in buckets[b]
                        if o == "yielded_knowledge") / n if n else None)
        return {"decisions": len(rows), "resolved": len(done),
                "yield_rate_high": rate("high"),
                "yield_rate_mid": rate("mid"),
                "yield_rate_low": rate("low"),
                "counts": {k: len(v) for k, v in buckets.items()}}

    # ---------- 4. structured deliverable ----------

    def _dependency_digest(self, contract_id):
        """Version this contract's evidence, not merely its coarse verdicts.

        Store only a digest; do not create another copy of source excerpts.
        Unrelated contracts do not invalidate this one.
        """
        context = dict(contract=dict(self._owned_contract(contract_id)),
                       hypotheses=self.board(contract_id), reports=[],
                       links=[dict(r) for r in self.op.db.execute(
                           'SELECT c.* FROM claim_links c JOIN hypotheses h ON h.id=c.hypothesis_id WHERE h.contract_id=? ORDER BY c.id',
                           (contract_id,))])
        for rid in sorted({r['report_id'] for r in context['links']}):
            row = self.op.db.execute('SELECT * FROM reports WHERE id=? AND venture_id=?', (rid,self.vid)).fetchone()
            record = dict(report=dict(row) if row else None, artifacts=[], review=None)
            if row:
                for aid in json.loads(row['evidence']):
                    artifact = self.op.db.execute('SELECT * FROM artifacts WHERE id=? AND venture_id=?', (aid,self.vid)).fetchone()
                    record['artifacts'].append(dict(artifact) if artifact else None)
                review = self.op.db.execute('SELECT * FROM verifications WHERE report_id=? ORDER BY id DESC LIMIT 1', (rid,)).fetchone()
                record['review'] = dict(review) if review else None
            context['reports'].append(record)
        for table in ('attacks', 'boundary_conditions', 'replications'):
            context[table] = [dict(r) for r in self.op.db.execute(
                f'SELECT t.* FROM {table} t JOIN hypotheses h ON h.id=t.hypothesis_id WHERE h.contract_id=? ORDER BY t.id',
                (contract_id,))]
        context['external_research'] = self.web_brief(contract_id)
        return hashlib.sha256(json.dumps(context,sort_keys=True,allow_nan=False).encode()).hexdigest()

    def synthesize(self, contract_id: int) -> dict:
        """Build the deliverable from the pool + board — sections are
        mandatory even when empty. 'Cannot determine' is a success."""
        self._authorize_write('research:export', 1)
        before = self._dependency_digest(contract_id)
        c = self._owned_contract(contract_id)
        board = self.board(contract_id)
        linked_ids = {r['report_id'] for r in self.op.db.execute(
            'SELECT DISTINCT c.report_id FROM claim_links c JOIN hypotheses h ON h.id=c.hypothesis_id WHERE h.contract_id=?',
            (contract_id,))}
        tenant_layer = self.op.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND "
            "name='tenant_venture_ownership'").fetchone()
        bundle = (self.op.evidence_bundle(
            self.vid, principal_id=self.principal_id)
            if tenant_layer else self.op.evidence_bundle(self.vid))
        findings = [f for f in bundle if f['report_id'] in linked_ids]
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
                f for f in findings if f["verification"] == "supported" and f['provenance'] in ('observed','reported_by_source')],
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
            "external_research": self.web_brief(contract_id),
        }
        if self._dependency_digest(contract_id) != before:
            raise PermissionError('evidence changed during synthesis; rebuild from the current sources')
        snapshot = {"hypotheses": board, "dependency_digest": before}
        self.op.db.execute(
            "INSERT INTO deliverables(contract_id,content,snapshot,"
            "created_at) VALUES(?,?,?,?)",
            (contract_id, json.dumps(content),
             json.dumps(snapshot), time.time()))
        self.op.db.commit()
        return content

    def is_stale(self, deliverable_id: int) -> bool:
        """Any changed evidence/contract/source version requires a new brief.

        Legacy verdict-only snapshots cannot establish current evidence.
        """
        self._authorize_read()
        row = self.op.db.execute(
            "SELECT d.contract_id,d.snapshot,d.content FROM deliverables d "
            "JOIN research_contracts c ON c.id=d.contract_id "
            "WHERE d.id=? AND c.venture_id=?",
            (deliverable_id, self.vid)).fetchone()
        if row is None: raise PermissionError('unknown deliverable')
        self._owned_contract(row['contract_id'])
        if json.loads(row['content']).get('stale'):
            return True
        snap = json.loads(row["snapshot"])
        return snap.get('dependency_digest') != self._dependency_digest(row['contract_id'])
