"""Build the external dependency register for neural-research activation.

The committed register intentionally omits personal professional contact details.
Exact operator-transmission packages remain in gitignored data/private files.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ops.research_resources import atomic_write_json

OUT = Path("NEURAL_ARCHITECTURE_RESEARCH/EXTERNAL_EVIDENCE_DEPENDENCY_REGISTER.json")
COMMS_PRIVATE = "data/private/external_clarification_communications_2026-12-12.json"
COMMS_PRIVATE_SHA256 = "a7da4aa79d3b980e1ade47210c0ef8fde8674e28c400528f2225463e88559fa9"
REVIEW_PRIVATE = "data/private/independent_review_recruitment_2026-12-12.json"
REVIEW_PRIVATE_SHA256 = "b5a5de21dd566938ff27c0846ba455f85ea5385c08200e15d691afe811478f8b"
RECONCILIATION_PRIVATE = "data/private/external_evidence_reconciliation_2026-12-13.json"
RECONCILIATION_PRIVATE_SHA256 = "c66db772f1fefd3fd863012d3e58f47932dc8c4f0e4373a2630cdafd971ab640"
BASELINE_COMMIT = "a5dc21238f91981c81bfe3a6f38509438ec0f7d0"


def dataset_dependency(dataset_id: str, title: str, verification_url: str,
                       body_sha256: str, operator_action: str,
                       research_value: str, caveats: list[str]) -> dict:
    return {
        "dependency_id": dataset_id,
        "type": "dataset_access_and_license_clarification",
        "title": title,
        "status": "clarification_prepared_not_transmitted_no_response",
        "verified_official_route_url": verification_url,
        "recipient_handling": "exact recipient address and message body are in the gitignored private operator package; committed artifacts omit professional contact details",
        "private_package_path": COMMS_PRIVATE,
        "private_package_sha256": COMMS_PRIVATE_SHA256,
        "message_body_sha256": body_sha256,
        "operator_action_required": operator_action,
        "communications_transmitted": 0,
        "responses_received": 0,
        "accounts_created": 0,
        "terms_accepted": 0,
        "restricted_downloads": 0,
        "expected_research_value": research_value,
        "unresolved_uncertainties": [
            "academic/independent-researcher access eligibility",
            "machine-learning and neural-model training permission",
            "derived model ownership and distribution",
            "commercial downstream use",
            "aggregate publication permission",
            "redistribution/caching/backup/deletion restrictions",
            "privacy/confidentiality and re-identification obligations",
            "institutional/ethics/IRB approval requirements",
        ] + caveats,
    }


def apply_operator_gmail_reconciliation(register: dict) -> None:
    """Apply the operator-supplied Gmail transmission reconciliation.

    This is transmission-status evidence only. It must not be represented as
    locally archived message content, licensing permission, reviewer acceptance
    or institutional sponsorship.
    """
    evidence = {
        "evidence_source": "operator connected Gmail account independently verified by the operator",
        "evidence_class": "Gmail-verified transmission status only; complete sent messages and replies are not locally archived",
        "transmission_date": "2026-12-13",
        "private_reconciliation_path": RECONCILIATION_PRIVATE,
        "private_reconciliation_sha256": RECONCILIATION_PRIVATE_SHA256,
        "locally_archived_sent_copies": 0,
        "locally_archived_replies": 0,
        "total_outgoing_messages": 10,
        "unique_intended_communications": 9,
        "duplicate_outgoing_messages": 1,
        "counting_explanation": "dataset-clarification outgoing objects are four because CAUSEE was transmitted twice and one combined World Bank request covered Kenya and Togo; six reviewer invitations make ten total outgoing messages",
        "do_not_send_duplicate_causee": True,
        "acknowledgment_interpretation": "ICPSR ticket USERS-34416 is an acknowledgment only, not licensing approval, neural-training permission or institutional sponsorship",
    }
    register["generated_at_utc"] = "2026-12-13T07:24:39Z"
    register["operator_gmail_reconciliation"] = evidence
    register["communications_summary"].update({
        "transmitted": 4,
        "dataset_clarification_outgoing_messages": 4,
        "dataset_clarification_intents_covered": 3,
        "prepared_not_transmitted": 0,
        "prepared_message_bodies_exactly_verified_transmitted": 0,
        "prepared_worldbank_individual_messages_superseded_by_combined_request": 2,
        "prepared_not_transmitted_counting_basis": "zero means every dataset clarification intent has some Gmail-verified transmission coverage; it does not prove the exact prepared body bytes were sent",
        "responses_received": 1,
        "acknowledgments_received": 1,
        "substantive_permission_responses_received": 0,
        "reviewer_recruitment_transmitted": 6,
        "reviewer_candidates_identified_not_contacted": 0,
        "reviewer_invitations_transmitted": 6,
        "reviewer_acceptances_received": 0,
        "reviewer_conflict_disclosures_received": 0,
        "total_outgoing_messages": 10,
        "unique_intended_communications": 9,
        "duplicate_outgoing_messages": 1,
        "locally_archived_sent_copies": 0,
        "locally_archived_replies": 0,
        "agent_transmission_boundary": "the agent did not send or resend messages; the operator transmitted through the operator-connected Gmail account and supplied the verified status",
    })

    common = {
        "gmail_verified_transmitted": True,
        "transmission_date": "2026-12-13",
        "evidence_source": "operator connected Gmail account independently verified by the operator",
        "locally_archived_sent_copy": False,
        "exact_outgoing_gmail_message_ids_supplied": False,
        "prepared_body_sha256_is_not_transmitted_byte_proof": True,
    }
    by_id = {row["dependency_id"]: row for row in register["dataset_dependencies"]}

    causee = by_id["causee-qut-access-license"]
    causee["status"] = "gmail_verified_transmitted_twice_no_response_license_pending_local_copy_not_archived"
    causee["communications_transmitted"] = 2
    causee["responses_received"] = 0
    causee["substantive_permission_responses_received"] = 0
    causee["operator_action_required"] = "do not send further duplicates; preserve the complete sent copies and any reply in the private evidence directory when supplied; await substantive written licensing permission"
    causee["transmission_reconciliation"] = common | {
        "outgoing_message_count": 2,
        "duplicate_transmission_count": 1,
        "further_duplicates_prohibited": True,
    }

    psed = by_id["psed-icpsr-access-license"]
    psed["status"] = "gmail_verified_transmitted_acknowledged_support_ticket_only_license_pending_local_copy_not_archived"
    psed["communications_transmitted"] = 1
    psed["responses_received"] = 1
    psed["acknowledgments_received"] = 1
    psed["substantive_permission_responses_received"] = 0
    psed["operator_action_required"] = "do not resend; track ICPSR ticket USERS-34416, preserve the complete sent copy and acknowledgment in the private evidence directory when supplied, and await substantive written licensing permission"
    psed["transmission_reconciliation"] = common | {
        "outgoing_message_count": 1,
        "duplicate_transmission_count": 0,
    }
    psed["acknowledgment"] = {
        "received": True,
        "kind": "support_ticket_acknowledgment_only",
        "ticket": "USERS-34416",
        "gmail_message_id": "1a26e30af10c048d",
        "complete_reply_locally_archived": False,
        "not_dataset_licensing_approval": True,
        "not_neural_training_permission": True,
        "not_institutional_sponsorship": True,
    }

    wb_common = {
        "outgoing_message_count": 1,
        "duplicate_transmission_count": 0,
        "shared_combined_worldbank_request": True,
        "separate_permission_determination_requested": True,
        "counting_basis": "the same combined Gmail message covers both World Bank dependencies; it is counted once in the top-level outgoing-message total and once per covered dependency row",
    }
    for dep_id, other in [
        ("worldbank-kenya-get-ahead-access-license", "worldbank-togo-personal-initiative-access-license"),
        ("worldbank-togo-personal-initiative-access-license", "worldbank-kenya-get-ahead-access-license"),
    ]:
        row = by_id[dep_id]
        row["status"] = "gmail_verified_transmitted_combined_request_no_response_license_pending_local_copy_not_archived"
        row["communications_transmitted"] = 1
        row["responses_received"] = 0
        row["substantive_permission_responses_received"] = 0
        row["operator_action_required"] = "do not resend; preserve the complete combined sent copy and any reply in the private evidence directory when supplied; await a separate substantive written permission determination for this dataset"
        row["transmission_reconciliation"] = common | wb_common | {"shared_outgoing_message_with": other}

    review = register["independent_review_dependencies"]
    review["status"] = "invitations_gmail_verified_transmitted_no_acceptances_disclosures_or_reviews"
    review["invitations_transmitted"] = 6
    review["acceptances_received"] = 0
    review["conflict_disclosures_received"] = 0
    review["written_reviews_received"] = 0
    review["locally_archived_sent_copies"] = 0
    review["locally_archived_replies"] = 0
    review["transmission_reconciliation"] = common | {
        "outgoing_message_count": 6,
        "operator_action_required": "do not resend invitations; preserve complete sent copies, acceptances, declines and conflict disclosures in the private evidence directory when supplied",
    }


def build_register(commit: str = BASELINE_COMMIT) -> dict:
    register = {
        "schema": "external-evidence-dependency-register-v1",
        "generated_at_utc": "2026-12-12T17:10:00Z",
        "baseline_commit": commit,
        "program_qualification_status": "NO_QUALIFIED_ARCHITECTURE",
        "activation_state": "BLOCKED_EXTERNAL_EVIDENCE_AND_AUTHORIZATION",
        "spending_limit_usd": 0,
        "communications_summary": {
            "transmitted": 0,
            "prepared_not_transmitted": 4,
            "responses_received": 0,
            "reviewer_recruitment_transmitted": 0,
            "reviewer_candidates_identified_not_contacted": 6,
            "agent_transmission_boundary": "repository guardrails require operator execution of external communications; no live-send approval item was executed",
        },
        "dataset_dependencies": [
            dataset_dependency(
                "causee-qut-access-license",
                "CAUSEE Interview Data, DOI 10.4225/09/585751d5c4c87",
                "https://researchdatafinder.qut.edu.au/display/q62",
                "a53f5c9bf6e0712802143de1db2b2c400165d63b7242d0688e22fb5624266ae9",
                "review and transmit the prepared CAUSEE clarification from an operator-controlled mailbox; file the sent copy and any reply beside the private record",
                "highest priority because a local copy has already been acquired and schema-audited; longitudinal nascent/young-firm observations may support observational world-model evaluation if licensed",
                ["collaborative-access terms are unclear", "the correct remediation for the already acquired local copy is unresolved if permission is denied"],
            ),
            dataset_dependency(
                "psed-icpsr-access-license",
                "PSED I/II and harmonized transitions/outcomes data",
                "https://www.icpsr.umich.edu/sites/icpsr/about/contact-us",
                "91a696ce9dff46b180f38013f2c50c17989399ffaac5e564dd655015042e6335",
                "review and transmit the prepared ICPSR clarification from an operator-controlled mailbox; do not create an account or accept terms before written clarification",
                "longitudinal business-creation panel evidence with public and restricted components; potentially complementary to CAUSEE if access is legally available",
                ["restricted-use data may require IRB approval/exemption and institutional eligibility", "membership or independent-researcher eligibility is unresolved"],
            ),
            dataset_dependency(
                "worldbank-kenya-get-ahead-access-license",
                "Kenya GET Ahead Business Impact Evaluation 2013-2017, DOI 10.48529/z7z6-bp29",
                "https://microdata.worldbank.org/catalog/1985",
                "0ed293bca5b8c0cfec85be351e5d8398e93fc15061cdddca0dee3c73f7532502",
                "review and transmit the prepared Kenya clarification from an operator-controlled mailbox; do not register, accept terms or download before written clarification",
                "randomized enterprise-training impact evidence may support explicitly causal or covariate-adjusted forecasting evaluation if licensed",
                ["randomized intervention assignment must not be misrepresented as venture-operator decision evidence", "research-only confidentiality declaration may prohibit commercial downstream use"],
            ),
            dataset_dependency(
                "worldbank-togo-personal-initiative-access-license",
                "Togo entrepreneurship Personal Initiative Training data, DOI 10.48529/bj14-jj83",
                "https://microdata.worldbank.org/catalog/2860",
                "eac9330647a5016996888984f7c268e9818fa19a366f20ce4e3d869117393c07",
                "review and transmit the prepared Togo clarification from an operator-controlled mailbox; do not register, accept terms or download before written clarification",
                "enterprise panel/intervention evidence may complement Kenya for probabilistic forecasting and controlled evaluation if licensed",
                ["randomized intervention assignment must not be misrepresented as venture-operator decision evidence", "anonymization and research-only obligations need exact interpretation for derived models"],
            ),
        ],
        "independent_review_dependencies": {
            "status": "candidates_identified_not_contacted_no_review_completed",
            "private_recruitment_package_path": REVIEW_PRIVATE,
            "private_recruitment_package_sha256": REVIEW_PRIVATE_SHA256,
            "candidate_count": 6,
            "committed_candidate_handling": "names and professional contact details are confined to the gitignored private package; public register records only roles and counts",
            "required_review_areas": [
                "evidence-separated research amendment",
                "economic research methodology",
                "statistical evidence adequacy",
                "dataset qualification",
                "privacy and research ethics",
                "prospective evidence system security",
            ],
            "acceptance_requirements": [
                "written independence and conflict-of-interest disclosure",
                "scope-specific accept/reject/concerns output",
                "no blanket endorsement and no internal-agent self-review substitution",
            ],
        },
        "security_boundary_software_validation_resolved": [
            "real participant evidence append/export requires complete Ed25519-authenticated activation approvals with strict Boolean decisions",
            "approval records are bound to study, workspace, storage mode, payload-key fingerprint, retention policy and activation-chain position",
            "export authorization is signed, role-bound and bound to the workspace/security configuration and activation-chain head",
            "active secure exports reuse keyed HMAC reference commitments rather than unsalted hashes of local identifiers",
            "export staleness includes protocol state, activation chain/trust anchor and secure payload/key/certificate control-plane changes",
            "timezone-less evidence and activation approval timestamps are rejected as temporally ambiguous",
        ],
        "security_boundary_residual_blockers": [
            "no production KMS/HSM key custody, key separation or rotation approval",
            "no enforced role-based access control or independently verified OS ACL deployment",
            "local file-backed trust anchors can be subverted by an attacker who can rewrite both workspace and trust roots without operational access control",
            "filesystem deletion is best effort and backup/derived-artifact propagation is procedural only",
            "direct-identifier scanner requires precision/recall review before real use",
            "small-cell scan is heuristic and not a disclosure-risk proof; exported quasi-identifying state/outcome combinations still require expert review",
            "incident response is local quarantine only, not an approved organizational plan",
        ],
        "neural_activation_gates": {
            "dataset_access_authorization": False,
            "permitted_neural_training_use": False,
            "applicable_amendment_approval": False,
            "privacy_ethics_requirements": False,
            "scientific_identifiability": False,
            "statistical_adequacy": False,
            "competitive_baseline_availability": False,
            "reproducible_evaluation_partitions": False,
            "sufficient_authorized_compute": False,
            "all_required_gates_passed": False,
        },
        "eligible_evidence_counts": {
            "verified_eligible_decisions": 0,
            "verified_eligible_ventures": 0,
        },
        "neural_experiments_completed": 0,
        "neural_experiment_count_interpretation": "zero new neural training or candidate experiments in this activation cycle; historical synthetic nonqualifying neural screens remain archived negative/mixed evidence and do not count as observational qualification",
        "candidate_state": {
            "shortlisted_hypotheses_not_approved_not_trained": [
                "candidate_a_structured_probabilistic_world_model",
                "candidate_b_compact_recurrent_latent_world_model",
            ],
            "current_scientific_execution_boundary": "even where synthetic methodology is permitted, no new candidate training is justified until a continuous endpoint passes identifiability and shows a residual bottleneck not solved by cash-flow/structured statistical constructors",
            "eliminated_candidates_reopened": False,
        },
    }
    apply_operator_gmail_reconciliation(register)
    return register


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--commit", default=BASELINE_COMMIT)
    args = ap.parse_args(argv)
    digest = atomic_write_json(OUT, build_register(args.commit))
    print(json.dumps({"out": str(OUT), "sha256": digest}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
