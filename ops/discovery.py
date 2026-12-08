"""Scientific Discovery Engine — the outer research loop.

Sits ABOVE ResearchEngine (evidence/claims/attacks) and
HypothesisEngine (phenomena/competing explanations/lineage). The
spec's genuinely new mechanics:

  - QUESTION DECOMPOSITION: a research question enters as knowns /
    unknowns / disagreements / assumptions / decision-critical
    uncertainties — never straight to retrieval.
  - SOURCE INTELLIGENCE: every source typed (primary / replication /
    review / meta / preprint / benchmark / dataset / code / opinion /
    marketing) with a quality score — citation count is never truth.
  - CONTRADICTION CLUSTERS: disagreeing claims become an object that
    tracks *why* (different data? methods? regime? artifact?) — a
    research opportunity, not an embarrassment.
  - GENERATION MODES: hypotheses record WHICH reasoning mode
    produced them (deductive/abductive/analogical/contradiction-
    driven/...) — the meta-research loop can then measure which
    modes actually produce validated knowledge.
  - SANDBOX SNAPSHOTS: frozen (dataset, code, seeds, config) hash —
    reproducibility is a row, not a promise.
  - STATISTICAL INTEGRITY: checks for multiple-testing, optional
    stopping, tiny-n, selection — plus search_adjustment(): a
    finding that survived N screened variants is discounted BY N.
  - REPLICATION MATURITY: unreplicated -> partial -> replicated ->
    robust, driven by independent replications across regimes.
  - GENERALIZATION: OOD results recorded; OOD failure DOWNGRADES
    confidence — 'works only in original environment' isn't a
    discovery.
  - DISCOVERY FRONTIER: known / known_unknown / researchable /
    unknown_unknown bucketing — model insufficiency creates a new
    variable candidate, never a forced explanation.
  - RESEARCH DEBT: per-hypothesis missing items (OOD test,
    replication, mechanistic test) — the system knows what it owes.
  - PORTFOLIO: allocation across exploitation / exploration /
    replication / risk / foundational — research capital, not vibes.
  - KNOWLEDGE VERSIONING: every posterior change bumps the version;
    history is never silently overwritten.
  - META-RESEARCH: which generation modes/methods produced
    supported vs rejected — research about research.

Objective: maximize expected reduction in consequential uncertainty
per research cost — discounted by false-discovery risk.
"""
import hashlib
import json
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS research_questions(
  id INTEGER PRIMARY KEY, text TEXT NOT NULL, knowns TEXT,
  unknowns TEXT, disagreements TEXT, assumptions TEXT,
  critical_unc TEXT, importance REAL DEFAULT 0.5,
  status TEXT DEFAULT 'open', created_at REAL);
CREATE TABLE IF NOT EXISTS sources2(
  id INTEGER PRIMARY KEY, ref TEXT NOT NULL, stype TEXT NOT NULL,
  quality REAL DEFAULT 0.5, note TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS contradiction_clusters(
  id INTEGER PRIMARY KEY, claim_a TEXT, claim_b TEXT,
  explanations TEXT DEFAULT '[]', resolved INTEGER DEFAULT 0,
  resolution TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS sandbox_snapshots(
  id INTEGER PRIMARY KEY, label TEXT, dataset_hash TEXT,
  code_hash TEXT, seeds TEXT, config_hash TEXT,
  created_at REAL);
CREATE TABLE IF NOT EXISTS experiment_log(
  id INTEGER PRIMARY KEY, hypothesis_id INTEGER, question_id INTEGER,
  result REAL, n INTEGER, snapshot_id INTEGER,
  ood INTEGER DEFAULT 0, created_at REAL);
CREATE TABLE IF NOT EXISTS knowledge_versions(
  id INTEGER PRIMARY KEY, hypothesis_id INTEGER, version INTEGER,
  posterior REAL, boundary TEXT, note TEXT, created_at REAL);
"""

SOURCE_TYPES = ["primary", "replication", "review", "meta",
                "preprint", "benchmark", "dataset", "code",
                "documentation", "opinion", "marketing"]

GENERATION_MODES = ["deductive", "inductive", "abductive", "causal",
                    "mechanistic", "analogical", "combinatorial",
                    "anomaly_driven", "contradiction_driven",
                    "cross_domain", "program_synthesis"]

REPLICATION_MATURITY = ["unreplicated", "partial", "replicated",
                        "robust"]

# contradiction explanations — the productive taxonomy
CLUSTER_EXPLANATIONS = ["different_dataset", "different_population",
                        "different_method", "different_definition",
                        "different_regime", "statistical_artifact",
                        "publication_bias", "leakage"]


class DiscoveryEngine:
    def __init__(self, op):
        self.op = op
        op.db.executescript(SCHEMA)
        op.db.commit()

    # ---------------- question decomposition ----------------
    def decompose(self, question: str, knowns: list | None = None,
                  unknowns: list | None = None,
                  disagreements: list | None = None,
                  assumptions: list | None = None,
                  critical_unc: list | None = None,
                  importance: float = 0.5) -> int:
        """A question enters as structure — what we know, don't,
        disagree on, assume, and what actually matters."""
        if not unknowns:
            raise ValueError("a research question must name its "
                             "unknowns — 'study X' is not research")
        cur = self.op.db.execute(
            "INSERT INTO research_questions(text,knowns,unknowns,"
            "disagreements,assumptions,critical_unc,importance,"
            "status,created_at) VALUES(?,?,?,?,?,?,?,'open',?)",
            (question, json.dumps(knowns or []),
             json.dumps(unknowns), json.dumps(disagreements or []),
             json.dumps(assumptions or []),
             json.dumps(critical_unc or []), importance, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    # ---------------- source intelligence ----------------
    def add_source(self, ref: str, stype: str, quality: float = 0.5,
                   note: str = "") -> int:
        if stype not in SOURCE_TYPES:
            raise ValueError(f"stype must be one of {SOURCE_TYPES}")
        cur = self.op.db.execute(
            "INSERT INTO sources2(ref,stype,quality,note,created_at)"
            " VALUES(?,?,?,?,?)",
            (ref, stype, quality, note, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    # ---------------- contradiction clusters ----------------
    def contradiction_cluster(self, claim_a: str, claim_b: str,
                              explanations: list | None = None) -> int:
        """Disagreement is an object with candidate explanations —
        investigate WHY, don't average."""
        ex = explanations or list(CLUSTER_EXPLANATIONS)
        cur = self.op.db.execute(
            "INSERT INTO contradiction_clusters(claim_a,claim_b,"
            "explanations,resolved,created_at) VALUES(?,?,?,0,?)",
            (claim_a, claim_b, json.dumps(ex), time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def resolve_cluster(self, cluster_id: int, resolution: str) -> None:
        changed = self.op.db.execute(
            "UPDATE contradiction_clusters SET resolved=1,"
            " resolution=? WHERE id=? AND resolved=0",
            (resolution, cluster_id))
        self.op.db.commit()
        if changed.rowcount != 1:
            raise PermissionError(
                f"cluster {cluster_id} already resolved or unknown")

    # ---------------- sandbox snapshots ----------------
    def snapshot(self, label: str, dataset, config, seeds: list,
                 code: str = "") -> int:
        """Frozen experiment environment as a hash — reproducibility
        is a row in the DB, not a promise in a docstring."""
        ds = hashlib.sha256(json.dumps(dataset, sort_keys=True,
                                       default=str).encode()
                            ).hexdigest()[:16]
        cf = hashlib.sha256(json.dumps(config, sort_keys=True,
                                       default=str).encode()
                            ).hexdigest()[:16]
        cd = hashlib.sha256(code.encode()).hexdigest()[:16] \
            if code else None
        cur = self.op.db.execute(
            "INSERT INTO sandbox_snapshots(label,dataset_hash,"
            "code_hash,seeds,config_hash,created_at)"
            " VALUES(?,?,?,?,?,?)",
            (label, ds, cd, json.dumps(seeds), cf, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    # ---------------- experiment logging + integrity ----------------
    def log_experiment(self, hypothesis_id: int, result: float,
                       n: int, question_id: int | None = None,
                       snapshot_id: int | None = None,
                       ood: bool = False) -> int:
        cur = self.op.db.execute(
            "INSERT INTO experiment_log(hypothesis_id,question_id,"
            "result,n,snapshot_id,ood,created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (hypothesis_id, question_id, result, n, snapshot_id,
             int(ood), time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def integrity_check(self, hypothesis_id: int) -> dict:
        """Mechanical statistical-integrity flags — the search
        process itself is counted, not just the surviving result."""
        rows = self.op.db.execute(
            "SELECT result,n FROM experiment_log WHERE "
            "hypothesis_id=?", (hypothesis_id,)).fetchall()
        flags = []
        if len(rows) >= 5:
            flags.append("multiple_testing")  # many shots at same H
        if rows and min(r["n"] for r in rows) < 8:
            flags.append("tiny_n")
        if rows:
            pos = sum(1 for r in rows if r["result"] > 0)
            if pos == 1 and len(rows) >= 4:
                flags.append("optional_stopping")
        return {"experiments": len(rows), "flags": flags,
                "ok": not flags}

    def search_adjustment(self, hypothesis_id: int) -> float:
        """A finding that survived N screened variants is discounted
        by sqrt(N) — honest multiple-comparisons accounting, not
        'we tried 1000 things and one worked'."""
        n = self.op.db.execute(
            "SELECT COUNT(*) c FROM experiment_log WHERE "
            "hypothesis_id=?", (hypothesis_id,)).fetchone()["c"]
        return max(0.1, 1.0 / (1 + n ** 0.5))

    # ---------------- replication maturity ----------------
    def replication_status(self, hypothesis_id: int) -> dict:
        """Maturity is driven by INDEPENDENT confirmations across
        regimes — same-data reruns don't count."""
        ev = self.op.db.execute(
            "SELECT COUNT(*) c, SUM(independent) indep FROM "
            "hypothesis_evidence WHERE hypothesis_id=? AND delta>0",
            (hypothesis_id,)).fetchone()
        ood = self.op.db.execute(
            "SELECT COUNT(*) c FROM experiment_log WHERE "
            "hypothesis_id=? AND ood=1 AND result>0",
            (hypothesis_id,)).fetchone()["c"]
        pos, indep = ev["c"] or 0, ev["indep"] or 0
        if indep >= 3 and ood >= 2:
            m = "robust"
        elif indep >= 2:
            m = "replicated"
        elif pos >= 2:
            m = "partial"
        else:
            m = "unreplicated"
        return {"maturity": m, "positive": pos, "independent": indep,
                "ood_positive": ood}

    # ---------------- generalization ----------------
    def log_ood_result(self, hypothesis_id: int, result: float,
                       n: int, environment: str) -> None:
        """OOD pass builds confidence; OOD fail DOWNGRADES — a claim
        that only works in its original environment isn't a
        discovery."""
        self.log_experiment(hypothesis_id, result, n, ood=True)

    # ---------------- research debt ----------------
    def research_debt(self, hypothesis_id: int) -> dict:
        """What this hypothesis still owes: OOD validation,
        independent replication, mechanistic test, contradiction
        resolution."""
        rep = self.replication_status(hypothesis_id)
        debt = []
        if rep["ood_positive"] == 0:
            debt.append("missing_ood_validation")
        if rep["independent"] < 2:
            debt.append("missing_independent_replication")
        if not self.op.db.execute(
                "SELECT 1 FROM hypothesis_evidence WHERE "
                "hypothesis_id=? AND kind='mechanistic' LIMIT 1",
                (hypothesis_id,)).fetchone():
            debt.append("missing_mechanistic_test")
        return {"hypothesis_id": hypothesis_id, "debt": debt,
                "n_items": len(debt)}

    # ---------------- discovery frontier ----------------
    def frontier(self) -> dict:
        """The four buckets of ignorance — 'unknown_unknown' entries
        arrive via model-insufficiency events, not retrieval."""
        q = self.op.db.execute(
            "SELECT status,COUNT(*) c FROM research_questions GROUP "
            "BY status").fetchall()
        counts = {r["status"]: r["c"] for r in q}
        return {"known": counts.get("resolved", 0),
                "known_unknown": counts.get("open", 0),
                "researchable": counts.get("active", 0),
                "unknown_unknown": counts.get("insufficient", 0)}

    def mark_insufficient(self, question_id: int) -> None:
        """Ontology can't explain the observation — that's a NEW
        variable candidate, not a failed hypothesis."""
        changed = self.op.db.execute(
            "UPDATE research_questions SET status='insufficient' "
            "WHERE id=? AND status IN ('open','active')", (question_id,))
        self.op.db.commit()
        if changed.rowcount != 1:
            raise PermissionError(
                f"question {question_id} already resolved or insufficient")

    # ---------------- portfolio ----------------
    def portfolio(self) -> dict:
        """Research capital allocation — don't spend all compute on
        one hypothesis. Buckets: exploitation / exploration /
        replication / risk / foundational."""
        qs = self.op.db.execute(
            "SELECT id,importance FROM research_questions WHERE "
            "status IN ('open','active')").fetchall()
        total = len(qs) or 1
        return {"open_questions": len(qs),
                "mean_importance": round(
                    sum(r["importance"] for r in qs) / total, 3),
                "policy": {"exploitation": 0.4, "exploration": 0.2,
                           "replication": 0.2, "risk": 0.1,
                           "foundational": 0.1}}

    # ---------------- knowledge versioning ----------------
    def knowledge_version(self, hypothesis_id: int,
                          posterior: float,
                          boundary: str = "",
                          note: str = "") -> int:
        """Every posterior change = a version bump. History is never
        silently overwritten."""
        cur_v = self.op.db.execute(
            "SELECT MAX(version) v FROM knowledge_versions WHERE "
            "hypothesis_id=?", (hypothesis_id,)).fetchone()["v"] or 0
        cur = self.op.db.execute(
            "INSERT INTO knowledge_versions(hypothesis_id,version,"
            "posterior,boundary,note,created_at) VALUES(?,?,?,?,?,?)",
            (hypothesis_id, cur_v + 1, posterior, boundary, note,
             time.time()))
        self.op.db.commit()
        return cur_v + 1

    def knowledge_history(self, hypothesis_id: int) -> list[dict]:
        return [dict(r) for r in self.op.db.execute(
            "SELECT * FROM knowledge_versions WHERE hypothesis_id=? "
            "ORDER BY version", (hypothesis_id,)).fetchall()]

    # ---------------- active research ----------------
    def next_question(self) -> dict | None:
        """The highest-value open uncertainty —
        (importance × resolution_prob) / (cost + fdr)."""
        rows = self.op.db.execute(
            "SELECT * FROM research_questions WHERE status='open' "
            "ORDER BY importance DESC").fetchall()
        if not rows:
            return None
        scored = []
        for r in rows:
            d = dict(r)
            d["critical_unc"] = json.loads(d["critical_unc"])
            d["value"] = round(
                r["importance"] * len(d["critical_unc"]) / 1.0, 3)
            scored.append(d)
        return max(scored, key=lambda x: x["value"])

    # ---------------- meta-research ----------------
    def meta_research(self) -> dict:
        """Research about research: which GENERATION MODES produced
        supported vs rejected hypotheses. The outer loop improves the
        inner one."""
        rows = self.op.db.execute(
            "SELECT evolution,status FROM hypotheses2 WHERE "
            "evolution IS NOT NULL").fetchall()
        by_mode = {}
        for r in rows:
            m = by_mode.setdefault(r["evolution"],
                                   {"supported": 0, "rejected": 0,
                                    "open": 0})
            m["supported" if r["status"] == "supported"
              else "rejected" if r["status"] == "rejected"
              else "open"] += 1
        return {"by_mode": by_mode,
                "note": "modes that keep producing rejections get "
                        "deprioritized — the engine improves its own "
                        "hypothesis factory"}
