"""Unified Cognitive Runtime (ucr-1): thin integration, not a new brain.

This module connects components that already exist: VentureWorkspace,
ResearchEngine, HypothesisEngine, statistical belief summaries, AgentLoop,
ExecutiveCore, the independent kernel, TrustedToolRegistry, outcome review
and SelfImproveLoop. It does not add a neural architecture, another database,
external-action authority or automatic promotion.

Scope of the qualified path:
  * synthetic_local mode only — the measurement tool must be a registered
    local synthetic tool and external_actions remain zero;
  * stage-level resumability through durable receipts plus idempotent lookup
    of pre-existing workspace/kernel records;
  * no atomic cross-store crash recovery claim. SQLite and JSONL remain
    separate authoritative stores with their existing ownership boundaries.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
from datetime import date

from aean.memory import VentureWorkspace
from ops.effect_envelope import (build_effect_envelope,
                                 canonical_envelope_sha256)
from belief.summary import metric_stream, summarize

from .action_contract import validate_action_candidates
from .agent_loop import AgentLoop
from .executive import ExecutiveCore
from .founder_tick import tick as founder_tick
from .hypotheses import HypothesisEngine
from .ledger_read import load as load_ledger
from .research import ResearchEngine
from .self_improve import SelfImproveLoop
from .tool_registry import TrustedToolRegistry

PROTOCOL = "ucr-1"
STAGES = (
    "observe", "ground", "understand", "predict",
    "generate_alternatives", "evaluate", "challenge", "authorize",
    "execute", "observe_outcomes", "learn", "improve_or_terminate")

UCR_SCHEMA = """
CREATE TABLE IF NOT EXISTS ucr_runs(
  run_id TEXT PRIMARY KEY, venture_id INTEGER NOT NULL,
  workspace_path TEXT NOT NULL, status TEXT NOT NULL,
  stage_cursor TEXT, spec_hash TEXT NOT NULL, spec_json TEXT NOT NULL,
  created_at REAL NOT NULL, updated_at REAL NOT NULL,
  completed_at REAL);
CREATE TABLE IF NOT EXISTS ucr_receipts(
  id INTEGER PRIMARY KEY, run_id TEXT NOT NULL, step INTEGER NOT NULL,
  stage TEXT NOT NULL, owner TEXT NOT NULL, input_hash TEXT NOT NULL,
  output_json TEXT NOT NULL, status TEXT NOT NULL,
  external_actions INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL, prev_hash TEXT, receipt_hash TEXT NOT NULL,
  UNIQUE(run_id,stage));
"""

STATE_OWNERS = {
    "observations": "venture_jsonl evidence events + kernel artifacts/reports",
    "hypotheses": "kernel sqlite research board + hypotheses2",
    "forecasts": "venture_jsonl proposal prediction + kernel predictions",
    "decisions": "venture_jsonl operator review + kernel authority events",
    "experiments": "venture_jsonl proposal/artifact/result events",
    "outcomes": "venture_jsonl result/outcomes events",
    "capability_measurements": "kernel sqlite capabilities/gaps",
    "runtime_receipts": "kernel sqlite ucr_receipts",
}


def canonical_json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


def _sha(value) -> str:
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()



NON_EXECUTING_KINDS = ("wait", "abstain", "ask")


def _candidate_sha(selected: dict) -> str:
    """Canonical hash of the selected candidate over stable fields —
    excludes ranking noise so the same selection always binds the same hash."""
    stable = {k: v for k, v in (selected or {}).items()
              if k not in ("ranked", "rejected_candidates")}
    return _sha(stable)

def _finite(value, name: str, lo: float | None = None,
            hi: float | None = None) -> float:
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value)):
        raise ValueError(f"{name} must be a finite number")
    value = float(value)
    if lo is not None and value < lo or hi is not None and value > hi:
        raise ValueError(f"{name} outside required range")
    return value


def validate_cycle_spec(spec: dict) -> dict:
    """Validate the typed input boundary before any stage mutates state."""
    if not isinstance(spec, dict):
        raise ValueError("cycle spec must be a dict")
    required = ("venture_id", "business_type", "objective", "evidence",
                "hypothesis", "metric", "predicted_value", "cost_cap",
                "stop_rule", "alternatives", "what_would_change",
                "failure_modes", "permissions_needed",
                "operator_review", "measurement", "mode")
    missing = [k for k in required if k not in spec]
    if missing:
        raise ValueError("cycle spec missing: " + ",".join(missing))
    if spec["mode"] not in ("synthetic_local", "advisory_only"):
        raise ValueError("mode must be synthetic_local or advisory_only")
    if "run_id" in spec and (
            not isinstance(spec["run_id"], str)
            or len(spec["run_id"]) > 128
            or not re.fullmatch(r"[A-Za-z0-9_.:-]+", spec["run_id"])):
        raise ValueError("run_id must be a bounded identifier")
    for key in ("venture_id", "business_type", "objective", "hypothesis",
                "metric", "stop_rule", "what_would_change"):
        if not isinstance(spec[key], str) or not spec[key].strip():
            raise ValueError(f"{key} must be nonempty text")
    if not isinstance(spec["alternatives"], list) or \
            len(spec["alternatives"]) < 1:
        raise ValueError("at least one alternative is required")
    if not isinstance(spec["failure_modes"], list) or \
            not spec["failure_modes"]:
        raise ValueError("failure_modes must be a nonempty list")
    if not isinstance(spec["permissions_needed"], list):
        raise ValueError("permissions_needed must be a list")
    _finite(spec["predicted_value"], "predicted_value", 0.0, 1.0)
    _finite(spec["cost_cap"], "cost_cap", 0.0)

    ev = spec["evidence"]
    if not isinstance(ev, dict):
        raise ValueError("evidence must be an object")
    for key in ("claim", "source_id", "observed_at", "known_at", "basis"):
        if not isinstance(ev.get(key), str) or not ev[key].strip():
            raise ValueError(f"evidence.{key} must be nonempty text")
    date.fromisoformat(ev["observed_at"])
    date.fromisoformat(ev["known_at"])
    if spec["mode"] == "synthetic_local":
        if ev["basis"] != "simulated":
            raise ValueError("synthetic_local evidence basis must be simulated")
        fields = ev.get("fields") or {}
        if not isinstance(fields, dict):
            raise ValueError("evidence.fields must be an object")
        for name, field in fields.items():
            if not isinstance(field, dict) or field.get("basis") != "simulated":
                raise ValueError(
                    f"synthetic_local evidence field {name} basis must be simulated")
    if "conflicts" in ev and (not isinstance(ev["conflicts"], list)
                              or not all(isinstance(x, str) and x.strip()
                                         for x in ev["conflicts"])):
        raise ValueError("evidence.conflicts must be nonempty text entries")

    generate = bool(spec.get("generate_candidates"))
    supplied = spec.get("candidates")
    if supplied:
        candidates = validate_action_candidates(supplied)
        if len(candidates) < 2:
            raise ValueError("UCR requires at least two competing candidates")
    elif generate:
        if not isinstance(spec["objective"], str) or len(spec["objective"].strip()) < 20:
            raise ValueError("generate_candidates requires an objective with "
                             "extractable structure (>=20 chars)")
        candidates = []
    else:
        raise ValueError("cycle spec requires candidates or generate_candidates")

    review = spec["operator_review"]
    if not isinstance(review, dict) or not review.get("reviewer") \
            or not isinstance(review.get("approve"), bool):
        raise ValueError("operator_review requires reviewer and boolean approve")
    _finite(review.get("approved_budget", 0.0), "approved_budget", 0.0)
    if review["approve"] and review.get("approved_budget", 0.0) > spec["cost_cap"]:
        raise ValueError("approved budget exceeds proposal cost cap")
    if not review["approve"] and review.get("approved_budget", 0.0) != 0:
        raise ValueError("rejection cannot carry a budget")

    meas = spec["measurement"]
    if not isinstance(meas, dict):
        raise ValueError("measurement must be an object")
    for key in ("source_id", "observed_at", "known_at"):
        if not isinstance(meas.get(key), str) or not meas[key].strip():
            raise ValueError(f"measurement.{key} must be nonempty text")
    date.fromisoformat(meas["observed_at"])
    date.fromisoformat(meas["known_at"])
    _finite(meas.get("value"), "measurement.value", 0.0, 1.0)
    if spec["mode"] == "synthetic_local":
        tool = meas.get("tool", "synthetic_measure")
        if not isinstance(tool, str) or not tool.startswith("synthetic_"):
            raise ValueError("synthetic_local mode requires a synthetic_* tool")
    out = dict(spec)
    out["candidates"] = candidates
    return out


def synthetic_cycle_spec(today: str | None = None) -> dict:
    """Frozen-shape local fixture used by ucr-1 smoke/demo runs.

    The fixture is deliberately labelled synthetic at every output boundary;
    it is a wiring harness, not venture evidence.
    """
    today = today or date.today().isoformat()
    return {
        "venture_id": "ucr-demo",
        "business_type": "b2b_software",
        "objective": "Decide whether a narrowly scoped follow-up experiment is worthwhile",
        "evidence": {
            "claim": "Two synthetic interviews mention slow follow-up as a pain",
            "source_id": "synthetic-fixture-001",
            "observed_at": today,
            "known_at": today,
            "basis": "simulated",
            "fields": {"demo": {"value": 0.30, "basis": "simulated",
                                 "known_at": today,
                                 "source_id": "synthetic-fixture-001"}},
        },
        "hypothesis": "Faster follow-up increases the demo conversion metric",
        "metric": "demo",
        "predicted_value": 0.42,
        "cost_cap": 0.20,
        "stop_rule": "stop after one synthetic observation or cost cap breach",
        "alternatives": ["the effect is measurement noise",
                         "the pain is real but follow-up is not the bottleneck"],
        "what_would_change": "demo below 0.20 after the experiment",
        "failure_modes": ["synthetic fixture is not a real customer sample"],
        "permissions_needed": [],
        "candidates": [
            {"kind": "act", "action": "measure_demo", "goal_progress": 0.6,
             "info_gain": 0.1, "option_value": 0.1, "learning_value": 0.2,
             "cost": 0.1, "risk": 0.1, "irreversibility": 0.0,
             "predictions": ["demo near 0.42"], "budget": 0.2,
             "rollback": "local only"},
            {"kind": "investigate", "action": "inspect_evidence",
             "goal_progress": 0.2, "info_gain": 0.3, "option_value": 0.0,
             "learning_value": 0.2, "cost": 0.1, "risk": 0.1,
             "irreversibility": 0.0,
             "predictions": ["evidence is consistent"], "budget": 0.2,
             "rollback": "local only"},
            {"kind": "wait", "action": "defer", "goal_progress": 0.0,
             "info_gain": 0.0, "option_value": 0.0, "learning_value": 0.0,
             "cost": 0.0, "risk": 0.0, "irreversibility": 0.0,
             "predictions": ["no new information"], "budget": 0.2,
             "rollback": "not applicable"},
        ],
        "operator_review": {"reviewer": "operator-test", "approve": True,
                            "approved_budget": 0.20},
        "measurement": {"tool": "synthetic_measure", "value": 0.43,
                        "source_id": "synthetic-measurement-001",
                        "observed_at": today, "known_at": today},
        "mode": "synthetic_local",
    }


def ev_basis_is_simulated(spec: dict) -> bool:
    return (spec.get("mode") == "synthetic_local"
            or spec.get("evidence", {}).get("basis") == "simulated")


class UnifiedCognitiveRuntime:
    """Bounded, receipted entrepreneurial cycle over existing owners."""

    def __init__(self, op, workspace_path: str, kernel_venture_id: int,
                 tool_registry: TrustedToolRegistry | None = None):
        self.op = op
        self.workspace_path = workspace_path
        self.vid = kernel_venture_id
        self.registry = tool_registry or TrustedToolRegistry(op)
        self._workspace_identity: tuple[str, str] | None = None
        op.db.executescript(UCR_SCHEMA)
        op.db.commit()

    def _ws(self) -> VentureWorkspace:
        os.makedirs(os.path.dirname(self.workspace_path) or ".", exist_ok=True)
        venture_id, business = self._workspace_identity or (
            "ucr-venture", "b2b_software")
        return VentureWorkspace(
            self.workspace_path, venture_id, business_type=business)

    def _run_row(self, run_id: str):
        return self.op.db.execute(
            "SELECT * FROM ucr_runs WHERE run_id=?", (run_id,)).fetchone()

    def _validated_receipts(self, run_id: str) -> dict:
        """Return a verified receipt prefix; replay never trusts unverified rows."""
        rows = [dict(r) for r in self.op.db.execute(
            "SELECT * FROM ucr_receipts WHERE run_id=? ORDER BY step,id",
            (run_id,))]
        prev, out = None, {}
        failed_stage = None
        for expected_step, row in enumerate(rows):
            stage = STAGES[expected_step] if expected_step < len(STAGES) else None
            output = None
            try:
                output = json.loads(row["output_json"])
            except Exception:
                output = None
            body = {"run_id": row["run_id"], "step": row["step"],
                    "stage": row["stage"], "owner": row["owner"],
                    "input_hash": row["input_hash"],
                    "output_json": row["output_json"],
                    "status": row["status"],
                    "external_actions": row["external_actions"],
                    "created_at": row["created_at"],
                    "prev_hash": row["prev_hash"]}
            valid_status = row["status"] in ("completed", "failed", "skipped")
            if valid_status:
                if row["status"] == "failed":
                    valid_status = failed_stage is None
                    failed_stage = stage
                elif row["status"] == "skipped":
                    valid_status = failed_stage is not None
                elif failed_stage is not None:
                    valid_status = False
            if (row["run_id"] != run_id or row["step"] != expected_step
                    or row["stage"] != stage
                    or row["owner"] != STATE_OWNERS[self._owner_key(stage)]
                    or not valid_status
                    or row["external_actions"] != 0
                    or row["prev_hash"] != prev
                    or _sha(body) != row["receipt_hash"]
                    or not isinstance(output, dict)):
                raise ValueError("ucr receipt prefix failed verification")
            row["output"] = output
            out[stage] = row
            prev = row["receipt_hash"]
        return out

    def _write_receipt(self, run_id: str, step: int, stage: str,
                       owner: str, input_obj: dict, output: dict,
                       status: str = "completed") -> dict:
        prior = self.op.db.execute(
            "SELECT receipt_hash FROM ucr_receipts WHERE run_id=? "
            "ORDER BY step DESC,id DESC LIMIT 1", (run_id,)).fetchone()
        prev = prior["receipt_hash"] if prior else None
        input_hash = _sha(input_obj)
        output_json = canonical_json(output)
        created = time.time()
        body = {"run_id": run_id, "step": step, "stage": stage,
                "owner": owner, "input_hash": input_hash,
                "output_json": output_json, "status": status,
                "external_actions": 0, "created_at": created,
                "prev_hash": prev}
        receipt_hash = _sha(body)
        self.op.db.execute(
            "INSERT INTO ucr_receipts(run_id,step,stage,owner,input_hash,"
            "output_json,status,external_actions,created_at,prev_hash,"
            "receipt_hash) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, step, stage, owner, input_hash, output_json, status,
             0, created, prev, receipt_hash))
        self.op.db.execute(
            "UPDATE ucr_runs SET stage_cursor=?,updated_at=? WHERE run_id=?",
            (stage, created, run_id))
        self.op.db.commit()
        return {"stage": stage, "receipt_hash": receipt_hash,
                "output": output, "status": status}

    @staticmethod
    def run_id_for(spec: dict) -> str:
        return "ucr-" + _sha(spec)[:16]

    def run(self, input_spec: dict) -> dict:
        spec = validate_cycle_spec(input_spec)
        self._workspace_identity = (spec["venture_id"], spec["business_type"])
        if spec["venture_id"] != self._ws().venture_id:
            raise ValueError("cycle spec venture_id does not match workspace")
        run_id = spec.get("run_id") or self.run_id_for(spec)
        spec_hash = _sha(spec)
        row = self._run_row(run_id)
        if row is None:
            self.op.db.execute(
                "INSERT INTO ucr_runs(run_id,venture_id,workspace_path,"
                "status,stage_cursor,spec_hash,spec_json,created_at,"
                "updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (run_id, self.vid, self.workspace_path, "running", None,
                 spec_hash, canonical_json(spec), time.time(), time.time()))
            self.op.db.commit()
            existing_receipts = {}
        elif row["spec_hash"] != spec_hash:
            raise ValueError("run_id already belongs to a different spec")
        else:
            existing_receipts = self._validated_receipts(run_id)

        outputs = {}
        receipts = []
        failure: dict | None = None
        for step, stage in enumerate(STAGES):
            existing = existing_receipts.get(stage)
            if existing:
                outputs[stage] = existing["output"]
                if existing["status"] == "failed" and failure is None:
                    failure = {"stage": stage,
                               "error_type": outputs[stage].get("error_type"),
                               "error": outputs[stage].get("error")}
                receipts.append({"stage": stage,
                                 "receipt_hash": existing["receipt_hash"],
                                 "replayed": True})
                continue
            if failure is not None:
                output = {"skipped": True,
                          "reason": "upstream stage failure",
                          "upstream_stage": failure["stage"]}
                receipt_status = "skipped"
            else:
                method = getattr(self, "_stage_" + stage)
                try:
                    output = method(spec, run_id, outputs)
                    receipt_status = "completed"
                except Exception as exc:  # bounded runtime boundary: failures become receipts
                    failure = {"stage": stage,
                               "error_type": type(exc).__name__,
                               "error": str(exc)[:300]}
                    output = {"failed": True, **failure,
                              "external_actions": 0}
                    receipt_status = "failed"
            rec = self._write_receipt(
                run_id, step, stage, STATE_OWNERS.get(
                    self._owner_key(stage), "kernel sqlite ucr_receipts"),
                {"spec_hash": spec_hash, "prior": outputs}, output,
                status=receipt_status)
            outputs[stage] = output
            receipts.append({"stage": stage,
                             "receipt_hash": rec["receipt_hash"],
                             "replayed": False})

        terminal = outputs["improve_or_terminate"]
        status = ("terminated_stage_failure" if failure is not None
                  else terminal["terminal_status"])
        self.op.db.execute(
            "UPDATE ucr_runs SET status=?,completed_at=?,updated_at=? "
            "WHERE run_id=?", (status, time.time(), time.time(), run_id))
        self.op.db.commit()
        replay = self.replay(run_id)
        return {"protocol": PROTOCOL, "run_id": run_id, "status": status,
                "failure": failure,
                "stages": outputs, "receipts": receipts,
                "replay_valid": replay["valid"],
                "external_actions": 0, "action_authorized": False,
                "changes_default_policy": False,
                "real_world_outcome": False,
                "synthetic_fixture": spec["mode"] == "synthetic_local"}

    @staticmethod
    def _owner_key(stage: str) -> str:
        return {"observe": "observations", "ground": "observations",
                "understand": "hypotheses", "predict": "forecasts",
                "generate_alternatives": "forecasts",
                "evaluate": "decisions", "challenge": "decisions",
                "authorize": "decisions", "execute": "experiments",
                "observe_outcomes": "outcomes", "learn": "outcomes",
                "improve_or_terminate": "capability_measurements"}[stage]

    def replay(self, run_id: str) -> dict:
        """Verify the durable receipt chain and return decoded stage outputs."""
        rows = [dict(r) for r in self.op.db.execute(
            "SELECT * FROM ucr_receipts WHERE run_id=? ORDER BY step,id",
            (run_id,))]
        prev, valid, bad = None, True, None
        outputs = {}
        failed_stage = None
        for expected_step, r in enumerate(rows):
            stage = STAGES[expected_step] if expected_step < len(STAGES) else None
            try:
                output = json.loads(r["output_json"])
            except Exception:
                output = None
            body = {"run_id": r["run_id"], "step": r["step"],
                    "stage": r["stage"], "owner": r["owner"],
                    "input_hash": r["input_hash"],
                    "output_json": r["output_json"],
                    "status": r["status"],
                    "external_actions": r["external_actions"],
                    "created_at": r["created_at"],
                    "prev_hash": r["prev_hash"]}
            valid_status = r["status"] in ("completed", "failed", "skipped")
            if valid_status:
                if r["status"] == "failed":
                    valid_status = failed_stage is None
                    failed_stage = stage
                elif r["status"] == "skipped":
                    valid_status = failed_stage is not None
                elif failed_stage is not None:
                    valid_status = False
            if (r["run_id"] != run_id or r["step"] != expected_step
                    or r["stage"] != stage
                    or (stage is not None and
                        r["owner"] != STATE_OWNERS[self._owner_key(stage)])
                    or not valid_status
                    or r["external_actions"] != 0
                    or r["prev_hash"] != prev
                    or _sha(body) != r["receipt_hash"]
                    or not isinstance(output, dict)):
                valid, bad = False, r["id"]
                break
            prev = r["receipt_hash"]
            outputs[r["stage"]] = output
        return {"protocol": PROTOCOL, "run_id": run_id, "valid": valid,
                "bad_receipt": bad, "checked": len(rows),
                "stages": outputs}

    # ---------- stage implementations ----------

    def _ucr_evidence(self, spec: dict) -> dict | None:
        ev = spec["evidence"]
        return next(
            (e for e in self._ws().events
             if e.get("kind") == "evidence"
             and e.get("claim") == ev["claim"]
             and e.get("source_id") == ev["source_id"]
             and e.get("observed_at") == ev["observed_at"]
             and e.get("known_at") == ev["known_at"]
             and e.get("basis") == ev["basis"]
             and e.get("fields") == (ev.get("fields") or {})), None)

    def _ucr_proposal(self, spec: dict, run_id: str,
                      evidence_id: str) -> dict | None:
        expected = {"hypothesis": spec["hypothesis"],
                    "metric": spec["metric"],
                    "predicted_value": spec["predicted_value"],
                    "cost_cap": spec["cost_cap"],
                    "stop_rule": spec["stop_rule"],
                    "alternatives": spec["alternatives"],
                    "evidence_ids": [evidence_id],
                    "what_would_change": spec["what_would_change"],
                    "failure_modes": spec["failure_modes"],
                    "permissions_needed": spec["permissions_needed"],
                    "basis": "draft"}
        for event in self._ws().events:
            provenance = event.get("provenance") or {}
            if (event.get("kind") != "proposal"
                    or provenance.get("run_id") != run_id):
                continue
            if (provenance.get("sources") != ["ucr-1"]
                    or provenance.get("synthetic_fixture")
                    != ev_basis_is_simulated(spec)
                    or any(event.get(key) != value
                           for key, value in expected.items())):
                raise ValueError(
                    "ucr proposal provenance does not match cycle spec")
            return event
        return None

    def _stage_observe(self, spec, run_id, outputs):
        ws = self._ws()
        ev = spec["evidence"]
        found = next((e for e in ws.events if e.get("kind") == "evidence"
                      and e.get("claim") == ev["claim"]
                      and e.get("source_id") == ev["source_id"]
                      and e.get("observed_at") == ev["observed_at"]
                      and e.get("known_at") == ev["known_at"]
                      and e.get("basis") == ev["basis"]
                      and e.get("fields") == (ev.get("fields") or {})), None)
        if found is None:
            found = ws.add_evidence(
                ev["claim"], ev["source_id"], ev["observed_at"],
                ev["known_at"], ev["basis"], fields=ev.get("fields"))
        return {"evidence_id": found["id"], "basis": found["basis"],
                "ledger_events": len(ws.events),
                "authoritative_store": "venture_jsonl"}

    def _stage_ground(self, spec, run_id, outputs):
        ev_id = outputs["observe"]["evidence_id"]
        ev = spec["evidence"]
        locator = f"ucr://{run_id}/evidence/{ev_id}"
        artifact = self.op.db.execute(
            "SELECT id FROM artifacts WHERE venture_id=? AND locator=?",
            (self.vid, locator)).fetchone()
        if artifact is None:
            artifact_id = self.op.store_artifact(
                self.vid, ev["source_id"], locator=locator,
                content=ev["claim"], excerpt=ev["claim"][:500],
                observed_at=time.time(), agent_id="ucr-runtime")
        else:
            artifact_id = artifact["id"]
        claim = f"[ucr-grounding:{run_id}] {ev['claim']}"
        report = self.op.db.execute(
            "SELECT id,status FROM reports WHERE venture_id=? AND claim=?",
            (self.vid, claim)).fetchone()
        if report is None:
            report_id = self.op.submit_report(
                self.vid, "ucr-runtime", claim,
                "reported_by_source" if ev["basis"] == "reported_by_source"
                else ev["basis"], confidence=0.5,
                evidence=[artifact_id], known_at=time.time())
            status = "draft"
        else:
            report_id, status = report["id"], report["status"]
        verifier = spec.get("evidence_verifier", "verifier-1")
        verification = "pre_existing_or_not_required"
        if spec["mode"] == "synthetic_local":
            # The fixture verifier is part of the synthetic harness. This
            # path must never be used to upgrade real advisory evidence.
            if status == "draft":
                self.op.register_agent(verifier, "verifier")
                self.op.verify_report(report_id, verifier, "supported",
                                      "synthetic fixture evidence binding")
                status = "verified"
            if status == "verified":
                self.op.commit_report(report_id, by=verifier)
                status = "committed"
            verification = "synthetic_fixture_verifier"
        elif status != "committed":
            verification = "independent_verification_required"
        conflicts = list(ev.get("conflicts") or [])
        return {"artifact_id": artifact_id, "report_id": report_id,
                "report_status": status, "verification": verification,
                "conflicts": conflicts, "conflict_count": len(conflicts),
                "conflict_requires_operator_resolution": bool(conflicts),
                "grounding": "local source copy and provenance, not truth"}

    def _stage_understand(self, spec, run_id, outputs):
        research = ResearchEngine(self.op, self.vid)
        question = f"UCR {run_id}: {spec['hypothesis']}"
        decision = spec["objective"]
        row = self.op.db.execute(
            "SELECT id FROM research_contracts WHERE venture_id=? AND "
            "question=? AND decision=? ORDER BY id LIMIT 1",
            (self.vid, question, decision)).fetchone()
        contract_id = row["id"] if row else research.open_contract(
            question, decision, falsifiers=spec["what_would_change"],
            stop_rule=spec["stop_rule"], budget_cap=spec["cost_cap"])
        row = self.op.db.execute(
            "SELECT id FROM hypotheses WHERE contract_id=? AND statement=?",
            (contract_id, spec["hypothesis"])).fetchone()
        board_hid = row["id"] if row else research.add_hypothesis(
            contract_id, spec["hypothesis"])
        link_id = research.link_evidence(
            board_hid, outputs["ground"]["report_id"], "supports")

        he = HypothesisEngine(self.op)
        observation = f"{spec['metric']} evidence for {spec['venture_id']}"
        row = self.op.db.execute(
            "SELECT id FROM phenomena WHERE observation=? AND source=?",
            (observation, spec["evidence"]["source_id"])).fetchone()
        phenomenon_id = row["id"] if row else he.record_phenomenon(
            observation, source=spec["evidence"]["source_id"],
            measured=spec["predicted_value"], baseline=0.0,
            context="ucr synthetic integration fixture")
        row = self.op.db.execute(
            "SELECT id FROM hypotheses2 WHERE phenomenon_id=? AND claim=? "
            "AND contract_id=?",
            (phenomenon_id, spec["hypothesis"], contract_id)).fetchone()
        hypothesis_id = row["id"] if row else he.propose(
            phenomenon_id, spec["hypothesis"],
            mechanism="operator-supplied entrepreneurial mechanism",
            predictions=[f"{spec['metric']} near {spec['predicted_value']}"],
            falsifiers=[spec["what_would_change"]],
            alternatives=spec["alternatives"],
            expected_effect=spec["predicted_value"],
            prior=0.5, hclass="mechanistic", decision_relevance=0.8,
            contract_id=contract_id)
        return {"contract_id": contract_id, "board_hypothesis_id": board_hid,
                "claim_link_id": link_id, "phenomenon_id": phenomenon_id,
                "hypothesis_id": hypothesis_id,
                "venture_scope_warning":
                    "hypotheses2 is linked through contract_id and has no "
                    "direct venture_id column"}

    def _stage_predict(self, spec, run_id, outputs):
        ws = self._ws()
        ev_id = outputs["observe"]["evidence_id"]
        proposal = self._ucr_proposal(spec, run_id, ev_id)
        if proposal is None:
            proposal = ws.draft_experiment(
                spec["hypothesis"], spec["metric"], spec["predicted_value"],
                spec["cost_cap"], spec["stop_rule"], spec["alternatives"],
                [ev_id], what_would_change=spec["what_would_change"],
                failure_modes=spec["failure_modes"],
                permissions_needed=spec["permissions_needed"],
                provenance={"sources": ["ucr-1"], "run_id": run_id,
                            "synthetic_fixture": ev_basis_is_simulated(spec)},
                allow_simulated_evidence=ev_basis_is_simulated(spec))
        al = AgentLoop(self.op, self.vid)
        expected = (f"ucr:{run_id}:{proposal['id']}:{spec['metric']}="
                    f"{spec['predicted_value']}")
        row = self.op.db.execute(
            "SELECT id FROM predictions WHERE venture_id=? AND domain=? "
            "AND expected=?", (self.vid, spec["metric"], expected)).fetchone()
        prediction_id = row["id"] if row else al.predict(
            spec["metric"], expected, 0.5, "ucr-runtime")
        return {"proposal_id": proposal["id"], "prediction_id": prediction_id,
                "predicted_value": spec["predicted_value"],
                "preregistered": True}

    def _stage_generate_alternatives(self, spec, run_id, outputs):
        generation = None
        if not spec.get("candidates"):
            # Objective-driven generation (V1.2): the runtime transforms the
            # natural-language objective into competing candidates through the
            # objective pipeline instead of consuming operator-authored ones.
            # Deterministic regeneration keeps replay equivalence: the stored
            # spec hash is fixed before stages execute and regeneration from
            # the same objective yields the identical lever-space enumeration.
            from .objective_pipeline import candidates_for_runtime, run_pipeline
            result = run_pipeline(spec["objective"])
            if result.get("status") != "complete":
                raise ValueError("objective pipeline abstained: "
                                 + result.get("reason", "insufficient structure"))
            generated = candidates_for_runtime(result)
            validated = validate_action_candidates(generated)
            if len(validated) < 2 or len({c["kind"] for c in validated}) < 2:
                raise ValueError("generated candidates do not compete")
            spec["candidates"] = validated
            generation = {
                "generator": result["pipeline_version"],
                "hypothesis_count": len(result["hypotheses"]),
                "research_question_count": len(result["research_questions"]),
                "experiment_count": len(result["experiments"]),
                "primary_recommendation": result["recommendation"]["primary_action"],
                "provenance": "generated_not_operator_supplied",
                "numeric_basis": "assumed",
                "pipeline_result": {k: result[k] for k in
                                    ("structured_problem", "research_questions",
                                     "hypotheses", "financial_assessment",
                                     "recommendation", "approval_request")},
            }
        kinds = [c["kind"] for c in spec["candidates"]]
        out = {"candidate_count": len(spec["candidates"]),
               "kinds": kinds, "competing": len(set(kinds)) >= 2,
               "contract": "action-candidate-contract-v1"}
        if generation:
            out["generation"] = generation
        return out

    def _belief_source(self):
        """Decision-time read adapter for the B1+B3 evidence channel.

        Returns a callable mapping a metric name (or None for the pooled
        comparison arm) to the workspace observation stream as plain
        dicts. Provenance filtering happens inside AgentLoop — this
        adapter is plumbing only and cannot widen what counts as
        validated. The stream is read lazily at decision time so the
        evaluate stage sees every event written before it."""
        ws = self._ws()

        def source(metric):
            names = {metric} if isinstance(metric, str) else set()
            # metric_stream extracts every numeric field; the per-metric
            # contract of the evidence channel requires filtering to the
            # requested field here (EAC12 discriminant).
            return [{"value": o.value, "basis": o.basis,
                     "observed_at": o.observed_at, "seq": o.seq}
                    for o in metric_stream(ws.events, names)
                    if not isinstance(metric, str) or o.field == metric]
        return source

    def _stage_evaluate(self, spec, run_id, outputs):
        al = AgentLoop(self.op, self.vid,
                       belief_source=self._belief_source())
        choice = al.choose(spec["candidates"])
        # The deterministic founder policy remains visible as the operating
        # baseline. UCR records its card but does not let either advisory
        # policy execute; operator review remains the authorization input.
        evidence_id = outputs["observe"]["evidence_id"]
        proposal_id = outputs["predict"]["proposal_id"]
        registry = [{
            "id": spec["metric"], "proposal_id": proposal_id,
            "numerator": {"ids": [evidence_id]},
            "denominator": None,
            "denominator_caveat": "ucr synthetic wiring comparison",
            "weaken_below": 0.20, "min_n": 1,
        }]
        baseline = founder_tick({
            "ledger": load_ledger(self.workspace_path),
            "registry": registry,
            "today": spec["evidence"]["known_at"]})
        return {"choice": choice,
                "deterministic_baseline": baseline,
                "baseline_controls_execution": False,
                "uncertainty_model": "agent_loop domain calibration",
                "calibrated_economic_utility": False}

    def _stage_challenge(self, spec, run_id, outputs):
        ec = ExecutiveCore(self.op, self.vid)
        objective_text = f"UCR {spec['venture_id']}: {spec['objective']}"
        row = self.op.db.execute(
            "SELECT id FROM objectives WHERE text=?", (objective_text,)).fetchone()
        objective_id = row["id"] if row else ec.compile_goal(
            objective_text, metrics=[spec["metric"]],
            constraints=[], eval_criteria=["preregistered prediction error"],
            budget=spec["cost_cap"], authority_level=0)
        executive = ec.tick({
            "proposal": {"action": "ucr_execute_experiment",
                         "payload": {"spend": spec["cost_cap"]}},
            "plan": {"predictions": [
                         f"{spec['metric']} near {spec['predicted_value']}"],
                     "cost": spec["cost_cap"],
                     "budget": spec["cost_cap"],
                     "dependencies": []},
            "task": {"risk": 0.4, "uncertainty": 0.4,
                     "irreversibility": 0.1, "impact": 0.5},
            "candidates": spec["candidates"]})
        selected = outputs["evaluate"]["choice"]
        selected_adv = ec.adversarial_review(selected)
        evidence_committed = outputs["ground"]["report_status"] == "committed"
        # Candidate-specific challenge enforcement: the adversarial review of
        # the SELECTED candidate gates proceed — it is not decorative.
        survives = bool(selected_adv.get("survives"))
        # Deferred/rejected/operator-referral selections are decisions too:
        # they must never trigger measurement execution.
        selected_kind = selected.get("kind") or selected.get("action")
        executable = selected_kind not in NON_EXECUTING_KINDS and bool(selected_kind)
        proceed = bool(evidence_committed and survives and executable
                       and executive["verdict"]
                       and executive["verdict"] not in ("blocked", "abstain"))
        if proceed:
            blocked_reason = None
        elif not evidence_committed:
            blocked_reason = "evidence not committed"
        elif not executable:
            blocked_reason = f"selection '{selected_kind}' is not an executing decision"
        elif not survives:
            blocked_reason = "selected candidate failed adversarial review"
        else:
            blocked_reason = "executive did not proceed"
        return {"objective_id": objective_id, "executive": executive,
                "selected_adversarial": selected_adv,
                "evidence_committed": evidence_committed,
                "selection_kind": selected_kind,
                "selection_executable": executable,
                "candidate_sha256": _candidate_sha(selected),
                "proceed": proceed,
                "blocked_reason": blocked_reason,
                "action_authorized": False}

    def _invocation_arguments(self, spec, run_id):
        return {"value": spec["measurement"]["value"],
                "metric": spec["metric"], "run_id": run_id}

    def _effect_envelope(self, spec, run_id, outputs, approved_budget,
                         candidate_sha_override=None):
        """Construct the exact-effect envelope. Used at authorize time (before
        operator approval) and recomputed at execution time from the actual
        invocation inputs — the digest must be identical or execution fails
        closed."""
        pid = outputs["predict"]["proposal_id"]
        tool = spec["measurement"].get("tool", "synthetic_measure")
        return build_effect_envelope(
            venture_id=spec["venture_id"], kernel_venture_id=self.vid,
            run_id=run_id, proposal_id=pid,
            candidate_sha256=(candidate_sha_override
                              or outputs["challenge"].get("candidate_sha256")),
            candidate_kind=outputs["challenge"].get("selection_kind"),
            challenge=outputs["challenge"],
            execution_mode=spec["mode"], tool=tool,
            tool_arguments=self._invocation_arguments(spec, run_id),
            metric=spec["metric"], cost_cap=spec["cost_cap"],
            approved_budget=approved_budget,
            idempotency_key=f"ucr-{run_id}-measure")

    def _stage_authorize(self, spec, run_id, outputs):
        ws = self._ws()
        pid = outputs["predict"]["proposal_id"]
        review_spec = spec["operator_review"]
        existing = next((e for e in ws.events if e.get("kind") == "review"
                         and e.get("proposal_id") == pid), None)
        envelope = None
        if outputs["challenge"]["proceed"] and spec["mode"] == "synthetic_local":
            envelope = self._effect_envelope(spec, run_id, outputs,
                                             review_spec.get("approved_budget", 0.0))
        if existing is None and outputs["challenge"]["proceed"]:
            existing = ws.review_experiment(
                pid, review_spec["reviewer"], review_spec["approve"],
                review_spec.get("approved_budget", 0.0),
                effect_envelope_sha256=(
                    canonical_envelope_sha256(envelope)
                    if envelope is not None else None))
        approved = bool(outputs["challenge"]["proceed"]
                        and existing and existing.get("approved"))
        task_id = None
        if approved and spec["mode"] == "synthetic_local":
            for row in self.op.db.execute(
                    "SELECT id,payload FROM tasks WHERE venture_id=?",
                    (self.vid,)).fetchall():
                try:
                    payload = json.loads(row["payload"] or "{}")
                except Exception:
                    continue
                if payload.get("ucr_run_id") == run_id and \
                        payload.get("proposal_id") == pid:
                    task_id = row["id"]
                    break
            if task_id is None:
                bound_sha = (existing or {}).get("effect_envelope_sha256")
                task_id = self.op.spawn_task(
                    self.vid, "ucr_synthetic_measurement",
                    payload={"ucr_run_id": run_id, "proposal_id": pid,
                             "metric": spec["metric"],
                             "candidate_sha256": outputs["challenge"].get("candidate_sha256"),
                             "candidate_kind": outputs["challenge"].get("selection_kind"),
                             "effect_envelope_sha256": bound_sha},
                    budget_cap=spec["cost_cap"])
        return {"review_id": existing.get("id") if existing else None,
                "operator_approved": approved,
                "reviewer": existing.get("reviewer") if existing else None,
                "task_id": task_id,
                "system_action_authorized": False,
                "operator_input_not_model_authority": True}

    def _stage_execute(self, spec, run_id, outputs):
        auth = outputs["authorize"]
        if spec["mode"] != "synthetic_local" or not auth.get("operator_approved"):
            return {"skipped": True, "reason": "not approved for synthetic execution",
                    "external_actions": 0}
        evidence = self._ucr_evidence(spec)
        proposal = (self._ucr_proposal(spec, run_id, evidence["id"])
                    if evidence else None)
        if proposal is None or \
                outputs["predict"].get("proposal_id") != proposal["id"]:
            raise PermissionError("ucr proposal does not match durable workspace")
        review_spec = spec["operator_review"]
        review = next((e for e in self._ws().events
                       if e.get("kind") == "review"
                       and e.get("proposal_id") == proposal["id"]), None)
        if (review is None or not review.get("approved")
                or review.get("id") != auth.get("review_id")
                or review.get("reviewer") != review_spec["reviewer"]
                or review.get("approved_budget")
                != review_spec.get("approved_budget", 0.0)):
            raise PermissionError("durable operator approval is missing")
        task_id = auth.get("task_id")
        if isinstance(task_id, bool) or not isinstance(task_id, int) or task_id <= 0:
            raise PermissionError("ucr measurement task is missing")
        task = self.op.db.execute(
            "SELECT payload FROM tasks WHERE id=? AND venture_id=?",
            (task_id, self.vid)).fetchone()
        try:
            payload = json.loads(task["payload"] or "{}") if task else {}
        except Exception:
            payload = {}
        if (task is None or payload.get("ucr_run_id") != run_id
                or payload.get("proposal_id") != proposal["id"]
                or payload.get("metric") != spec["metric"]):
            raise PermissionError("ucr measurement task does not match run")
        # Three-way anchoring: the durable task payload, the challenge record,
        # and the recomputed upstream selection must agree. Verifying only
        # payload-vs-challenge would let a corrupted challenge output carry a
        # consistent-but-wrong identity downstream.
        selection_sha = _candidate_sha(outputs["evaluate"].get("choice"))
        challenged_sha = outputs["challenge"].get("candidate_sha256")
        if (not challenged_sha or challenged_sha != selection_sha
                or payload.get("candidate_sha256") != selection_sha):
            raise PermissionError(
                "measurement task is not bound to the challenged candidate")
        # REL-03 exact-effect boundary: the durable approval must authorize
        # the EXACT effect. Recompute the envelope digest from the actual
        # invocation inputs — durable review budget, recomputed candidate
        # identity, exact normalized arguments — and verify it against the
        # hash-chained approval record. Authority is never reconstructed
        # from mutable runtime outputs.
        bound_sha = review.get("effect_envelope_sha256")
        if not bound_sha:
            raise PermissionError(
                "legacy unbound approval cannot authorize execution — "
                "the effect must be explicitly reauthorized")
        envelope = self._effect_envelope(
            spec, run_id, outputs, review.get("approved_budget", 0.0),
            candidate_sha_override=selection_sha)
        recomputed = canonical_envelope_sha256(envelope)
        if recomputed != bound_sha:
            raise PermissionError(
                "invocation does not match the durably approved effect envelope")
        if payload.get("effect_envelope_sha256") != bound_sha:
            raise PermissionError(
                "measurement task is not bound to the approved effect envelope")
        tool = spec["measurement"].get("tool", "synthetic_measure")
        key = f"ucr-{run_id}-measure"
        invocation_args = self._invocation_arguments(spec, run_id)
        # The executed identity is the kernel's request hash over exactly
        # these invocation inputs — computed BEFORE crossing the boundary so
        # the receipt can be cross-verified against it afterwards.
        expected_request_hash = self.op._hash(
            tool, "ucr-runtime", self.op._canonical_json(invocation_args), 0.0)
        result = self.registry.execute(
            task_id, self.vid, "ucr-runtime", tool,
            invocation_args,
            est_cost=0.0, idempotency_key=key)
        # Cross-verify the durable executed receipt: the stored request hash
        # must be exactly the invocation the approved envelope covers. The
        # receipt thus preserves BOTH identities — the approved effect
        # envelope digest and the executed request hash — and proves they
        # commit to the same effect.
        receipt_row = self.op.db.execute(
            "SELECT request_hash, status FROM tool_receipts "
            "WHERE venture_id=? AND task_id=? AND idempotency_key=?",
            (self.vid, task_id, key)).fetchone()
        if (receipt_row is None
                or receipt_row["request_hash"] != expected_request_hash
                or receipt_row["status"] != "completed"):
            raise PermissionError(
                "executed receipt does not match the approved invocation")
        value = result.get("metric_value", result.get("value"))
        _finite(value, "synthetic metric value", 0.0, 1.0)
        return {"skipped": False, "tool": tool, "metric_value": float(value),
                "tool_receipt": result, "synthetic": True,
                "candidate_sha256": challenged_sha,
                "effect_envelope_sha256": recomputed,
                "approved_effect_sha256": recomputed,
                "executed_request_hash": expected_request_hash,
                "external_actions": 0}

    def _stage_observe_outcomes(self, spec, run_id, outputs):
        if outputs["execute"].get("skipped"):
            return {"skipped": True, "reason": "no executed measurement"}
        ws = self._ws()
        pid = outputs["predict"]["proposal_id"]
        result = next((e for e in ws.events if e.get("kind") == "result"
                       and e.get("proposal_id") == pid), None)
        if result is None:
            meas = spec["measurement"]
            result = ws.record_result(
                pid, outputs["execute"]["metric_value"], meas["source_id"],
                meas["observed_at"], meas["known_at"],
                basis="simulated" if spec["mode"] == "synthetic_local"
                else "reported_by_source",
                effect_envelope_sha256=outputs["execute"].get(
                    "effect_envelope_sha256"))
        err = round(result["metric_value"] - spec["predicted_value"], 6)
        return {"skipped": False, "result_id": result["id"],
                "realized": result["metric_value"], "prediction_error": err,
                "basis": result["basis"],
                "approved_effect_sha256": outputs["execute"].get(
                    "approved_effect_sha256"),
                "executed_request_hash": outputs["execute"].get(
                    "executed_request_hash"),
                "synthetic_fixture": True}

    def _stage_learn(self, spec, run_id, outputs):
        if outputs["observe_outcomes"].get("skipped"):
            return {"skipped": True, "reason": "no outcome to learn from"}
        realized = outputs["observe_outcomes"]["realized"]
        al = AgentLoop(self.op, self.vid)
        pred_id = outputs["predict"]["prediction_id"]
        row = self.op.db.execute(
            "SELECT realized FROM predictions WHERE id=? AND venture_id=?",
            (pred_id, self.vid)).fetchone()
        if row and row["realized"] is None:
            closure = al.observe_result(
                pred_id, "synthetic measurement recorded",
                realized_value=realized,
                expected_value=spec["predicted_value"])
        else:
            closure = {"error": abs(realized - spec["predicted_value"]),
                       "resolved": True, "already_closed": True}
        ws = self._ws()
        outcome = ws.outcome_review()
        stream = metric_stream(ws.events, {spec["metric"]})
        beliefs = summarize(stream, today=date.today())
        belief = beliefs.get(spec["metric"])
        # Hypothesis evidence is explicitly marked synthetic. It is a wiring
        # demonstration, never real-world confirmation.
        he = HypothesisEngine(self.op)
        source_id = f"ucr:{run_id}:synthetic-outcome"
        existing = self.op.db.execute(
            "SELECT 1 FROM hypothesis_evidence WHERE hypothesis_id=? AND "
            "source_id=?", (outputs["understand"]["hypothesis_id"],
                           source_id)).fetchone()
        posterior = None
        if not existing:
            delta = 0.2 if abs(closure["error"] or 0) <= 0.10 else -0.2
            posterior = he.update_evidence(
                outputs["understand"]["hypothesis_id"], delta,
                quality=0.2, independent=False, n=1, kind="simulation",
                note="ucr synthetic lifecycle wiring only", source_id=source_id)
        return {"skipped": False, "prediction_closure": closure,
                "outcome_review": outcome,
                "belief_summary": (belief.__dict__ if belief else None),
                "hypothesis_posterior": posterior,
                "simulated_evidence_not_real_world": True}

    def _stage_improve_or_terminate(self, spec, run_id, outputs):
        learn = outputs["learn"]
        si = SelfImproveLoop(self.op, self.vid)
        if learn.get("skipped"):
            capability_id = si.record_capability(
                "ucr_cycle_completion", 0.0, 1.0)
            terminal = "terminated_before_outcome"
            reason = learn.get("reason")
            calibration = None
        else:
            err = abs(learn["prediction_closure"].get("error") or 0.0)
            calibration = max(0.0, 1.0 - err)
            capability_id = si.record_capability(
                "ucr_prediction_calibration", calibration, 0.9)
            reopen = learn["outcome_review"].get("reopen_recommendations") or []
            terminal = ("operator_review_required" if reopen
                        else "synthetic_cycle_complete")
            reason = ("outcome control recommends reopen" if reopen
                      else "bounded cycle reached explicit termination")
        return {"terminal_status": terminal, "reason": reason,
                "capability_gap_id": capability_id,
                "prediction_calibration_measure": calibration,
                "self_improvement": "measurement recorded; no promotion",
                "automatic_promotion": False,
                "default_policy_changed": False,
                "external_actions": 0}
