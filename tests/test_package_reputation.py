"""package-reputation-v1: receipt-derived per-package counters.

Aggregates operator-recorded work orders, outcomes, complaints,
disputes and reopen requests into honest counts — explicitly not a
calibrated reputation score. Unbound stores report null, never zero.
"""
import pytest

from ops.claim_graph import ClaimStore
from ops.disputes import DisputeRegistry
from ops.manual_outcome import ManualOutcomeStore
from ops.package_registry import PackageRegistry
from ops.package_reputation import reputation
from ops.work_orders import WorkOrderRegistry


def _package(pid="pkg-a", expert="expert-1"):
    return {
        "package_id": pid, "expert_id": expert, "venture_id": "o",
        "title": "t", "promised_outcome": "p", "metric": "m",
        "baseline": "b", "target": "t", "deadline": "d",
        "procedure": "p", "stop_rule": "s", "refund_rule": "r",
        "data_policy": "d", "price": 100, "authorized_budget": 50,
        "currency": "KES", "required_permissions": [],
        "required_evidence_subjects": ["authorized budget"],
        "consent_required": True, "version": 1,
    }


_EV = {"authorized budget": {"a": "The authorized budget is KES 0."}}


def _world():
    """In-memory registries: pkg-a listed, pkg-b draft."""
    claims = ClaimStore()
    pkgs = PackageRegistry(claims=claims)
    pkgs.register(_package("pkg-a"))
    for st, kw in (("structurally_valid", {}),
                   ("evidence_qualified",
                    {"evidence_by_subject": _EV}),
                   ("operator_review", {}), ("listed", {})):
        pkgs.transition("pkg-a", st, 1, **kw)
    pkgs.register(_package("pkg-b", expert="expert-2"))
    wos = WorkOrderRegistry(packages=pkgs)
    mo = ManualOutcomeStore(work_orders=wos)
    disp = DisputeRegistry(work_orders=wos)
    return pkgs, wos, mo, disp


def _accepted_wo(wos, *, key="k1", customer="cust-alias-1"):
    """Drive one work order to 'accepted' via the legal chain."""
    o = wos.quote("pkg-a", customer=customer, goal="g",
                  acceptance_criteria="a", approved_budget=0,
                  deadline="d", idempotency_key=key)["work_order"]
    wid = o["work_order_id"]
    wos.transition(wid, "awaiting_consent")
    wos.transition(wid, "authorized", consent_ref="consent-rec-1")
    wos.transition(wid, "executing", kernel_receipt_id=1)
    wos.transition(wid, "review")
    wos.transition(wid, "accepted",
                   acceptance={"by": customer})
    return wid


def test_reputation_aggregates_receipts():
    pkgs, wos, mo, disp = _world()
    wid = _accepted_wo(wos)
    mo.record_outcome(wid, metric="m", baseline="b", realized="r",
                      observed_at="2026-11-01", evidence_ids=["ev-1"],
                      verification_status="verified_observed",
                      complaints=1, owner_minutes=30.0)
    mo.request_reopen(wid, reason="metric disputed")
    d = disp.open(wid, reason="late delivery")
    disp.resolve(d["dispute_id"], resolution="reject_claim")

    rep = reputation(packages=pkgs, work_orders=wos, outcomes=mo,
                     disputes=disp)
    p = rep["packages"]["pkg-a"]
    assert p["listed"] is True and p["catalog_state"] == "listed"
    assert p["work_orders_total"] == 1
    assert p["work_order_states"] == {"review": 1}
    assert p["outcomes_total"] == 1
    assert p["verified_observed_outcomes"] == 1
    assert p["outcomes_by_verification"] == {"verified_observed": 1}
    assert p["complaints_total"] == 1
    assert p["owner_minutes_total"] == 30.0
    assert p["latest_outcome_observed_at"] == "2026-11-01"
    assert p["reopens_total"] == 1
    assert p["disputes_resolved"] == 1 and p["disputes_open"] == 0
    assert p["dispute_resolutions"] == {"reject_claim": 1}
    assert p["distinct_customers"] == 1
    assert p["distinct_outcome_evidence_ids"] == 1
    assert p["receipts_seen"] is True
    # draft package: catalog context only, honest zeros (bound stores)
    b = rep["packages"]["pkg-b"]
    assert b["catalog_state"] == "draft" and b["listed"] is False
    assert b["work_orders_total"] == 0 and b["outcomes_total"] == 0
    assert b["distinct_customers"] == 0
    assert b["distinct_outcome_evidence_ids"] == 0
    assert b["receipts_seen"] is False
    # honesty labels — a counter, never a score
    assert rep["calibrated"] is False and rep["is_score"] is False
    assert rep["basis"] == "operator_recorded_receipts"
    assert rep["unmapped_records"] == {"disputes": 0, "reopens": 0}


def test_reputation_exposes_single_source_concentration():
    pkgs, wos, mo, disp = _world()
    for i in range(3):
        wid = _accepted_wo(wos, key=f"k{i + 1}",
                           customer="cust-alias-1")
        mo.record_outcome(
            wid, metric="m", baseline="b", realized="r",
            observed_at="2026-11-01", evidence_ids=["ev-shared"],
            verification_status="verified_observed")
    rep = reputation(packages=pkgs, work_orders=wos, outcomes=mo,
                     disputes=disp)
    p = rep["packages"]["pkg-a"]
    assert p["outcomes_total"] == 3
    assert p["verified_observed_outcomes"] == 3
    assert p["distinct_customers"] == 1
    assert p["distinct_outcome_evidence_ids"] == 1


def test_reputation_exposes_shared_evidence_across_customers():
    pkgs, wos, mo, disp = _world()
    for i, customer in enumerate(("cust-alias-1", "cust-alias-2")):
        wid = _accepted_wo(wos, key=f"shared-{i}", customer=customer)
        mo.record_outcome(
            wid, metric="m", baseline="b", realized="r",
            observed_at="2026-11-01", evidence_ids=["ev-shared"],
            verification_status="verified_observed")
    rep = reputation(packages=pkgs, work_orders=wos, outcomes=mo,
                     disputes=disp)
    p = rep["packages"]["pkg-a"]
    assert p["outcomes_total"] == 2
    assert p["verified_observed_outcomes"] == 2
    assert p["distinct_customers"] == 2
    assert p["distinct_outcome_evidence_ids"] == 1


def test_reputation_unbound_stores_report_null():
    pkgs, wos, mo, disp = _world()
    rep = reputation(packages=pkgs)  # only catalog bound
    p = rep["packages"]["pkg-a"]
    assert p["listed"] is True
    assert p["work_orders_total"] is None      # unmeasured, not zero
    assert p["outcomes_total"] is None
    assert p["verified_observed_outcomes"] is None
    assert p["distinct_customers"] is None
    assert p["distinct_outcome_evidence_ids"] is None
    assert p["disputes_open"] is None


def test_reputation_bound_stores_zero_fill():
    pkgs, wos, mo, disp = _world()
    rep = reputation(packages=pkgs, work_orders=wos, outcomes=mo,
                     disputes=disp)
    # no receipts recorded anywhere -> honest zeros, not null
    p = rep["packages"]["pkg-a"]
    assert p["work_orders_total"] == 0
    assert p["work_order_states"] == {}
    assert p["outcomes_total"] == 0
    assert p["verified_observed_outcomes"] == 0
    assert p["distinct_customers"] == 0
    assert p["distinct_outcome_evidence_ids"] == 0
    assert p["disputes_open"] == 0
    assert p["receipts_seen"] is False


def test_reputation_unmapped_records_counted():
    pkgs, wos, mo, disp = _world()
    wid = _accepted_wo(wos)
    mo.request_reopen(wid, reason="r")
    # bind outcomes+disputes but NOT work_orders: wo->package join is
    # impossible, so records surface as unmapped, never guessed
    rep = reputation(packages=pkgs, outcomes=mo, disputes=disp)
    assert rep["unmapped_records"]["reopens"] == 1
    # the unmapped reopen is NOT attributed to pkg-a — it surfaces
    # only in the global unmapped count, never guessed
    assert rep["packages"]["pkg-a"]["reopens_total"] == 0
    assert "pkg-a" in rep["packages"]


def test_reputation_empty_world():
    rep = reputation()
    assert rep["packages"] == {}
    assert rep["contract"] == "package-reputation-v1"
