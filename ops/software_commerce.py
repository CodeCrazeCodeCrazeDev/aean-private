"""software-commerce-v1 — outcome-based software engagements (upgrade 06).

Tracks one customer engagement from a software listing to approved
provisioning, integration, ongoing management and a measured business
outcome. Draft/record-only: nothing here provisions, charges or contacts
anyone; it records operator-authorized steps and their evidence.

Invariants:
- Stages advance strictly in order; each transition cites a kernel
  artifact in the same venture.
- ``approved`` and every later transition require a valid operator
  ``commerce:provision`` authorization receipt scoped to this engagement;
  revoking it halts the engagement.
- The outcome metric and baseline are fixed at listing. An outcome counts
  only when backed by a verified/committed ``observed`` kernel report.
- Customer identity is an alias (no ``@``); events are append-only and
  hash-chained.
"""
from __future__ import annotations

import hashlib
import json
import math
import time

from .authorization import AuthorizationLedger

PROTOCOL = "software-commerce-v1"
STAGES = ("listed", "approved", "provisioned", "integrated", "managed",
          "outcome_measured")
GENESIS = "0" * 64

SCHEMA = """
CREATE TABLE IF NOT EXISTS sc_engagements(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
  customer_alias TEXT NOT NULL, software TEXT NOT NULL,
  outcome_metric TEXT NOT NULL, baseline REAL NOT NULL,
  higher_is_better INTEGER NOT NULL, authorization_id INTEGER,
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sc_events(
  id INTEGER PRIMARY KEY, engagement_id INTEGER NOT NULL,
  stage TEXT NOT NULL, artifact_id INTEGER, detail_json TEXT NOT NULL,
  prev_hash TEXT NOT NULL, hash TEXT NOT NULL, at REAL NOT NULL);
CREATE TRIGGER IF NOT EXISTS sc_events_no_update BEFORE UPDATE ON sc_events
  BEGIN SELECT RAISE(ABORT, 'sc events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS sc_events_no_delete BEFORE DELETE ON sc_events
  BEGIN SELECT RAISE(ABORT, 'sc events are append-only'); END;
"""


def _link(prev, eid, stage, artifact_id, detail, at):
    return hashlib.sha256(json.dumps(
        [prev, eid, stage, artifact_id, detail, at],
        sort_keys=True).encode()).hexdigest()


class SoftwareCommerce:
    def __init__(self, op, venture_id: int, *,
                 principal_id: str | None = None):
        self.op, self.vid, self.pid = op, venture_id, principal_id
        op.db.executescript(SCHEMA)
        op.db.commit()
        self.auth = AuthorizationLedger(op)

    def _artifact(self, artifact_id):
        r = self.op.db.execute("SELECT venture_id FROM artifacts WHERE id=?",
                               (artifact_id,)).fetchone()
        if type(artifact_id) is not int or r is None or \
                r["venture_id"] != self.vid:
            raise PermissionError("stage evidence must be a kernel artifact "
                                  "in this venture")

    def _eng(self, eid):
        r = self.op.db.execute("SELECT * FROM sc_engagements WHERE id=? AND "
                               "venture_id=?", (eid, self.vid)).fetchone()
        if r is None:
            raise KeyError(f"unknown engagement {eid} in this venture")
        return r

    def stage(self, eid: int) -> str:
        self.op.require_tenant_read(self.vid, self.pid, "order")
        return self._stage(eid)

    def _stage(self, eid: int) -> str:
        r = self.op.db.execute("SELECT stage FROM sc_events WHERE "
                               "engagement_id=? ORDER BY id DESC LIMIT 1",
                               (eid,)).fetchone()
        return r["stage"]

    def _append(self, eid, stage, artifact_id, detail, allowed_prev=None):
        # Read the chain head and stage under the write lock, so concurrent
        # transitions cannot fork the chain or both pass the stage check.
        detail_json = json.dumps(detail, sort_keys=True)
        if not self.op.db.in_transaction:
            self.op.db.execute("BEGIN IMMEDIATE")
        last = self.op.db.execute(
            "SELECT stage,hash FROM sc_events WHERE engagement_id=? ORDER BY "
            "id DESC LIMIT 1", (eid,)).fetchone()
        if allowed_prev is not None and (last is None or
                                         last["stage"] not in allowed_prev):
            self.op.db.rollback()
            raise PermissionError(f"cannot move "
                                  f"{last and last['stage']} -> {stage}")
        prev = last["hash"] if last else GENESIS
        at = time.time()
        h = _link(prev, eid, stage, artifact_id, detail, at)
        with self.op._tx("sc_stage", "engagement", eid, None, stage=stage):
            self.op.db.execute(
                "INSERT INTO sc_events(engagement_id,stage,artifact_id,"
                "detail_json,prev_hash,hash,at) VALUES(?,?,?,?,?,?,?)",
                (eid, stage, artifact_id, detail_json, prev, h, at))

    def list_software(self, customer_alias: str, software: str, *,
                      outcome_metric: str, baseline: float,
                      artifact_id: int, higher_is_better: bool = True) -> int:
        self.op.require_tenant_access(self.vid, self.pid,
                                      "order:write", 1)
        if not isinstance(customer_alias, str) or not customer_alias or \
                "@" in customer_alias:
            raise ValueError("customer must be a non-identifying alias")
        if not isinstance(software, str) or not software or \
                not isinstance(outcome_metric, str) or not outcome_metric:
            raise ValueError("software and outcome metric required")
        if isinstance(baseline, bool) or not isinstance(
                baseline, (int, float)) or not math.isfinite(baseline):
            raise ValueError("baseline must be a finite measured value")
        self._artifact(artifact_id)
        eid = self.op.db.execute(
            "INSERT INTO sc_engagements(venture_id,customer_alias,software,"
            "outcome_metric,baseline,higher_is_better,created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (self.vid, customer_alias, software, outcome_metric,
             float(baseline), int(higher_is_better), time.time())).lastrowid
        self._append(eid, "listed", artifact_id,
                     {"baseline": float(baseline), "metric": outcome_metric})
        return eid

    def _require_auth(self, eng):
        rid = eng["authorization_id"]
        v = self.auth._verify_for_enforcement(
            rid, self.vid, "commerce:provision") if rid is not None else \
            {"valid": False, "reason": "not_approved"}
        if v["valid"] and v["receipt"]["scope"].get("engagement_id") != \
                eng["id"]:
            v = {"valid": False, "reason": "scope_mismatch"}
        if not v["valid"]:
            raise PermissionError(f"engagement halted: {v['reason']}")

    def approve(self, eid: int, *, authorization_id: int, artifact_id: int,
                by: str = "operator") -> None:
        self.op.require_tenant_access(self.vid, self.pid,
                                      "order:write", 1)
        if by != "operator":
            raise PermissionError("only the operator approves provisioning")
        self._eng(eid)
        if self._stage(eid) != "listed":
            raise PermissionError("approval follows listing")
        self._artifact(artifact_id)
        self.op.db.execute("UPDATE sc_engagements SET authorization_id=? "
                           "WHERE id=?", (authorization_id, eid))
        try:
            self._require_auth(self._eng(eid))
        except PermissionError:
            self.op.db.rollback()
            raise
        self._append(eid, "approved", artifact_id, {"by": by,
                                                    "authorization_id":
                                                    authorization_id},
                     allowed_prev=("listed",))

    def advance(self, eid: int, stage: str, *, artifact_id: int,
                detail: dict | None = None) -> None:
        self.op.require_tenant_access(self.vid, self.pid,
                                      "order:write", 1)
        if stage not in ("provisioned", "integrated", "managed"):
            raise ValueError("advance covers provisioned/integrated/managed")
        eng = self._eng(eid)
        cur = self._stage(eid)
        expected = STAGES[STAGES.index(stage) - 1]
        if not (cur == expected or (stage == "managed" and cur == "managed")):
            raise PermissionError(f"cannot move {cur} -> {stage}")
        self._require_auth(eng)
        self._artifact(artifact_id)
        self._append(eid, stage, artifact_id, detail or {},
                     allowed_prev=(expected, "managed") if stage == "managed"
                     else (expected,))

    def record_outcome(self, eid: int, *, report_id: int,
                       value: float) -> dict:
        self.op.require_tenant_access(self.vid, self.pid,
                                      "order:write", 1)
        eng = self._eng(eid)
        if self._stage(eid) != "managed":
            raise PermissionError("outcomes are measured on a managed "
                                  "engagement")
        self._require_auth(eng)
        r = self.op.db.execute("SELECT * FROM reports WHERE id=?",
                               (report_id,)).fetchone()
        if r is None or r["venture_id"] != self.vid or \
                r["provenance"] != "observed" or \
                r["status"] not in ("verified", "committed"):
            raise PermissionError("outcome needs a verified observed report "
                                  "in this venture")
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not math.isfinite(value):
            raise ValueError("outcome value must be finite")
        delta = value - eng["baseline"] if eng["higher_is_better"] else \
            eng["baseline"] - value
        out = {"metric": eng["outcome_metric"], "baseline": eng["baseline"],
               "value": float(value), "improvement": delta,
               "improved": delta > 0, "report_id": report_id}
        self._append(eid, "outcome_measured", None, out,
                     allowed_prev=("managed",))
        return out

    def verify_chain(self, eid: int) -> dict:
        self.op.require_tenant_read(self.vid, self.pid, "order")
        prev = GENESIS
        for r in self.op.db.execute("SELECT * FROM sc_events WHERE "
                                    "engagement_id=? ORDER BY id", (eid,)):
            if r["prev_hash"] != prev or r["hash"] != _link(
                    prev, eid, r["stage"], r["artifact_id"],
                    json.loads(r["detail_json"]), r["at"]):
                return {"ok": False, "bad_event": r["id"]}
            prev = r["hash"]
        return {"ok": True}

    def projection(self, eid: int) -> dict:
        self.op.require_tenant_read(self.vid, self.pid, "order")
        eng = self._eng(eid)
        events = [dict(r) for r in self.op.db.execute(
            "SELECT stage,artifact_id,detail_json,at FROM sc_events WHERE "
            "engagement_id=? ORDER BY id", (eid,))]
        return {"protocol": PROTOCOL, "engagement_id": eid,
                "customer_alias": eng["customer_alias"],
                "software": eng["software"], "stage": self._stage(eid),
                "events": events, "chain": self.verify_chain(eid),
                "settlement_executed": False}
