"""stage1-workflow-demo-v1 — the 21 §11 Stage-1 exit, made runnable.

One Outcome Package walks the entire synthetic workflow:

    package draft -> structurally_valid -> evidence_qualified
      (claims auto-registered) -> operator_review -> listed
    -> claims verified -> work order quoted (idempotent replay)
    -> awaiting_consent -> authorized -> executing (kernel receipt)
    -> review -> accepted -> settlement_candidate -> settled

Every operation is appended to ops.jsonl BEFORE it executes. `--replay`
rebuilds the whole workspace from that log into a fresh directory with
the SAME executor and compares the resulting state — replayability is
verified, not asserted. Timestamps are excluded from comparison;
everything else (states, history sequences, claim statuses, ids,
receipt counts) must match exactly.

This is a SYNTHETIC fixture: fictional package, fictional customer,
trivial kernel tool. It demonstrates the machinery, not a real
outcome. Usage:

    python scripts/stage1_workflow_demo.py --out <new-dir>
    python scripts/stage1_workflow_demo.py --replay <dir>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

from ops import Operator                      # noqa: E402
from ops.claim_graph import ClaimStore        # noqa: E402
from ops.package_registry import PackageRegistry  # noqa: E402
from ops.work_orders import WorkOrderRegistry  # noqa: E402

PROTOCOL = "stage1-workflow-demo-v1"

ELIGIBLE = {
    "authorized budget": {"a": "The authorized budget is KES 0."},
    "delivery capacity": {"a": "The delivery capacity is 2 units."},
}
GOOD_OUTCOME = {
    "package_id": "callback-plan-v1", "metric": "verified_callback_plan",
    "baseline": "no plan", "realized": "one reviewed plan",
    "observed_at": "2026-11-12", "evidence_ids": ["receipt-1"],
    "verification_status": "verified_observed",
}


def _package(version=1):
    return {
        "package_id": "callback-plan-v1", "expert_id": "expert-7",
        "venture_id": "owner-3", "title": "Manual callback plan",
        "promised_outcome": "Prioritized callback plan delivered",
        "metric": "verified_callback_plan", "baseline": "no plan",
        "target": "one reviewed plan", "deadline": "2 business days",
        "procedure": "Review owned missed-call records and draft a plan",
        "stop_rule": "stop if consent expires or evidence conflicts",
        "refund_rule": "full refund if verified plan is not delivered",
        "data_policy": "venture isolated; delete on withdrawal",
        "price": 0, "authorized_budget": 0, "currency": "KES",
        "required_permissions": ["read_owned_call_log"],
        "required_evidence_subjects": ["authorized budget",
                                       "delivery capacity"],
        "consent_required": True, "version": version,
    }


def _quote_kwargs(venture_id):
    return {"customer": "owner-3", "goal": "get a reviewed callback "
            "plan", "acceptance_criteria": "one reviewed plan "
            "delivered", "approved_budget": 0,
            "deadline": "2 business days",
            "idempotency_key": "demo-quote-1",
            "venture_id": venture_id}


def canonical_ops():
    """The golden-path operation list. Deterministic: every id is
    either literal or resolved through ctx placeholders."""
    return [
        {"op": "package_register", "package": _package()},
        {"op": "package_transition", "package_id": "callback-plan-v1",
         "to": "structurally_valid", "version": 1},
        {"op": "package_transition", "package_id": "callback-plan-v1",
         "to": "evidence_qualified", "version": 1,
         "evidence_by_subject": ELIGIBLE},
        {"op": "package_transition", "package_id": "callback-plan-v1",
         "to": "operator_review", "version": 1},
        {"op": "package_transition", "package_id": "callback-plan-v1",
         "to": "listed", "version": 1},
        # claims the package depends on: reported -> verified
        {"op": "claim_transition",
         "claim_id": "callback-plan-v1@v1:authorized_budget:a",
         "to": "verified"},
        {"op": "claim_transition",
         "claim_id": "callback-plan-v1@v1:delivery_capacity:a",
         "to": "verified"},
        {"op": "venture_create", "name": "demo-venture"},
        {"op": "agent_register", "agent_id": "operator-agent"},
        {"op": "grant", "venture_id": "$venture",
         "action_class": "tool:noop", "level": 1},
        {"op": "task_spawn", "venture_id": "$venture", "kind": "demo"},
        {"op": "tool_execute", "task_id": "$task",
         "venture_id": "$venture", "agent_id": "operator-agent",
         "tool": "noop", "args": {}},
        {"op": "wo_quote", "package_id": "callback-plan-v1",
         "kwargs": _quote_kwargs("$venture")},
        # idempotent replay: same key + same request returns same order
        {"op": "wo_quote", "package_id": "callback-plan-v1",
         "kwargs": _quote_kwargs("$venture")},
        {"op": "wo_transition", "wo_id": "$wo",
         "to": "awaiting_consent"},
        {"op": "wo_transition", "wo_id": "$wo",
         "to": "authorized", "consent_ref": "consent-demo-1"},
        {"op": "wo_transition", "wo_id": "$wo", "to": "executing",
         "kernel_receipt_id": "$receipt"},
        {"op": "wo_transition", "wo_id": "$wo", "to": "review"},
        {"op": "wo_transition", "wo_id": "$wo", "to": "accepted",
         "acceptance": {"by": "owner-3", "at": "2026-11-12",
                        "evidence": ["receipt-1"]}},
        {"op": "wo_transition", "wo_id": "$wo",
         "to": "settlement_candidate", "outcome": GOOD_OUTCOME},
        {"op": "wo_transition", "wo_id": "$wo", "to": "settled",
         "settlement_ref": "settlement-auth-demo-1"},
    ]


def _resolve(v, ctx):
    if isinstance(v, str) and v.startswith("$") and \
            v[1:] in ctx:
        return ctx[v[1:]]
    if isinstance(v, dict):
        return {k: _resolve(x, ctx) for k, x in v.items()}
    if isinstance(v, list):
        return [_resolve(x, ctx) for x in v]
    return v


class _World:
    """Fresh registries bound to one output directory."""

    def __init__(self, out_dir):
        os.makedirs(out_dir, exist_ok=True)
        self.claims = ClaimStore(os.path.join(out_dir,
                                              "claims.json"))
        self.packages = PackageRegistry(
            os.path.join(out_dir, "packages.json"), claims=self.claims)
        self.op = Operator(os.path.join(out_dir, "kernel.sqlite"))
        self.wos = WorkOrderRegistry(
            os.path.join(out_dir, "work_orders.json"), op=self.op,
            packages=self.packages)
        self.log_path = os.path.join(out_dir, "ops.jsonl")
        self.ctx = {}

    def apply(self, rec):
        """Execute one recorded op against the live registries."""
        op = rec["op"]
        a = {k: _resolve(v, self.ctx) for k, v in rec.items()
             if k != "op"}
        if op == "package_register":
            self.packages.register(a["package"])
        elif op == "package_transition":
            self.packages.transition(a["package_id"], a["to"],
                                     a.get("version"),
                                     evidence_by_subject=
                                     a.get("evidence_by_subject"))
        elif op == "claim_transition":
            self.claims.transition_claim(a["claim_id"], a["to"])
        elif op == "venture_create":
            self.ctx["venture"] = self.op.create_venture(a["name"])
        elif op == "agent_register":
            self.op.register_agent(a["agent_id"])
        elif op == "grant":
            self.op.grant(a["venture_id"], a["action_class"],
                          a["level"], "operator")
        elif op == "task_spawn":
            self.ctx["task"] = self.op.spawn_task(a["venture_id"],
                                                 a["kind"])
        elif op == "tool_execute":
            self.op.execute_tool(a["task_id"], a["venture_id"],
                                 a["agent_id"], a["tool"], a["args"],
                                 lambda args: {"ok": True,
                                               "cost": 0.0})
            self.ctx["receipt"] = self.op.db.execute(
                "SELECT MAX(id) FROM tool_receipts").fetchone()[0]
        elif op == "wo_quote":
            kw = dict(a["kwargs"])
            res = self.wos.quote(a["package_id"], **kw)
            self.ctx["wo"] = res["work_order"]["work_order_id"]
            self.ctx.setdefault("quote_replays", []).append(
                {"replayed": res["replayed"],
                 "wo_id": res["work_order"]["work_order_id"]})
        elif op == "wo_transition":
            kw = {k: v for k, v in a.items()
                  if k not in ("wo_id", "to")}
            self.wos.transition(a["wo_id"], a["to"], **kw)
        else:
            raise ValueError(f"unknown op {op!r}")
        return self

    def record_and_apply(self, rec):
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, sort_keys=True) + "\n")
        return self.apply(rec)

    def snapshot(self):
        """Comparable end-state: no timestamps, no history ts — the
        structural truth replay must reproduce."""
        pkg_states = {}
        for pid, vers in self.packages._catalog.items():
            pkg_states[pid] = {str(v): rec["state"]
                               for v, rec in vers.items()}
        wo_states = {wid: {"state": wo["state"],
                           "package_version": wo["package_version"],
                           "receipt_verified": wo["receipt_verified"],
                           "settlement_ref": wo["settlement_ref"]}
                     for wid, wo in self.wos._orders.items()}
        claim_states = {cid: c["status"]
                        for cid, c in self.claims._claims.items()}
        dep_count = sum(len(v) for v in self.claims._deps.values())
        receipts = self.op.db.execute(
            "SELECT COUNT(*) c FROM tool_receipts").fetchone()["c"]
        hist = {wid: [h["to"] for h in wo["history"]]
                for wid, wo in self.wos._orders.items()}
        return {"packages": pkg_states, "work_orders": wo_states,
                "claims": claim_states, "dependency_edges": dep_count,
                "tool_receipts": receipts, "wo_history": hist}


def run_workflow(out_dir):
    w = _World(out_dir)
    ops = canonical_ops()
    for rec in ops:
        w.record_and_apply(rec)
    snap = w.snapshot()
    report = {
        "protocol": PROTOCOL, "synthetic": True,
        "ops_executed": len(ops),
        "wo_id": w.ctx.get("wo"),
        "quote_idempotent": (
            len(w.ctx.get("quote_replays", [])) == 2 and
            w.ctx["quote_replays"][0]["replayed"] is False and
            w.ctx["quote_replays"][1]["replayed"] is True and
            w.ctx["quote_replays"][0]["wo_id"] ==
            w.ctx["quote_replays"][1]["wo_id"]),
        "final": snap,
        "catalog_hashes": {
            name: hashlib.sha256(open(os.path.join(out_dir, name),
                                     "rb").read()).hexdigest()
            for name in ("claims.json", "packages.json",
                         "work_orders.json", "kernel.sqlite",
                         "ops.jsonl")
            if os.path.exists(os.path.join(out_dir, name))},
    }
    with open(os.path.join(out_dir, "workflow-report.json"), "w",
              encoding="utf-8") as f:
        json.dump(report, f, sort_keys=True, indent=1)
    return report


def replay(in_dir):
    ops_path = os.path.join(in_dir, "ops.jsonl")
    with open(ops_path, encoding="utf-8") as f:
        ops = [json.loads(line) for line in f if line.strip()]
    with tempfile.TemporaryDirectory() as tmp:
        w = _World(tmp)
        for rec in ops:
            w.apply(rec)          # same executor, no re-logging
        snap = w.snapshot()
        w.op.db.close()           # Windows: release kernel.sqlite
                                  # before tempdir cleanup
    with open(os.path.join(in_dir, "workflow-report.json"),
              encoding="utf-8") as f:
        expected = json.load(f)["final"]
    diffs = {k: {"expected": expected.get(k), "replayed": snap.get(k)}
             for k in set(expected) | set(snap)
             if expected.get(k) != snap.get(k)}
    result = {"protocol": PROTOCOL, "ops_replayed": len(ops),
              "match": not diffs, "diffs": diffs}
    with open(os.path.join(in_dir, "replay-report.json"), "w",
              encoding="utf-8") as f:
        json.dump(result, f, sort_keys=True, indent=1)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", help="new directory for the demo workspace")
    ap.add_argument("--replay", help="re-verify an existing workspace")
    args = ap.parse_args()
    if args.replay:
        res = replay(args.replay)
        print(json.dumps({"match": res["match"],
                          "ops_replayed": res["ops_replayed"],
                          "diffs": list(res["diffs"])}, indent=1))
        return 0 if res["match"] else 1
    if not args.out:
        ap.error("--out or --replay required")
    rep = run_workflow(args.out)
    wo = rep["final"]["work_orders"]
    state = next(iter(wo.values()))["state"] if wo else "none"
    print(json.dumps({"protocol": PROTOCOL, "synthetic": True,
                      "ops": rep["ops_executed"],
                      "work_order_state": state,
                      "packages": rep["final"]["packages"],
                      "claims": len(rep["final"]["claims"]),
                      "report": os.path.join(args.out,
                                             "workflow-report.json")},
                     indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
