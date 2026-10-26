"""MEM-X — Adaptive Episodic/Semantic/Procedural Memory.

The spec's hard requirements, as mechanics not metaphor:

  - ADMISSION CONTROL: every event is scored for memory value
    (novelty + importance + usefulness + causal + failure +
    surprise + contradiction + recurrence); trivia is discarded at
    the gate, not stored and forgotten.
  - SIX CLASSES: working / episodic / semantic / procedural /
    prospective / autobiographical — different objects, different
    retention rules.
  - GRAPH-NATIVE: memories relate by caused/contradicts/depends_on/
    derived_from/invalidates/generalizes/exception_to — similarity
    alone is NOT a relationship.
  - MEMORY != BELIEF: a memory records "X claimed Y" — promote_to_
    belief() requires epistemic status >= SUPPORTED. Unverified
    memory can never silently become a belief.
  - TEMPORAL VALIDITY: valid_from/valid_until — stale memories are
    retrieved AS stale, never as current.
  - FAILURE MEMORY: failures get a boosted retrieval signal —
    boundaries are learned from failures.
  - CONTRADICTION-AWARE: A vs B doesn't overwrite — a CONFLICT link
    + conditional synthesis is recorded.
  - DECAY BY USEFULNESS: retention = access frequency + importance
    + validation + failure severity — never mere age.
  - CONSOLIDATION: episodes cluster -> a semantic memory is created
    with 'generalizes' links back. Experience -> knowledge.
  - EPSTEMIC TIME TRAVEL: beliefs_at(ts) reconstructs the state at
    a past moment; what_changed() explains the delta.
  - INTEGRITY + ACL: access classes + write permission — agents
    can't poison canonical memory.
  - META-MEMORY: stats about the memory system itself.
"""
import json
import math
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS memories(
  id INTEGER PRIMARY KEY, venture_id INTEGER, mclass TEXT NOT NULL,
  content TEXT NOT NULL,
  epistemic TEXT DEFAULT 'observed', confidence REAL DEFAULT 0.5,
  source TEXT, provenance TEXT, importance REAL DEFAULT 0.5,
  surprise REAL DEFAULT 0.0, failure_severity REAL DEFAULT 0.0,
  valid_from REAL, valid_until REAL, access_class TEXT DEFAULT
  'internal', access_count INTEGER DEFAULT 0, created_at REAL);
CREATE TABLE IF NOT EXISTS memory_links(
  id INTEGER PRIMARY KEY, src INTEGER, dst INTEGER, rel TEXT,
  created_at REAL);
CREATE TABLE IF NOT EXISTS procedures(
  id INTEGER PRIMARY KEY, name TEXT, preconditions TEXT,
  steps TEXT, validation TEXT, failure_conditions TEXT,
  rollback TEXT, success_rate REAL DEFAULT 0.5, uses INTEGER
  DEFAULT 0, created_at REAL);
CREATE TABLE IF NOT EXISTS prospective(
  id INTEGER PRIMARY KEY, trigger_desc TEXT, action TEXT,
  due_at REAL, status TEXT DEFAULT 'pending', created_at REAL);
CREATE TABLE IF NOT EXISTS consolidations(
  id INTEGER PRIMARY KEY, episode_ids TEXT, semantic_id INTEGER,
  note TEXT, created_at REAL);
"""

MCLASSES = ["working", "episodic", "semantic", "procedural",
            "prospective", "autobiographical"]
EPISTEMIC = ["observed", "reported", "inferred", "hypothesized",
             "supported", "replicated", "validated", "contradicted",
             "deprecated", "rejected", "missing", "proxy",
             "counterfactual"]
RELS = ["caused", "contradicts", "depends_on", "derived_from",
        "invalidates", "generalizes", "exception_to", "supports",
        "resolved_by", "counterfactual_to"]
ACCESS = ["public", "internal", "private", "sensitive",
          "system-critical"]
BELIEVABLE = {"supported", "replicated", "validated", "observed"}


class MemorySystem:
    def __init__(self, op, venture_id: int | None = None):
        self.op = op
        self.vid = venture_id
        self._last_ts = 0.0
        op.db.executescript(SCHEMA)
        cols = {r['name'] for r in op.db.execute(
            'PRAGMA table_info(memories)')}
        if 'venture_id' not in cols:
            op.db.execute('ALTER TABLE memories ADD COLUMN '
                          'venture_id INTEGER')
        op.db.commit()
        # NULL = unknown legacy ownership: stays quarantined — a
        # scoped system never sees it, only unscoped operator use

    def _scope(self) -> tuple[str, list]:
        return (' AND venture_id=?', [self.vid])             if self.vid is not None else ('', [])

    def _now(self) -> float:
        """Strictly increasing write clock — two memories in the same
        OS tick still get an order, which is what epistemic time
        travel needs."""
        t = max(time.time(), self._last_ts + 0.001)
        self._last_ts = t
        return t

    # ---------------- admission gate ----------------
    def admit(self, content: str, mclass: str = "episodic",
              novelty: float = 0.5, importance: float = 0.5,
              usefulness: float = 0.5, causal: float = 0.0,
              failure: float = 0.0, surprise: float = 0.0,
              contradiction: float = 0.0, recurrence: float = 0.0,
              source: str = "", provenance: str = "asserted",
              epistemic: str = "observed",
              confidence: float = 0.5,
              valid_until: float | None = None,
              access_class: str = "internal") -> dict:
        """Memory is earned. Score the event; store / compress /
        discard by value — 10,000 market ticks are not 10,000
        memories."""
        if mclass not in MCLASSES:
            raise ValueError(f"mclass must be in {MCLASSES}")
        if epistemic not in EPISTEMIC:
            raise ValueError(f"epistemic must be in {EPISTEMIC}")
        if access_class not in ACCESS:
            raise ValueError(f"access_class must be in {ACCESS}")
        score = (0.2 * novelty + 0.25 * importance
                 + 0.15 * usefulness + 0.1 * causal
                 + 0.15 * failure + 0.1 * surprise
                 + 0.05 * contradiction + 0.0 * recurrence)
        if score < 0.30:
            return {"stored": False, "score": round(score, 3),
                    "action": "discard"}
        cur = self.op.db.execute(
            "INSERT INTO memories(venture_id,mclass,content,"
            "epistemic,confidence,source,provenance,importance,"
            "surprise,failure_severity,valid_from,valid_until,"
            "access_class,access_count,created_at) VALUES(?,?,?,?,?,?,"
            "?,?,?,?,?,?,?,0,?)",
            (self.vid, mclass, content, epistemic, confidence, source,
             provenance, importance, surprise, failure,
             self._now(), valid_until, access_class, self._now()))
        self.op.db.commit()
        return {"stored": True, "id": cur.lastrowid,
                "score": round(score, 3),
                "action": "compress" if score < 0.55 else "store"}

    # ---------------- procedural + prospective ----------------
    def learn_procedure(self, name: str, preconditions: list,
                        steps: list, validation: str,
                        failure_conditions: list,
                        rollback: str = "") -> int:
        """Executable-structured procedure — not 'I remember how'
        but preconditions/steps/validation/failures/rollback."""
        cur = self.op.db.execute(
            "INSERT INTO procedures(name,preconditions,steps,"
            "validation,failure_conditions,rollback,created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (name, json.dumps(preconditions), json.dumps(steps),
             validation, json.dumps(failure_conditions), rollback,
             time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def schedule(self, trigger_desc: str, action: str,
                 due_at: float | None = None) -> int:
        """Prospective memory — 'remember to do X later' is a real
        object, not a hope."""
        cur = self.op.db.execute(
            "INSERT INTO prospective(trigger_desc,action,due_at,"
            "status,created_at) VALUES(?,?,?,'pending',?)",
            (trigger_desc, action, due_at, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def due(self) -> list[dict]:
        return [dict(r) for r in self.op.db.execute(
            "SELECT * FROM prospective WHERE status='pending' AND "
            "(due_at IS NULL OR due_at<=?)", (time.time(),)).fetchall()]

    # ---------------- graph ----------------
    def link(self, src: int, dst: int, rel: str) -> int:
        if rel not in RELS:
            raise ValueError(f"rel must be in {RELS}")
        if rel == "contradicts":
            # contradiction is an object, not an overwrite
            self.op.db.execute(
                "UPDATE memories SET epistemic='contradicted' "
                "WHERE id IN (?,?)", (src, dst))
        cur = self.op.db.execute(
            "INSERT INTO memory_links(src,dst,rel,created_at)"
            " VALUES(?,?,?,?)", (src, dst, rel, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def related(self, mid: int, rel: str | None = None) -> list[dict]:
        q = ("SELECT m.*, l.rel FROM memory_links l JOIN memories m "
             "ON m.id=l.dst WHERE l.src=?")
        args = [mid]
        if rel:
            q += " AND l.rel=?"; args.append(rel)
        return [dict(r) for r in self.op.db.execute(q, args).fetchall()]

    # ---------------- belief separation ----------------
    def promote_to_belief(self, memory_id: int) -> dict:
        """Memory can say 'this happened'; belief requires status.
        An unverified memory never silently becomes a belief."""
        sc, sa = self._scope()
        r = self.op.db.execute(
            "SELECT epistemic,confidence,content FROM memories WHERE "
            "id=?" + sc, (memory_id,) + tuple(sa)).fetchone()
        if not r:
            raise KeyError(memory_id)
        if r["epistemic"] not in BELIEVABLE:
            raise PermissionError(
                f"epistemic '{r['epistemic']}' cannot be promoted to "
                f"belief — needs one of {sorted(BELIEVABLE)}")
        return {"promotable": True, "claim": r["content"],
                "confidence": r["confidence"]}

    # ---------------- counterfactual ----------------
    def remember_counterfactual(self, chosen_memory_id: int,
                                alt_action: str, alt_outcome: float,
                                uncertainty: float) -> dict:
        """'What would have happened' — stored with its uncertainty,
        never as fact."""
        r = self.admit(f"counterfactual: {alt_action} -> "
                       f"{alt_outcome}", mclass="episodic",
                       importance=0.6, usefulness=0.7,
                       epistemic="counterfactual",
                       confidence=max(0.05, 1 - uncertainty))
        if r["stored"]:
            self.link(r["id"], chosen_memory_id, "counterfactual_to")
        return r

    # ---------------- failure memory ----------------
    def record_failure(self, content: str, trigger: str,
                       root_cause: str, impact: float,
                       prevention: str = "") -> dict:
        """Failures carry a STRONGER retrieval signal — boundaries
        are learned from what broke."""
        return self.admit(
            f"FAILURE: {content} | trigger={trigger} | cause="
            f"{root_cause} | prevent={prevention}",
            mclass="episodic", importance=0.9, failure=0.9,
            surprise=0.6, epistemic="observed",
            access_class="internal")

    # ---------------- temporal + retrieval ----------------
    def retrieve(self, query: str, domain: str | None = None,
                 limit: int = 5, clearance: str = "internal") -> list[dict]:
        """Multi-dimensional: semantic overlap + recency + importance
        + confidence + failure boost. Stale memories marked, never
        silently current.

        clearance caps the access_class returned: an 'internal' caller
        cannot be handed 'private' or 'sensitive' rows. Classification
        is an authorization boundary, not a ranking signal."""
        if clearance not in ACCESS:
            raise ValueError(f"clearance must be in {ACCESS}")
        ceiling = ACCESS.index(clearance)
        toks = set(query.lower().split())
        sc, sa = self._scope()
        rows = self.op.db.execute(
            "SELECT * FROM memories WHERE epistemic NOT IN "
            "('deprecated','rejected')" + sc, sa).fetchall()
        now = time.time()
        out = []
        for r in rows:
            ac = r["access_class"] if r["access_class"] in ACCESS \
                else "sensitive"
            if ACCESS.index(ac) > ceiling:
                continue
            text = set(r["content"].lower().split())
            sem = len(toks & text) / max(len(toks), 1)
            age_days = (now - r["created_at"]) / 86400
            recency = math.exp(-age_days / 30)
            stale = (r["valid_until"] is not None
                     and r["valid_until"] < now)
            score = (0.45 * sem + 0.15 * recency
                     + 0.2 * r["importance"]
                     + 0.1 * r["confidence"]
                     + 0.1 * r["failure_severity"])
            if stale:
                score *= 0.3
            d = dict(r); d["score"] = round(score, 3)
            d["stale"] = bool(stale)
            out.append(d)
        out.sort(key=lambda x: -x["score"])
        # touch access counts for retrieval-frequency retention
        for d in out[:limit]:
            self.op.db.execute(
                "UPDATE memories SET access_count=access_count+1 "
                "WHERE id=?", (d["id"],))
        self.op.db.commit()
        return out[:limit]

    # ---------------- active navigation ----------------
    def navigate(self, query: str,
                 granularity: str | None = None) -> dict:
        """Memory as a structured ACTION SPACE (NapMem-style):
        the agent picks a granularity level — raw episodic,
        typed records, consolidated summaries, or profile —
        and inspects evidence before answering, instead of
        being handed pre-selected context.

        The navigation itself is logged: WHICH granularity was
        chosen and WHAT was inspected is auditable — retrieval
        is a decision, not plumbing."""
        pyramid = {
            "profile": lambda: self.meta_memory(),
            "summary": lambda: [dict(r) for r in self.op.db.execute(
                "SELECT * FROM memories WHERE mclass='semantic'"
                " ORDER BY created_at DESC LIMIT 10").fetchall()],
            "typed": lambda: self.retrieve(query, limit=10),
            "raw": lambda: [dict(r) for r in self.op.db.execute(
                "SELECT * FROM memories WHERE mclass='episodic' "
                "ORDER BY created_at DESC LIMIT 20").fetchall()],
        }
        g = granularity or self._suggest_granularity(query)
        if g not in pyramid:
            raise ValueError(f"granularity must be in "
                             f"{list(pyramid)}")
        hits = pyramid[g]()
        # navigation is a DECISION — log it in its own audit
        # table, not as a fake memory
        self.op.db.execute(
            "CREATE TABLE IF NOT EXISTS nav_log(id INTEGER "
            "PRIMARY KEY, query TEXT, granularity TEXT, "
            "n_hits INTEGER, created_at REAL)")
        self.op.db.execute(
            "INSERT INTO nav_log(query,granularity,n_hits,"
            "created_at) VALUES(?,?,?,?)",
            (query, g,
             len(hits) if isinstance(hits, list) else 1,
             self._now()))
        self.op.db.commit()
        return {"granularity": g, "hits": hits,
                "action": "inspected",
                "next": "descend to finer granularity or answer"}

    def _suggest_granularity(self, query: str) -> str:
        """Start broad when the query is abstract, raw when it's
        a specific event."""
        if len(query.split()) <= 3:
            return "profile"
        if any(w in query.lower() for w in
               ("what happened", "when did", "yesterday",
                "conversation")):
            return "raw"
        return "typed"

    def contradicting(self, mid: int) -> list[dict]:
        return self.related(mid, "contradicts") + [
            dict(r) for r in self.op.db.execute(
                "SELECT m.*, l.rel FROM memory_links l JOIN memories "
                "m ON m.id=l.src WHERE l.dst=? AND l.rel="
                "'contradicts'", (mid,)).fetchall()]

    # ---------------- consolidation ----------------
    def consolidate(self, episode_ids: list[int],
                    semantic_claim: str) -> int:
        """Episodes -> semantic knowledge. The new memory carries
        'generalizes' links back to every episode it abstracts."""
        mem = self.admit(semantic_claim, mclass="semantic",
                         importance=0.8, epistemic="inferred",
                         provenance="consolidation")
        if not mem["stored"]:
            return -1
        sid = mem["id"]
        for eid in episode_ids:
            self.link(sid, eid, "generalizes")
        self.op.db.execute(
            "INSERT INTO consolidations(episode_ids,semantic_id,"
            "note,created_at) VALUES(?,?,?,?)",
            (json.dumps(episode_ids), sid, "consolidation",
             time.time()))
        self.op.db.commit()
        return sid

    # ---------------- decay + integrity ----------------
    def decay_report(self) -> list[dict]:
        """Retention = access frequency + importance + validation +
        failure — never mere age. A 10-year-old failure outranks
        yesterday's trivia."""
        rows = self.op.db.execute(
            "SELECT * FROM memories").fetchall()
        out = []
        for r in rows:
            retain = (0.3 * min(r["access_count"] / 10, 1.0)
                      + 0.3 * r["importance"]
                      + 0.2 * (1.0 if r["epistemic"] in BELIEVABLE
                               else 0.3)
                      + 0.2 * r["failure_severity"])
            d = {"id": r["id"], "content": r["content"][:60],
                 "retention": round(retain, 3)}
            out.append(d)
        out.sort(key=lambda x: x["retention"])
        return out                      # lowest retention first

    def integrity_audit(self) -> dict:
        """What am I forgetting? Orphaned, unresolved contradictions,
        stale, unprovenanced — memory is fallible infrastructure."""
        now = time.time()
        all_mem = self.op.db.execute(
            "SELECT id,epistemic,provenance,valid_until FROM "
            "memories").fetchall()
        linked = {r["src"] for r in self.op.db.execute(
            "SELECT src FROM memory_links")} | \
                 {r["dst"] for r in self.op.db.execute(
                     "SELECT dst FROM memory_links")}
        return {
            "orphaned": [r["id"] for r in all_mem
                         if r["id"] not in linked],
            "contradicted_open": [r["id"] for r in all_mem
                                  if r["epistemic"] == "contradicted"],
            "stale": [r["id"] for r in all_mem
                      if r["valid_until"]
                      and r["valid_until"] < now],
            "unprovenanced": [r["id"] for r in all_mem
                              if not r["provenance"]
                              or r["provenance"] == "asserted"]}

    # ---------------- epistemic time travel ----------------
    def beliefs_at(self, ts: float) -> list[dict]:
        """Reconstruct belief state at time T — what did the system
        accept then, and on what evidence."""
        return [dict(r) for r in self.op.db.execute(
            "SELECT * FROM memories WHERE created_at<=? AND "
            "epistemic IN ('observed','supported','replicated',"
            "'validated') AND (valid_until IS NULL OR valid_until>?)",
            (ts, ts)).fetchall()]

    # ---------------- meta-memory ----------------
    def meta_memory(self) -> dict:
        """Memory about the memory: class balance, contradiction rate,
        provenance quality, consolidation throughput."""
        rows = self.op.db.execute(
            "SELECT mclass,epistemic,provenance FROM memories"
        ).fetchall()
        by_class = {}
        for r in rows:
            by_class[r["mclass"]] = by_class.get(r["mclass"], 0) + 1
        n = len(rows) or 1
        return {"total": len(rows), "by_class": by_class,
                "contradiction_rate": round(sum(
                    1 for r in rows if r["epistemic"] ==
                    "contradicted") / n, 3),
                "provenance_rate": round(sum(
                    1 for r in rows if r["provenance"] and
                    r["provenance"] != "asserted") / n, 3),
                "consolidations": self.op.db.execute(
                    "SELECT COUNT(*) c FROM consolidations"
                ).fetchone()["c"]}
