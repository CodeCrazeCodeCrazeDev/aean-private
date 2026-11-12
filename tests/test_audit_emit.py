"""audit-emit: registries bound to an Operator write every mutation
into the kernel's hash-chained event log; unbound stays silent."""
import pytest

from ops import Operator
from ops.audit_emit import emit
from ops.claim_graph import ClaimStore
from ops.disputes import DisputeRegistry
from ops.manual_outcome import ManualOutcomeStore
from ops.package_registry import PackageRegistry
from ops.quotes import QuoteRegistry
from ops.work_orders import WorkOrderRegistry


def _events(op):
    return op.db.execute(
        "SELECT kind, entity, entity_id, agent_id, data "
        "FROM events ORDER BY id").fetchall()


def _kinds(op):
    return [r["kind"] for r in _events(op)]


def _package():
    return {
        "package_id": "callback-plan-v1", "expert_id": "e",
        "venture_id": "o", "title": "t",
        "promised_outcome": "p", "metric": "m", "baseline": "b",
        "target": "t", "deadline": "d", "procedure": "p",
        "stop_rule": "s", "refund_rule": "r", "data_policy": "d",
        "price": 500, "authorized_budget": 50, "currency": "KES",
        "required_permissions": ["x"],
        "required_evidence_subjects": ["authorized budget",
                                       "delivery capacity"],
        "consent_required": True, "version": 1,
    }


EV = {"authorized budget": {"a": "The authorized budget is KES 0."},
      "delivery capacity": {"a": "The delivery capacity is 2."}}


def _listed(pkgs):
    pkgs.register(_package())
    for st, kw in (("structurally_valid", {}),
                   ("evidence_qualified", {"evidence_by_subject": EV}),
                   ("operator_review", {}), ("listed", {})):
        pkgs.transition("callback-plan-v1", st, 1, **kw)


def test_unbound_emit_is_noop():
    emit(None, "x", "y", "z", "operator")   # must not raise


def test_full_chain_emits_hash_linked_events():
    op = Operator(":memory:")
    vid = op.create_venture("v")
    claims = ClaimStore(op=op)
    pkgs = PackageRegistry(claims=claims, op=op)
    _listed(pkgs)
    wo = WorkOrderRegistry(packages=pkgs, op=op)
    wid = wo.quote("callback-plan-v1", customer="c", goal="g",
                   acceptance_criteria="a", approved_budget=0,
                   deadline="d", idempotency_key="k1",
                   venture_id=vid)["work_order"]["work_order_id"]
    wo.transition(wid, "awaiting_consent")
    wo.transition(wid, "authorized", consent_ref="c")
    op.register_agent("a", "worker")
    op.grant(vid, "tool:noop", 1, "operator")
    tid = op.spawn_task(vid, "t")
    op.execute_tool(tid, vid, "a", "noop", {},
                    lambda a: {"ok": True, "cost": 0.0})
    rid = op.db.execute(
        "SELECT MAX(id) FROM tool_receipts").fetchone()[0]
    wo.transition(wid, "executing", kernel_receipt_id=rid)
    quotes = QuoteRegistry(packages=pkgs, work_orders=wo, op=op)
    quotes.issue("callback-plan-v1", customer="c2", goal="g",
                 acceptance_criteria="a", deadline="d",
                 idempotency_key="q1")
    mo = ManualOutcomeStore(work_orders=wo, op=op)
    mo.record_consent(wid, customer="c", scope="s", method="m")
    disp = DisputeRegistry(work_orders=wo, op=op)
    disp.open(wid, reason="r")

    kinds = _kinds(op)
    for expected in ("package_registered", "package_transition",
                     "claim_registered", "work_order_quoted",
                     "work_order_transition", "quote_issued",
                     "manual_outcome_consent", "dispute_opened"):
        assert expected in kinds, f"missing {expected} in {kinds}"
    # every emitted event is hash-chained
    assert op.verify_event_chain()["ok"] is True


def test_event_rows_carry_string_ids_and_actor():
    op = Operator(":memory:")
    pkgs = PackageRegistry(op=op)
    _listed(pkgs)
    rows = [r for r in _events(op)
            if r["kind"] == "package_transition"]
    assert rows and rows[0]["agent_id"] == "operator"
    assert rows[0]["entity_id"] == "callback-plan-v1@v1"
    data = __import__("json").loads(rows[0]["data"])
    assert data["to"] == "structurally_valid"
