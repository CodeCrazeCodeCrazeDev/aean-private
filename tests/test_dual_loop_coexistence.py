"""W1-02: dual-loop reconciliation contract — the operator-facing
venture_cycle JSONL loop and the kernel cognitive_runtime lifecycle
write to the SAME venture workspace without corrupting the append-only
chain, and the combined ledger imports into the kernel store and
reconciles. This is the integration-contract verification for the
documented seam (release/M1 freeze decision 4)."""
import json
from datetime import date

from aean.memory import VentureWorkspace
from ops.cognitive_runtime import UnifiedCognitiveRuntime
from ops.jsonl_bridge import import_venture_workspace, reconcile
from ops.kernel import Operator
from ops.ledger_read import parse_events, verify_chain
from ops.tool_registry import TrustedToolRegistry

def _registry(op):
    reg = TrustedToolRegistry(op)

    def measure(args):
        return {"cost": 0.0, "metric_value": args["value"],
                "synthetic": True}

    reg.register("synthetic_measure", measure,
                 irreversible=False, requires_idempotency=True,
                 max_cost=0.0)
    return reg


def _spec():
    today = date.today().isoformat()
    base = {
        "venture_id": "ucr-demo",
        "business_type": "b2b_software",
        "objective": "Decide whether a narrowly scoped follow-up experiment is worthwhile",
        "evidence": {
            "claim": "Two synthetic interviews mention slow follow-up as a pain",
            "source_id": "synthetic-fixture-001",
            "observed_at": today,
            "known_at": today,
            "basis": "simulated",
            "fields": {"demo": {"value": 0.30, "basis": "simulated", "known_at": today, "source_id": "synthetic-fixture-001"}},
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
             "predictions": ["demo near 0.42"], "budget": 0.2, "rollback": "local only"},
            {"kind": "investigate", "action": "inspect_evidence", "goal_progress": 0.2,
             "info_gain": 0.3, "option_value": 0.0, "learning_value": 0.2,
             "cost": 0.1, "risk": 0.1, "irreversibility": 0.0,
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
    return base


def test_operator_and_kernel_loops_coexist_on_one_workspace(tmp_path):
    ws_path = str(tmp_path / "ucr-demo.jsonl")
    # operator loop writes first: evidence through the venture_cycle surface
    ws = VentureWorkspace(ws_path, venture_id="ucr-demo",
                          business_type="b2b_software")
    ws.add_evidence("operator-observed pain in interviews",
                    source_id="op-src-1", observed_at="2026-09-01",
                    known_at="2026-09-01", basis="reported_by_source")

    # kernel loop runs a full synthetic lifecycle against the SAME file
    op = Operator(str(tmp_path / "ops.db"))
    vid = op.create_venture("ucr-demo")
    op.grant(vid, "tool:synthetic_measure", 1, "operator")
    reg = _registry(op)
    rt = UnifiedCognitiveRuntime(op, ws_path, vid, reg)
    spec = _spec()
    out = rt.run(spec)
    assert out["status"] == "synthetic_cycle_complete"

    # the combined ledger: operator event + runtime lifecycle events,
    # chain still verifies across the interleave
    events = parse_events(ws_path)
    chain = verify_chain(events)
    assert chain["ok"] is True, chain
    kinds = [e.get("kind") for e in events]
    assert kinds.count("evidence") == 2  # operator + runtime grounding
    assert "operator-observed pain in interviews" in (
        json.dumps(events))

    # the combined ledger imports into the kernel store and reconciles
    rep = import_venture_workspace(op, ws_path)
    assert rep["hash_chain"] == "verified"
    rec = reconcile(op, ws_path)
    assert rec["ok"] is True, rec["errors"] + rec["mismatched_artifacts"]

    # no store auto-promoted imported content: imported reports are drafts
    rows = op.db.execute(
        "SELECT status FROM reports WHERE agent_id='jsonl-import'"
    ).fetchall()
    assert rows and all(r["status"] == "draft" for r in rows)
    # and the runtime's own ucr-namespaced rows coexist without collision
    ucr_rows = op.db.execute(
        "SELECT COUNT(*) c FROM artifacts WHERE locator LIKE 'ucr://%'"
    ).fetchone()["c"]
    assert ucr_rows >= 1
