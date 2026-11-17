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

from .kernel import PermissionDenied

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
  id INTEGER PRIMARY KEY, venture_id INTEGER, name TEXT, preconditions TEXT,
  steps TEXT, validation TEXT, failure_conditions TEXT,
  rollback TEXT, success_rate REAL DEFAULT 0.5, uses INTEGER
  DEFAULT 0, created_at REAL);
CREATE TABLE IF NOT EXISTS prospective(
  id INTEGER PRIMARY KEY, venture_id INTEGER, trigger_desc TEXT, action TEXT,
  due_at REAL, status TEXT DEFAULT 'pending', created_at REAL);
CREATE TABLE IF NOT EXISTS consolidations(
  id INTEGER PRIMARY KEY, venture_id INTEGER, episode_ids TEXT, semantic_id INTEGER,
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
# Consolidation can never raise a claim's epistemic status above its
# weakest source: a cluster of guesses stays a guess. Ordered weakest
# -> strongest for floor propagation; statuses that require_current()
# already rejects (-1) can never win a floor.
EPISTEMIC_FLOOR = {"missing": -1, "contradicted": -1, "deprecated": -1,
                   "rejected": -1, "counterfactual": 0, "proxy": 1,
                   "hypothesized": 2, "inferred": 3, "reported": 4,
                   "observed": 5, "supported": 6, "replicated": 7,
                   "validated": 8}
# A consolidation is at most an INFERENCE — generalizing N episodes,
# however strong, does not itself validate the generalization.
CONSOLIDATION_CEILING = "inferred"


class MemorySystem:
    def __init__(self, op, venture_id: int | None = None,
                 principal_id: str | None = None):
        self.op = op
        self.vid = venture_id
        self.principal_id = principal_id
        self._last_ts = 0.0
        op.db.executescript(SCHEMA)
        cols = {r['name'] for r in op.db.execute(
            'PRAGMA table_info(memories)')}
        if 'venture_id' not in cols:
            op.db.execute('ALTER TABLE memories ADD COLUMN '
                          'venture_id INTEGER')
        if 'prev_epistemic' not in cols:
            op.db.execute("ALTER TABLE memories ADD COLUMN "
                          "prev_epistemic TEXT")
        for table in ("procedures", "prospective", "consolidations"):
            table_cols = {r['name'] for r in op.db.execute(
                f'PRAGMA table_info({table})')}
            if 'venture_id' not in table_cols:
                op.db.execute(
                    f'ALTER TABLE {table} ADD COLUMN venture_id INTEGER')
        op.db.commit()
        # NULL = unknown legacy ownership: stays quarantined — a
        # scoped system never sees it, only unscoped operator use

    def _tenant_layer_initialized(self) -> bool:
        return bool(self.op.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND "
            "name='tenant_venture_ownership'").fetchone())

    def _require_scoped(self) -> None:
        if self.vid is None and self._tenant_layer_initialized():
            raise PermissionDenied(
                'tenant memory access requires an explicit venture')

    def _authorize_read(self) -> None:
        self._require_scoped()
        if self.vid is not None:
            self.op.require_tenant_read(
                self.vid, self.principal_id, 'research')

    def _authorize_write(self, action: str = 'research:write',
                         needed: int = 1) -> None:
        self._require_scoped()
        if self.vid is not None:
            self.op.require_tenant_access(
                self.vid, self.principal_id, action, needed)

    def _scope(self) -> tuple[str, list]:
        self._authorize_read()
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
        self._authorize_write()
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
        self._authorize_write()
        cur = self.op.db.execute(
            "INSERT INTO procedures(venture_id,name,preconditions,steps,"
            "validation,failure_conditions,rollback,created_at)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (self.vid, name, json.dumps(preconditions), json.dumps(steps),
             validation, json.dumps(failure_conditions), rollback,
             time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def schedule(self, trigger_desc: str, action: str,
                 due_at: float | None = None) -> int:
        """Prospective memory — 'remember to do X later' is a real
        object, not a hope."""
        self._authorize_write()
        cur = self.op.db.execute(
            "INSERT INTO prospective(venture_id,trigger_desc,action,due_at,"
            "status,created_at) VALUES(?,?,?,?,'pending',?)",
            (self.vid, trigger_desc, action, due_at, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    def due(self) -> list[dict]:
        self._authorize_read()
        scope, args = self._scope()
        return [dict(r) for r in self.op.db.execute(
            "SELECT * FROM prospective WHERE status='pending' AND "
            "(due_at IS NULL OR due_at<=?)" + scope,
            [time.time()] + args).fetchall()]

    # ---------------- graph ----------------
    def link(self, src: int, dst: int, rel: str) -> int:
        self._authorize_write()
        if rel not in RELS:
            raise ValueError(f"rel must be in {RELS}")
        a, b = self._owned_memory(src), self._owned_memory(dst)
        if a['venture_id'] != b['venture_id']:
            raise PermissionError('memory links cannot cross venture ownership')
        if rel in ('depends_on', 'derived_from', 'generalizes'):
            level = max(ACCESS.index(a['access_class']), ACCESS.index(b['access_class']))
            for mid in self._dependents(src):
                existing=self._owned_memory(mid)
                self.op.db.execute('UPDATE memories SET access_class=? WHERE id=?',
                                  (ACCESS[max(level,ACCESS.index(existing['access_class']))],mid))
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

    def _owned_memory(self, mid):
        sc, args = self._scope()
        row = self.op.db.execute('SELECT * FROM memories WHERE id=?' + sc, [mid] + args).fetchone()
        if row is None:
            raise PermissionError('unknown or foreign memory')
        return row

    def _dependents(self, mid):
        self._owned_memory(mid)
        found, todo = {mid}, [mid]
        while todo:
            parent = todo.pop()
            for row in self.op.db.execute("SELECT src FROM memory_links WHERE dst=? AND rel IN ('depends_on','derived_from','generalizes')", (parent,)):
                self._owned_memory(row['src'])
                if row['src'] not in found:
                    found.add(row['src']); todo.append(row['src'])
        return sorted(found)

    def invalidate(self, mid, reason='corrected or expired'):
        """Invalidate a premise and every registered dependent; retain history."""
        self._authorize_write('research:correct', 1)
        ids = self._dependents(mid)
        with self.op._tx('memory_invalidated', 'memory', mid, reason=reason, affected=ids):
            now = self._now()
            self.op.db.executemany("UPDATE memories SET prev_epistemic=COALESCE(prev_epistemic,epistemic),epistemic='deprecated',confidence=0,valid_until=? WHERE id=?",
                                  [(now, i) for i in ids])
        return ids

    def delete(self, mid):
        """Purge registered derivatives as well as the source, in one
        transaction. Returns a manifest: registered stores are emptied,
        but artifacts the deleted rows cited (locators, snapshots,
        exports) are NOT physically removed — the operator must handle
        those. Reporting them is how 'deleted' stays honest."""
        self._authorize_write('research:delete', 2)
        ids = set(self._dependents(mid))
        while True:
            replacements={r['dst'] for r in self.op.db.execute("SELECT src,dst FROM memory_links WHERE rel='resolved_by'") if r['src'] in ids}
            more=set().union(*(set(self._dependents(i)) for i in replacements)) if replacements else set()
            if more <= ids: break
            ids |= more
        ids=sorted(ids)
        # collect the provenance of everything about to be purged so
        # cited external material can be reported, not quietly orphaned
        rows = [self.op.db.execute(
            'SELECT source,provenance,venture_id FROM memories WHERE id=?',
            (i,)).fetchone() for i in ids]
        owners = {r['venture_id'] for r in rows}
        srcs = {v for r in rows for v in (r['source'], r['provenance'])
                if v}
        external = []
        if self.op.db.execute("SELECT 1 FROM sqlite_master WHERE "
                              "name='artifacts'").fetchone():
            for a in self.op.db.execute(
                    'SELECT id,source_id,locator,venture_id FROM artifacts'):
                # Unscoped use is the explicit operator-wide maintenance API.
                if (self.vid is None or a['venture_id'] in owners) and (a['source_id'] in srcs or a['locator'] in srcs):
                    external.append({'artifact_id': a['id'],
                                     'source_id': a['source_id'],
                                     'locator': a['locator']})
        with self.op._tx('memory_deleted', 'memory', mid, affected=ids,
                         external_copies=len(external)):
            for i in ids:
                self.op.db.execute('DELETE FROM memory_links WHERE src=? OR dst=?', (i, i))
                self.op.db.execute('DELETE FROM consolidations WHERE semantic_id=?', (i,))
                self.op.db.execute('DELETE FROM memories WHERE id=?', (i,))
        return {'deleted': ids,
                'external_copies': external,
                'physical_deletion': 'registered stores only — '
                    'locators/snapshots above require operator removal'}

    def correct(self, mid, content, reason='source corrected'):
        """Replace a premise and invalidate old derivatives without rewriting history."""
        self._authorize_write('research:correct', 1)
        old=self._owned_memory(mid)
        if not isinstance(content,str) or not content.strip(): raise ValueError('correction text required')
        ids=self._dependents(mid)
        now=self._now()
        with self.op._tx('memory_corrected','memory',mid,affected=ids):
            self.op.db.executemany("UPDATE memories SET prev_epistemic=COALESCE(prev_epistemic,epistemic),epistemic='deprecated',confidence=0,valid_until=? WHERE id=?",[(now,i) for i in ids])
            new=self.op.db.execute('''INSERT INTO memories(venture_id,mclass,content,epistemic,confidence,source,provenance,importance,valid_from,access_class,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)''',(old['venture_id'],old['mclass'],content,'reported',0,old['source'],
                    'correction',old['importance'],now,old['access_class'],now)).lastrowid
            self.op.db.execute("INSERT INTO memory_links(src,dst,rel,created_at) VALUES(?,?,'resolved_by',?)",(mid,new,now))
        return {'replacement_id':new,'invalidated':ids,'verification':'reported, not automatically verified'}

    def require_current(self, ids):
        """Execution-time check of a conclusion and its complete premise graph."""
        seen, todo = set(), list(ids)
        while todo:
            mid = todo.pop()
            if mid in seen: continue
            seen.add(mid)
            row = self._owned_memory(mid)
            if row['epistemic'] in ('deprecated','rejected','contradicted','missing') or (
                    row['valid_until'] is not None and row['valid_until'] <= time.time()):
                raise PermissionError('memory premise is expired or invalidated')
            todo.extend(r['dst'] for r in self.op.db.execute(
                "SELECT dst FROM memory_links WHERE src=? AND rel IN ('depends_on','derived_from','generalizes')", (mid,)))
        return sorted(seen)

    def related(self, mid: int, rel: str | None = None) -> list[dict]:
        self._owned_memory(mid)
        q = ("SELECT m.*, l.rel FROM memory_links l JOIN memories m "
             "ON m.id=l.dst WHERE l.src=?")
        args = [mid]
        if rel:
            q += " AND l.rel=?"; args.append(rel)
        visible = {r['id'] for r in self._visible_rows()}
        if mid not in visible:
            raise PermissionError('memory exceeds reader clearance')
        return [dict(r) for r in self.op.db.execute(q, args).fetchall() if r['id'] in visible]

    def _visible_rows(self, clearance='internal'):
        """One ownership/clearance boundary for every memory read surface."""
        if clearance not in ACCESS:
            raise ValueError('unknown memory clearance')
        scope, args = self._scope()
        ceiling = ACCESS.index(clearance)
        return [dict(r) for r in self.op.db.execute('SELECT * FROM memories WHERE 1=1' + scope, args)
                if r['access_class'] in ACCESS and ACCESS.index(r['access_class']) <= ceiling]

    # ---------------- belief separation ----------------
    def promote_to_belief(self, memory_id: int, *, clearance='internal') -> dict:
        """Memory can say 'this happened'; belief requires status.
        An unverified memory never silently becomes a belief."""
        self.require_current([memory_id])
        if memory_id not in {r['id'] for r in self._visible_rows(clearance)}:
            raise PermissionError('memory exceeds reader clearance')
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
                 limit: int = 5, clearance: str = "internal",
                 epistemic: list[str] | None = None) -> list[dict]:
        """Multi-dimensional: semantic overlap + recency + importance
        + confidence + failure boost. Stale memories marked, never
        silently current.

        clearance caps the access_class returned: an 'internal' caller
        cannot be handed 'private' or 'sensitive' rows. Classification
        is an authorization boundary, not a ranking signal."""
        if clearance not in ACCESS:
            raise ValueError(f"clearance must be in {ACCESS}")
        ceiling = ACCESS.index(clearance)
        if epistemic is not None and (
                not epistemic or any(e not in EPISTEMIC
                                     for e in epistemic)):
            raise ValueError(f"epistemic filter must be within {EPISTEMIC}")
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
            if epistemic is not None and r["epistemic"] not in epistemic:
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
        out.sort(key=lambda x: (-x["score"], x["id"]))
        # touch access counts for retrieval-frequency retention
        for d in out[:limit]:
            self.op.db.execute(
                "UPDATE memories SET access_count=access_count+1 "
                "WHERE id=?", (d["id"],))
        self.op.db.commit()
        return out[:limit]

    # ---------------- active navigation ----------------
    def navigate(self, query: str,
                 granularity: str | None = None, *, clearance='internal') -> dict:
        """Memory as a structured ACTION SPACE (NapMem-style):
        the agent picks a granularity level — raw episodic,
        typed records, consolidated summaries, or profile —
        and inspects evidence before answering, instead of
        being handed pre-selected context.

        The navigation itself is logged: WHICH granularity was
        chosen and WHAT was inspected is auditable — retrieval
        is a decision, not plumbing."""
        visible = sorted((r for r in self._visible_rows(clearance)
                          if r['epistemic'] not in ('deprecated','rejected')),
                         key=lambda r: r['created_at'], reverse=True)
        pyramid = {
            'profile': lambda: self.meta_memory(clearance=clearance),
            'summary': lambda: [r for r in visible if r['mclass']=='semantic'][:10],
            'typed': lambda: self.retrieve(query, limit=10, clearance=clearance),
            'raw': lambda: [r for r in visible if r['mclass']=='episodic'][:20],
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
        visible = {r['id'] for r in self._visible_rows()}
        return self.related(mid, "contradicts") + [
            dict(r) for r in self.op.db.execute(
                "SELECT m.*, l.rel FROM memory_links l JOIN memories "
                "m ON m.id=l.src WHERE l.dst=? AND l.rel="
                "'contradicts'", (mid,)).fetchall() if r['id'] in visible]

    # ---------------- consolidation ----------------
    def consolidate(self, episode_ids: list[int],
                    semantic_claim: str) -> int:
        """Episodes -> semantic knowledge. The new memory carries
        'generalizes' links back to every episode it abstracts."""
        self._authorize_write()
        if not episode_ids:
            raise ValueError('consolidation requires source memories')
        sources = [self._owned_memory(eid) for eid in episode_ids]
        owners = {r['venture_id'] for r in sources}
        if len(owners) != 1:
            raise PermissionError('cannot consolidate different venture owners')
        self.require_current(episode_ids)
        access = max((r['access_class'] for r in sources), key=ACCESS.index)
        expiries = [r['valid_until'] for r in sources if r['valid_until'] is not None]
        floor = min(EPISTEMIC_FLOOR[r['epistemic']] for r in sources)
        if floor < 0:
            raise PermissionError('dead epistemic status cannot ground a consolidation')
        ceiling = EPISTEMIC_FLOOR[CONSOLIDATION_CEILING]
        epistemic = next(e for e, s in EPISTEMIC_FLOOR.items()
                         if s == min(floor, ceiling))
        confidence = min(r['confidence'] for r in sources)
        target = MemorySystem(
            self.op, sources[0]['venture_id'], self.principal_id)
        mem = target.admit(semantic_claim, mclass="semantic", access_class=access,
                         valid_until=min(expiries) if expiries else None,
                         importance=0.8, epistemic=epistemic,
                         confidence=confidence,
                         provenance="consolidation")
        if not mem["stored"]:
            return -1
        sid = mem["id"]
        for eid in episode_ids:
            self.link(sid, eid, "generalizes")
        self.op.db.execute(
            "INSERT INTO consolidations(venture_id,episode_ids,semantic_id,"
            "note,created_at) VALUES(?,?,?,?,?)",
            (self.vid, json.dumps(episode_ids), sid, "consolidation",
             time.time()))
        self.op.db.commit()
        return sid

    # ---------------- consolidation fidelity ----------------
    _FIDELITY_STOP = frozenset(
        "with that this from were have been they their into under "
        "when what said also each them then than some over such "
        "will would could about there where which while".split())

    @classmethod
    def _sig_tokens(cls, text: str) -> set:
        return {t for t in (w.strip(",.:;!?()[]{}\"'")
                            for w in text.lower().split())
                if len(t) >= 4 and t not in cls._FIDELITY_STOP}

    def consolidation_fidelity(self, *, clearance='internal') -> list[dict]:
        """Replay check: does the semantic memory still carry the
        content of every episode it generalizes? Mechanical token
        overlap, not a judge — each source episode must share at
        least one significant token with the claim it was compressed
        into. A failed check means the compression lost the episode:
        sources stay, the semantic memory is flagged, never deleted
        here."""
        visible = {r['id'] for r in self._visible_rows(clearance)}
        scope, args = self._scope()
        out = []
        for c in self.op.db.execute(
                'SELECT id,episode_ids,semantic_id FROM consolidations '
                'WHERE 1=1' + scope, args):
            if c['semantic_id'] not in visible:
                continue
            sem = self._owned_memory(c['semantic_id'])
            claim_toks = self._sig_tokens(sem['content'])
            episodes = json.loads(c['episode_ids'])
            overlaps, missing = [], []
            for eid in episodes:
                ep = self.op.db.execute(
                    'SELECT content FROM memories WHERE id=?',
                    (eid,)).fetchone()
                if ep is None:
                    missing.append(eid)
                    continue
                shared = len(self._sig_tokens(ep['content']) & claim_toks)
                overlaps.append(shared / max(len(self._sig_tokens(
                    ep['content'])), 1) if shared else 0.0)
            out.append({
                'consolidation_id': c['id'],
                'semantic_id': c['semantic_id'],
                'epistemic': sem['epistemic'],
                'n_episodes': len(episodes),
                'missing_sources': missing,
                'min_token_overlap': round(min(overlaps), 3)
                if overlaps else 0.0,
                'mean_token_overlap': round(
                    sum(overlaps) / len(overlaps), 3) if overlaps else 0.0,
                'ok': not missing and all(o > 0 for o in overlaps)})
        return out

    # ---------------- decay + integrity ----------------
    def decay_report(self, *, clearance='internal') -> list[dict]:
        """Retention = access frequency + importance + validation +
        failure — never mere age. A 10-year-old failure outranks
        yesterday's trivia."""
        rows = self._visible_rows(clearance)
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

    def integrity_audit(self, *, clearance='internal') -> dict:
        """What am I forgetting? Orphaned, unresolved contradictions,
        stale, unprovenanced — memory is fallible infrastructure."""
        now = time.time()
        all_mem = self._visible_rows(clearance)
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
    def beliefs_at(self, ts: float, *, clearance='internal') -> list[dict]:
        """Reconstruct belief state at time T — what did the system
        accept THEN, and on what evidence. Deprecation rewrites
        epistemic in place, so rows deprecated *after* T are counted
        by the status they carried at T (preserved in prev_epistemic),
        not the status they carry now."""
        visible = {r['id'] for r in self._visible_rows(clearance)}
        return [dict(r) for r in self.op.db.execute(
            "SELECT * FROM memories WHERE created_at<=? AND "
            "(valid_until IS NULL OR valid_until>?) AND ("
            "epistemic IN ('observed','supported','replicated','validated') OR "
            "(epistemic='deprecated' AND prev_epistemic IN "
            "('observed','supported','replicated','validated')))",
            (ts, ts)).fetchall() if r['id'] in visible]

    # ---------------- meta-memory ----------------
    def meta_memory(self, *, clearance='internal') -> dict:
        """Memory about the memory: class balance, contradiction rate,
        provenance quality, consolidation throughput."""
        rows = self._visible_rows(clearance)
        visible = {r['id'] for r in rows}
        by_class = {}
        for r in rows:
            by_class[r["mclass"]] = by_class.get(r["mclass"], 0) + 1
        n = len(rows) or 1
        scope, args = self._scope()
        return {"total": len(rows), "by_class": by_class,
                "contradiction_rate": round(sum(
                    1 for r in rows if r["epistemic"] ==
                    "contradicted") / n, 3),
                "provenance_rate": round(sum(
                    1 for r in rows if r["provenance"] and
                    r["provenance"] != "asserted") / n, 3),
                "consolidations": sum(
                    r['semantic_id'] in visible for r in self.op.db.execute(
                        'SELECT semantic_id FROM consolidations WHERE 1=1' +
                        scope, args))}
