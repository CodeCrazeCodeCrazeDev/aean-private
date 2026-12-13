"""Build the operator-ready dataset access and licensing clarification package.

This package prepares exact questions and actions. It does not send messages,
create accounts, accept agreements or make legal determinations.
"""
from __future__ import annotations

import argparse
import json
import sys

from ops.research_resources import atomic_write_json

OUT = "NEURAL_ARCHITECTURE_RESEARCH/DATASET_ACCESS_CLARIFICATION_PACKAGE.json"


def package(commit: str) -> dict:
    return {
        "schema": "dataset-access-clarification-package-v1",
        "generated_at_utc": "2026-12-11T21:20:00Z",
        "baseline_commit": commit,
        "program_qualification_status": "NO_QUALIFIED_ARCHITECTURE",
        "status": "operator_gmail_transmissions_reconciled_substantive_permissions_pending_not_approved",
        "transmission_reconciliation": {
            "reconciled_at_utc": "2026-12-13T07:24:39Z",
            "evidence_source": "operator connected Gmail account independently verified by the operator",
            "evidence_class": "transmission-status evidence only; complete sent messages and replies are not locally archived",
            "dataset_clarification_outgoing_messages": 4,
            "dataset_clarification_intents_covered": 3,
            "duplicate_outgoing_messages": 1,
            "causee_duplicate_transmissions": 1,
            "combined_worldbank_request_covers": [
                "worldbank-kenya-get-ahead-1985",
                "worldbank-togo-personal-initiative-2860",
            ],
            "icpsr_acknowledgment": {
                "ticket": "USERS-34416",
                "gmail_message_id": "1a26e30af10c048d",
                "kind": "support_ticket_acknowledgment_only",
                "not_dataset_licensing_approval": True,
                "not_neural_training_permission": True,
                "not_institutional_sponsorship": True,
            },
            "substantive_permission_responses_received": 0,
            "locally_archived_sent_copies": 0,
            "locally_archived_replies": 0,
            "do_not_resend": True,
        },
        "legal_notice": "This is an evidence-access preparation artifact, not legal advice. Neural-training, commercial downstream-use, redistribution and derived-model rights remain unresolved until the operator obtains authoritative written clarification or qualified legal review.",
        "shared_intended_use_statement": {
            "project": "AEAN evidence-separated economic research",
            "technical_use": "local privacy-preserving analysis, schema validation and potentially training/evaluating machine-learning or neural economic representation, forecasting and decision-support models",
            "data_handling": "no participant reidentification, no row-level publication, no redistribution, no external upload, venture-level/chronological partitioning, aggregate-only reporting",
            "commercial_context": "AEAN may eventually become part of a commercial decision-support system; the operator therefore needs explicit clarification even if initial research is noncommercial",
        },
        "sources": [
            {
                "source_id": "causee-qut-2012",
                "name": "CAUSEE Comprehensive Australian Study of Entrepreneurial Emergence",
                "official_access_locations": [
                    "https://eprints.qut.edu.au/49327/",
                    "https://researchdatafinder.qut.edu.au/display/q62",
                    "https://research.qut.edu.au/ace/projects/comprehensive-australian-study-of-entrepreneurial-emergence/",
                ],
                "access_requirements": "the dataset and documentation are publicly downloadable from QUT ePrints in this environment; QUT Research Data Finder says collaborative access questions should go to the Primary Contact; no account was created and no agreement was accepted",
                "observed_terms_evidence": [
                    "QUT project page says the dataset is 'in the public domain, free for anyone to use'",
                    "QUT ePrints metadata says copyright 2012 Australian Centre for Entrepreneurship Research and free-to-read/public access wording",
                    "no exact machine-readable reuse license or copyright waiver was located in the audited metadata",
                ],
                "permission_matrix": {
                    "metadata_reading": "permitted_publicly_accessible",
                    "local_schema_audit": "performed_read_only_as conservative interpretation; not a legal determination",
                    "neural_training": "unresolved_not_explicit",
                    "commercial_downstream_use": "unresolved_not_granted",
                    "redistribution": "unresolved_not_granted",
                    "derived_model_distribution": "unresolved_not_addressed",
                    "aggregate_statistics_publication": "likely_lower_risk_but_requires_review_before publication",
                },
                "privacy_obligations": [
                    "use only the confidentialised/deidentified public file",
                    "do not attempt reidentification or linkage that could identify participants",
                    "do not publish row-level or small-cell outputs",
                    "honor withdrawal/confidentiality obligations if the custodian identifies any",
                ],
                "required_institutional_approvals": [
                    "operator legal/license review",
                    "privacy/confidentiality review",
                    "independent schema and overlap review before counting or training",
                ],
                "exact_unanswered_legal_questions": [
                    "Is the CAUSEE public CSV licensed under a specific copyright/database license, or did QUT/ACE intend a copyright waiver when describing it as public domain?",
                    "Does the permission to use the data include training neural networks or other machine-learning systems?",
                    "May trained model weights, embeddings or other derived artifacts be used or distributed, and under what conditions?",
                    "May downstream commercial decision-support systems use models trained on CAUSEE?",
                    "Are there any restrictions on publishing aggregate schema statistics, hashes or benchmark results derived from CAUSEE?",
                    "Are there confidentiality, attribution, notice-back or publication-review obligations beyond those in the handbook?",
                ],
                "custodian_contact_route": "Primary Contact listed on the QUT Research Data Finder record or the QUT ePrints/repository contact route; no unverified email address is asserted here",
                "clarification_request_draft": "Hello,\n\nI am preparing a research-use compliance review for the public CAUSEE dataset at https://eprints.qut.edu.au/49327/. Before using the data beyond local schema inspection, could you please clarify the exact reuse terms?\n\nSpecifically: (1) Is the dataset released under a named copyright/database license or an actual public-domain dedication? (2) Does permitted use include training machine-learning or neural-network models? (3) May model weights, embeddings, benchmarks or other derived artifacts be used or distributed, including in downstream commercial decision-support systems? (4) May aggregate schema statistics and validation results be published if no row-level data are redistributed? (5) Are there attribution, confidentiality, publication-review, notice-back or other obligations we should follow?\n\nWe will not train on, redistribute or commercialize the data until these points are clear.\n\nThank you.",
                "operator_actions_required": [
                    "do not send further duplicates; preserve or supply the complete Gmail sent copies and any reply, or commission legal review if no substantive answer arrives",
                    "if a substantive written response is received, preserve it with date and respondent role in the private evidence registry",
                    "do not authorize training or downstream use until the answer is reviewed",
                ],
                "transmission_reconciliation": {
                    "gmail_verified_transmitted": True,
                    "outgoing_message_count": 2,
                    "duplicate_transmission_count": 1,
                    "locally_archived_sent_copy": False,
                    "responses_received": 0,
                    "substantive_permission_responses_received": 0,
                },
            },
            {
                "source_id": "psed-five-cohort-icpsr38154",
                "name": "PSED Five-Cohort Outcomes Harmonized Data Set",
                "official_access_locations": [
                    "https://www.icpsr.umich.edu/web/ICPSR/studies/38154",
                    "https://doi.org/10.3886/ICPSR38154.v1",
                    "https://www.icpsr.umich.edu/sites/icpsr/about/policies/terms-of-use",
                ],
                "access_requirements": "freely available to users at ICPSR member institutions; nonmember path requires ICPSR guidance; account/login and personal acceptance of ICPSR terms are required before download",
                "observed_terms_evidence": [
                    "ICPSR terms limit use to research or statistical purposes",
                    "intentional identification or unauthorized disclosure of research subjects is prohibited",
                    "redistribution is prohibited without written ICPSR agreement except narrow authorized collaboration/representative cases",
                    "metadata record licensing does not itself grant microdata training/commercial rights",
                ],
                "permission_matrix": {
                    "metadata_reading": "permitted_publicly_accessible",
                    "microdata_access": "requires_authorized_account_and_terms_acceptance",
                    "neural_training": "unresolved_requires_icpsr_clarification_whether_it_is_research_or_statistical_use_for_this_project",
                    "commercial_downstream_use": "not_permitted_or_highly_unlikely_without_explicit_written_permission",
                    "redistribution": "prohibited_without_written_icpsr_agreement",
                    "derived_model_distribution": "unresolved_not_addressed_in_public_terms",
                    "aggregate_statistics_publication": "subject_to_icpsr_confidentiality_and_terms_review",
                },
                "privacy_obligations": [
                    "no intentional identification of individuals or organizations",
                    "report inadvertent identification to ICPSR",
                    "no disclosure risk increase through linkage or small-cell outputs",
                    "store and access data only under the approved account/terms",
                ],
                "required_institutional_approvals": [
                    "operator or institutional account authorization",
                    "operator personal terms acceptance",
                    "legal review of neural/downstream use",
                    "privacy and overlap review including CAUSEE duplication",
                ],
                "exact_unanswered_legal_questions": [
                    "Does 'research or statistical purposes' permit training machine-learning/neural economic models on the microdata when the immediate purpose is scientific research?",
                    "Would use of trained model weights in a commercial decision-support product violate the terms even if no row-level data are distributed?",
                    "Are derived model weights or embeddings considered redistributeable materials or derived data under ICPSR policy?",
                    "May aggregate schema statistics and benchmark results be published, subject to disclosure controls?",
                    "What nonmember access route applies if the operator is not affiliated with a member institution?",
                    "Are there additional dataset-specific terms for ICPSR 38154 beyond the general ICPSR terms?",
                ],
                "custodian_contact_route": "icpsr-help@umich.edu",
                "clarification_request_draft": "Hello ICPSR support,\n\nI am evaluating authorized access to ICPSR 38154, the PSED Five-Cohort Outcomes Harmonized Data Set. Before accepting terms or downloading microdata, could you clarify how the ICPSR terms apply to machine-learning research?\n\nThe intended use is privacy-preserving economic research: local schema validation, temporal linkage analysis and potentially training/evaluating machine-learning or neural representation/forecasting/decision-support models. No subjects would be investigated or reidentified, no row-level data would be published or redistributed, and outputs would be aggregate or model-based.\n\nSpecifically: (1) Is neural/machine-learning training a permitted research or statistical use? (2) Are trained model weights or embeddings treated as derived data subject to redistribution limits? (3) Is downstream commercial decision-support use prohibited even if no microdata are disclosed? (4) May aggregate schema statistics or benchmark results be published after disclosure review? (5) What access path applies for a researcher outside a member institution?\n\nThank you.",
                "operator_actions_required": [
                    "identify whether the operator has ICPSR member-institution access without creating new unauthorized access",
                    "personally create/login to the account and accept terms only after deciding the intended use is permitted",
                    "do not resend; track ticket USERS-34416, preserve or supply the complete sent copy and acknowledgment, and await substantive written clarification",
                    "supply lawfully obtained files for local read-only schema extraction only after authorization",
                ],
                "transmission_reconciliation": {
                    "gmail_verified_transmitted": True,
                    "outgoing_message_count": 1,
                    "duplicate_transmission_count": 0,
                    "locally_archived_sent_copy": False,
                    "acknowledgment_received": True,
                    "acknowledgment_ticket": "USERS-34416",
                    "acknowledgment_is_not_permission": True,
                    "substantive_permission_responses_received": 0,
                },
            },
            {
                "source_id": "worldbank-kenya-get-ahead-1985",
                "name": "Kenya GET Ahead / Growing Markets through Business Training for Female Entrepreneurs",
                "official_access_locations": [
                    "https://microdata.worldbank.org/catalog/1985",
                    "https://microdata.worldbank.org/terms-of-use",
                    "https://datacatalog.worldbank.org/public-licenses",
                    "https://www.icpsr.umich.edu/sites/aea/view/studies/119063/versions/V1.0",
                ],
                "access_requirements": "World Bank metadata/access page requires registration/login and acceptance of applicable terms; a distinct AEA/ICPSR replication package is marked CC BY 4.0 and may have a different access/legal path, requiring deduplication and separate review",
                "observed_terms_evidence": [
                    "World Bank metadata states public access for research purposes only",
                    "World Bank Microdata Research License generally limits use to statistical and scientific research, sole-user use and no redistribution/sale without written agreement",
                    "the AEA replication package metadata states Creative Commons Attribution 4.0 International",
                ],
                "permission_matrix": {
                    "metadata_reading": "permitted_publicly_accessible",
                    "worldbank_microdata_access": "requires_authorized_registration_and_terms_acceptance",
                    "worldbank_neural_training": "unresolved_requires_clarification",
                    "worldbank_commercial_downstream_use": "not_permitted_by_research_only_terms_unless_written_permission",
                    "worldbank_redistribution": "prohibited_or_restricted_without_written_agreement",
                    "aea_replication_neural_training": "license text appears permissive_but_privacy_and_dataset_specific_terms_must_be_reviewed",
                    "aea_replication_commercial_downstream_use": "cc_by_4.0_generally_permits_commercial_use_but_privacy_ethics_and_provenance_review_required",
                    "derived_model_distribution": "unresolved_dataset_specific_question_for_both_paths",
                },
                "privacy_obligations": [
                    "no participant reidentification",
                    "use anonymized files exactly as distributed",
                    "respect confidentiality declarations and ethical constraints even under CC BY",
                    "deduplicate overlapping World Bank/AEA copies and never double-count entities",
                ],
                "required_institutional_approvals": [
                    "operator World Bank account/terms decision or AEA/ICPSR access decision",
                    "legal review of the two license paths",
                    "privacy review and independent schema review",
                ],
                "exact_unanswered_legal_questions": [
                    "For the World Bank microdata path, is neural/machine-learning training within 'statistical and scientific research purposes'?",
                    "Does the research-only license prohibit all downstream commercial use of trained models, or only redistribution/commercial exploitation of the data itself?",
                    "Are derived model weights/embeddings considered materials derived from the data for license purposes?",
                    "Does the CC BY 4.0 AEA replication package contain the same unit-level microdata as the World Bank catalog, and which license controls if copies overlap?",
                    "Are there additional confidentiality or ethics restrictions beyond the license text?",
                ],
                "custodian_contact_route": "microdata@worldbank.org for the World Bank path; AEA/ICPSR repository contact for the replication-package path",
                "clarification_request_draft": "Hello,\n\nI am evaluating the Kenya GET Ahead / Growing Markets through Business Training datasets before requesting access. Could you clarify how the applicable license treats machine-learning research?\n\nIntended use is local, privacy-preserving statistical/schema analysis and potentially training neural or machine-learning economic models. No participant reidentification, row-level publication or redistribution would occur.\n\nPlease clarify: (1) whether neural/machine-learning training is permitted under the World Bank research license; (2) whether downstream commercial use of trained model weights or embeddings is prohibited when no row-level data are distributed; (3) whether derived models count as redistributeable derived materials; (4) whether the CC BY 4.0 AEA replication package is the same unit-level data and which terms control overlapping copies; and (5) any additional confidentiality or ethics obligations.\n\nThank you.",
                "operator_actions_required": [
                    "choose the World Bank or AEA/ICPSR access path only after written clarification and before any download",
                    "personally complete account/terms steps if using gated access and only after deciding the intended use is permitted",
                    "do not resend; preserve or supply the complete combined World Bank sent copy and any separate reply for this dataset",
                    "commission privacy/overlap review before use",
                ],
                "transmission_reconciliation": {
                    "gmail_verified_transmitted": True,
                    "outgoing_message_count": 1,
                    "duplicate_transmission_count": 0,
                    "shared_combined_worldbank_request": True,
                    "shared_outgoing_message_with": "worldbank-togo-personal-initiative-2860",
                    "separate_permission_determination_requested": True,
                    "locally_archived_sent_copy": False,
                    "responses_received": 0,
                    "substantive_permission_responses_received": 0,
                },
            },
            {
                "source_id": "worldbank-togo-personal-initiative-2860",
                "name": "Togo Personal Initiative Entrepreneurship Study",
                "official_access_locations": [
                    "https://microdata.worldbank.org/catalog/2860",
                    "https://microdata.worldbank.org/terms-of-use",
                    "https://datacatalog.worldbank.org/public-licenses",
                ],
                "access_requirements": "World Bank registration/login and acceptance of applicable terms are required before microdata download",
                "observed_terms_evidence": [
                    "metadata states public access for research purposes only",
                    "data are anonymized by removing personal identifying information of businesses",
                    "World Bank Microdata Research License generally restricts redistribution/sale and non-research use",
                ],
                "permission_matrix": {
                    "metadata_reading": "permitted_publicly_accessible",
                    "microdata_access": "requires_authorized_registration_and_terms_acceptance",
                    "neural_training": "unresolved_requires_clarification",
                    "commercial_downstream_use": "not_permitted_by_research_only_terms_unless_written_permission",
                    "redistribution": "prohibited_or_restricted_without_written_agreement",
                    "derived_model_distribution": "unresolved_not_addressed",
                    "aggregate_statistics_publication": "subject_to_research-license_and_confidentiality_review",
                },
                "privacy_obligations": [
                    "no reidentification of businesses or owners",
                    "no publication of small-cell or row-level confidential information",
                    "preserve anonymization and access restrictions",
                ],
                "required_institutional_approvals": [
                    "operator World Bank account/terms decision",
                    "legal review of neural/downstream use",
                    "privacy and independent schema review",
                ],
                "exact_unanswered_legal_questions": [
                    "Is neural/machine-learning training a permitted statistical or scientific research use?",
                    "May trained model weights or embeddings be used in a commercial downstream decision-support system if no row-level data are distributed?",
                    "Are derived models or embeddings restricted as materials derived from the dataset?",
                    "May aggregate validation statistics and benchmark outcomes be published?",
                    "Are there dataset-specific restrictions beyond the general World Bank research license?",
                ],
                "custodian_contact_route": "microdata@worldbank.org",
                "clarification_request_draft": "Hello World Bank Microdata Library team,\n\nI am evaluating authorized use of catalog 2860, Firm Surveys for Comparing Personal Initiative Training to Traditional Business Training 2013-2021. Could you clarify how the license applies to machine-learning research?\n\nIntended use is local privacy-preserving statistical/schema analysis and potentially training/evaluating neural or machine-learning economic models. No business or participant would be reidentified, no row-level data would be published or redistributed, and only aggregate or model-based outputs would be reported.\n\nPlease clarify: (1) whether neural/machine-learning training is within the permitted statistical/scientific research use; (2) whether downstream commercial use of trained weights or embeddings is prohibited if no microdata are disclosed; (3) whether derived models are treated as restricted derived materials; (4) whether aggregate validation statistics may be published; and (5) whether any dataset-specific restrictions apply beyond the general Microdata Research License.\n\nThank you.",
                "operator_actions_required": [
                    "personally complete registration/login and terms review if choosing this path and only after deciding the intended use is permitted",
                    "do not resend; preserve or supply the complete combined World Bank sent copy and any separate reply for this dataset",
                    "commission privacy/schema/independent review after lawful acquisition",
                ],
                "transmission_reconciliation": {
                    "gmail_verified_transmitted": True,
                    "outgoing_message_count": 1,
                    "duplicate_transmission_count": 0,
                    "shared_combined_worldbank_request": True,
                    "shared_outgoing_message_with": "worldbank-kenya-get-ahead-1985",
                    "separate_permission_determination_requested": True,
                    "locally_archived_sent_copy": False,
                    "responses_received": 0,
                    "substantive_permission_responses_received": 0,
                },
            },
        ],
        "cross_source_actions_for_operator": [
            {
                "action": "do not resend transmitted clarification requests; preserve or supply complete Gmail sent copies and replies",
                "reason": "transmission is already operator-Gmail-verified and another CAUSEE duplicate or repeated World Bank/ICPSR request could create confusion",
            },
            {
                "action": "choose the intended legal/access path for each source",
                "reason": "the agent cannot create accounts, accept terms or determine legal rights",
            },
            {
                "action": "obtain written clarification or qualified legal review on neural training, commercial downstream use and derived models",
                "reason": "these are exact unresolved license questions blocking row-level training use",
            },
            {
                "action": "preserve written answers and dates in the evidence registry",
                "reason": "license status must be auditable and versioned",
            },
            {
                "action": "arrange privacy, schema, overlap and independent qualification reviews after lawful acquisition",
                "reason": "even license-cleared data do not count toward the frozen gate without these reviews",
            },
        ],
        "communications_sent": [],
        "communications_sent_interpretation": "empty because the agent sent no communications; operator-Gmail transmission-status evidence is recorded separately in transmission_reconciliation",
        "accounts_created": [],
        "accounts_created_interpretation": "empty means the agent created no accounts; no new operator account evidence was supplied during reconciliation",
        "agreements_accepted": [],
        "agreements_accepted_interpretation": "empty means the agent accepted no agreements; no new operator terms-acceptance evidence was supplied during reconciliation",
        "verified_eligible_counts_unchanged": {
            "decisions": 0,
            "ventures": 0,
        },
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--commit", default="2b39fea604a625e1e24b2ecba79fd97129a9239d")
    args = ap.parse_args(argv)
    digest = atomic_write_json(OUT, package(args.commit))
    print(json.dumps({OUT: digest}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
