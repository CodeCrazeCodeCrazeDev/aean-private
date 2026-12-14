"""Executable checks for execution-fabric-v1 (upgrade 04)."""
import pytest

from ops.authorization import AuthorizationLedger
from ops.execution_fabric import ExecutionFabric
from ops.kernel import Operator, PermissionDenied

STEPS = [
    {"id": "spec", "domain": "engineering", "tool": "write_spec",
     "est_cost": 0},
    {"id": "invoice", "domain": "financial", "tool": "draft_invoice",
     "depends_on": ["spec"], "est_cost": 1, "args": {"amount_minor": 900}},
    {"id": "onboard", "domain": "operational", "tool": "onboard_checklist",
     "depends_on": ["invoice"], "est_cost": 0},
]


def setup(path=":memory:"):
    op = Operator(path)
    vid = op.create_venture("fab")
    op.register_agent("worker")
    for s in STEPS:
        op.grant(vid, f"tool:{s['tool']}", 1, "operator")
    f = ExecutionFabric(op, vid)
    return op, vid, f, f.define("first-customer", STEPS)


def test_only_operator_defines_and_cycles_rejected():
    op, vid, f, wf = setup()
    with pytest.raises(PermissionError):
        f.define("x", STEPS, by="planner")
    with pytest.raises(ValueError):
        f.define("x", [{"id": "a", "domain": "engineering", "tool": "t",
                        "depends_on": ["b"]},
                       {"id": "b", "domain": "engineering", "tool": "t"}])
    with pytest.raises(ValueError):
        f.define("x", [{"id": "a", "domain": "marketing", "tool": "t"}])


def test_dependencies_permissions_and_financial_authorization():
    op, vid, f, wf = setup()
    assert f.status(wf)["runnable"] == ["spec"]
    with pytest.raises(PermissionError):
        f.run_step(wf, "invoice", "worker", lambda a: {})
    f.run_step(wf, "spec", "worker", lambda a: {"doc": "v1"})
    with pytest.raises(PermissionError, match="authorization"):
        f.run_step(wf, "invoice", "worker", lambda a: {})
    auth = AuthorizationLedger(op)
    wrong = auth.issue(vid, "fabric:send_invoice")
    with pytest.raises(PermissionError):
        f.run_step(wf, "invoice", "worker", lambda a: {},
                   authorization_id=wrong["id"])
    other = auth.issue(vid, "fabric:draft_invoice",
                       {"workflow_id": wf + 99, "step_id": "invoice"})
    with pytest.raises(PermissionError, match="scope_mismatch"):
        f.run_step(wf, "invoice", "worker", lambda a: {},
                   authorization_id=other["id"])
    rec = auth.issue(vid, "fabric:draft_invoice",
                     {"workflow_id": wf, "step_id": "invoice"})
    calls = []
    f.run_step(wf, "invoice", "worker",
               lambda a: calls.append(a) or {"cost": 1},
               authorization_id=rec["id"])
    again = f.run_step(wf, "invoice", "worker",
                       lambda a: calls.append(a) or {"cost": 1},
                       authorization_id=rec["id"])
    assert again["replayed"] and len(calls) == 1
    op.revoke(vid, "tool:onboard_checklist")
    with pytest.raises(PermissionDenied):
        f.run_step(wf, "onboard", "worker", lambda a: {})
    assert f.status(wf)["runnable"] == ["onboard"]


def test_durable_resume_after_restart(tmp_path):
    db = str(tmp_path / "fabric.db")
    op, vid, f, wf = setup(db)
    f.run_step(wf, "spec", "worker", lambda a: {"doc": "v1"})
    op.db.close()
    op2 = Operator(db)
    f2 = ExecutionFabric(op2, vid)
    st = f2.status(wf)
    assert st["runnable"] == ["invoice"]
    assert st["steps"][0]["task_status"] == "resolved"
    assert f2.run_step(wf, "spec", "worker", lambda a: {})["replayed"]
    assert op2.verify_event_chain()["ok"]


def test_failure_cancels_only_dependents():
    op, vid, f, wf = setup()

    def boom(_):
        raise RuntimeError("tool crashed")
    with pytest.raises(RuntimeError):
        f.run_step(wf, "spec", "worker", boom)
    st = {s["step_id"]: s["status"] for s in f.status(wf)["steps"]}
    assert st == {"spec": "failed", "invoice": "cancelled",
                  "onboard": "cancelled"}
    with pytest.raises(PermissionError):
        f.run_step(wf, "spec", "worker", lambda a: {})


def test_resolved_task_recovers_stranded_step():
    op, vid, f, wf = setup()
    f._set = lambda *a, **k: None  # crash between resolve_task and _set
    f.run_step(wf, "spec", "worker", lambda a: {"doc": "v1"})
    del f._set
    assert f.status(wf)["runnable"] == ["spec"]
    out = f.run_step(wf, "spec", "worker", lambda a: 1 / 0)
    assert out["replayed"] and out["doc"] == "v1"
    assert f.status(wf)["runnable"] == ["invoice"]


def test_failure_cascade_leaves_independent_branch_pending():
    op, vid, f, _ = setup()
    steps = [dict(s) for s in STEPS] + [
        {"id": "independent", "domain": "engineering",
         "tool": "write_spec", "est_cost": 0},
    ]
    wf = f.define("independent-branch", steps)

    def boom(_):
        raise RuntimeError("tool crashed")
    with pytest.raises(RuntimeError):
        f.run_step(wf, "spec", "worker", boom)
    st = {s["step_id"]: s["status"] for s in f.status(wf)["steps"]}
    assert st["spec"] == "failed"
    assert st["invoice"] == st["onboard"] == "cancelled"
    assert st["independent"] == "pending"
    assert op.verify_event_chain()["ok"]
