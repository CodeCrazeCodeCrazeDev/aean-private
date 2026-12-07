"""FounderLoop — one venture's observe -> verify -> synthesize ->
propose cycle over the kernel + domain layer.

What it does NOT do: send, spend, deploy, or decide for you. Every
cycle ends with a *proposal* — an inferred report plus (optionally) a
queued task waiting on your permission grant and your `resolve_task`.
The operator runs the adapters; the loop runs the evidence discipline.

step(vid) returns a plain dict of what happened this cycle so the
operator can audit it against the event log.
"""
from __future__ import annotations

from .agents import AnalystAgent, RetrieverAgent, VerifierAgent
from .kernel import Operator


class FounderLoop:
    def __init__(self, op: Operator, fetch=None,
                 check_fn=None, synth=None,
                 retriever_id: str = "retriever-1",
                 verifier_id: str = "verifier-1",
                 analyst_id: str = "analyst-1"):
        self.op = op
        self.retriever = RetrieverAgent(op, retriever_id, fetch=fetch)
        self.verifier = VerifierAgent(op, verifier_id,
                                      check_fn=check_fn)
        self.analyst = AnalystAgent(op, analyst_id,
                                    synthesize=synth)

    def step(self, venture_id: int,
             principal: str | None = None) -> dict:
        """Run one founder-loop tick: drain queued retrieve tasks,
        sweep the pool, commit what verifies, synthesize, propose.
        `principal` is the acting member a queued synthesize task is
        attributed to on tenant-owned ventures."""
        self.op.require_tenant_read(venture_id, principal, "task")
        out = {"retrieved": [], "verified": [], "rejected": [],
               "committed": [], "proposals": []}

        import json
        rows = self.op.db.execute(
            "SELECT id,kind,payload FROM tasks WHERE venture_id=? AND "
            "status='queued' AND kind LIKE 'retrieve%'",
            (venture_id,)).fetchall()
        for t in rows:
            try:
                q = json.loads(t["payload"] or "{}").get("q", "")
                rid = self.retriever.run(t["id"], q, venture_id)
                out["retrieved"].append(rid)
            except Exception as e:              # task failure is data
                self.op.fail_task(t["id"], self.retriever.agent_id,
                                  str(e))

        swept = self.verifier.sweep(venture_id)
        out["verified"], out["rejected"] = (swept["verified"],
                                            swept["rejected"])
        for rid in out["verified"]:
            self.op.commit_report(rid, by=self.verifier.agent_id)
            out["committed"].append(rid)

        if out["committed"]:
            tid = self.op.spawn_task(venture_id, "synthesize",
                                     actor=principal)
            out["proposals"].append(
                self.analyst.run(tid, venture_id))
        return out
