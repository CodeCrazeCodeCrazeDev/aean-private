import json
import time

import pytest

from ops.kernel import Operator, PermissionDenied
from ops.software_selection import SoftwareSelectionService


def setup_service():
    op = Operator(":memory:")
    venture_id = op.create_venture("software-selection-fixture")
    op.register_agent("catalog-collector", "worker")
    op.register_agent("catalog-verifier", "verifier")
    for permission in ("software:catalog", "software:selection", "software:review"):
        op.grant(venture_id, permission, 1, "operator")
    return op, SoftwareSelectionService(op), venture_id


def source_report(op, venture_id, source_id, text="synthetic vendor documentation"):
    observed = time.time() - 1
    artifact = op.store_artifact(
        venture_id, source_id, content=text, excerpt=text[:80],
        observed_at=observed, agent_id="catalog-collector")
    report = op.submit_report(
        venture_id, "catalog-collector", text, "reported_by_source",
        evidence=[artifact], known_at=time.time())
    op.verify_report(report, "catalog-verifier", "supported")
    op.commit_report(report)
    return report, artifact


def register_product(service, venture_id, product_id, vendor_id, name=None):
    return service.register_product(venture_id, {
        "product_id": product_id, "version": 1, "vendor_id": vendor_id,
        "name": name or product_id.title(), "category": "operations",
        "product_type": "saas",
    })


def add_claim(service, venture_id, *, claim_id, product_id, vendor_id,
              subject, value, report_id, source_id, supersedes=None):
    payload = {
        "claim_id": claim_id, "product_id": product_id, "product_version": 1,
        "subject": subject, "value": value, "asserted_by": vendor_id,
        "source_id": source_id, "report_id": report_id,
        "provenance": "reported_by_source", "valid_until": time.time() + 3600,
    }
    if supersedes:
        payload["supersedes"] = supersedes
    return service.record_claim(venture_id, payload)


def add_offer(service, venture_id, *, offer_id, product_id, vendor_id,
              amount_minor, report_id, source_id, currency="KES", period="month"):
    return service.register_offer(venture_id, {
        "offer_id": offer_id, "product_id": product_id, "product_version": 1,
        "vendor_id": vendor_id, "payment_recipient_id": vendor_id + "-payee",
        "amount_minor": amount_minor, "currency": currency,
        "billing_period": period, "effective_from": time.time() - 10,
        "effective_until": time.time() + 3600,
        "resale_rights_status": "not_required_direct_purchase",
        "source_id": source_id, "report_id": report_id,
    })


def candidate(op, service, venture_id, product_id, vendor_id, amount,
              *, automation=True, source_suffix=""):
    source_id = f"source-{product_id}{source_suffix}"
    report_id, artifact_id = source_report(
        op, venture_id, source_id,
        f"{product_id} supports invoicing and Shopify; price {amount} KES minor units")
    register_product(service, venture_id, product_id, vendor_id)
    add_claim(service, venture_id, claim_id=f"{product_id}-invoicing",
              product_id=product_id, vendor_id=vendor_id,
              subject="capability:invoicing", value=True,
              report_id=report_id, source_id=source_id)
    add_claim(service, venture_id, claim_id=f"{product_id}-shopify",
              product_id=product_id, vendor_id=vendor_id,
              subject="integration:shopify", value=True,
              report_id=report_id, source_id=source_id)
    add_claim(service, venture_id, claim_id=f"{product_id}-automation",
              product_id=product_id, vendor_id=vendor_id,
              subject="capability:automation", value=automation,
              report_id=report_id, source_id=source_id)
    add_offer(service, venture_id, offer_id=f"offer-{product_id}",
              product_id=product_id, vendor_id=vendor_id, amount_minor=amount,
              report_id=report_id, source_id=source_id)
    return report_id, artifact_id, source_id


def requirements(**updates):
    value = {
        "goal": "select invoicing software for an online shop",
        "required_capabilities": ["invoicing"],
        "required_integrations": ["shopify"],
        "preferred_capabilities": ["automation"],
        "excluded_vendors": [], "non_goals": ["automatic purchasing"],
        "budget_minor": 3000, "currency": "KES", "billing_period": "month",
        "consent_ref": "consent-selection-1", "consent_status": "active",
        "consent_expires_at": time.time() + 3600,
    }
    value.update(updates)
    return value


def open_case(service, venture_id, req=None, key="case-key"):
    return service.open_case(
        venture_id, "customer-alias-1", req or requirements(),
        idempotency_key=key)


def test_evidence_bound_comparison_and_review_do_not_authorize_purchase():
    op, service, venture_id = setup_service()
    candidate(op, service, venture_id, "alpha", "vendor-alpha", 2000,
              automation=True)
    candidate(op, service, venture_id, "beta", "vendor-beta", 1500,
              automation=False)
    case_id = open_case(service, venture_id)["case_id"]
    result = service.compare(case_id, venture_id, idempotency_key="compare-1")
    assert result["decision"] == "recommend_for_human_purchase_decision"
    assert result["comparison"]["recommendation"]["product_id"] == "alpha"
    assert result["comparison"]["recommendation"]["purchase_authorized"] is False
    reviewed = service.review(
        result["result_id"], case_id, venture_id, decision="approve",
        notes="sources, currency, period and exclusions checked")
    assert reviewed == {
        "review_id": reviewed["review_id"], "status": "reviewed",
        "purchase_authorized": False,
        "purchase_or_provisioning_executed": False,
    }
    replay = service.replay(result["result_id"], case_id, venture_id)
    assert replay["current"] and replay["event_chain_valid"]
    assert replay["purchase_or_provisioning_executed"] is False


def test_unknown_required_field_is_not_zero_and_missing_capability_abstains():
    op, service, venture_id = setup_service()
    with pytest.raises(ValueError, match="budget_minor"):
        open_case(service, venture_id,
                  {k: v for k, v in requirements().items() if k != "budget_minor"})
    source_id = "source-partial"
    report, _ = source_report(op, venture_id, source_id)
    register_product(service, venture_id, "partial", "vendor-partial")
    add_offer(service, venture_id, offer_id="offer-partial", product_id="partial",
              vendor_id="vendor-partial", amount_minor=0, report_id=report,
              source_id=source_id)
    case_id = open_case(service, venture_id, key="partial-case")["case_id"]
    result = service.compare(case_id, venture_id, idempotency_key="partial-compare")
    assert result["decision"] == "abstain_no_eligible_product"
    reasons = result["comparison"]["candidates"][0]["exclusion_reasons"]
    assert "missing:capability:invoicing" in reasons
    assert "missing:integration:shopify" in reasons


def test_conflicting_claims_force_abstention():
    op, service, venture_id = setup_service()
    report, _, source_id = candidate(
        op, service, venture_id, "conflicted", "vendor-conflicted", 0)
    add_claim(service, venture_id, claim_id="conflicted-invoicing-no",
              product_id="conflicted", vendor_id="vendor-conflicted",
              subject="capability:invoicing", value=False,
              report_id=report, source_id=source_id)
    case_id = open_case(service, venture_id, key="conflict-case")["case_id"]
    result = service.compare(case_id, venture_id, idempotency_key="conflict-compare")
    assert result["decision"] == "abstain_no_eligible_product"
    assert "conflict:capability:invoicing" in \
        result["comparison"]["candidates"][0]["exclusion_reasons"]


def test_correction_invalidates_old_result_and_requires_fresh_comparison():
    op, service, venture_id = setup_service()
    candidate(op, service, venture_id, "changeable", "vendor-changeable", 0)
    case_id = open_case(service, venture_id, key="correction-case")["case_id"]
    first = service.compare(case_id, venture_id, idempotency_key="before-correction")
    new_source = "source-changeable-v2"
    report, _ = source_report(op, venture_id, new_source,
                              "updated vendor documentation: no invoicing")
    correction = add_claim(
        service, venture_id, claim_id="changeable-invoicing-v2",
        product_id="changeable", vendor_id="vendor-changeable",
        subject="capability:invoicing", value=False, report_id=report,
        source_id=new_source, supersedes="changeable-invoicing")
    assert correction["stale_results"] == [first["result_id"]]
    assert service.replay(first["result_id"], case_id, venture_id)["current"] is False
    second = service.compare(case_id, venture_id, idempotency_key="after-correction")
    assert second["decision"] == "abstain_no_eligible_product"


def test_deleted_review_source_makes_replay_stale():
    op, service, venture_id = setup_service()
    _, artifact_id, _ = candidate(
        op, service, venture_id, "stale", "vendor-stale", 0)
    case_id = open_case(service, venture_id, key="stale-case")["case_id"]
    result = service.compare(case_id, venture_id, idempotency_key="stale-compare")
    with op._tx("fixture_source_deleted", "artifact", artifact_id, "operator"):
        op.db.execute("DELETE FROM artifacts WHERE id=?", (artifact_id,))
    replay = service.replay(result["result_id"], case_id, venture_id)
    assert replay["current"] is False
    assert any("reviewed_source_changed" in failure or
               "offer_source_changed" in failure for failure in replay["failures"])
    with pytest.raises(PermissionDenied, match="stale"):
        service.review(result["result_id"], case_id, venture_id,
                       decision="approve", notes="should fail")


def test_tie_abstains_and_zero_budget_accepts_free_offers():
    op, service, venture_id = setup_service()
    candidate(op, service, venture_id, "free-a", "vendor-free-a", 0,
              automation=False)
    candidate(op, service, venture_id, "free-b", "vendor-free-b", 0,
              automation=False)
    req = requirements(budget_minor=0, preferred_capabilities=[])
    case_id = open_case(service, venture_id, req, key="tie-case")["case_id"]
    result = service.compare(case_id, venture_id, idempotency_key="tie-compare")
    assert result["decision"] == "abstain_tie"
    assert all(row["eligible"] for row in result["comparison"]["candidates"])


def test_case_and_comparison_retries_are_idempotent():
    op, service, venture_id = setup_service()
    candidate(op, service, venture_id, "retry", "vendor-retry", 0)
    req = requirements()
    first = open_case(service, venture_id, req, key="same-case")
    second = open_case(service, venture_id, req, key="same-case")
    assert first["case_id"] == second["case_id"] and second["replayed"]
    result1 = service.compare(first["case_id"], venture_id,
                              idempotency_key="same-compare")
    result2 = service.compare(first["case_id"], venture_id,
                              idempotency_key="same-compare")
    assert result1["result_id"] == result2["result_id"] and result2["replayed"]
    assert op.db.execute(
        "SELECT COUNT(*) FROM software_selection_results WHERE case_id=?",
        (first["case_id"],)).fetchone()[0] == 1


def test_expired_consent_and_cross_venture_access_are_blocked():
    op, service, venture_id = setup_service()
    with pytest.raises(PermissionDenied, match="consent"):
        open_case(service, venture_id,
                  requirements(consent_expires_at=time.time() - 1), key="expired")
    candidate(op, service, venture_id, "owned", "vendor-owned", 0)
    case_id = open_case(service, venture_id, key="owned-case")["case_id"]
    result = service.compare(case_id, venture_id, idempotency_key="owned-compare")
    other = op.create_venture("foreign-selection-venture")
    with pytest.raises(PermissionDenied):
        service.replay(result["result_id"], case_id, other)
