"""Self-training layer — the RLSF / SeRL / SCoRe / Self-HPO
research made structural on this machine.

Actual gradient updates are out of scope (no GPU, no training
budget) — what IS real here is the STRUCTURE the papers
specify, wired to the existing stack:

  H-STEP / P-STEP (Self-HPO): hp_step() alternates harness
    proposals (H) with policy-update triggers (P). P only
    fires when eos.allow_weight_update() says harness edits
    plateaued — the alternation is real; the gradient step is
    recorded intent, tier-gated.

  SDPO dense feedback: feedback_to_signal() converts textual /
    runtime error feedback into per-step dense rewards — no
    separate reward model, the error TEXT is the signal.

  SCoRe self-correction: self_correct() logs attempt pairs and
    measures the delta — is the second attempt better? The
    structure exists; the 'learn to self-correct' claim needs
    the tier-2 lever.

  SIRLC dual roles: student proposes, teacher critiques — but
    the teacher's critique is stored as an INDEPENDENT record
    (can't see the student's rationale). One model playing both
    roles is only as independent as the separation forces.

  Cost-aware group rank (EvoHarness-RL / GRPO): candidates are
    ranked by relative advantage WITHIN the group minus a cost
    penalty — absolute scores are unreliable across different
    task types; relative advantage transfers.

  Harness-1 stateful offload: offload() moves routine
    bookkeeping into env-side state — the 'policy' shouldn't
    carry what the environment can hold.
"""
import json
import re
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS self_corrections(
  id INTEGER PRIMARY KEY, agent TEXT, attempt1 TEXT,
  attempt2 TEXT, delta REAL, better INTEGER,
  created_at REAL);
CREATE TABLE IF NOT EXISTS teacher_critiques(
  id INTEGER PRIMARY KEY, student_output TEXT, critique TEXT,
  score REAL, rationale_visible INTEGER DEFAULT 0,
  created_at REAL);
CREATE TABLE IF NOT EXISTS hp_cycles(
  id INTEGER PRIMARY KEY, agent TEXT, phase TEXT, result TEXT,
  created_at REAL);
CREATE TABLE IF NOT EXISTS self_tests(
  id INTEGER PRIMARY KEY, failure_desc TEXT, test_case TEXT,
  passed INTEGER, created_at REAL);
CREATE TABLE IF NOT EXISTS offloaded_state(
  key TEXT PRIMARY KEY, value TEXT, agent TEXT,
  updated_at REAL);
"""


class SelfTrain:
    def __init__(self, op):
        self.op = op
        self._last = 0.0
        op.db.executescript(SCHEMA)
        op.db.commit()

    def _now(self) -> float:
        t = max(time.time(), self._last + 0.001)
        self._last = t
        return t

    # ---------------- SDPO: error text -> dense signal ----------------
    def feedback_to_signal(self, step: dict,
                           feedback: str) -> dict:
        """Dense reward from error text — 'step 3 parsed wrong
        field' is a signal for step 3, not a flat failure."""
        low = feedback.lower()
        err_words = ("error", "fail", "wrong", "crash", "timeout",
                     "denied", "miss", "invalid", "exception")
        hits = sum(1 for w in err_words if w in low)
        # a step mentioned BY NAME in the feedback gets the blame
        step_id = step.get("action", "")
        targeted = step_id and step_id.lower() in low
        reward = -1.0 if targeted else (-0.5 * hits)
        return {"step": step_id, "reward": reward,
                "targeted": bool(targeted),
                "note": "dense per-step signal from error text, "
                        "no reward model"}

    # ---------------- SCoRe: attempt pairs ----------------
    def self_correct(self, agent: str, attempt1: str,
                     attempt2: str, score_fn) -> dict:
        """Log the correction pair and measure the delta — did
        the self-critique actually help?"""
        s1, s2 = score_fn(attempt1), score_fn(attempt2)
        delta = s2 - s1
        self.op.db.execute(
            "INSERT INTO self_corrections(agent,attempt1,"
            "attempt2,delta,better,created_at) VALUES(?,?,?,?,?,?)",
            (agent, attempt1[:300], attempt2[:300], delta,
             int(delta > 0), self._now()))
        self.op.db.commit()
        return {"delta": round(delta, 3), "better": delta > 0,
                "note": "self-correction measured, not assumed"}

    def correction_rate(self, agent: str) -> dict:
        """Is this agent's self-correction actually working?
        If attempts don't improve, the loop is theater."""
        rows = self.op.db.execute(
            "SELECT better FROM self_corrections WHERE agent=?",
            (agent,)).fetchall()
        if not rows:
            return {"agent": agent, "n": 0, "rate": None}
        rate = sum(r["better"] for r in rows) / len(rows)
        return {"agent": agent, "n": len(rows),
                "improvement_rate": round(rate, 3),
                "verdict": "self-correction works" if rate > .5
                else "self-correction is theater"}

    # ---------------- SIRLC: dual roles, independent ----------------
    def teacher_critique(self, student_output: str,
                         critique: str, score: float,
                         rationale_visible: bool = False) -> int:
        """Student proposes; teacher scores. rationale_visible
        tracks whether the teacher saw the student's reasoning —
        a critique informed by the answer's justification is
        weaker evidence than a blind one."""
        cur = self.op.db.execute(
            "INSERT INTO teacher_critiques(student_output,"
            "critique,score,rationale_visible,created_at) "
            "VALUES(?,?,?,?,?)",
            (student_output[:300], critique, score,
             int(rationale_visible), self._now()))
        self.op.db.commit()
        return cur.lastrowid

    # ---------------- Self-HPO alternation ----------------
    def hp_step(self, agent: str, phase: str,
                result: dict) -> dict:
        """Alternate H (harness proposal) and P (policy trigger)
        phases. P only fires when the EOS plateau gate allows —
        the ALTERNATION is real; the gradient step is a recorded,
        tier-gated trigger."""
        if phase not in ("H", "P"):
            raise ValueError("phase must be 'H' or 'P'")
        self.op.db.execute(
            "INSERT INTO hp_cycles(agent,phase,result,created_at)"
            " VALUES(?,?,?,?)",
            (agent, phase, json.dumps(result), self._now()))
        self.op.db.commit()
        if phase == "P":
            from .eos import EOSSubstrate
            gate = EOSSubstrate(self.op).allow_weight_update(agent)
            return {"phase": "P", "unlocked": gate["allow"],
                    "action": "weight update RECORDED (tier-2 "
                    "gated)" if gate["allow"] else
                    "plateau not reached — P-step deferred to H"}
        return {"phase": "H", "action": "harness proposal"}

    # ---------------- GRPO-style group rank ----------------
    def group_rank(self, candidates: list[dict]) -> list[dict]:
        """Relative advantage within the group, cost-penalized.
        Absolute scores don't transfer across task types;
        'better than the rest of this batch' does."""
        if not candidates:
            return []
        scores = [c["score"] for c in candidates]
        mean = sum(scores) / len(scores)
        var = sum((s - mean) ** 2 for s in scores) / len(scores)
        std = max(var ** 0.5, 1e-6)
        ranked = []
        for c in candidates:
            adv = (c["score"] - mean) / std
            net = adv - 0.3 * c.get("cost", 0.0) / max(mean, 0.1)
            ranked.append({**c, "advantage": round(adv, 3),
                           "net_advantage": round(net, 3)})
        ranked.sort(key=lambda x: -x["net_advantage"])
        return ranked

    # ---------------- SeRL: self-generated tests ----------------
    def self_test(self, failure_desc: str,
                  case: dict) -> dict:
        """The system writes its own regression cases from
        failures — SeRL's self-generated training data."""
        cur = self.op.db.execute(
            "INSERT INTO self_tests(failure_desc,test_case,created_at)"
            " VALUES(?,?,?)",
            (failure_desc, json.dumps(case), self._now()))
        self.op.db.commit()
        return {"case_id": cur.lastrowid,
                "note": "self-generated from a real failure, "
                        "not hand-written"}

    # ---------------- Harness-1: env-side working memory ----------------
    def offload(self, key: str, value: dict,
                agent: str) -> dict:
        """Routine bookkeeping lives environment-side — the
        policy carries decisions, not state."""
        self.op.db.execute(
            "INSERT INTO offloaded_state(key,value,agent,"
            "updated_at) VALUES(?,?,?,?) ON CONFLICT(key) DO "
            "UPDATE SET value=excluded.value,updated_at="
            "excluded.updated_at",
            (key, json.dumps(value), agent, self._now()))
        self.op.db.commit()
        return {"offloaded": key,
                "note": "state held env-side, not in-context"}

    def recall_offload(self, key: str) -> dict | None:
        r = self.op.db.execute(
            "SELECT value FROM offloaded_state WHERE key=?",
            (key,)).fetchone()
        return json.loads(r["value"]) if r else None
