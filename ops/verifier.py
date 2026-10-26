"""Verifier — L3's teeth. Self-judging that's a mechanism,
not 'the model looked at it twice.'

From the research base:

  GENERATOR-VERIFIER GAP (RLSR): checking is structurally
    easier than generating — the verifier only checks
    structure: does every claim cite evidence? does every
    rubric criterion get addressed? That's verifiable without
    being smart enough to write the answer.

  RUBRIC VERIFICATION (DeepVerifier): verify() scores each
    rubric criterion independently; the verdict is the WEAKEST
    criterion — one unverified claim sinks the answer, a high
    average doesn't rescue it.

  PROCESS LOCALIZATION (ProcessBench): localize_failure()
    finds the FIRST step that fails its criterion — 'the plan
    broke at step 3' not 'the plan failed.'

  REWARD INFLATION GUARD (Soft-SVeRL): when the same system
    generates AND judges, the yes-rate drifts permissive.
    inflation_check() compares recent acceptance against
    historical baseline — a verifier that starts saying yes
    too much is itself a failure signal.

  DO-BEFORE-JUDGE: judge() records whether the judge first
    attempted the task — a judge that tried the problem grades
    better; the flag makes the evidence-grade honest.

  AREX OUTER LOOP: audit_claims() finds claims without
    evidence references -> the unresolved list IS the next
    research pass. Provisional answer -> audit -> targeted
    follow-up, not 'research more.'
"""
import json
import re
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS rubric_verifications(
  id INTEGER PRIMARY KEY, artifact TEXT, rubric TEXT,
  criterion_scores TEXT, verdict TEXT, judge_attempted INTEGER,
  created_at REAL);
CREATE TABLE IF NOT EXISTS judge_records(
  id INTEGER PRIMARY KEY, artifact TEXT, attempted INTEGER,
  score REAL, created_at REAL);
CREATE TABLE IF NOT EXISTS rubric_versions(
  id INTEGER PRIMARY KEY, thread TEXT, version INTEGER,
  criteria TEXT, retired TEXT, reason TEXT, created_at REAL);
"""


class Verifier:
    def __init__(self, op):
        self.op = op
        self._last = 0.0
        op.db.executescript(SCHEMA)
        op.db.commit()

    def _now(self) -> float:
        t = max(time.time(), self._last + 0.001)
        self._last = t
        return t

    # ---------------- rubric verification ----------------
    def verify(self, artifact: dict, rubric: list[dict],
               judge_attempted: bool = False) -> dict:
        """Each rubric criterion gets scored independently;
        the verdict is the weakest — one unverified claim
        sinks the answer regardless of average quality."""
        scores = {}
        weakest = None
        for crit in rubric:
            cid = crit["id"]
            check = crit.get("check")
            if check is None:
                # criterion without a check is unverifiable — it
                # sinks the answer by design
                scores[cid] = "unverified"
                weakest = cid
                continue
            try:
                scores[cid] = "pass" if check(artifact) \
                    else "fail"
            except Exception:
                scores[cid] = "error"
            if scores[cid] != "pass" and weakest is None:
                weakest = cid
        verdict = ("verified" if weakest is None else
                   f"failed at '{weakest}'")
        cur = self.op.db.execute(
            "INSERT INTO rubric_verifications(artifact,rubric,"
            "criterion_scores,verdict,judge_attempted,created_at)"
            " VALUES(?,?,?,?,?,?)",
            (json.dumps(artifact)[:500],
             json.dumps([c["id"] for c in rubric]),
             json.dumps(scores), verdict, int(judge_attempted),
             self._now()))
        self.op.db.commit()
        return {"verdict": verdict, "scores": scores,
                "weakest": weakest, "id": cur.lastrowid}

    # ---------------- process localization ----------------
    def localize_failure(self, steps: list[dict],
                         criteria: list) -> dict:
        """Walk steps in order; the FIRST failing step is the
        fault — downstream errors are downstream."""
        for i, step in enumerate(steps):
            for crit in criteria:
                if not crit(step):
                    return {"failed_step": i,
                            "step": step.get("action"),
                            "note": "first failure localizes the "
                                    "fault — later steps are "
                                    "downstream"}
        return {"failed_step": None, "note": "all steps pass"}

    # ---------------- judge records ----------------
    def judge(self, artifact: dict, score: float,
              attempted: bool) -> int:
        """A judge that first attempted the task itself grades
        better — record the flag, weight the evidence."""
        cur = self.op.db.execute(
            "INSERT INTO judge_records(artifact,attempted,score,"
            "created_at) VALUES(?,?,?,?)",
            (json.dumps(artifact)[:300], int(attempted), score,
             self._now()))
        self.op.db.commit()
        return cur.lastrowid

    # ---------------- reward inflation guard ----------------
    def inflation_check(self, window: int = 20) -> dict:
        """Soft-SVeRL's failure mode: shared generator/verifier
        makes yes-rate drift permissive. Compare recent vs
        historical acceptance — drift is the signal."""
        rows = self.op.db.execute(
            "SELECT verdict FROM rubric_verifications ORDER BY "
            "created_at").fetchall()
        if len(rows) < 2 * window:
            return {"inflated": False,
                    "reason": f"insufficient data ({len(rows)} "
                              f"< {2*window})"}
        yes = lambda r: r["verdict"] == "verified"
        hist = [yes(r) for r in rows[:-window]]
        recent = [yes(r) for r in rows[-window:]]
        h_rate = sum(hist) / len(hist)
        r_rate = sum(recent) / len(recent)
        inflated = r_rate - h_rate > 0.25
        return {"inflated": inflated,
                "historical_yes": round(h_rate, 3),
                "recent_yes": round(r_rate, 3),
                "drift": round(r_rate - h_rate, 3),
                "note": "verifier getting more permissive is a "
                        "failure signal, not progress"
                if inflated else "within tolerance"}

    # ---------------- AREX outer loop ----------------
    def audit_claims(self, answer: dict) -> dict:
        """Find claims without evidence references — the
        unresolved list IS the next research pass."""
        claims = answer.get("claims", [])
        unresolved = []
        for c in claims:
            text = c.get("text", "") if isinstance(c, dict) \
                else str(c)
            ev = c.get("evidence", []) if isinstance(c, dict) \
                else []
            if not ev:
                unresolved.append(text)
        return {"total_claims": len(claims),
                "resolved": len(claims) - len(unresolved),
                "unresolved": unresolved,
                "next_pass": "targeted research on: " +
                "; ".join(unresolved) if unresolved else
                "no unresolved claims — answer is supported"}

    # ---------------- AREX recursive loop ----------------
    def research_loop(self, question: str, gather_fn,
                      answer_fn, max_passes: int = 4) -> dict:
        """AREX's inner/outer loop:
          inner: gather evidence -> provisional answer
          outer: audit claims -> unresolved -> targeted follow-up
        Runs until the answer is fully supported or the pass
        budget is spent — 'research more' is never the output;
        'here's exactly what's unresolved' is."""
        unresolved = [question]
        passes = 0
        while unresolved and passes < max_passes:
            passes += 1
            evidence = gather_fn(unresolved)
            answer = answer_fn(evidence)
            audit = self.audit_claims(answer)
            unresolved = audit["unresolved"]
        done = not unresolved
        return {"question": question, "passes": passes,
                "done": done,
                "answer": answer if done else None,
                "still_unresolved": unresolved,
                "note": "loop ended with a supported answer"
                if done else
                "budget spent — these claims never got evidence"}

    # ---------------- Red Queen: evolving rubric ----------------
    def evolve_rubric(self, thread: str, new_criteria: list[str],
                      retire: list[str] | None = None,
                      reason: str = "") -> dict:
        """DR Tulu / Red Queen: the evaluator co-evolves with
        what's evaluated. When verified answers keep failing in
        the world, the rubric was too weak — evolve it. Versions
        keep old verdicts interpretable."""
        last = self.op.db.execute(
            "SELECT version,criteria FROM rubric_versions WHERE "
            "thread=? ORDER BY version DESC LIMIT 1",
            (thread,)).fetchone()
        ver = (last["version"] + 1) if last else 1
        cur = self.op.db.execute(
            "INSERT INTO rubric_versions(thread,version,criteria,"
            "retired,reason,created_at) VALUES(?,?,?,?,?,?)",
            (thread, ver, json.dumps(new_criteria),
             json.dumps(retire or []), reason, self._now()))
        self.op.db.commit()
        return {"thread": thread, "version": ver,
                "active": new_criteria,
                "retired": retire or [],
                "note": "the evaluator evolves too — a static "
                        "judge gets gamed"}

    def current_rubric(self, thread: str) -> dict | None:
        r = self.op.db.execute(
            "SELECT * FROM rubric_versions WHERE thread=? ORDER "
            "BY version DESC LIMIT 1", (thread,)).fetchone()
        return ({"version": r["version"],
                 "criteria": json.loads(r["criteria"]),
                 "retired": json.loads(r["retired"])}
                if r else None)
