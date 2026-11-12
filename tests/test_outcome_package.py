from ops.outcome_package import (package_eligibility, settlement_candidate,
                                 validate_outcome_package)


def package():
    return {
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
        "required_evidence_subjects": ["authorized budget", "delivery capacity"],
        "consent_required": True, "version": 1,
    }


def test_valid_package_is_only_a_contract_not_authority():
    assert validate_outcome_package(package()) == {"valid": True, "errors": []}


def test_conflicting_required_evidence_blocks_listing():
    p = package()
    result = package_eligibility(p, {
        "authorized budget": {"a": "The authorized budget is KES 0."},
        "delivery capacity": {"a": "The delivery capacity is 2 units.",
                              "b": "The delivery capacity is 8 units."},
    })
    assert not result["eligible"]
    assert result["unresolved_subjects"] == ["delivery capacity"]
    assert result["authority_granted"] is False


def test_resolved_evidence_allows_operator_review_not_execution():
    result = package_eligibility(package(), {
        "authorized budget": {"a": "The authorized budget is KES 0."},
        "delivery capacity": {"a": "The delivery capacity is 2 units."},
    })
    assert result["eligible"]
    assert result["reason"] == "eligible_for_operator_review"
    assert result["authority_granted"] is False


def test_negative_budget_and_optional_consent_are_rejected():
    p = package(); p["authorized_budget"] = -1; p["consent_required"] = False
    result = validate_outcome_package(p)
    assert not result["valid"]
    assert "negative:authorized_budget" in result["errors"]
    assert "consent_must_be_required" in result["errors"]


def test_settlement_needs_verified_observation_and_operator():
    outcome = {"package_id": "callback-plan-v1",
               "metric": "verified_callback_plan", "baseline": "no plan",
               "realized": "one reviewed plan", "observed_at": "2026-11-12",
               "evidence_ids": ["receipt-1"],
               "verification_status": "verified_observed"}
    denied = settlement_candidate(package(), outcome, operator_approved=False)
    assert not denied["settlement_candidate"]
    allowed = settlement_candidate(package(), outcome, operator_approved=True)
    assert allowed["settlement_candidate"]
    assert allowed["payment_executed"] is False
