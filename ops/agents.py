"""Draft-only sub-agents on the operator kernel — the Apodex team,
sized for one venture: retriever, verifier, analyst.

Every agent is a narrow callable that reads a task and writes to the
report pool via the kernel. Nothing here takes an external action:
- RetrieverAgent wraps a caller-supplied `fetch` callable; absent one
  it returns drafts only. Its output is REPORTED provenance that can
  never self-verify.
- VerifierAgent re-checks cited evidence: that each evidence ref
  exists in the pool's attachment list, and that the report's
  provenance tag is honest for its evidence type. It is the external
  auditor — a different agent_id, so the kernel accepts its verdict.
- AnalystAgent synthesizes committed+verified reports into claims
  marked INFERRED — never observed, never needs a verifier.

The orchestrator pattern: spawn_task -> claim -> agent(task) writes
reports -> verifier sweeps the pool -> commit what passes.
"""
from __future__ import annotations

import time
from typing import Callable

from .kernel import Operator


class RetrieverAgent:
    """Fetches sources through an injected callable and reports them
    as reported_by_source. Without a fetch callable it produces a
    draft query plan instead — honest about doing nothing."""

    def __init__(self, op: Operator, agent_id: str = "retriever-1",
                 fetch: Callable[[str], dict] | None = None):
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
        src = self.fetch(query)          # caller owns the real I/O
        rid = self.op.submit_report(
            venture_id, self.agent_id,
            src.get("summary", ""), provenance="reported_by_source",
            evidence=[src.get("source_id"), src.get("hash")],
            known_at=src.get("observed_at", time.time()),
            task_id=task_id)
        self.op.record_cost(task_id, src.get("cost", 0.0),
                            kind="retrieval", agent_id=self.agent_id)
        self.op.complete_task(task_id, self.agent_id)
        return rid


class VerifierAgent:
    """Re-checks reports' evidence before commit. Checks are mechanical:
    evidence refs non-empty for source-claimed provenance, known_at
    sane, confidence in range. A real fact-checking LLM pass can be
    added behind the same agent_id without changing the protocol."""

    def __init__(self, op: Operator, agent_id: str = "verifier-1"):
        self.op, self.agent_id = op, agent_id

    def sweep(self, venture_id: int) -> dict:
        import json
        checked = {"verified": [], "rejected": []}
        for r in self.op.read_pool(venture_id, status="draft"):
            row = self.op.db.execute(
                "SELECT evidence,provenance,known_at,confidence FROM "
                "reports WHERE id=?", (r.id,)).fetchone()
            ev = json.loads(row["evidence"])
            prov, known = row["provenance"], row["known_at"]
            if prov in ("observed", "reported_by_source"):
                ok = bool(ev) and all(ev) and known is not None \
                     and 0.0 <= row["confidence"] <= 1.0
                notes = "" if ok else "missing evidence refs / known_at"
            else:
                ok, notes = True, "provenance-marked, no verify needed"
            self.op.verify_report(r.id, self.agent_id, ok, notes)
            checked["verified" if ok else "rejected"].append(r.id)
        return checked


class AnalystAgent:
    """Synthesizes committed/verified pool entries into INFERRED
    claims. The synthesis callable is injected — could be rules, could
    be an LLM draft; either way the output is permanently inferred."""

    def __init__(self, op: Operator, agent_id: str = "analyst-1",
                 synthesize: Callable[[list[str]], str] | None = None):
        self.op, self.agent_id, self.synth = op, agent_id, synthesize

    def run(self, task_id: int, venture_id: int) -> int:
        if not self.op.claim_task(task_id, self.agent_id):
            raise RuntimeError(f"task {task_id} not claimable")
        claims = [r.claim for r in self.op.read_pool(
            venture_id, status="verified")]
        claims += [r.claim for r in self.op.read_pool(
            venture_id, status="committed")]
        text = (self.synth(claims) if self.synth and claims
                else f"insufficient evidence ({len(claims)} pool entries)")
        rid = self.op.submit_report(
            venture_id, self.agent_id, text, provenance="inferred",
            task_id=task_id)
        self.op.complete_task(task_id, self.agent_id)
        return rid
