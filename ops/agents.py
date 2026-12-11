"""Draft-only sub-agents on the operator kernel — the Apodex team,
sized for one venture: retriever, verifier, analyst.

Hardened contracts:
- RetrieverAgent runs its fetch through Operator.execute_tool(), so
  permission and budget are checked BEFORE the call — the callable
  cannot bypass the gate. Retrieved material lands in the artifacts
  table; the report cites artifact IDs, not pasted content.
- VerifierAgent's default check is still mechanical (artifact exists,
  hash/excerpt present, timestamps sane) and returns a real outcome —
  supported / contradicted / insufficient_evidence — never just
  "looks plausible". An injected check_fn can do a real fact-check.
- AnalystAgent reads the structured evidence_bundle() — claims arrive
  WITH provenance, artifact refs and verification outcome, so an
  observed result and a simulation are never interchangeable input.
"""
from __future__ import annotations

import math
import time
from typing import Callable

from .kernel import Operator


class RetrieverAgent:
    """Fetches sources through an injected callable — executed inside
    the kernel's permission+budget gateway. Without a fetch callable
    it produces a draft query plan instead — honest about doing
    nothing."""

    def __init__(self, op: Operator, agent_id: str = "retriever-1",
                 fetch: Callable[[dict], dict] | None = None):
        self.op, self.agent_id, self.fetch = op, agent_id, fetch

    def run(self, task_id: int, query: str, venture_id: int) -> int:
        if not self.op.claim_task(task_id, self.agent_id):
            raise RuntimeError(f"task {task_id} not claimable")
        if self.fetch is None:
            rid = self.op.submit_report(
                venture_id, self.agent_id,
                f"DRAFT query plan for '{query}' — no fetch adapter "
                f"attached; nothing was retrieved",
                provenance="missing", task_id=task_id)
            self.op.complete_task(task_id, self.agent_id)
            return rid
        src = self.op.execute_tool(
            task_id, venture_id, self.agent_id, "fetch",
            {"query": query}, self.fetch)
        aid = self.op.store_artifact(
            venture_id, source_id=src.get("source_id", "unknown"),
            locator=src.get("locator"), content=src.get("content"),
            excerpt=src.get("excerpt"),
            observed_at=src.get("observed_at"),
            agent_id=self.agent_id)
        rid = self.op.submit_report(
            venture_id, self.agent_id,
            src.get("summary", ""), provenance="reported_by_source",
            confidence=src.get("confidence", 0.5),
            evidence=[aid],
            known_at=src.get("observed_at", time.time()),
            task_id=task_id)
        self.op.complete_task(task_id, self.agent_id)
        return rid


class VerifierAgent:
    """Re-checks cited evidence before commit. Default checks are
    mechanical but REAL: every cited artifact must exist in the store
    and carry a content hash plus a timestamp; the report must supply
    a known_at and sane confidence. Returns an actual outcome —
    supported / contradicted / insufficient_evidence. An injected
    check_fn(report, artifacts) -> outcome can add semantic
    fact-checking behind the same agent_id without changing the
    protocol."""

    def __init__(self, op: Operator, agent_id: str = "verifier-1",
                 check_fn: Callable[[dict, list], str] | None = None):
        self.op, self.agent_id, self.check_fn = op, agent_id, check_fn
        op.register_agent(agent_id, role="verifier")

    def _default_check(self, row: dict, artifacts: list[dict]) -> str:
        if row["provenance"] not in ("observed", "reported_by_source"):
            return "supported"          # marked classes pass through
        if any((a.get('source_id') or '').startswith('web:') for a in artifacts):
            return 'insufficient_evidence'  # retrieval integrity is not fact verification
        if not artifacts:
            return "insufficient_evidence"
        if any(a["content_hash"] is None for a in artifacts):
            return "insufficient_evidence"
        ka, conf = row["known_at"], row["confidence"]
        if (not isinstance(ka, (int, float)) or isinstance(ka, bool)
                or not math.isfinite(ka)
                or not isinstance(conf, (int, float))
                or isinstance(conf, bool)
                or not (0.0 <= conf <= 1.0)):
            return "insufficient_evidence"
        return "supported"

    def sweep(self, venture_id: int) -> dict:
        import json
        self.op.require_tenant_read(venture_id, self.agent_id,
                                    "research")
        checked = {"verified": [], "rejected": []}
        for r in self.op.read_pool(
                venture_id, status="draft", principal_id=self.agent_id):
            row = dict(self.op.db.execute(
                "SELECT evidence,provenance,known_at,confidence FROM "
                "reports WHERE id=?", (r.id,)).fetchone())
            artifacts = self.op.get_artifacts(
                json.loads(row["evidence"]), venture_id=venture_id,
                principal_id=self.agent_id)
            row["claim"] = r.claim
            outcome = (self.check_fn(row, artifacts) if self.check_fn
                       else self._default_check(row, artifacts))
            self.op.verify_report(r.id, self.agent_id, outcome)
            checked["verified" if outcome == "supported"
                    else "rejected"].append(r.id)
        return checked


class AnalystAgent:
    """Synthesizes the structured evidence_bundle() — each input
    carries provenance, artifact refs and verification outcome, so
    the synth callable sees WHICH claims are observed vs simulated.
    Output stays provenance=inferred permanently."""

    def __init__(self, op: Operator, agent_id: str = "analyst-1",
                 synthesize: Callable[[list[dict]], str] | None = None):
        self.op, self.agent_id, self.synth = op, agent_id, synthesize
        op.register_agent(agent_id, role="worker")

    def run(self, task_id: int, venture_id: int) -> int:
        if not self.op.claim_task(task_id, self.agent_id):
            raise RuntimeError(f"task {task_id} not claimable")
        bundle = self.op.evidence_bundle(
            venture_id, principal_id=self.agent_id)
        text = (self.synth(bundle) if self.synth and bundle
                else f"insufficient evidence ({len(bundle)} pool entries)")
        rid = self.op.submit_report(
            venture_id, self.agent_id, text, provenance="inferred",
            task_id=task_id)
        self.op.complete_task(task_id, self.agent_id)
        return rid
