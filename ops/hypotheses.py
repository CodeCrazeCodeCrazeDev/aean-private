"""Hypothesis Intelligence Engine — the layer above the research OS.

The research engine manages contracts, evidence, attacks, replication.
This manages the *ideas* themselves: phenomena → competing formal
hypotheses → steelman → discriminating tests → posterior → lineage →
cemetery. Design deltas over "observe→hypothesize→test→update":

  - start with a PHENOMENON (observation + baseline + deviation),
    not a hypothesis — prevents premature anchoring
  - hypotheses are STRUCTURED objects: claim, mechanism, scope,
    assumptions, predictions, falsifiers, alternatives, prior,
    posterior, decision relevance — vague claims are rejected
  - competitive explanation SET: required classes — mechanistic,
    statistical, measurement-artifact, confounder, reverse-causal,
    selection, regime, novel — plus explicit H0 "none of the above"
  - STEELMAN before attack: the strongest defensible version is
    what's tested, not a strawman
  - DISCRIMINATOR: an experiment is only worth running if competing
    hypotheses predict DIFFERENT outcomes on it — separation/cost
  - continuous POSTERIOR: evidence events move belief by
    delta × quality × independence, not pass/fail
  - CONTRADICTION → LINEAGE: a hypothesis supported in A and
    rejected in B spawns children (regime-limited, confounded,
    measurement-different, non-stationary) — evolution, not death
  - CEMETERY: falsified hypotheses stay searchable so the same bad
    idea is never rediscovered as "novel"
  - boundary synthesis: the output is "H valid under C", not "H true"

Objective: maximize expected reduction in consequential uncertainty
per unit research cost — not hypothesis count or confirmations.
"""
import json
import math
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS phenomena(
  id INTEGER PRIMARY KEY, observation TEXT NOT NULL,
  source TEXT, measured REAL, baseline REAL, deviation REAL,
  context TEXT, known_unc REAL, created_at REAL);
CREATE TABLE IF NOT EXISTS hypotheses2(
  id INTEGER PRIMARY KEY, phenomenon_id INTEGER, contract_id INTEGER,
  claim TEXT NOT NULL, mechanism TEXT, scope TEXT,
  assumptions TEXT DEFAULT '[]', predictions TEXT DEFAULT '[]',
  falsifiers TEXT DEFAULT '[]', alternatives TEXT DEFAULT '[]',
  expected_effect REAL, expected_unc REAL,
  prior REAL DEFAULT 0.5, posterior REAL DEFAULT 0.5,
  hclass TEXT DEFAULT 'novel', steelman TEXT,
  decision_relevance REAL DEFAULT 0.5,
  status TEXT DEFAULT 'discovered',
  parent_id INTEGER, evolution TEXT,
  created_at REAL);
CREATE TABLE IF NOT EXISTS hypothesis_evidence(
  id INTEGER PRIMARY KEY, hypothesis_id INTEGER, delta REAL,
  quality REAL, independent INTEGER, n INTEGER, kind TEXT,
  note TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS discriminating_tests(
  id INTEGER PRIMARY KEY, h_a INTEGER, h_b INTEGER,
  experiment TEXT, pred_a REAL, pred_b REAL,
  cost REAL, value REAL, status TEXT DEFAULT 'proposed',
  created_at REAL);
"""

# every phenomenon must produce an explanation set spanning classes —
# a single plausible story is anchoring, not reasoning
EXPLANATION_CLASSES = [
    "mechanistic", "statistical", "measurement", "confounder",
    "reverse_causal", "selection", "regime", "novel"]

# contradiction spawns these children — the productive taxonomy
EVOLUTION_TEMPLATES = {
    "regime_limited": "{claim} — only under regime conditions",
    "confounded": "{claim} — A-dataset result is a confounder",
    "measurement": "{claim} — B-dataset measures differently",
    "nonstationary": "{claim} — mechanism is non-stationary"}

LIFECYCLE = ["discovered", "normalized", "competing", "steelmanned",
             "testing", "supported", "uncertain", "rejected",
             "archived", "evolved"]


class HypothesisEngine:
    def __init__(self, op):
        self.op = op
        op.db.executescript(SCHEMA)
        if 'source_id' not in {r['name'] for r in op.db.execute('PRAGMA table_info(hypothesis_evidence)')}:
            op.db.execute('ALTER TABLE hypothesis_evidence ADD COLUMN source_id TEXT')
        op.db.execute('CREATE UNIQUE INDEX IF NOT EXISTS hypothesis_source_once ON hypothesis_evidence(hypothesis_id,source_id) WHERE source_id IS NOT NULL')
        op.db.commit()

    # ---------------- phenomenon first ----------------
    def record_phenomenon(self, observation: str, source: str = "",
                          measured: float | None = None,
                          baseline: float | None = None,
                          context: str = "",
                          known_unc: float = 0.0) -> int:
        """What requires explanation? Records the deviation BEFORE
        any hypothesis exists — anchoring guard."""
        dev = (measured - baseline
               if measured is not None and baseline is not None
               else None)
        cur = self.op.db.execute(
            "INSERT INTO phenomena(observation,source,measured,"
            "baseline,deviation,context,known_unc,created_at)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (observation, source, measured, baseline, dev, context,
             known_unc, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def problem_statement(self, phenomenon_id: int) -> dict:
        r = self.op.db.execute(
            "SELECT * FROM phenomena WHERE id=?",
            (phenomenon_id,)).fetchone()
        if not r:
            raise KeyError(phenomenon_id)
        sig = ("significant" if r["deviation"] is not None
               and abs(r["deviation"]) > 2 * r["known_unc"]
               else "weak/unknown")
        return {"id": phenomenon_id, "observation": r["observation"],
                "deviation": r["deviation"], "significance": sig,
                "requires": "competing explanations, not a story"}

    # ---------------- formal hypothesis ----------------
    def propose(self, phenomenon_id: int, claim: str,
                mechanism: str = "", scope: str = "",
                assumptions: list | None = None,
                predictions: list | None = None,
                falsifiers: list | None = None,
                alternatives: list | None = None,
                expected_effect: float | None = None,
                expected_unc: float | None = None,
                prior: float = 0.5, hclass: str = "novel",
                decision_relevance: float = 0.5,
                contract_id: int | None = None,
                parent_id: int | None = None,
                evolution: str | None = None) -> int:
        """A hypothesis must commit: claim + mechanism + at least one
        falsifiable prediction. Vague claims are rejected outright."""
        if not mechanism:
            raise ValueError("hypothesis requires a mechanism")
        if not predictions:
            raise ValueError("hypothesis requires >=1 testable "
                             "prediction — 'maybe X helps' is not one")
        if hclass not in EXPLANATION_CLASSES and hclass != "unknown":
            raise ValueError(f"hclass must be one of "
                             f"{EXPLANATION_CLASSES} or 'unknown'")
        cur = self.op.db.execute(
            "INSERT INTO hypotheses2(phenomenon_id,contract_id,claim,"
            "mechanism,scope,assumptions,predictions,falsifiers,"
            "alternatives,expected_effect,expected_unc,prior,"
            "posterior,hclass,decision_relevance,status,parent_id,"
            "evolution,created_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (phenomenon_id, contract_id, claim, mechanism, scope,
             json.dumps(assumptions or []),
             json.dumps(predictions or []),
             json.dumps(falsifiers or []),
             json.dumps(alternatives or []),
             expected_effect, expected_unc, prior, prior, hclass,
             decision_relevance,
             "discovered" if parent_id is None else "evolved",
             parent_id, evolution, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def unknown(self, phenomenon_id: int) -> int:
        """H0: 'none of the current hypotheses explain this' — a real
        hypothesis that wins when everything else dies."""
        cur = self.op.db.execute(
            "INSERT INTO hypotheses2(phenomenon_id,claim,mechanism,"
            "hclass,status,prior,posterior,created_at)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (phenomenon_id,
             "model insufficiency: no current hypothesis explains "
             "the observation",
             "absence of adequate mechanism", "unknown",
             "competing", 0.05, 0.05, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def h(self, hid: int) -> dict:
        r = self.op.db.execute(
            "SELECT * FROM hypotheses2 WHERE id=?", (hid,)).fetchone()
        if not r:
            raise KeyError(hid)
        d = dict(r)
        for k in ("assumptions", "predictions", "falsifiers",
                  "alternatives"):
            d[k] = json.loads(d[k])
        return d

    # ---------------- competitive set ----------------
    def explanation_set(self, phenomenon_id: int) -> dict:
        """Coverage of the required explanation classes — the bias
        guard. A set that is all 'mechanistic' is confirmation."""
        rows = self.op.db.execute(
            "SELECT id,claim,hclass,status,posterior FROM hypotheses2"
            " WHERE phenomenon_id=? ORDER BY id",
            (phenomenon_id,)).fetchall()
        covered = {r["hclass"] for r in rows}
        return {"hypotheses": [dict(r) for r in rows],
                'none_adequate': not any(r['posterior'] > .75 and r['hclass'] != 'unknown' for r in rows),
                'unknown_alternative': 'none of our current explanations is adequate',
                'probability_basis': 'heuristic evidence updates; not calibrated likelihoods',
                "classes_covered": sorted(covered),
                "classes_missing": [c for c in EXPLANATION_CLASSES
                                    if c not in covered],
                "competitive": len(rows) >= 3 and len(covered) >= 3}

    # ---------------- steelman ----------------
    def steelman(self, hid: int, strengthened_claim: str,
                 added_assumptions: list | None = None) -> None:
        """The strongest defensible version is what gets tested.
        Strawman results don't count."""
        h = self.h(hid)
        assump = h["assumptions"] + (added_assumptions or [])
        self.op.db.execute(
            "UPDATE hypotheses2 SET steelman=?, assumptions=?,"
            " status='steelmanned' WHERE id=?",
            (strengthened_claim, json.dumps(assump), hid))
        self.op.db.commit()

    # ---------------- discriminator ----------------
    def discriminate(self, h_a: int, h_b: int, experiment: str,
                     pred_a: float, pred_b: float,
                     cost: float = 1.0) -> tuple[int, float]:
        """An experiment matters only if the hypotheses DISAGREE on
        its outcome. Value = separation × relevance / cost."""
        sep = abs(pred_a - pred_b)
        rel = max(self.h(h_a)["decision_relevance"],
                  self.h(h_b)["decision_relevance"])
        value = sep * rel / max(cost, 1e-6)
        cur = self.op.db.execute(
            "INSERT INTO discriminating_tests(h_a,h_b,experiment,"
            "pred_a,pred_b,cost,value,status,created_at)"
            " VALUES(?,?,?,?,?,?,?,'proposed',?)",
            (h_a, h_b, experiment, pred_a, pred_b, cost, value,
             time.time()))
        self.op.db.commit()
        return cur.lastrowid, value

    def best_test(self, phenomenon_id: int) -> dict | None:
        """The experiment that maximally separates live hypotheses —
        per unit cost."""
        rows = self.op.db.execute(
            "SELECT d.* FROM discriminating_tests d"
            " JOIN hypotheses2 h ON h.id=d.h_a"
            " WHERE h.phenomenon_id=? AND d.status='proposed'"
            " ORDER BY d.value DESC",
            (phenomenon_id,)).fetchall()
        return dict(rows[0]) if rows else None

    # ---------------- posterior updating ----------------
    def update_evidence(self, hid: int, delta: float,
                        quality: float = 0.5, independent: bool = True,
                        n: int = 1, kind: str = "experiment",
                        note: str = "", *, source_id=None) -> float:
        """Evidence moves belief continuously. weight = quality ×
        independence × size-factor — five replications outweigh one
        lucky pass."""
        if (isinstance(delta,bool) or not isinstance(delta,(int,float)) or not math.isfinite(delta) or not -1 <= delta <= 1
                or isinstance(quality,bool) or not isinstance(quality,(int,float)) or not math.isfinite(quality) or not 0 <= quality <= 1
                or type(n) is not int or n < 1 or type(independent) is not bool):
            raise ValueError('bounded evidence update, quality, positive sample count and explicit independence required')
        if source_id is not None:
            if not isinstance(source_id,str) or not source_id.strip(): raise ValueError('nonempty source ID required')
            if self.op.db.execute('SELECT 1 FROM hypothesis_evidence WHERE hypothesis_id=? AND source_id=?',(hid,source_id)).fetchone():
                raise PermissionError('source evidence already counted for this hypothesis')
        h = self.h(hid)
        w = quality * (1.0 if independent else 0.4) * min(
            math.sqrt(max(n, 1)) / 4.0, 1.0)
        post = min(0.99, max(0.01, h["posterior"] + delta * w))
        self.op.db.execute(
            "INSERT INTO hypothesis_evidence(hypothesis_id,delta,"
            "quality,independent,n,kind,note,created_at,source_id)"
            " VALUES(?,?,?,?,?,?,?,?,?)",
            (hid, delta, quality, int(independent), n, kind, note,
             time.time(),source_id))
        status = h["status"]
        if status not in ('deprecated', 'superseded'):
            status = ("supported" if post > 0.75
                      else "rejected" if post < 0.25
                      else "uncertain")
        self.op.db.execute(
            "UPDATE hypotheses2 SET posterior=?, status=? WHERE id=?",
            (post, status, hid))
        self.op.db.commit()
        return post

    def verdict(self, hid: int) -> str:
        h = self.h(hid)
        if h["posterior"] > 0.75:
            return "supported"
        if h["posterior"] < 0.25:
            return "rejected"
        return "uncertain"

    # ---------------- evolution / lineage ----------------
    def spawn_contradiction(self, parent_id: int,
                            templates: list[str] | None = None) -> list[int]:
        """Supported in A, rejected in B is not 'average it' — spawn
        the productive children."""
        parent = self.h(parent_id)
        out = []
        for name in (templates or list(EVOLUTION_TEMPLATES)):
            tmpl = EVOLUTION_TEMPLATES.get(
                name, "{claim} — variant " + name)
            out.append(self.propose(
                parent["phenomenon_id"],
                tmpl.format(claim=parent["claim"]),
                mechanism=parent["mechanism"],
                scope=parent["scope"],
                predictions=[f"pred differs across conditions for "
                             f"H{parent_id}→child"],
                falsifiers=parent["falsifiers"],
                prior=max(0.05, parent["posterior"] * 0.6),
                hclass=parent["hclass"],
                decision_relevance=parent["decision_relevance"],
                contract_id=parent["contract_id"],
                parent_id=parent_id, evolution=name))
        return out

    def lineage(self, hid: int) -> dict:
        """The hypothesis family tree — falsified parents remain
        ancestors, not deletions."""
        node = self.h(hid)
        kids = self.op.db.execute(
            "SELECT id FROM hypotheses2 WHERE parent_id=?",
            (hid,)).fetchall()
        return {"id": hid, "claim": node["claim"],
                "status": node["status"],
                "posterior": node["posterior"],
                "children": [self.lineage(k["id"]) for k in kids]}

    # ---------------- cemetery ----------------
    def cemetery(self, text: str | None = None) -> list[dict]:
        """Failed ideas stay searchable — 'novel' hypotheses get
        checked against the graveyard first."""
        q = ("SELECT id,claim,posterior,status,phenomenon_id FROM "
             "hypotheses2 WHERE status IN ('rejected','archived')")
        rows = self.op.db.execute(q).fetchall()
        out = [dict(r) for r in rows]
        if text:
            toks = set(text.lower().split())
            out = [r for r in out
                   if toks & set(r["claim"].lower().split())]
        return out

    # ---------------- boundary synthesis ----------------
    def boundaries(self, hid: int) -> dict:
        """The output is 'H valid under C', not 'H true' — collected
        from evidence notes tagged works_when:/fails_when:."""
        ev = self.op.db.execute(
            "SELECT note,kind FROM hypothesis_evidence WHERE "
            "hypothesis_id=?", (hid,)).fetchall()
        works = [e["note"][11:] for e in ev
                 if e["note"].startswith("works_when:")]
        fails = [e["note"][11:] for e in ev
                 if e["note"].startswith("fails_when:")]
        h = self.h(hid)
        return {"claim": h["claim"], "posterior": h["posterior"],
                "verdict": self.verdict(hid),
                "works_when": works, "fails_when": fails}

    # ---------------- scoring / next question ----------------
    def hypothesis_value(self, hid: int) -> dict:
        """Multi-objective score — novelty alone doesn't win:
        falsifiability × relevance × uncertainty-reduction potential
        / parsimony cost."""
        h = self.h(hid)
        n_pred = len(h["predictions"]); n_fals = len(h["falsifiers"])
        falsifiability = min(1.0, 0.25 * (n_pred + n_fals))
        uncertainty_red = 1.0 - abs(h["posterior"] - 0.5) * 2  # max @.5
        score = (falsifiability * h["decision_relevance"]
                 * max(uncertainty_red, 0.1))
        return {"id": hid, "claim": h["claim"],
                "falsifiability": falsifiability,
                "relevance": h["decision_relevance"],
                "uncertainty_reduction": uncertainty_red,
                "score": round(score, 4)}

    def next_question(self, phenomenon_id: int) -> dict:
        """What to work on next: highest-value live hypothesis or the
        discriminating test that splits them."""
        t = self.best_test(phenomenon_id)
        hyps = self.op.db.execute(
            "SELECT id FROM hypotheses2 WHERE phenomenon_id=? AND "
            "status NOT IN ('rejected','archived','supported')",
            (phenomenon_id,)).fetchall()
        scored = sorted((self.hypothesis_value(r["id"]) for r in hyps),
                        key=lambda x: -x["score"])
        return {"best_test": t, "ranked_hypotheses": scored}

    def board(self, phenomenon_id: int) -> dict:
        es = self.explanation_set(phenomenon_id)
        roots = [h for h in es["hypotheses"]
                 if not self.h(h["id"])["parent_id"]]
        return {"phenomenon": self.problem_statement(phenomenon_id),
                **es,
                "lineages": [self.lineage(h["id"]) for h in roots],
                "n_dead": len(self.cemetery())}
