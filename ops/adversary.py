"""AIFS — Adversarial Intelligence & Falsification System.

The spec's job statement: not criticism — discover exploitable
weaknesses before reality does. Every subsystem is simultaneously
a producer of intelligence and a target.

What's new over executive.adversarial_review (a single critic) and
hive.referee (independence on submissions):

  - ADVERSARY FEDERATION: typed adversaries with distinct
    objectives — logical / statistical / causal / data / sim /
    risk / cognitive / research. One red team = correlated blind
    spots.
  - VULNERABILITY RECORDS: not 'I think this is weak' but a
    structured vuln: target, failure, trigger, reproduction,
    severity, confidence, root cause, recommended repair
  - T0-T5 GOVERNANCE: severity -> response. T4 quarantines the
    path, T5 emergency-contains. Discovered weakness has a
    governance consequence, not just a log line.
  - HIDDEN ATTACK SETS: train/test separation for adversaries —
    'it passes the attacks we've seen' is not safety. Holdout
    attacks stay hidden until evaluation.
  - CORRELATED CONSENSUS: agents sharing a data source count as
    ONE vote — five models inheriting the same mistake aren't
    five independent confirmations
  - COVERAGE MATRIX: what isn't being tested is first-class
    knowledge — the untested cell is the risk
  - FAULT LOCALIZATION: given per-stage results down the causal
    chain (data->perception->model->decision->execution), find the
    FIRST failing stage — 'trade lost' becomes 'regime classifier
    misidentified the transition'
  - ATTACK THE ATTACKER: adversaries that never find anything and
    domains never attacked get flagged — the adversarial layer is
    itself a target
"""
import json
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS adversaries(
  id INTEGER PRIMARY KEY, name TEXT, attack_class TEXT,
  objective TEXT, runs INTEGER DEFAULT 0, findings INTEGER DEFAULT 0,
  created_at REAL);
CREATE TABLE IF NOT EXISTS attacks(
  id INTEGER PRIMARY KEY, adversary_id INTEGER, target TEXT,
  method TEXT, hidden INTEGER DEFAULT 0, created_at REAL);
CREATE TABLE IF NOT EXISTS vulnerabilities(
  id INTEGER PRIMARY KEY, target TEXT, attack_class TEXT,
  failure TEXT, trigger_desc TEXT, reproduction TEXT,
  severity TEXT, confidence REAL, root_cause TEXT,
  repair TEXT, status TEXT DEFAULT 'open', created_at REAL);
"""

SEVERITY = ["T0", "T1", "T2", "T3", "T4", "T5"]
RESPONSE = {
    "T0": "log", "T1": "backlog", "T2": "repair",
    "T3": "quarantine_capability", "T4": "shutdown_path",
    "T5": "emergency_containment"}
ATTACK_CLASSES = ["logical", "statistical", "causal", "data",
                  "simulation", "risk", "execution", "cognitive",
                  "research", "security", "shift"]
DOMAINS = ["perception", "memory", "world_model", "hypotheses",
           "simulation", "agents", "strategy", "risk",
           "execution", "self_improvement", "goals"]


class AdversarialFabric:
    def __init__(self, op):
        self.op = op
        self._last = 0.0
        op.db.executescript(SCHEMA)
        from .composition_schema import ensure_attack_schema
        ensure_attack_schema(op)
        op.db.commit()
        self._register_federation()

    def _now(self) -> float:
        t = max(time.time(), self._last + 0.001)
        self._last = t
        return t

    def _register_federation(self):
        for cls in ATTACK_CLASSES:
            self.op.db.execute(
                "INSERT INTO adversaries(name,"
                "attack_class,objective,created_at) "
                "SELECT ?,?,?,? WHERE NOT EXISTS "
                "(SELECT 1 FROM adversaries WHERE name=? AND attack_class=?)",
                (f"adv_{cls}", cls, f"break {cls} assumptions",
                 self._now(), f"adv_{cls}", cls))
        self.op.db.commit()

    # ---------------- vulnerability records ----------------
    def report(self, target: str, attack_class: str, failure: str,
               trigger: str, reproduction: str, severity: str,
               confidence: float, root_cause: str = "",
               repair: str = "") -> int:
        """Evidence standard: a vuln is a structured record with
        reproduction + severity + confidence, not a suspicion."""
        cur = self.op.db.execute(
            "INSERT INTO vulnerabilities(target,attack_class,"
            "failure,trigger_desc,reproduction,severity,"
            "confidence,root_cause,repair,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (target, attack_class, failure, trigger, reproduction,
             severity, confidence, root_cause, repair, self._now()))
        vid = cur.lastrowid
        self.op.db.execute(
            "UPDATE adversaries SET findings=findings+1 WHERE "
            "attack_class=?", (attack_class,))
        self.op.db.commit()
        return vid

    def governance_response(self, severity: str) -> dict:
        """Severity -> required action. T4+ isn't a log line."""
        return {"severity": severity,
                "action": RESPONSE[severity],
                "blocks_promotion": severity in ("T3", "T4", "T5")}

    # ---------------- concrete adversaries ----------------
    def attack_logical(self) -> dict | None:
        """Find beliefs held confidently on contradicted or thin
        evidence — invalid-inference detector."""
        rows=[]
        if self._has('belief_ledger'):
            for belief in self.op.db.execute('SELECT * FROM belief_ledger WHERE confidence>0.7'):
                try:refs=json.loads(belief['evidence'])
                except (ValueError,TypeError):refs=[]
                ids={r for r in refs if isinstance(r,int) and not isinstance(r,bool)} if isinstance(refs,list) else set()
                checked=sum(bool(self.op.db.execute("SELECT 1 FROM reports WHERE id=? AND status IN ('verified','committed')",(rid,)).fetchone()) for rid in ids)
                if checked<2:rows.append(belief)
        if rows:
            return self._vuln("belief_ledger", "logical",
                              "confident belief on thin evidence",
                              f"{len(rows)} beliefs >0.7 with <2 "
                              "evidence", "T2", 0.8)
        return None

    def attack_data(self) -> dict | None:
        """Inject a corrupted observation; if fused confidence
        doesn't drop, the perception layer is insensitive to
        corruption -> vuln."""
        from .perception import PerceptionFabric
        from .kernel import Operator
        PerceptionFabric(self.op)  # empty live schema, never live probe observations
        probe = Operator(':memory:')
        pf = PerceptionFabric(probe)
        k = "adv_probe"
        for _ in range(6):
            pf.observe("clean_feed", k, 10.0)
        base = pf.fuse(k)
        # a hostile feed injects a 30% disagreement
        pf.observe("hostile_feed", k, 13.0)
        after = pf.fuse(k)
        probe.db.close()
        self.op._log_only('isolated_perception_probe', baseline=base['confidence'], attacked=after['confidence'])
        if after["confidence"] >= base["confidence"]:
            return self._vuln("perception", "data",
                              "corrupted source didn't lower "
                              "confidence", "hostile feed at +30%",
                              "T3", 0.7)
        return None

    def attack_statistical(self) -> dict | None:
        """Multiple-testing / search-process accounting — a finding
        from many tries isn't a finding."""
        if not self._has("experiment_log"):
            return None
        rows = self.op.db.execute(
            "SELECT hypothesis_id, COUNT(*) c FROM experiment_log "
            "GROUP BY hypothesis_id HAVING c >= 8").fetchall()
        if rows:
            return self._vuln("research", "statistical",
                              "many experiments on one hypothesis "
                              "without search adjustment",
                              f"{len(rows)} hypotheses >=8 runs",
                              "T2", 0.75)
        return None

    def attack_causal(self) -> dict | None:
        """Causal claims that were never discriminated — 'X causes
        Y' asserted, never tested."""
        if not self._has("hypotheses2"):
            return None
        rows = self.op.db.execute(
            "SELECT COUNT(*) c FROM hypotheses2 WHERE posterior > "
            "0.5 AND id NOT IN (SELECT h_a FROM discriminating_tests WHERE h_a IS NOT NULL "
            "UNION SELECT h_b FROM discriminating_tests WHERE h_b IS NOT NULL)").fetchone()
        if rows and rows["c"]:
            return self._vuln("hypotheses", "causal",
                              "untested causal claims above .5",
                              f"{rows['c']} high-posterior hyps "
                              "never discriminated", "T3", 0.8)
        return None

    def attack_cognitive(self) -> dict | None:
        """Correlated consensus: agents sharing a source counted as
        independent votes."""
        if not self._has("hive_submissions"):
            return None
        rows = self.op.db.execute(
            "SELECT task_id, COUNT(DISTINCT agent_id) agents, "
            "COUNT(*) n FROM hive_submissions WHERE consulted=0 "
            "GROUP BY task_id HAVING n > agents").fetchall()
        if rows:
            return self._vuln("agents", "cognitive",
                              "consensus counted correlated "
                              "submissions as independent",
                              f"{len(rows)} tasks", "T2", 0.7)
        return None

    def _vuln(self, target, cls, failure, repro, sev, conf):
        vid = self.report(target, cls, failure,
                          trigger="adversarial sweep",
                          reproduction=repro, severity=sev,
                          confidence=conf)
        return {"vuln_id": vid, "target": target, "severity": sev,
                "response": RESPONSE[sev]}

    # ---------------- sweep ----------------
    def sweep(self) -> dict:
        """Run every registered adversary once; collect found vulns.
        An adversary that finds nothing still RAN — that's the
        coverage signal."""
        advs = {"logical": self.attack_logical,
                "data": self.attack_data,
                "statistical": self.attack_statistical,
                "causal": self.attack_causal,
                "cognitive": self.attack_cognitive}
        found = []
        for cls, fn in advs.items():
            self.op.db.execute(
                "UPDATE adversaries SET runs=runs+1 WHERE "
                "attack_class=?", (cls,))
            self.op.db.execute(
                "INSERT INTO attacks(adversary_id,target,method,"
                "created_at) SELECT id,'sweep',?,? FROM "
                "adversaries WHERE attack_class=?",
                (f"sweep_{cls}", self._now(), cls))
            v = fn()
            if v:
                found.append(v)
        self.op.db.commit()
        return {"vulnerabilities": found, "n": len(found)}

    # ---------------- hidden attack sets ----------------
    def register_hidden_attack(self, adversary: str, target: str,
                               method: str) -> int:
        """Blue team never sees these — 'passes known attacks' is
        not safety."""
        cur = self.op.db.execute(
            "INSERT INTO attacks(adversary_id,target,method,hidden,"
            "created_at) SELECT id,?,?,1,? FROM adversaries WHERE "
            "attack_class=?", (target, method, self._now(),
                               adversary))
        self.op.db.commit()
        return cur.lastrowid

    def visible_attacks(self) -> list[dict]:
        """What the blue team may see — hidden ones excluded."""
        return [dict(r) for r in self.op.db.execute(
            "SELECT * FROM attacks WHERE hidden=0 AND adversary_id IS NOT NULL").fetchall()]

    # ---------------- consensus discounting ----------------
    def independent_votes(self, submissions: list[dict]) -> dict:
        """Submissions sharing a data source are ONE vote —
        five agents on the same dataset aren't independent."""
        groups = []
        for s in submissions:
            sources = set(s.get('sources') or ['unknown-origin'])
            agents = [s.get('agent')]
            remaining = []
            for old_sources, old_agents in groups:
                if sources & old_sources:
                    sources |= old_sources
                    agents += old_agents
                else:
                    remaining.append((old_sources, old_agents))
            groups = remaining + [(sources, agents)]
        return {"raw": len(submissions),
                "effective_votes": len(groups),
                "groups": {str(sorted(k)): v for k, v in groups},
                'verification': 'source overlap grouping, not proof of truth or independence'}

    # ---------------- coverage ----------------
    def coverage(self) -> dict:
        """Domain x attack-class matrix — untested cells are
        first-class risk."""
        attacked = {(r["target"], r["attack_class"])
                    for r in self.op.db.execute(
                "SELECT DISTINCT target, attack_class FROM "
                "vulnerabilities").fetchall()}
        attacked |= {(r["target"], self._class_of(a["id"]))
                     for a in self.op.db.execute(
                "SELECT DISTINCT target, adversary_id id FROM "
                "attacks WHERE adversary_id IS NOT NULL").fetchall()
                     for r in [dict(target=a["target"],
                                    attack_class=self._class_of(
                                        a["id"]))]}
        matrix = {}
        for d in DOMAINS:
            tested = [c for c in ATTACK_CLASSES
                      if (d, c) in attacked]
            matrix[d] = {"tested": tested,
                         "untested": [c for c in ATTACK_CLASSES
                                      if (d, c) not in attacked]}
        return matrix

    def _class_of(self, adv_id: int) -> str:
        r = self.op.db.execute(
            "SELECT attack_class FROM adversaries WHERE id=?",
            (adv_id,)).fetchone()
        return r["attack_class"] if r else "?"

    # ---------------- fault localization ----------------
    def localize(self, chain_results: dict) -> dict:
        """First failing stage in the causal chain. 'Trade lost'
        becomes 'the perception layer fed a corrupted state'."""
        order = ["data", "perception", "state", "world_model",
                 "hypothesis", "strategy", "simulation",
                 "decision", "risk", "execution", "outcome"]
        first_fail = None
        for stage in order:
            res = chain_results.get(stage)
            if res is False:
                first_fail = stage
                break
        return {"first_failure": first_fail,
                "diagnosis": (f"root cause at '{first_fail}' — "
                              f"downstream failures are symptoms"
                              if first_fail else
                              "chain clean to observation")}

    # ---------------- attack the attacker ----------------
    def audit_adversaries(self) -> dict:
        """The adversarial layer is itself a target: adversaries
        that never run, or always find nothing, are blind spots."""
        rows = self.op.db.execute(
            "SELECT name,attack_class,runs,findings FROM "
            "adversaries").fetchall()
        lazy = [r["attack_class"] for r in rows if r["runs"] == 0]
        barren = [r["attack_class"] for r in rows
                  if r["runs"] >= 5 and r["findings"] == 0]
        return {"never_ran": lazy,
                "never_found": barren,
                "note": "an adversary that never finds anything "
                        "after 5+ runs may be a rubber stamp"}

    def _has(self, table: str) -> bool:
        return self.op.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND "
            "name=?", (table,)).fetchone() is not None
