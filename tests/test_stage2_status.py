"""stage2_status — per-work-order runbook position, read-only."""
import json
import os

from scripts.stage2_status import status


def _world(tmp_path):
    mdir = str(tmp_path / "mkt")
    os.makedirs(mdir, exist_ok=True)
    from ops.claim_graph import ClaimStore
    from ops.package_registry import PackageRegistry
    from ops.work_orders import WorkOrderRegistry
    claims = ClaimStore(os.path.join(mdir, "claims.json"))
    pkgs = PackageRegistry(os.path.join(mdir, "packages.json"),
                           claims=claims)
    pkg = {
        "package_id": "callback-plan-v1", "expert_id": "e",
        "venture_id": "o", "title": "t",
        "promised_outcome": "p", "metric": "m", "baseline": "b",
        "target": "t", "deadline": "d", "procedure": "p",
        "stop_rule": "s", "refund_rule": "r", "data_policy": "d",
        "price": 0, "authorized_budget": 0, "currency": "KES",
        "required_permissions": [],
        "required_evidence_subjects": ["authorized budget",
                                       "delivery capacity"],
        "consent_required": True, "version": 1,
    }
    ev = {"authorized budget":
          {"a": "The authorized budget is KES 0."},
          "delivery capacity":
          {"a": "The delivery capacity is 2."}}
    pkgs.register(pkg)
    for st, kw in (("structurally_valid", {}),
                   ("evidence_qualified",
                    {"evidence_by_subject": ev}),
                   ("operator_review", {}), ("listed", {})):
        pkgs.transition("callback-plan-v1", st, 1, **kw)
    wo = WorkOrderRegistry(os.path.join(mdir, "work_orders.json"),
                           packages=pkgs)
    wid = wo.quote("callback-plan-v1", customer="c", goal="g",
                   acceptance_criteria="a", approved_budget=0,
                   deadline="d", idempotency_key="k1"
                   )["work_order"]["work_order_id"]
    return mdir, wo, wid


def test_status_walks_runbook(tmp_path):
    mdir, wo, wid = _world(tmp_path)
    out = status(mdir)
    assert len(out["work_orders"]) == 1
    row = out["work_orders"][0]
    assert row["state"] == "quoted" and row["next_step"] == \
        "record_consent"
    # advance the work order to executing so delivery is legal
    wo.transition(wid, "awaiting_consent")
    wo.transition(wid, "authorized", consent_ref="c")
    wo.transition(wid, "executing", kernel_receipt_id=1)
    # record consent + delivery -> next is outcome
    from ops.manual_outcome import ManualOutcomeStore
    mo = ManualOutcomeStore(os.path.join(mdir,
                                         "manual_outcomes.json"),
                            work_orders=wo)
    mo.record_consent(wid, customer="c", scope="s", method="m")
    mo.record_delivery(wid, delivered_by="op",
                       artifact_ref="manual-v1")
    row = status(mdir)["work_orders"][0]
    assert row["records"] == ["consent", "delivery"]
    assert row["next_step"] == "record_outcome"


def test_absent_catalog_is_empty(tmp_path):
    out = status(str(tmp_path / "nope"))
    assert out["work_orders"] == []
