"""AI-EOS — the self-improvement substrate under AEAN/Apodex.

Four layers, each a mechanism, per the spec's build order
(L1 -> L3 -> L2 -> L4):

  L1 RECOVERY: trajectories logged as action-decision graphs.
    match_recovery() finds the successful trajectory sharing the
    longest common prefix and returns the EDIT PATH — 'change
    step N from X to Y' — one-shot, no reflection loop.

  L2 HARNESS: six editable control dims (retry, parse, dispatch,
    prompt, tools, memory). Weakness Mining -> Proposal ->
    Validation. The WEIGHT-UPDATE lever exists but is GATED:
    allow_weight_update() only fires after N consecutive harness
    proposals failed to beat baseline — scaffold edits plateau
    first, weights earn their cost later (SIA's own finding).

  L3 GOVERNANCE: matched-budget validation — a harness edit
    beats a do-nothing baseline under the SAME budget or it
    doesn't ship. Dense subtask grading: partial credit, not
    binary pass/fail — 'got 80% there' is distinguishable from
    'produced nothing'.

  L4 DISCOVERY: register_primitive() stores a new
    representational primitive as 'candidate'. It's unverifiable
    noise until promote() with real evidence — candidate
    primitives CANNOT be consumed by venture decisions
    (the verifier gap, handled conservatively).

The honest scope: harness edits and trajectory graphs run here;
actual weight updates are a TIER-2 capability gated by plateau —
the lever exists, the trigger is real, the training is out of
scope for this machine.
"""
import json
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS trajectories(
  id INTEGER PRIMARY KEY, agent TEXT, outcome TEXT,
  steps TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS harness_config(
  id INTEGER PRIMARY KEY, agent TEXT, dim TEXT, config TEXT,
  version INTEGER, created_at REAL);
CREATE TABLE IF NOT EXISTS proposals(
  id INTEGER PRIMARY KEY, agent TEXT, dim TEXT, edit TEXT,
  weakness TEXT, status TEXT DEFAULT 'proposed',
  score REAL, baseline_score REAL, created_at REAL);
CREATE TABLE IF NOT EXISTS experience_bank(
  id INTEGER PRIMARY KEY, agent TEXT, kind TEXT, diagnosis TEXT,
  pattern TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS primitives(
  id INTEGER PRIMARY KEY, name TEXT, fields TEXT,
  status TEXT DEFAULT 'candidate', evidence TEXT,
  created_at REAL);
CREATE TABLE IF NOT EXISTS progress_grades(
  id INTEGER PRIMARY KEY, thread TEXT, subtasks_done INTEGER,
  subtasks_total INTEGER, grade REAL, created_at REAL);
"""

DIMS = ("retry", "parse", "dispatch", "prompt", "tools", "memory")
PLATEAU_N = 3          # consecutive failed proposals before
                       # the weight-update lever unlocks


class EOSSubstrate:
    def __init__(self, op):
        self.op = op
        self._last = 0.0
        op.db.executescript(SCHEMA)
        op.db.commit()

    def _now(self) -> float:
        t = max(time.time(), self._last + 0.001)
        self._last = t
        return t

    # ---------------- L1: recovery ----------------
    def log_trajectory(self, agent: str, steps: list[dict],
                       outcome: str) -> int:
        """outcome: 'success'|'failure'. Steps are action-decision
        graph nodes."""
        cur = self.op.db.execute(
            "INSERT INTO trajectories(agent,outcome,steps,"
            "created_at) VALUES(?,?,?,?)",
            (agent, outcome, json.dumps(steps), self._now()))
        self.op.db.commit()
        return cur.lastrowid

    def match_recovery(self, trajectory_id: int) -> dict:
        """EMG-style one-shot: find the success sharing the
        longest common prefix; the first divergence IS the edit."""
        t = self.op.db.execute(
            "SELECT * FROM trajectories WHERE id=?",
            (trajectory_id,)).fetchone()
        if not t or t["outcome"] != "failure":
            return {"edit": None, "reason": "not a failure"}
        steps = json.loads(t["steps"])
        best = None
        for r in self.op.db.execute(
                "SELECT * FROM trajectories WHERE agent=? AND "
                "outcome='success'", (t["agent"],)).fetchall():
            ws = json.loads(r["steps"])
            i = 0
            while i < min(len(steps), len(ws)) and \
                    steps[i].get("action") == ws[i].get("action"):
                i += 1
            if best is None or i > best[0]:
                best = (i, r, ws)
        if not best or best[0] == 0:
            return {"edit": None,
                    "reason": "no matching success — escalate"}
        i, r, ws = best
        return {"edit": {"at_step": i,
                         "change_from": steps[i] if i < len(steps)
                         else None,
                         "change_to": ws[i] if i < len(ws) else
                         None},
                "matched_trajectory": r["id"],
                "common_prefix": i,
                "note": "one-shot edit, no reflection loop"}

    # ---------------- L2: harness ----------------
    def propose_edit(self, agent: str, dim: str, edit: dict,
                     weakness: str) -> int:
        """Weakness Mining -> Proposal. Validation is separate —
        a proposal is not a deployment."""
        if dim not in DIMS:
            raise ValueError(f"dim '{dim}' not in {DIMS}")
        cur = self.op.db.execute(
            "INSERT INTO proposals(agent,dim,edit,weakness,"
            "created_at) VALUES(?,?,?,?,?)",
            (agent, dim, json.dumps(edit), weakness, self._now()))
        self.op.db.commit()
        return cur.lastrowid

    def validate(self, proposal_id: int, score: float,
                 baseline_score: float, budget: float) -> dict:
        """L3 matched-budget gate: the edit must beat the
        do-nothing baseline under the SAME budget. If it doesn't,
        it never ships — 'the harness got smarter' and 'you
        spent more compute' are only separable this way."""
        self.op.db.execute(
            "UPDATE proposals SET score=?,baseline_score=?,"
            "status=? WHERE id=?",
            (score, baseline_score,
             "accepted" if score > baseline_score else "rejected",
             proposal_id))
        self.op.db.commit()
        accepted = score > baseline_score
        return {"proposal": proposal_id, "accepted": accepted,
                "margin": round(score - baseline_score, 3),
                "budget": budget,
                "rule": "matched-budget: beat do-nothing or die"}

    def allow_weight_update(self, agent: str) -> dict:
        """The SIA lever, gated: weights only earn their cost once
        scaffold edits have plateaued (PLATEAU_N consecutive
        proposals that failed to beat baseline)."""
        recent = self.op.db.execute(
            "SELECT status FROM proposals WHERE agent=? ORDER BY "
            "id DESC LIMIT ?", (agent, PLATEAU_N)).fetchall()
        failed = sum(1 for r in recent
                     if r["status"] == "rejected")
        plateau = len(recent) == PLATEAU_N and failed == PLATEAU_N
        return {"agent": agent, "plateau": plateau,
                "failed_edits": failed,
                "allow": plateau,
                "tier": 2 if plateau else 1,
                "note": "weight updates are tier-2 — they unlock "
                        "only when harness edits stop moving the "
                        "number" if plateau else
                        "harness levers still live"}

    def experience(self, agent: str, kind: str, diagnosis: str,
                   pattern: dict) -> int:
        """Dual-layer bank: 'case' = this-run diagnosis; 'global'
        = distilled cross-run pattern."""
        if kind not in ("case", "global"):
            raise ValueError("kind must be 'case' or 'global'")
        cur = self.op.db.execute(
            "INSERT INTO experience_bank(agent,kind,diagnosis,"
            "pattern,created_at) VALUES(?,?,?,?,?)",
            (agent, kind, diagnosis, json.dumps(pattern),
             self._now()))
        self.op.db.commit()
        return cur.lastrowid

    # ---------------- L3: dense grading ----------------
    def grade(self, thread: str, done: int, total: int) -> dict:
        """Partial credit — '80% of a validated opportunity' is
        distinguishable from 'produced nothing'."""
        g = done / max(total, 1)
        self.op.db.execute(
            "INSERT INTO progress_grades(thread,subtasks_done,"
            "subtasks_total,grade,created_at) VALUES(?,?,?,?,?)",
            (thread, done, total, g, self._now()))
        self.op.db.commit()
        return {"thread": thread, "grade": round(g, 3),
                "distinction": "dense progress, not binary "
                "pass/fail"}

    # ---------------- L4: discovery ----------------
    def register_primitive(self, name: str,
                           fields: dict) -> int:
        """A new representational primitive enters as CANDIDATE —
        the vocabulary gap acknowledged, the verifier gap
        enforced."""
        cur = self.op.db.execute(
            "INSERT INTO primitives(name,fields,created_at) "
            "VALUES(?,?,?)",
            (name, json.dumps(fields), self._now()))
        self.op.db.commit()
        return cur.lastrowid

    def promote_primitive(self, pid: int,
                          evidence: dict) -> dict:
        """A candidate primitive only becomes usable with real
        evidence — 'new market category' outputs never reach
        spend decisions un-vetted."""
        verified = self.op.db.execute(
            "UPDATE primitives SET status='verified',evidence=? "
            "WHERE id=? AND status='candidate'", (json.dumps(evidence), pid))
        self.op.db.commit()
        if verified.rowcount != 1:
            raise PermissionError(f"primitive {pid} is not a candidate")
        return {"primitive": pid, "status": "verified"}

    def consume_primitive(self, pid: int) -> dict:
        """Decisions may only consume VERIFIED primitives — the
        verifier gap handled conservatively."""
        r = self.op.db.execute(
            "SELECT * FROM primitives WHERE id=?",
            (pid,)).fetchone()
        if not r:
            raise ValueError("no such primitive")
        if r["status"] != "verified":
            return {"usable": False,
                    "reason": f"'{r['name']}' is "
                    f"{r['status']} — unvetted primitives "
                    "can't reach decisions"}
        return {"usable": True, "name": r["name"],
                "fields": json.loads(r["fields"])}
