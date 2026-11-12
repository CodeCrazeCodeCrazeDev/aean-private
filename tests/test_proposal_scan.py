"""proposal-scan-v1: requirement-aware proposal cards, advisory only."""
import os

import pytest

from ops import Operator
from ops.approvals import Approvals
from ops.claim_graph import ClaimStore
from ops.package_registry import PackageRegistry
from ops.proposal_scan import (requirement_scan,
                               tick_requirement_scan)
from ops.quotes import QuoteRegistry
from ops.work_orders import WorkOrderRegistry

_EV = {"authorized budget": {"a": "The authorized budget is KES 0."}}


def _pkg(pid, expert):
    return {
        "package_id": pid, "expert_id": expert, "venture_id": "o",
        "title": "callback plan", "promised_outcome": "one callback plan",
        "metric": "reply_rate", "baseline": "none", "target": "plan",
        "deadline": "7d", "procedure": "p", "stop_rule": "s",
        "refund_rule": "r", "data_policy": "d", "price": 0,
        "authorized_budget": 0, "currency": "KES",
        "required_permissions": [],
        "required_evidence_subjects": ["authorized budget"],
        "consent_required": True, "version": 1,
    }


def _world():
    claims = ClaimStore()
    pkgs = PackageRegistry(claims=claims)
    pkgs.register(_pkg("callback-plan-v1", "expert-a"))
    for st, kw in (("structurally_valid", {}),
                   ("evidence_qualified",
                    {"evidence_by_subject": _EV}),
                   ("operator_review", {}), ("listed", {})):
        pkgs.transition("callback-plan-v1", st, 1, **kw)
    wos = WorkOrderRegistry(packages=pkgs)
    quotes = QuoteRegistry(packages=pkgs, work_orders=wos)
    return pkgs, quotes


def test_cards_carry_score_and_requirements():
    pkgs, quotes = _world()
    rep = requirement_scan(pkgs, quotes, {
        "customer": "cust-1", "terms": ["callback"],
        "metric": "reply_rate"})
    assert rep["contract"] == "proposal-scan-v1"
    assert rep["counts"]["proposed"] == 1
    card = rep["cards"][0]
    # same shape as scan_for_proposals plus evidence
    for key in ("kind", "priority", "title", "detail", "package_id",
                "package_version", "customer", "proposed_kind"):
        assert key in card
    assert card["package_id"] == "callback-plan-v1"
    assert card["customer"] == "cust-1"
    assert card["score"] is not None
    assert card["score_components"]["metric_match"] == 1.0
    assert card["requirements_query"]["metric"] == "reply_rate"
    assert rep["files_nothing"] and rep["authorizes"] is False


def test_live_quote_suppressed():
    pkgs, quotes = _world()
    q = quotes.issue("callback-plan-v1", customer="cust-1", goal="g",
                     acceptance_criteria="a", deadline="d",
                     idempotency_key="k1")
    rep = requirement_scan(pkgs, quotes, {"customer": "cust-1"})
    assert rep["counts"]["skipped_live_quote"] == 1
    assert rep["counts"]["proposed"] == 0
    assert rep["cards"] == []
    # a different customer still gets the card
    rep2 = requirement_scan(pkgs, quotes, {"customer": "cust-2"})
    assert rep2["counts"]["proposed"] == 1


def test_gates_exclude_and_customer_required():
    pkgs, quotes = _world()
    with pytest.raises(ValueError, match="customer"):
        requirement_scan(pkgs, quotes, {"terms": ["callback"]})
    rep = requirement_scan(pkgs, quotes, {"customer": "cust-1",
                                          "max_price": 100,
                                          "currency": "USD"})
    assert rep["cards"] == []
    assert rep["counts"]["excluded"] == 1
    ex = rep["excluded"][0]
    assert ex["package_id"] == "callback-plan-v1"
    assert "currency_mismatch" in ex["reasons"]


def test_tick_requirement_scan_files_approvals(tmp_path):
    """Opt-in tick: scan + file quote_issue approvals, nothing
    executes."""
    mdir = str(tmp_path / "mkt")
    os.makedirs(mdir, exist_ok=True)
    claims = ClaimStore(os.path.join(mdir, "claims.json"))
    pkgs = PackageRegistry(os.path.join(mdir, "packages.json"),
                           claims=claims)
    pkgs.register(_pkg("callback-plan-v1", "expert-a"))
    for st, kw in (("structurally_valid", {}),
                   ("evidence_qualified",
                    {"evidence_by_subject": _EV}),
                   ("operator_review", {}), ("listed", {})):
        pkgs.transition("callback-plan-v1", st, 1, **kw)
    op = Operator(":memory:")
    vid = op.create_venture("v")
    appr = Approvals(op)

    res = tick_requirement_scan(
        appr, vid,
        {"customer": "cust-1", "terms": ["callback"]},
        marketplace_dir=mdir)
    assert res["scanned"] == 1 and len(res["filed"]) == 1
    assert res["failed"] == []
    pend = appr.pending(vid)
    assert len(pend) == 1 and pend[0]["kind"] == "quote_issue"
    # idempotent: second tick on same requirements files nothing new
    # (approvals.request collapses identical pending payloads and the
    # idempotency_key is deterministic)
    res2 = tick_requirement_scan(
        appr, vid,
        {"customer": "cust-1", "terms": ["callback"]},
        marketplace_dir=mdir)
    assert len(appr.pending(vid)) == 1
