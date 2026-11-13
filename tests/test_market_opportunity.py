"""Executable checks for market-opportunity-v1."""

import json
from pathlib import Path

from scripts.market_opportunity import validate_market_opportunity


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "audit/market_opportunity_v1.json"


def current():
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_current_market_contract_is_complete_but_demand_remains_unmeasured():
    result = validate_market_opportunity(current())
    assert result["valid"], result["errors"]
    assert result["source_record_count"] == 13
    assert result["access_limitation_count"] == 1
    assert result["market_system_count"] == 7
    assert result["rejected_claim_count"] == 5
    assert result["gap_hypothesis_count"] == 5
    assert result["verified_gap_count"] == 0
    assert result["candidate_segment_count"] == 5
    assert result["selected_segment_count"] == 0
    assert result["consenting_customer_interview_count"] == 0
    assert result["real_outcome_count"] == 0
    assert result["external_actions_authorized"] is False
    assert result["market_gap_verified"] is False
    assert result["commercial_launch_authorized"] is False
    assert result["scale_authorized"] is False


def test_source_document_retrieval_and_access_limitations_are_pinned():
    data = current()
    data["source_document"]["sha256"] = "0" * 64
    data["source_records"][0]["retrieved_on"] = "2026-01-01"
    data["source_records"][1]["retrieval_status"] = "assumed"
    salesforce = next(row for row in data["source_records"]
                      if row["id"] == "salesforce_security_review")
    salesforce["retrieval_status"] = "accessed"
    data["access_limitations"] = []
    result = validate_market_opportunity(data)
    assert any("source document hash mismatch" in error
               for error in result["errors"])
    assert any("wrong retrieval date" in error for error in result["errors"])
    assert sum("hides retrieval status" in error for error in result["errors"]) == 2
    assert any("access limitations are incomplete" in error
               for error in result["errors"])


def test_provider_documentation_cannot_be_laundered_into_independent_truth():
    data = current()
    source = data["source_records"][0]
    source["provider_claim_only"] = False
    source["independently_verified"] = True
    source["basis"] = "observed_customer_outcome"
    source["url"] = "http://insecure.example"
    result = validate_market_opportunity(data)
    assert any("lacks HTTPS URL" in error for error in result["errors"])
    assert any("invalid basis" in error for error in result["errors"])
    assert any("launders provider claims" in error for error in result["errors"])


def test_market_systems_require_sources_and_keep_gaps_unverified():
    data = current()
    system = data["market_systems"][0]
    system["source_ids"] = ["invented-source"]
    system["documented_capabilities"] = []
    system["gap_verified"] = True
    system["customer_demand_evidence"] = True
    result = validate_market_opportunity(data)
    assert any("has invalid sources" in error for error in result["errors"])
    assert any("lacks capability coverage" in error for error in result["errors"])
    assert any("overclaims opportunity evidence" in error
               for error in result["errors"])


def test_rejected_claims_and_gap_hypotheses_cannot_be_reversed():
    data = current()
    data["rejected_claims"][0]["rejected"] = False
    data["gap_hypotheses"][0]["verified"] = True
    data["rejected_claims"].pop()
    data["gap_hypotheses"].pop()
    result = validate_market_opportunity(data)
    assert any("rejected market-claim set is incomplete" in error
               for error in result["errors"])
    assert any("not explicit" in error for error in result["errors"])
    assert any("gap-hypothesis set is incomplete" in error
               for error in result["errors"])
    assert any("is overclaimed" in error for error in result["errors"])


def test_segments_cannot_be_selected_or_given_invented_evidence():
    data = current()
    segment = data["candidate_segments"][0]
    segment["selected"] = True
    segment["pain"] = "proven"
    segment["willingness_to_pay"] = "high"
    segment["acquisition_cost"] = "low"
    segment["delivery_economics"] = "positive"
    segment["real_outcomes"] = 1
    result = validate_market_opportunity(data)
    assert any("selected without customer evidence" in error
               for error in result["errors"])
    assert any("overclaims market evidence" in error
               for error in result["errors"])
    assert any("invents real outcomes" in error for error in result["errors"])


def test_customer_protocol_counts_and_authority_fail_closed():
    data = current()
    protocol = data["customer_research_protocol"]
    protocol["minimum_consented_participants_per_priority_segment"] = 1
    protocol["minimum_paid_commitments_in_selected_segment"] = 0
    protocol["maximum_privacy_failures"] = 1
    protocol["record_refusals_and_silence_without_inventing_reason"] = False
    data["current_evidence"]["consenting_customer_interviews"] = 1
    data["current_evidence"]["validated_gap_hypotheses"] = 1
    data["current_decision"]["entry_segment_selected"] = True
    data["current_decision"]["market_gap_verified"] = True
    data["current_decision"]["commercial_launch_authorized"] = True
    data["external_actions_authorized"] = True
    data["new_spending_cap"] = "1"
    result = validate_market_opportunity(data)
    for field in (
        "minimum_consented_participants_per_priority_segment",
        "minimum_paid_commitments_in_selected_segment",
        "maximum_privacy_failures",
        "record_refusals_and_silence_without_inventing_reason",
    ):
        assert any(field in error for error in result["errors"])
    assert any("overclaims consenting_customer_interviews" in error
               for error in result["errors"])
    assert any("overclaims validated_gap_hypotheses" in error
               for error in result["errors"])
    assert any("overclaims entry_segment_selected" in error
               for error in result["errors"])
    assert any("overclaims market_gap_verified" in error
               for error in result["errors"])
    assert any("overclaims commercial_launch_authorized" in error
               for error in result["errors"])
    assert any("cannot authorize external action" in error
               for error in result["errors"])
    assert any("new-spending cap" in error for error in result["errors"])
