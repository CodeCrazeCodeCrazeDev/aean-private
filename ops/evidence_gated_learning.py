"""evidence-gated-learning-v1 — reproduce, confirm, deploy, roll back (07).

Wraps ``ops.self_improve.SelfImproveLoop`` so a candidate model/decision
change is promoted only after:
- reproduction: a rerun with identical code ref, data ref and seeds lands
  within tolerance of the original measurement;
- independent confirmation: a registered agent other than the original
  runner, same code/data refs, disjoint seeds, meets the locked evaluation
  contract (direction, baseline + min_delta, min_samples);
- the existing SelfImproveLoop gates (frozen held-out, canary, review,
  rollback rehearsal).
After promotion the deployment is monitored against an operator guard
floor; a breach rolls back automatically through ``SelfImproveLoop``.
"""
from __future__ import annotations

import json
import math
import time

from .self_improve import SelfImproveLoop

PROTOCOL = "evidence-gated-learning-v1"
RUN_KINDS = ("original", "reproduction", "confirmation")

SCHEMA = """
CREATE TABLE IF NOT EXISTS egl_runs(
  id INTEGER PRIMARY KEY, candidate_id INTEGER NOT NULL, kind TEXT NOT NULL,
  runner TEXT NOT NULL, code_ref TEXT NOT NULL, data_ref TEXT NOT NULL,
  seeds_json TEXT NOT NULL, metric TEXT NOT NULL, value REAL NOT NULL,
  n INTEGER NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS egl_deployments(
  candidate_id INTEGER PRIMARY KEY, guard_metric TEXT NOT NULL,
  floor REAL NOT NULL, status TEXT NOT NULL, updated_at REAL NOT NULL);
CREATE TRIGGER IF NOT EXISTS egl_runs_no_update BEFORE UPDATE ON egl_runs
  BEGIN SELECT RAISE(ABORT, 'egl runs are append-only'); END;
CREATE TRIGGER IF NOT EXISTS egl_runs_no_delete BEFORE DELETE ON egl_runs
  BEGIN SELECT RAISE(ABORT, 'egl runs are append-only'); END;
"""


class EvidenceGatedLearning:
    def __init__(self, op, venture_id: int | None = None):
        self.op = op
        self.loop = SelfImproveLoop(op, venture_id)
        op.db.executescript(SCHEMA)
        op.db.commit()

    def record_run(self, candidate_id: int, kind: str, *, runner: str,
                   code_ref: str, data_ref: str, seeds: list[int],
                   metric: str, value: float, n: int) -> int:
        if kind not in RUN_KINDS:
            raise ValueError(f"kind must be one of {RUN_KINDS}")
        if not all(isinstance(x, str) and x for x in
                   (runner, code_ref, data_ref, metric)):
            raise ValueError("runner, code_ref, data_ref, metric required")
        if not seeds or any(type(s) is not int for s in seeds) or \
                len(set(seeds)) != len(seeds):
            raise ValueError("distinct integer seeds required")
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not math.isfinite(value) or type(n) is not int or n <= 0:
            raise ValueError("finite value and positive integer n required")
        with self.op._tx("egl_run_recorded", "candidate", candidate_id,
                         runner, run_kind=kind):
            return self.op.db.execute(
                "INSERT INTO egl_runs(candidate_id,kind,runner,code_ref,"
                "data_ref,seeds_json,metric,value,n,at) VALUES(?,?,?,?,?,?,?,"
                "?,?,?)", (candidate_id, kind, runner, code_ref, data_ref,
                           json.dumps(sorted(seeds)), metric, float(value), n,
                           time.time())).lastrowid

    def _runs(self, cid, kind):
        return [dict(r) for r in self.op.db.execute(
            "SELECT * FROM egl_runs WHERE candidate_id=? AND kind=? ORDER BY"
            " id", (cid, kind))]

    def gate(self, candidate_id: int, *, tolerance: float) -> dict:
        reasons = []
        ec = self.loop._contract(candidate_id)
        if ec is None:
            return {"ok": False, "reasons": ["no_locked_eval_contract"]}
        originals = self._runs(candidate_id, "original")
        if len(originals) != 1:
            return {"ok": False, "reasons": ["exactly_one_original_run"]}
        o = originals[0]
        if o["metric"] != ec["primary_metric"]:
            reasons.append("original_metric_not_locked_primary")
        reproduced = any(
            r["code_ref"] == o["code_ref"] and r["data_ref"] == o["data_ref"]
            and r["seeds_json"] == o["seeds_json"]
            and r["metric"] == o["metric"]
            and abs(r["value"] - o["value"]) <= tolerance
            for r in self._runs(candidate_id, "reproduction"))
        if not reproduced:
            reasons.append("not_reproduced")
        base = ec["baseline"] or 0.0
        o_seeds = set(json.loads(o["seeds_json"]))
        confirmed = False
        for c in self._runs(candidate_id, "confirmation"):
            gain = c["value"] - base if ec["higher_is_better"] \
                else base - c["value"]
            if (c["runner"] != o["runner"]
                    and self.op.agent_role(c["runner"]) is not None
                    and c["code_ref"] == o["code_ref"]
                    and c["data_ref"] == o["data_ref"]
                    and not o_seeds & set(json.loads(c["seeds_json"]))
                    and c["metric"] == ec["primary_metric"]
                    and c["n"] >= ec["min_samples"]
                    and gain >= ec["min_delta"]):
                confirmed = True
        if not confirmed:
            reasons.append("not_independently_confirmed")
        return {"ok": not reasons, "reasons": reasons,
                "reproduced": reproduced, "confirmed": confirmed}

    def promote(self, candidate_id: int, *, tolerance: float,
                guard_metric: str, floor: float) -> dict:
        g = self.gate(candidate_id, tolerance=tolerance)
        if not g["ok"]:
            raise PermissionError(f"evidence gate not met: {g['reasons']}")
        if isinstance(floor, bool) or not isinstance(floor, (int, float)) \
                or not math.isfinite(floor):
            raise ValueError("guard floor must be finite")
        cand = self.op.db.execute(
            "SELECT status FROM improvement_candidates WHERE id=?",
            (candidate_id,)).fetchone()
        dep = self.op.db.execute(
            "SELECT 1 FROM egl_deployments WHERE candidate_id=?",
            (candidate_id,)).fetchone()
        # Recovery: a promotion that landed without its guard registration
        # gets the guard now instead of staying unmonitored.
        if not (cand and cand["status"] == "promoted" and dep is None):
            self.loop.promote(candidate_id)
        self.op.db.execute(
            "INSERT OR REPLACE INTO egl_deployments VALUES(?,?,?,?,?)",
            (candidate_id, guard_metric, float(floor), "monitored",
             time.time()))
        self.op.db.commit()
        return {"status": "monitored", **g}

    def monitor(self, candidate_id: int, metric: str, value: float,
                n: int) -> dict:
        d = self.op.db.execute("SELECT * FROM egl_deployments WHERE "
                               "candidate_id=?", (candidate_id,)).fetchone()
        if d is None or d["status"] != "monitored":
            raise PermissionError("no monitored deployment")
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not math.isfinite(value) or type(n) is not int or n <= 0:
            raise ValueError("finite value and positive n required")
        if metric != d["guard_metric"] or value >= d["floor"]:
            return {"status": "monitored", "breach": False}
        self.loop.rollback(candidate_id, reason=f"guard {metric}={value} < "
                           f"{d['floor']}")
        self.op.db.execute("UPDATE egl_deployments SET status='rolled_back',"
                           "updated_at=? WHERE candidate_id=?",
                           (time.time(), candidate_id))
        self.op.db.commit()
        return {"status": "rolled_back", "breach": True}
