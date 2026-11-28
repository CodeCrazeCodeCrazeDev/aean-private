"""quote-v1 + dispute-v1: immutable priced offers -> work orders,
and dispute/refund recommendation records (never executed payments)."""
import json
import time

import pytest

from ops.disputes import DisputeRegistry
from ops.package_registry import PackageRegistry
from ops.quotes import QuoteRegistry
from ops.work_orders import WorkOrderRegistry


def _world(path_quotes=None):
    pkgs = PackageRegistry()
    pkg = {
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
    ev = {"authorized budget": {"a": "The authorized budget is KES 0."},
          "delivery capacity": {"a": "The delivery capacity is 2."}}
    pkgs.register(pkg)
    for st, kw in (("structurally_valid", {}),
                   ("evidence_qualified", {"evidence_by_subject": ev}),
                   ("operator_review", {}), ("listed", {})):
        pkgs.transition("callback-plan-v1", st, 1, **kw)
    wo = WorkOrderRegistry(packages=pkgs)
    quotes = QuoteRegistry(path_quotes, packages=pkgs,
                           work_orders=wo)
    return pkgs, wo, quotes


def _issue(quotes, **over):
    kw = {"customer": "cust-1", "goal": "g",
          "acceptance_criteria": "a", "deadline": "d",
          "idempotency_key": "qk-1"}
    kw.update(over)
    return quotes.issue("callback-plan-v1", **kw)


# ---------- quotes ----------

def test_issue_snapshots_price_and_terms():
    pkgs, wo, quotes = _world()
    r = _issue(quotes)
    q = r["quote"]
    assert q["status"] == "issued"
    assert q["amount"] == 500 and q["currency"] == "KES"
    assert q["package_version"] == 1
    assert q["valid_until"] > time.time()


def test_quote_idempotent_and_key_bound():
    pkgs, wo, quotes = _world()
    r1 = _issue(quotes)
    r2 = _issue(quotes)
    assert r2["replayed"] and \
        r2["quote"]["quote_id"] == r1["quote"]["quote_id"]
    with pytest.raises(PermissionError):
        _issue(quotes, goal="different")


def test_quote_requires_listed_package():
    pkgs = PackageRegistry()
    wo = WorkOrderRegistry(packages=pkgs)
    quotes = QuoteRegistry(packages=pkgs, work_orders=wo)
    with pytest.raises(ValueError):
        quotes.issue("nope", customer="c", goal="g",
                     acceptance_criteria="a", deadline="d",
                     idempotency_key="k")


def test_accept_creates_pinned_work_order():
    pkgs, wo, quotes = _world()
    qid = _issue(quotes)["quote"]["quote_id"]
    q = quotes.accept(qid)
    assert q["status"] == "accepted"
    wo_id = q["work_order_id"]
    order = wo.get(wo_id)
    assert order["state"] == "quoted"
    assert order["package_version"] == 1
    assert order["approved_budget"] == 500   # quote amount carried
    # accepted quote cannot transition again
    with pytest.raises(ValueError):
        quotes.decline(qid)


def test_accept_stale_package_leaves_quote_retryable():
    """work_orders.quote re-validates purchasability — if claims went
    stale between issue and accept, the failure must leave the quote
    'issued' (retryable), never stranded 'accepted' with no order."""
    pkgs, wo, quotes = _world()
    qid = _issue(quotes)["quote"]["quote_id"]
    # claims invalidated between issuance and acceptance
    real = pkgs.purchasable
    pkgs.purchasable = lambda *a, **k: None
    with pytest.raises(ValueError):
        quotes.accept(qid)
    q = quotes.get(qid)
    assert q["status"] == "issued" and q["work_order_id"] is None
    assert wo.list() == []
    # claims refreshed -> the SAME quote converges (idempotent WO key)
    pkgs.purchasable = real
    q = quotes.accept(qid)
    assert q["status"] == "accepted" and q["work_order_id"]
    assert wo.get(q["work_order_id"])["package_version"] == 1


def test_accept_terminal_quote_creates_no_work_order():
    """A declined/expired quote must raise before any order is made —
    the WO-first ordering must not leak an orphan 'quoted' order."""
    pkgs, wo, quotes = _world()
    qid = _issue(quotes)["quote"]["quote_id"]
    quotes.decline(qid)
    with pytest.raises(ValueError):
        quotes.accept(qid)
    assert wo.list() == []


def test_decline_expire_supersede_are_terminal():
    pkgs, wo, quotes = _world()
    for i, (meth, st) in enumerate(
            (("decline", "declined"), ("expire", "expired"),
             ("supersede", "superseded"))):
        qid = _issue(quotes, idempotency_key=f"k-{i}")["quote"][
            "quote_id"]
        if meth == "decline":
            quotes.decline(qid, reason="r")
        elif meth == "expire":
            quotes.expire(qid)
        else:
            quotes.supersede(qid, note="replaced")
        assert quotes.get(qid)["status"] == st
        with pytest.raises(ValueError):
            quotes.accept(qid)


def test_expired_quote_cannot_be_accepted(tmp_path):
    pkgs, wo, _ = _world()
    # tiny validity so it expires immediately after issuance
    quotes = QuoteRegistry(packages=pkgs, work_orders=wo)
    q = quotes.issue("callback-plan-v1", customer="c", goal="g",
                     acceptance_criteria="a", deadline="d",
                     idempotency_key="k-xyz", valid_days=0.000001
                     )["quote"]
    time.sleep(0.2)
    with pytest.raises(ValueError):
        quotes.accept(q["quote_id"])
    assert quotes.get(q["quote_id"])["status"] == "expired"


def test_quote_persistence_roundtrip(tmp_path):
    path = str(tmp_path / "quotes.json")
    pkgs, wo, _ = _world()
    quotes = QuoteRegistry(path, packages=pkgs, work_orders=wo)
    _issue(quotes)
    quotes.save()
    q2 = QuoteRegistry.load(path, packages=pkgs, work_orders=wo)
    assert len(q2.list()) == 1
    assert q2.list()[0]["amount"] == 500


# ---------- disputes ----------

def _quoted_wo(wo):
    return wo.quote("callback-plan-v1", customer="c", goal="g",
                    acceptance_criteria="a", approved_budget=0,
                    deadline="d", idempotency_key="wok-1"
                    )["work_order"]["work_order_id"]


def _drivable_wo(wo):
    wid = _quoted_wo(wo)
    wo.transition(wid, "awaiting_consent")
    wo.transition(wid, "authorized", consent_ref="c-1")
    wo.transition(wid, "executing", kernel_receipt_id=1)
    return wid


def test_dispute_drives_wo_to_disputed_then_refunded():
    pkgs, wo, _ = _world()
    disp = DisputeRegistry(work_orders=wo)
    wid = _drivable_wo(wo)
    d = disp.open(wid, reason="deliverable missing pages",
                  evidence_refs=["email-3"])
    assert d["wo_transitioned"] is True
    assert wo.get(wid)["state"] == "disputed"
    r = disp.resolve(d["dispute_id"], resolution="refund_partial",
                     amount=200.0, rationale="partial delivery")
    assert r["resolution"]["refund"] == {
        "type": "partial", "amount": 200.0,
        "payment_executed": False}
    assert r["resolution"]["wo_transitioned"] == \
        "disputed->refunded"
    assert wo.get(wid)["state"] == "refunded"


def test_dispute_records_pre_transition_state():
    """wo_state_at_open must record the state BEFORE the dispute
    drove the order — get() returns the live dict, so reading after
    transition would always say 'disputed'."""
    pkgs, wo, _ = _world()
    disp = DisputeRegistry(work_orders=wo)
    wid = _drivable_wo(wo)
    d = disp.open(wid, reason="r")
    assert d["wo_state_at_open"] == "executing"


def test_dispute_reject_claim_returns_to_review():
    pkgs, wo, _ = _world()
    disp = DisputeRegistry(work_orders=wo)
    wid = _drivable_wo(wo)
    wo.transition(wid, "review")
    d = disp.open(wid, reason="claims scope creep")
    disp.resolve(d["dispute_id"], resolution="reject_claim",
                 rationale="in scope per contract")
    assert wo.get(wid)["state"] == "review"


def test_dispute_rules():
    pkgs, wo, _ = _world()
    disp = DisputeRegistry(work_orders=wo)
    wid = _drivable_wo(wo)
    with pytest.raises(ValueError):
        disp.open(wid, reason="")
    d = disp.open(wid, reason="r1")
    with pytest.raises(ValueError):       # one open dispute per wo
        disp.open(wid, reason="r2")
    with pytest.raises(ValueError):       # partial needs amount
        disp.resolve(d["dispute_id"], resolution="refund_partial")
    with pytest.raises(ValueError):       # amount on full is invalid
        disp.resolve(d["dispute_id"], resolution="refund_full",
                     amount=5)
    with pytest.raises(ValueError):       # bad resolution
        disp.resolve(d["dispute_id"], resolution="yolo")


def test_post_terminal_dispute_is_record_only():
    pkgs, wo, _ = _world()
    disp = DisputeRegistry(work_orders=wo)
    wid = _quoted_wo(wo)
    wo.transition(wid, "cancelled")
    d = disp.open(wid, reason="late complaint")
    assert d["wo_transitioned"] is False
    assert wo.get(wid)["state"] == "cancelled"
    r = disp.resolve(d["dispute_id"], resolution="no_action")
    assert r["resolution"]["wo_transitioned"] is None
    assert wo.get(wid)["state"] == "cancelled"


def test_dispute_persistence_roundtrip(tmp_path):
    path = str(tmp_path / "disputes.json")
    pkgs, wo, _ = _world()
    disp = DisputeRegistry(path, work_orders=wo)
    wid = _drivable_wo(wo)
    disp.open(wid, reason="r")
    disp.save()
    d2 = DisputeRegistry.load(path, work_orders=wo)
    assert len(d2.list()) == 1
