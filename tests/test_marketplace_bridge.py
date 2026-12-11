"""marketplace-bridge-v1: propose -> approve -> execute for quotes
and work orders. Proposals are approval requests; executors
re-validate at execute time; nothing mutates without approval."""
import json
import os

import pytest

from ops import Operator
from ops.approvals import Approvals
from ops.claim_graph import ClaimStore
from ops.marketplace_bridge import (pending_marketplace,
                                    propose_quote,
                                    propose_quote_accept,
                                    quote_accept_exec,
                                    quote_issue_exec,
                                    scan_for_proposals)
from ops.package_registry import PackageRegistry
from ops.quotes import QuoteRegistry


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

QUOTE_FIELDS = {"package_id": "callback-plan-v1", "customer": "cust-1",
                "goal": "g", "acceptance_criteria": "a",
                "deadline": "d", "idempotency_key": "k-1"}


def _world(tmp_path):
    mdir = str(tmp_path / "mkt")
    os.makedirs(mdir, exist_ok=True)
    claims = ClaimStore(os.path.join(mdir, "claims.json"))
    pkgs = PackageRegistry(os.path.join(mdir, "packages.json"),
                           claims=claims)
    pkgs.register(_package())
    for st, kw in (("structurally_valid", {}),
                   ("evidence_qualified",
                    {"evidence_by_subject": EV}),
                   ("operator_review", {}), ("listed", {})):
        pkgs.transition("callback-plan-v1", st, 1, **kw)
    op = Operator(":memory:")
    vid = op.create_venture("v")
    appr = Approvals(op)
    return mdir, op, vid, appr, pkgs, claims


def _ctx(mdir, db_path=None):
    return {"marketplace_dir": mdir, "kernel_db": db_path}


def _approve_execute(op, appr, item_id, kind, payload, ctx):
    appr.decide(item_id, True, "operator")
    fn = {"quote_issue": quote_issue_exec,
          "quote_accept": quote_accept_exec}[kind]
    return fn(payload, ctx)


def test_propose_with_db_path_closes_kernel_handle(tmp_path):
    """propose_quote opens Operator(db_path) inside _world — the
    handle must be released or Windows locks the kernel file."""
    mdir, op, vid, appr, pkgs, claims = _world(tmp_path)
    kdb = tmp_path / "k.sqlite"
    propose_quote(appr, vid, dict(QUOTE_FIELDS),
                  marketplace_dir=mdir, db_path=str(kdb))
    kdb.unlink()


def test_tick_marketplace_closes_kernel_handle(tmp_path):
    """tick_marketplace opens _world for the scan AND one per
    propose_quote — none may leak a kernel handle."""
    from ops.marketplace_bridge import tick_marketplace
    mdir, op, vid, appr, pkgs, claims = _world(tmp_path)
    QuoteRegistry(os.path.join(mdir, "quotes.json"),
                  packages=pkgs).save()
    kdb = tmp_path / "k.sqlite"
    out = tick_marketplace(appr, vid, ["cust-1"],
                           marketplace_dir=mdir, db_path=str(kdb))
    assert out["filed"] and not out["failed"]
    kdb.unlink()


def test_propose_files_pending_approval(tmp_path):
    mdir, op, vid, appr, pkgs, claims = _world(tmp_path)
    item = propose_quote(appr, vid, dict(QUOTE_FIELDS),
                         marketplace_dir=mdir)
    pend = pending_marketplace(appr, vid)
    assert len(pend) == 1 and pend[0]["kind"] == "quote_issue"
    assert pend[0]["id"] == item


def test_propose_validates_package_and_fields(tmp_path):
    mdir, op, vid, appr, pkgs, claims = _world(tmp_path)
    with pytest.raises(ValueError):
        propose_quote(appr, vid, {"package_id": "callback-plan-v1"},
                      marketplace_dir=mdir)
    with pytest.raises(ValueError):
        propose_quote(appr, vid,
                      dict(QUOTE_FIELDS, package_id="nope"),
                      marketplace_dir=mdir)


def test_full_quote_to_work_order_path(tmp_path):
    mdir, op, vid, appr, pkgs, claims = _world(tmp_path)
    # 1. propose + approve + execute quote_issue
    item = propose_quote(appr, vid, dict(QUOTE_FIELDS),
                         marketplace_dir=mdir)
    payload = json.loads(appr._get(item)["payload_json"])
    res = _approve_execute(op, appr, item, "quote_issue", payload,
                           _ctx(mdir))
    assert res["status"] == "issued" and res["amount"] == 500
    # quote now exists in the catalog
    quotes = QuoteRegistry.load(os.path.join(mdir, "quotes.json"))
    qid = res["quote_id"]
    assert quotes.get(qid)["status"] == "issued"
    # 2. propose + approve + execute quote_accept -> work order
    item2 = propose_quote_accept(appr, vid, qid,
                                 marketplace_dir=mdir)
    payload2 = json.loads(appr._get(item2)["payload_json"])
    res2 = _approve_execute(op, appr, item2, "quote_accept",
                            payload2, _ctx(mdir))
    assert res2["status"] == "accepted"
    from ops.work_orders import WorkOrderRegistry
    wos = WorkOrderRegistry.load(os.path.join(mdir,
                                              "work_orders.json"))
    wo = wos.get(res2["work_order_id"])
    assert wo["state"] == "quoted" and wo["package_version"] == 1
    # audit events landed in the kernel chain
    kinds = [r["kind"] for r in op.db.execute(
        "SELECT kind FROM events")]
    assert "approval_granted" in kinds
    assert op.verify_event_chain()["ok"] is True


def test_stale_claims_block_at_execute_time(tmp_path):
    mdir, op, vid, appr, pkgs, claims = _world(tmp_path)
    item = propose_quote(appr, vid, dict(QUOTE_FIELDS),
                         marketplace_dir=mdir)
    payload = json.loads(appr._get(item)["payload_json"])
    # evidence invalidated between proposal and approval
    target = next(c for c in claims._claims
                  if "authorized_budget" in c)
    claims.transition_claim(target, "verified")
    claims.transition_claim(target, "retracted")
    appr.decide(item, True, "operator")
    with pytest.raises(ValueError):
        quote_issue_exec(payload, _ctx(mdir))


def test_stale_claims_block_versioned_quote_at_execute_time(tmp_path):
    """Marketplace cards pin package_version — the versioned
    purchasable branch used to skip the staleness check entirely,
    letting stale claims authorize work (21 §4.3)."""
    mdir, op, vid, appr, pkgs, claims = _world(tmp_path)
    item = propose_quote(appr, vid, dict(QUOTE_FIELDS, version=1),
                         marketplace_dir=mdir)
    payload = json.loads(appr._get(item)["payload_json"])
    target = next(c for c in claims._claims
                  if "authorized_budget" in c)
    claims.transition_claim(target, "verified")
    claims.transition_claim(target, "retracted")
    appr.decide(item, True, "operator")
    with pytest.raises(ValueError):
        quote_issue_exec(payload, _ctx(mdir))


def test_scan_for_proposals_cards_and_dedup(tmp_path):
    mdir, op, vid, appr, pkgs, claims = _world(tmp_path)
    quotes = QuoteRegistry(os.path.join(mdir, "quotes.json"),
                           packages=pkgs)
    cards = scan_for_proposals(pkgs, quotes, ["cust-1", "cust-2"])
    assert len(cards) == 2
    assert all(c["kind"] == "marketplace_proposal" for c in cards)
    # after a live quote exists for cust-1, only cust-2 remains
    quotes.issue("callback-plan-v1", customer="cust-1", goal="g",
                 acceptance_criteria="a", deadline="d",
                 idempotency_key="k-x")
    cards2 = scan_for_proposals(pkgs, quotes, ["cust-1", "cust-2"])
    assert [c["customer"] for c in cards2] == ["cust-2"]


def test_tick_marketplace_files_and_dedups(tmp_path):
    from ops.marketplace_bridge import tick_marketplace
    mdir, op, vid, appr, pkgs, claims = _world(tmp_path)
    out = tick_marketplace(appr, vid, ["cust-1", "cust-2"],
                           marketplace_dir=mdir)
    assert out["scanned"] == 2 and len(out["filed"]) == 2
    pend = pending_marketplace(appr, vid)
    assert len(pend) == 2
    # second tick: same pending requests collapse, no new items
    out2 = tick_marketplace(appr, vid, ["cust-1", "cust-2"],
                            marketplace_dir=mdir)
    assert len(pending_marketplace(appr, vid)) == 2
    # payload carries package-derived goal/criteria/deadline
    payload = json.loads(appr._get(out2["filed"][0]["item"])
                         ["payload_json"])
    assert payload["goal"] == "p"  # promised_outcome from package
    assert payload["idempotency_key"].startswith("mktq-")


def test_marketplace_candidates_feed_agent_loop(tmp_path):
    """agent_loop.choose() scores marketplace candidates; the winner
    carries everything propose_quote needs via _quote_fields."""
    from ops.agent_loop import AgentLoop
    from ops.marketplace_bridge import (_quote_fields,
                                        marketplace_candidates)
    mdir, op, vid, appr, pkgs, claims = _world(tmp_path)
    from ops.quotes import QuoteRegistry
    quotes = QuoteRegistry(os.path.join(mdir, "quotes.json"),
                           packages=pkgs)
    loop = AgentLoop(op, vid)
    cands = marketplace_candidates(pkgs, quotes, ["cust-1", "cust-2"])
    assert len(cands) == 2
    assert all(c["domain"] == "marketplace" for c in cands)
    choice = loop.choose(cands)
    assert choice["kind"] == "marketplace_proposal"
    assert choice["value"] > 0
    # chosen candidate converts to a fileable proposal
    fields = _quote_fields(pkgs, choice)
    item = propose_quote(appr, vid, fields, marketplace_dir=mdir)
    assert pending_marketplace(appr, vid)[0]["id"] == item
