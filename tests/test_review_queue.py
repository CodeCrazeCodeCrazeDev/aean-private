"""review-queue-v1: deterministic aggregation of pending-review items
across marketplace registries. Read-only; mutates/authorizes nothing."""
import pytest

from ops.claim_graph import ClaimStore
from ops.disputes import DisputeRegistry
from ops.manual_outcome import ManualOutcomeStore
from ops.package_registry import PackageRegistry
from ops.review_queue import QUEUES, review_queue
from ops.work_orders import WorkOrderRegistry

_EV = {"authorized budget": {"a": "The authorized budget is KES 0."}}


def _pkg(pid="pkg-a"):
    return {
        "package_id": pid, "expert_id": "e", "venture_id": "o",
        "title": "t", "promised_outcome": "p", "metric": "m",
        "baseline": "b", "target": "t", "deadline": "d",
        "procedure": "p", "stop_rule": "s", "refund_rule": "r",
        "data_policy": "d", "price": 0, "authorized_budget": 0,
        "currency": "KES", "required_permissions": [],
        "required_evidence_subjects": ["authorized budget"],
        "consent_required": True, "version": 1,
    }


def _world():
    claims = ClaimStore()
    pkgs = PackageRegistry(claims=claims)
    pkgs.register(_pkg("pkg-a"))
    wos = WorkOrderRegistry(packages=pkgs)
    mo = ManualOutcomeStore(work_orders=wos)
    disp = DisputeRegistry(work_orders=wos)
    return claims, pkgs, wos, mo, disp


def _to_accepted(wos):
    o = wos.quote("pkg-a", customer="c1", goal="g",
                  acceptance_criteria="a", approved_budget=0,
                  deadline="d", idempotency_key="k1")["work_order"]
    wid = o["work_order_id"]
    for st, kw in (("awaiting_consent", {}),
                   ("authorized", {"consent_ref": "cr-1"}),
                   ("executing", {"kernel_receipt_id": 1}),
                   ("review", {}),
                   ("accepted", {"acceptance": {"by": "c1"}})):
        wos.transition(wid, st, **kw)
    return wid


def _listed(pkgs, pid="pkg-a", ver=1):
    for st, kw in (("structurally_valid", {}),
                   ("evidence_qualified",
                    {"evidence_by_subject": _EV}),
                   ("operator_review", {}), ("listed", {})):
        pkgs.transition(pid, st, ver, **kw)


def test_empty_world_empty_queue():
    rep = review_queue()
    assert rep["total"] == 0 and rep["items"] == []
    assert rep["sources"] == {"packages": False, "quotes": False,
                              "work_orders": False, "disputes": False,
                              "outcomes": False}
    assert rep["advisory_only"] and rep["mutates"] is False


def test_package_review_and_stale_evidence():
    claims, pkgs, wos, mo, disp = _world()
    pkgs.register(_pkg("pkg-review"))
    for st, kw in (("structurally_valid", {}),
                   ("evidence_qualified",
                    {"evidence_by_subject": _EV}),
                   ("operator_review", {})):
        pkgs.transition("pkg-review", st, 1, **kw)
    _listed(pkgs, "pkg-a")
    rep = review_queue(packages=pkgs)
    queues = {i["queue"] for i in rep["items"]}
    assert queues == {"package_review"}
    # now stale the listed package's evidence -> new queue entry
    cid = next(c for c in claims._claims
               if c.startswith("pkg-a@v1"))
    claims.transition_claim(cid, "verified")
    claims.transition_claim(cid, "retracted")
    rep = review_queue(packages=pkgs)
    by_q = {i["queue"]: i for i in rep["items"]}
    assert "stale_evidence" in by_q
    assert cid in by_q["stale_evidence"]["refs"]["stale_claims"]


def test_work_order_and_dispute_items():
    claims, pkgs, wos, mo, disp = _world()
    _listed(pkgs)
    wid = _to_accepted(wos)
    mo.request_reopen(wid, reason="wrong metric")
    d = disp.open(wid, reason="late")
    rep = review_queue(work_orders=wos, disputes=disp, outcomes=mo)
    queues = [i["queue"] for i in rep["items"]]
    assert "reopen_requested" in queues
    assert "dispute_open" in queues
    assert "wo_disputed" in queues  # dispute drove wo -> disputed
    # deterministic ordering: dispute queues first, oldest within
    assert queues == sorted(queues, key=QUEUES.index)
    rep2 = review_queue(work_orders=wos, disputes=disp, outcomes=mo)
    assert rep2["items"] == rep["items"]


def test_settlement_pending_and_quote_issued():
    from ops.quotes import QuoteRegistry
    claims, pkgs, wos, mo, disp = _world()
    _listed(pkgs)
    quotes = QuoteRegistry(packages=pkgs, work_orders=wos)
    q = quotes.issue("pkg-a", customer="c1", goal="g",
                     acceptance_criteria="a", deadline="d",
                     idempotency_key="k1")
    wid = _to_accepted(wos)
    outcome = {"package_id": "pkg-a", "metric": "m", "baseline": "b",
               "realized": "r", "observed_at": "2026-11-01",
               "evidence_ids": ["e1"],
               "verification_status": "verified_observed"}
    wos.transition(wid, "settlement_candidate", outcome=outcome)
    rep = review_queue(quotes=quotes, work_orders=wos)
    queues = {i["queue"] for i in rep["items"]}
    assert "quote_awaiting_response" in queues
    assert "settlement_pending" in queues
    assert rep["counts"]["quote_awaiting_response"] == 1
