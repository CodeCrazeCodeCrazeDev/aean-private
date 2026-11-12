"""package-registry-v1 + work-order-v1: listing lifecycle gates,
version pinning, consent/receipt/outcome gates, idempotent quotes.
These objects track commercial state — nothing here moves money,
sends anything, or grants authority."""
import json

import pytest

from ops import Operator
from ops.package_registry import PackageRegistry
from ops.work_orders import WorkOrderRegistry


def good_package(**over):
    pkg = {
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
        "consent_required": True, "version": 1,
    }
    pkg.update(over)
    return pkg


ELIGIBLE = {
    "authorized budget": {"a": "The authorized budget is KES 0."},
    "delivery capacity": {"a": "The delivery capacity is 2 units."},
}
CONFLICTING = {
    "authorized budget": {"a": "The authorized budget is KES 0."},
    "delivery capacity": {"a": "The delivery capacity is 2 units.",
                          "b": "The delivery capacity is 8 units."},
}
GOOD_OUTCOME = {
    "package_id": "callback-plan-v1", "metric": "verified_callback_plan",
    "baseline": "no plan", "realized": "one reviewed plan",
    "observed_at": "2026-11-12", "evidence_ids": ["receipt-1"],
    "verification_status": "verified_observed",
}


def _walk_to_listed(reg, pkg=None):
    pkg = pkg or good_package()
    reg.register(pkg)
    pid, ver = pkg["package_id"], pkg["version"]
    steps = [("structurally_valid", {}),
             ("evidence_qualified", {"evidence_by_subject": ELIGIBLE}),
             ("operator_review", {}), ("listed", {})]
    for st, kw in steps:
        reg.transition(pid, st, ver, **kw)
    return pid, ver


def _listed_packages():
    reg = PackageRegistry()
    _walk_to_listed(reg)
    return reg


def _quote_kwargs(**over):
    kw = {"customer": "owner-3", "goal": "get a reviewed callback plan",
          "acceptance_criteria": "one reviewed plan delivered",
          "approved_budget": 0, "deadline": "2 business days",
          "idempotency_key": "quote-1"}
    kw.update(over)
    return kw


def _kernel_receipt(op, vid):
    op.grant(vid, "tool:noop", 1, "operator")
    tid = op.spawn_task(vid, "t")
    op.execute_tool(tid, vid, "a", "noop", {},
                    lambda a: {"ok": True, "cost": 0.0})
    return op.db.execute(
        "SELECT MAX(id) FROM tool_receipts").fetchone()[0]


# ---------- package registry ----------

def test_package_walks_to_listed_with_gated_history():
    reg = PackageRegistry()
    _walk_to_listed(reg)
    e = reg.get("callback-plan-v1")
    assert e["state"] == "listed"
    assert [h["to"] for h in e["history"]] == [
        "draft", "structurally_valid", "evidence_qualified",
        "operator_review", "listed"]
    eq = e["history"][2]["data"]
    assert eq["checks"] == 2 and eq["authority_granted"] is False


def test_structurally_valid_rejects_bad_contract():
    reg = PackageRegistry()
    bad = good_package()
    del bad["metric"]
    reg.register(bad)
    with pytest.raises(ValueError):
        reg.transition("callback-plan-v1", "structurally_valid")
    assert reg.get("callback-plan-v1")["state"] == "draft"


def test_evidence_qualified_needs_eligible_evidence():
    reg = PackageRegistry()
    reg.register(good_package())
    reg.transition("callback-plan-v1", "structurally_valid")
    with pytest.raises(ValueError):
        reg.transition("callback-plan-v1", "evidence_qualified")
    with pytest.raises(ValueError):
        reg.transition("callback-plan-v1", "evidence_qualified",
                       evidence_by_subject=CONFLICTING)
    assert reg.get("callback-plan-v1")["state"] == \
        "structurally_valid"


def test_only_listed_is_purchasable():
    reg = PackageRegistry()
    _walk_to_listed(reg)
    assert reg.purchasable("callback-plan-v1")["version"] == 1
    reg.transition("callback-plan-v1", "paused")
    assert reg.purchasable("callback-plan-v1") is None
    reg.transition("callback-plan-v1", "listed")
    reg.transition("callback-plan-v1", "suspended")
    assert reg.purchasable("callback-plan-v1") is None
    reg.transition("callback-plan-v1", "listed")
    assert reg.purchasable("callback-plan-v1") is not None


def test_package_versions_immutable_and_monotonic():
    reg = _listed_packages()
    with pytest.raises(ValueError):
        reg.register(good_package())
    reg.register(good_package(version=2))
    with pytest.raises(ValueError):
        reg.register(good_package(version=2))
    assert reg.get("callback-plan-v1")["version"] == 2
    assert reg.get("callback-plan-v1", version=1)["state"] == "listed"


def test_retired_is_terminal_and_draft_can_abandon():
    reg = PackageRegistry()
    reg.register(good_package())
    reg.transition("callback-plan-v1", "retired")
    with pytest.raises(ValueError):
        reg.transition("callback-plan-v1", "structurally_valid")


def test_only_operator_transitions_packages():
    reg = PackageRegistry()
    reg.register(good_package())
    with pytest.raises(PermissionError):
        reg.transition("callback-plan-v1", "structurally_valid",
                       by="agent-1")


def test_package_load_demotes_invalid_fail_closed(tmp_path):
    path = str(tmp_path / "pkgs.json")
    doc = {"contract": "package-registry-v1", "catalog": {
        "bad-pkg": {"versions": {"1": {
            "package": good_package(package_id="bad-pkg",
                                    metric=""),
            "state": "listed", "history": []}}}}}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f)
    reg = PackageRegistry.load(path)
    e = reg.get("bad-pkg")
    assert e["state"] == "draft"           # was stored 'listed'
    assert reg.load_report[0]["action"] == "demoted_to_draft"


# ---------- work orders ----------

def test_quote_requires_listed_package():
    pkgs = PackageRegistry()
    pkgs.register(good_package())          # still draft
    wo = WorkOrderRegistry(packages=pkgs)
    with pytest.raises(ValueError):
        wo.quote("callback-plan-v1", **_quote_kwargs())


def test_quote_pins_version_and_is_idempotent():
    pkgs = _listed_packages()
    wo = WorkOrderRegistry(packages=pkgs)
    r1 = wo.quote("callback-plan-v1", **_quote_kwargs())
    assert not r1["replayed"]
    o = r1["work_order"]
    assert o["state"] == "quoted"
    assert o["package_id"] == "callback-plan-v1"
    assert o["package_version"] == 1
    assert o["approved_budget"] == 0
    r2 = wo.quote("callback-plan-v1", **_quote_kwargs())
    assert r2["replayed"] and \
        r2["work_order"]["work_order_id"] == o["work_order_id"]
    with pytest.raises(PermissionError):
        wo.quote("callback-plan-v1",
                 **_quote_kwargs(goal="a different goal"))


def test_quote_requires_fields():
    pkgs = _listed_packages()
    wo = WorkOrderRegistry(packages=pkgs)
    with pytest.raises(ValueError):
        wo.quote("callback-plan-v1",
                 **_quote_kwargs(idempotency_key=""))
    with pytest.raises(ValueError):
        wo.quote("callback-plan-v1",
                 **_quote_kwargs(approved_budget=-1))


def _op_venture():
    op = Operator(":memory:")
    vid = op.create_venture("v")
    op.register_agent("a", "worker")
    return op, vid


def test_full_happy_path_to_settled():
    pkgs = _listed_packages()
    op, vid = _op_venture()
    wo = WorkOrderRegistry(packages=pkgs, op=op)
    o = wo.quote("callback-plan-v1", venture_id=vid,
                 **_quote_kwargs())["work_order"]
    wid = o["work_order_id"]
    wo.transition(wid, "awaiting_consent")
    wo.transition(wid, "authorized", consent_ref="consent-1")
    rid = _kernel_receipt(op, vid)
    wo.transition(wid, "executing", kernel_receipt_id=rid)
    assert wo.get(wid)["receipt_verified"] is True
    wo.transition(wid, "review")
    wo.transition(wid, "accepted",
                  acceptance={"by": "owner-3", "at": "2026-11-12",
                              "evidence": ["receipt-1"]})
    wo.transition(wid, "settlement_candidate", outcome=GOOD_OUTCOME)
    wo.transition(wid, "settled", settlement_ref="auth-77")
    e = wo.get(wid)
    assert e["state"] == "settled"
    assert e["settlement_ref"] == "auth-77"
    assert e["kernel_receipt_id"] == rid
    assert e["consent_ref"] == "consent-1"


def test_consent_required_before_authority():
    pkgs = _listed_packages()
    wo = WorkOrderRegistry(packages=pkgs)
    wid = wo.quote("callback-plan-v1",
                   **_quote_kwargs())["work_order"]["work_order_id"]
    wo.transition(wid, "awaiting_consent")
    with pytest.raises(ValueError):
        wo.transition(wid, "authorized")
    assert wo.get(wid)["state"] == "awaiting_consent"


def test_executing_requires_kernel_receipt():
    pkgs = _listed_packages()
    op, vid = _op_venture()
    wo = WorkOrderRegistry(packages=pkgs, op=op)
    wid = wo.quote("callback-plan-v1", venture_id=vid,
                   **_quote_kwargs())["work_order"]["work_order_id"]
    wo.transition(wid, "awaiting_consent")
    wo.transition(wid, "authorized", consent_ref="c-1")
    with pytest.raises(ValueError):
        wo.transition(wid, "executing")
    with pytest.raises(ValueError):
        wo.transition(wid, "executing", kernel_receipt_id=999999)
    assert wo.get(wid)["state"] == "authorized"


def test_unbound_registry_records_declared_receipt():
    pkgs = _listed_packages()
    wo = WorkOrderRegistry(packages=pkgs)   # no op bound
    wid = wo.quote("callback-plan-v1",
                   **_quote_kwargs())["work_order"]["work_order_id"]
    wo.transition(wid, "awaiting_consent")
    wo.transition(wid, "authorized", consent_ref="c-1")
    wo.transition(wid, "executing", kernel_receipt_id=42)
    e = wo.get(wid)
    assert e["state"] == "executing"
    assert e["receipt_verified"] is False   # declared, not verified


def test_receipt_must_match_work_order_venture():
    pkgs = _listed_packages()
    op, vid = _op_venture()
    vid2 = op.create_venture("other")
    wo = WorkOrderRegistry(packages=pkgs, op=op)
    wid = wo.quote("callback-plan-v1", venture_id=vid,
                   **_quote_kwargs())["work_order"]["work_order_id"]
    wo.transition(wid, "awaiting_consent")
    wo.transition(wid, "authorized", consent_ref="c-1")
    op.grant(vid2, "tool:noop", 1, "operator")
    tid = op.spawn_task(vid2, "t")
    op.execute_tool(tid, vid2, "a", "noop", {},
                    lambda a: {"ok": True, "cost": 0.0})
    rid = op.db.execute(
        "SELECT MAX(id) FROM tool_receipts").fetchone()[0]
    with pytest.raises(ValueError):
        wo.transition(wid, "executing", kernel_receipt_id=rid)


def test_settlement_candidate_needs_verified_outcome():
    pkgs = _listed_packages()
    wo = WorkOrderRegistry(packages=pkgs)
    wid = wo.quote("callback-plan-v1",
                   **_quote_kwargs())["work_order"]["work_order_id"]
    for st in ("awaiting_consent", "authorized", "executing",
               "review", "accepted"):
        kw = {"consent_ref": "c-1"} if st == "authorized" else \
             {"kernel_receipt_id": 1} if st == "executing" else \
             {"acceptance": {"by": "owner-3"}} if st == "accepted" else {}
        wo.transition(wid, st, **kw)
    bad = dict(GOOD_OUTCOME, verification_status="proxy")
    with pytest.raises(ValueError):
        wo.transition(wid, "settlement_candidate", outcome=bad)
    wo.transition(wid, "settlement_candidate", outcome=GOOD_OUTCOME)
    assert wo.get(wid)["state"] == "settlement_candidate"


def test_settled_requires_authorization_reference():
    pkgs = _listed_packages()
    wo = WorkOrderRegistry(packages=pkgs)
    wid = wo.quote("callback-plan-v1",
                   **_quote_kwargs())["work_order"]["work_order_id"]
    for st in ("awaiting_consent", "authorized", "executing",
               "review", "accepted", "settlement_candidate"):
        kw = {"consent_ref": "c-1"} if st == "authorized" else \
             {"kernel_receipt_id": 1} if st == "executing" else \
             {"acceptance": {"by": "o"}} if st == "accepted" else \
             {"outcome": GOOD_OUTCOME} if \
             st == "settlement_candidate" else {}
        wo.transition(wid, st, **kw)
    with pytest.raises(ValueError):
        wo.transition(wid, "settled")
    wo.transition(wid, "settled", settlement_ref="auth-1")
    assert wo.get(wid)["state"] == "settled"


def test_dispute_and_cancel_paths():
    pkgs = _listed_packages()
    wo = WorkOrderRegistry(packages=pkgs)
    wid = wo.quote("callback-plan-v1",
                   **_quote_kwargs())["work_order"]["work_order_id"]
    wo.transition(wid, "cancelled")
    with pytest.raises(ValueError):
        wo.transition(wid, "awaiting_consent")
    wid2 = wo.quote("callback-plan-v1", venture_id=None,
                    **_quote_kwargs(idempotency_key="q-2")
                    )["work_order"]["work_order_id"]
    wo.transition(wid2, "awaiting_consent")
    wo.transition(wid2, "authorized", consent_ref="c")
    wo.transition(wid2, "expired")
    assert wo.get(wid2)["state"] == "expired"


def test_only_operator_runs_work_orders():
    pkgs = _listed_packages()
    wo = WorkOrderRegistry(packages=pkgs)
    with pytest.raises(PermissionError):
        wo.quote("callback-plan-v1", by="agent-1",
                 **_quote_kwargs())


def test_work_order_persistence_roundtrip(tmp_path):
    path = str(tmp_path / "wos.json")
    pkgs = _listed_packages()
    wo = WorkOrderRegistry(path, packages=pkgs)
    wo.quote("callback-plan-v1", **_quote_kwargs())
    wo2 = WorkOrderRegistry.load(path, packages=pkgs)
    orders = wo2.list()
    assert len(orders) == 1 and orders[0]["state"] == "quoted"
    # idempotency survives reload
    r = wo2.quote("callback-plan-v1", **_quote_kwargs())
    assert r["replayed"]
