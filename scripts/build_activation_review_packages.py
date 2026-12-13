"""Build activation-critical evidence, amendment, feasibility and contract artifacts.

The artifacts are preparation/review packages only. They do not send messages,
accept terms, activate amendments, authorize training or qualify an architecture.
Personal contact details are not duplicated into the repository; use the cited
official contact pages and shared institutional mailboxes.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ops.research_resources import atomic_write_json

OUTDIR = Path("NEURAL_ARCHITECTURE_RESEARCH")
GENERATED_AT = "2026-12-11T23:30:00Z"
BASELINE_COMMIT = "a5dc21238f91981c81bfe3a6f38509438ec0f7d0"
QUALIFICATION = "NO_QUALIFIED_ARCHITECTURE"

ACCESS_OUT = OUTDIR / "OPERATOR_EVIDENCE_ACCESS_ACTION_PACKAGE.json"
AMENDMENT_OUT = OUTDIR / "AMD_2026_12_11_INDEPENDENT_REVIEW_PACKAGE.json"
FEASIBILITY_OUT = OUTDIR / "NEURAL_CANDIDATE_FEASIBILITY_ELIMINATION.json"
CONTRACTS_OUT = OUTDIR / "FUTURE_NEURAL_EXPERIMENT_CONTRACTS.json"
READINESS_OUT = OUTDIR / "PROSPECTIVE_SECURITY_STATISTICAL_REVIEW.json"


def _common(schema: str, commit: str) -> dict:
    return {
        "schema": schema,
        "generated_at_utc": GENERATED_AT,
        "baseline_commit": commit,
        "program_qualification_status": QUALIFICATION,
        "verified_eligible_decisions": 0,
        "verified_eligible_ventures": 0,
    }


def access_action_package(commit: str) -> dict:
    """Minimal operator package for lawful evidence access activation."""
    doc = _common("operator-evidence-access-action-package-v1", commit)
    doc.update({
        "status": "operator_gmail_transmissions_reconciled_substantive_permissions_pending",
        "pii_minimization_note": (
            "Publicly listed personal contact details are not copied into this repository. "
            "Use the exact official record or shared institutional mailbox cited below. This "
            "keeps committed artifacts free of unnecessary personal contact data while still "
            "giving the operator a deterministic contact path."
        ),
        "legal_notice": (
            "Preparation artifact only; not legal advice. No neural training, commercial "
            "downstream use, redistribution or derived-model use is authorized by this package."
        ),
        "priority_order": [
            "causee-qut-2012",
            "psed-five-cohort-icpsr38154",
            "worldbank-kenya-get-ahead-1985",
            "worldbank-togo-personal-initiative-2860",
        ],
        "sources": [
            {
                "source_id": "causee-qut-2012",
                "priority": 1,
                "why_first": (
                    "The public CSV has already been publicly acquired as a local read-only file "
                    "and audited without counting it. Resolving its reuse terms is the shortest path "
                    "to legitimate observational representation/forecasting research."
                ),
                "expected_research_value": {
                    "usable_for": [
                        "economic state representation after license/privacy clearance",
                        "startup activity sequence modeling as activities rather than decisions",
                        "survival, sales, profit/loss and trajectory forecasting after censoring review",
                    ],
                    "not_usable_for": [
                        "counting toward the frozen decision gate",
                        "causal claims about venture-operator decisions",
                        "commercial downstream use without explicit permission",
                    ],
                    "audited_upper_bound": {
                        "timed_activity_instances": 11054,
                        "activities_with_later_numeric_outcomes": 7980,
                        "ventures_with_activity_and_later_numeric_outcome": 479,
                        "certainly_ordered_activity_outcome_pairs_not_sample_count": 19886,
                    },
                },
                "verified_contact_route": {
                    "route_type": "official primary-contact channel shown on the QUT Research Data Finder record",
                    "official_verification_url": "https://researchdatafinder.qut.edu.au/display/q62",
                    "verification_observation": (
                        "The official q62 record has a Contacts section identifying the primary contact "
                        "and states that collaborative-access questions should go to the Primary Contact."
                    ),
                    "personal_contact_details_copied": False,
                    "fallback": "use the QUT ePrints/repository contact route linked from the same record",
                },
                "official_access_locations": [
                    "https://eprints.qut.edu.au/49327/",
                    "https://researchdatafinder.qut.edu.au/display/q62",
                    "https://research.qut.edu.au/ace/projects/comprehensive-australian-study-of-entrepreneurial-emergence/",
                ],
                "access_requirements": "public download already performed read-only; no account or terms acceptance was required in this environment",
                "exact_operator_action": (
                    "Open the official q62 record, use the primary-contact or repository contact channel "
                    "shown there, send the ready-to-send clarification below, and preserve the complete "
                    "reply with date/respondent role in the evidence registry. Do not authorize training "
                    "until the reply or qualified legal review resolves the questions."
                ),
                "exact_unanswered_legal_questions": [
                    "Is the public-domain wording a copyright/database waiver or merely a description of free access?",
                    "Does permitted use include machine-learning or neural-network training?",
                    "May model weights, embeddings, benchmarks or other derived artifacts be used or distributed?",
                    "May downstream commercial decision-support systems use models trained on CAUSEE?",
                    "May aggregate schema statistics, hashes and benchmark results be published without row-level data?",
                    "Are there attribution, confidentiality, publication-review or notice-back obligations?",
                ],
                "ready_to_send_message": (
                    "Hello,\n\n"
                    "I am the operator of AEAN, an independent economic intelligence research project. AEAN is not "
                    "affiliated with QUT, has no institutional sponsorship or ethics approval for this use, and has not "
                    "trained neural models on CAUSEE. I am preparing a research-use compliance review for the public "
                    "CAUSEE dataset at https://eprints.qut.edu.au/49327/. Before using the data beyond local schema "
                    "inspection, could you please clarify the exact reuse terms?\n\n"
                    "Specifically: (1) Is the dataset released under a named copyright/database license or an "
                    "actual public-domain dedication? (2) Does permitted use include training machine-learning "
                    "or neural-network models? (3) May model weights, embeddings, benchmarks or other derived "
                    "artifacts be used or distributed, including in downstream commercial decision-support systems? "
                    "(4) May aggregate schema statistics and validation results be published if no row-level data "
                    "are redistributed? (5) Are there attribution, confidentiality, publication-review, notice-back "
                    "or other obligations we should follow?\n\n"
                    "We will not train on, redistribute or commercialize the data until these points are clear.\n\n"
                    "Thank you."
                ),
                "account_or_institutional_access": "none for the public download; clarification route is through the official record",
                "permission_status": {
                    "neural_training": "unresolved_not_authorized",
                    "commercial_use": "unresolved_not_authorized",
                    "redistribution": "not_authorized",
                    "derived_models": "unresolved_not_authorized",
                },
            },
            {
                "source_id": "psed-five-cohort-icpsr38154",
                "priority": 2,
                "expected_research_value": {
                    "usable_for": [
                        "longitudinal nascent/young-firm representation and forecasting after authorized access and review",
                        "cross-checking CAUSEE schema/overlap hypotheses",
                    ],
                    "not_usable_for": [
                        "counting as venture-operator decisions without documented decision time/context",
                        "commercial downstream use under ordinary research-only terms",
                    ],
                },
                "verified_contact_route": {
                    "route_type": "shared institutional user-support mailbox",
                    "mailbox_handling": "exact shared institutional user-support address is in the operator's gitignored private communication package and on the official verification page",
                    "official_verification_url": "https://www.icpsr.umich.edu/sites/icpsr/about/contact-us",
                    "verification_observation": "The official ICPSR contact page lists this mailbox for data questions and user support.",
                },
                "official_access_locations": [
                    "https://www.icpsr.umich.edu/web/ICPSR/studies/38154",
                    "https://doi.org/10.3886/ICPSR38154.v1",
                    "https://www.icpsr.umich.edu/sites/icpsr/about/policies/terms-of-use",
                ],
                "access_requirements": "authorized ICPSR account; member-institution or nonmember path must be determined before download",
                "exact_operator_action": (
                    "Determine whether the operator has member-institution access. If membership or permitted use is unclear, "
                    "send the ready-to-send clarification to the shared support mailbox before creating an account, accepting terms "
                    "or downloading microdata."
                ),
                "exact_unanswered_legal_questions": [
                    "Is machine-learning/neural training a permitted research or statistical use for this project?",
                    "Are trained weights or embeddings restricted derived materials?",
                    "Is downstream commercial decision-support use prohibited even without row-level disclosure?",
                    "What nonmember access route applies?",
                    "Are there dataset-specific restrictions beyond the general ICPSR terms?",
                ],
                "ready_to_send_message": (
                    "Hello ICPSR support,\n\n"
                    "I am the operator of AEAN, an independent economic intelligence research project. AEAN is not "
                    "affiliated with ICPSR or the University of Michigan, has no institutional sponsorship or ethics "
                    "approval for this use, and has not created an account, accepted terms or downloaded microdata for "
                    "this purpose. I am evaluating authorized access to ICPSR 38154, the PSED Five-Cohort Outcomes "
                    "Harmonized Data Set. Before accepting terms or downloading microdata, could you clarify how the "
                    "ICPSR terms apply to machine-learning research?\n\n"
                    "The intended use is privacy-preserving economic research: local schema validation, temporal linkage analysis "
                    "and potentially training/evaluating machine-learning or neural representation/forecasting/decision-support models. "
                    "No subjects would be investigated or reidentified, no row-level data would be published or redistributed, and outputs "
                    "would be aggregate or model-based.\n\n"
                    "Specifically: (1) Is neural/machine-learning training a permitted research or statistical use? (2) Are trained model "
                    "weights or embeddings treated as derived data subject to redistribution limits? (3) Is downstream commercial "
                    "decision-support use prohibited even if no microdata are disclosed? (4) May aggregate schema statistics or benchmark "
                    "results be published after disclosure review? (5) What access path applies for a researcher outside a member institution?\n\n"
                    "Thank you."
                ),
                "permission_status": {
                    "neural_training": "unresolved_requires_written_clarification",
                    "commercial_use": "not_expected_without_explicit_permission",
                    "redistribution": "prohibited_without_written_agreement",
                    "derived_models": "unresolved_requires_written_clarification",
                },
            },
            {
                "source_id": "worldbank-kenya-get-ahead-1985",
                "priority": 3,
                "expected_research_value": {
                    "usable_for": [
                        "female-enterprise business-practice/outcome forecasting after lawful access",
                        "randomized program-effect methodology separately from operator-decision claims",
                    ],
                    "not_usable_for": [
                        "treatment assignments counted as operator decisions",
                        "the frozen venture decision gate without explicit operator-choice evidence",
                    ],
                },
                "verified_contact_route": {
                    "route_type": "catalog-listed contact channel plus shared Microdata Library mailbox for access/license questions",
                    "shared_mailbox_handling": "exact shared institutional Microdata Library address is in the operator's gitignored private communication package; the catalog and official Microdata contact evidence verify the route",
                    "official_verification_url": "https://microdata.worldbank.org/catalog/1985",
                    "verification_observation": (
                        "The official catalog has a Contacts section for the study and lists access-policy metadata; "
                        "the shared Microdata Library mailbox is the license/access route. Personal contact details are not duplicated."
                    ),
                },
                "official_access_locations": [
                    "https://microdata.worldbank.org/catalog/1985",
                    "https://microdata.worldbank.org/terms-of-use",
                    "https://datacatalog.worldbank.org/public-licenses",
                    "https://www.icpsr.umich.edu/sites/aea/view/studies/119063/versions/V1.0",
                ],
                "access_requirements": "World Bank registration/login/terms for the catalog path, or a separately reviewed AEA/ICPSR replication path",
                "exact_operator_action": (
                    "Choose either the World Bank catalog path or the AEA/ICPSR CC-BY replication path before any download. "
                    "If using the World Bank path, personally complete registration/terms only after deciding that the research-only "
                    "terms permit the intended use or after written clarification. Do not mix overlapping copies."
                ),
                "exact_unanswered_legal_questions": [
                    "Is neural/machine-learning training within the World Bank research license?",
                    "Does research-only licensing prohibit downstream commercial use of trained weights when no rows are disclosed?",
                    "Does the CC-BY AEA replication package contain the same unit-level data and which terms control overlap?",
                    "Are derived models restricted as materials derived from the dataset?",
                ],
                "ready_to_send_message": (
                    "Hello,\n\n"
                    "I am the operator of AEAN, an independent economic intelligence research project. AEAN is not "
                    "affiliated with the World Bank, has no institutional sponsorship or ethics approval for this use, "
                    "and has not registered, accepted terms or downloaded these microdata. I am evaluating the Kenya "
                    "GET Ahead / Growing Markets through Business Training datasets before requesting access. "
                    "Could you clarify how the applicable license treats machine-learning research?\n\n"
                    "Intended use is local, privacy-preserving statistical/schema analysis and potentially training neural or machine-learning "
                    "economic models. No participant reidentification, row-level publication or redistribution would occur.\n\n"
                    "Please clarify: (1) whether neural/machine-learning training is permitted under the World Bank research license; "
                    "(2) whether downstream commercial use of trained model weights or embeddings is prohibited when no row-level data are "
                    "distributed; (3) whether derived models count as redistributeable derived materials; (4) whether the CC BY 4.0 AEA "
                    "replication package is the same unit-level data and which terms control overlapping copies; and (5) any additional "
                    "confidentiality or ethics obligations.\n\nThank you."
                ),
                "permission_status": {
                    "neural_training": "unresolved_requires_path_choice_and_review",
                    "commercial_use": "worldbank_path_not_permitted_without_permission; aea_path_requires_privacy_and_provenance_review",
                    "redistribution": "restricted_not_authorized",
                    "derived_models": "unresolved",
                },
            },
            {
                "source_id": "worldbank-togo-personal-initiative-2860",
                "priority": 4,
                "expected_research_value": {
                    "usable_for": [
                        "microenterprise forecasting and intervention-program methodology after lawful access",
                        "long-term outcome/censoring methodology",
                    ],
                    "not_usable_for": [
                        "counting randomized training assignment as venture-operator decision evidence",
                        "commercial downstream use under ordinary research-only terms",
                    ],
                },
                "verified_contact_route": {
                    "route_type": "catalog-listed contact channel plus shared Microdata Library mailbox for access/license questions",
                    "shared_mailbox_handling": "exact shared institutional Microdata Library address is in the operator's gitignored private communication package; the catalog and official Microdata contact evidence verify the route",
                    "official_verification_url": "https://microdata.worldbank.org/catalog/2860",
                    "verification_observation": (
                        "The official catalog states direct data access, public access for research purposes only, "
                        "and a Contacts section. The shared Microdata Library mailbox is the license/access route; personal details are not duplicated."
                    ),
                },
                "official_access_locations": [
                    "https://microdata.worldbank.org/catalog/2860",
                    "https://microdata.worldbank.org/terms-of-use",
                    "https://datacatalog.worldbank.org/public-licenses",
                ],
                "access_requirements": "World Bank registration/login/terms before direct microdata access",
                "exact_operator_action": (
                    "Personally complete registration/terms only after deciding the research-only terms permit the intended use "
                    "or after sending the clarification below and receiving written confirmation."
                ),
                "exact_unanswered_legal_questions": [
                    "Is neural/machine-learning training a permitted statistical/scientific research use?",
                    "May trained weights or embeddings be used downstream commercially if no microdata are disclosed?",
                    "Are derived models restricted materials?",
                    "May aggregate validation statistics and benchmark outcomes be published?",
                ],
                "ready_to_send_message": (
                    "Hello World Bank Microdata Library team,\n\n"
                    "I am the operator of AEAN, an independent economic intelligence research project. AEAN is not "
                    "affiliated with the World Bank, has no institutional sponsorship or ethics approval for this use, "
                    "and has not registered, accepted terms or downloaded these microdata. I am evaluating authorized "
                    "use of catalog 2860, Firm Surveys for Comparing Personal Initiative Training to Traditional "
                    "Business Training 2013-2021. Could you clarify how the license applies to machine-learning research?\n\n"
                    "Intended use is local privacy-preserving statistical/schema analysis and potentially training/evaluating neural or "
                    "machine-learning economic models. No business or participant would be reidentified, no row-level data would be published "
                    "or redistributed, and only aggregate or model-based outputs would be reported.\n\n"
                    "Please clarify: (1) whether neural/machine-learning training is within the permitted statistical/scientific research use; "
                    "(2) whether downstream commercial use of trained weights or embeddings is prohibited if no microdata are disclosed; "
                    "(3) whether derived models are treated as restricted derived materials; (4) whether aggregate validation statistics may "
                    "be published; and (5) whether any dataset-specific restrictions apply beyond the general Microdata Research License.\n\n"
                    "Thank you."
                ),
                "permission_status": {
                    "neural_training": "unresolved_requires_written_clarification",
                    "commercial_use": "not_permitted_by_research_only_terms_without_permission",
                    "redistribution": "restricted_not_authorized",
                    "derived_models": "unresolved",
                },
            },
        ],
        "cross_source_operator_actions": [
            {
                "action_id": "OA1",
                "action": "choose the exact access path for each source and record the choice before accounts or downloads",
                "reason": "legal rights differ by path, especially Kenya World Bank versus AEA/ICPSR replication files",
            },
            {
                "action_id": "OA2",
                "action": "do not resend the transmitted clarification requests; preserve or supply complete Gmail sent copies and replies, or commission qualified legal review if substantive answers remain absent",
                "reason": "transmission has been operator-Gmail-verified; duplicates—especially the already duplicated CAUSEE request—can create confusion, and the agent cannot determine legal rights",
            },
            {
                "action_id": "OA3",
                "action": "preserve complete written answers with dates, respondent roles and official URLs",
                "reason": "license permission must be auditable and versioned",
            },
            {
                "action_id": "OA4",
                "action": "arrange privacy, schema, overlap, leakage and independent qualification reviews after lawful acquisition",
                "reason": "lawful access alone does not make observations eligible for training or the frozen corpus",
            },
        ],
        "transmission_reconciliation": {
            "reconciled_at_utc": "2026-12-13T07:24:39Z",
            "evidence_source": "operator connected Gmail account independently verified by the operator",
            "evidence_class": "transmission-status evidence only; complete sent messages and replies are not locally archived",
            "dataset_clarification_outgoing_messages": 4,
            "reviewer_invitation_outgoing_messages": 6,
            "total_outgoing_messages": 10,
            "unique_intended_communications": 9,
            "duplicate_outgoing_messages": 1,
            "causee_duplicate_transmissions": 1,
            "worldbank_combined_request_covers": [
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
            "reviewer_acceptances_received": 0,
            "reviewer_conflict_disclosures_received": 0,
            "locally_archived_sent_copies": 0,
            "locally_archived_replies": 0,
        },
        "not_performed": [
            "agent sent no communications",
            "agent created no accounts",
            "agent accepted no terms",
            "agent performed no restricted downloads",
            "no training authorized",
        ],
    })
    return doc


def amendment_review_package(commit: str) -> dict:
    doc = _common("independent-amendment-review-package-v1", commit)
    doc.update({
        "amendment_id": "AMD-2026-12-11-evidence-separated-nondecision-research",
        "status": "proposed_not_activated_not_self_authorized",
        "independence_requirement": (
            "The reviewer must not be the amendment author, the implementing agent, or an automated process controlled by either. "
            "The reviewer must have authority to reject or require changes and must record a signed/dated decision."
        ),
        "amendment_scope": {
            "would_permit": [
                "observational representation learning on license/privacy-cleared data",
                "probabilistic economic world-model research limited to observational dynamics",
                "temporal economic forecasting with explicit horizons and leakage controls",
                "nonqualifying methodology diagnostics that do not claim decision intelligence",
            ],
            "would_not_permit": [
                "causal claims about operator choices from observational associations",
                "decision-intelligence training or qualification before the frozen corpus gate",
                "autonomous economic policy learning",
                "production integration or external actions",
                "commercial-use claims where the source license is unresolved or restrictive",
            ],
        },
        "capability_distinctions": [
            {
                "capability": "observational_representation_learning",
                "definition": "compression or representation of pre-outcome economic observations without action authority",
                "permitted_objectives": ["masked reconstruction", "next-observation prediction", "missingness modeling"],
                "prohibited_claims": ["causal effect", "operator decision quality", "autonomous policy authority"],
                "decision_corpus_required": False,
            },
            {
                "capability": "probabilistic_economic_forecasting",
                "definition": "calibrated prediction of future observed economic states/outcomes under explicit horizons",
                "permitted_objectives": ["proper-scored forecasting", "survival/censoring-aware prediction", "calibration"],
                "prohibited_claims": ["interventional response", "decision superiority"],
                "decision_corpus_required": False,
            },
            {
                "capability": "causal_economic_inference",
                "definition": "estimation of effects of identified interventions/actions under explicit identification assumptions",
                "permitted_objectives": ["randomized program-effect analysis", "clearly labeled observational sensitivity analysis"],
                "prohibited_claims": ["operator-decision causal validity without decision evidence", "unconfoundedness by assertion"],
                "decision_corpus_required": "for operator-decision causal claims",
            },
            {
                "capability": "decision_intelligence",
                "definition": "learning or evaluating choices among documented operator actions using pre-decision state, alternatives, constraints and outcomes",
                "permitted_objectives": ["schema/protocol development only before evidence gate"],
                "prohibited_claims": ["any trained or qualified decision-intelligence capability before the frozen gate"],
                "decision_corpus_required": True,
            },
            {
                "capability": "autonomous_economic_policy_learning",
                "definition": "learning policies that select or execute economic actions over time",
                "permitted_objectives": ["governance interface and simulator diagnostics only before causal/decision gates"],
                "prohibited_claims": ["real-world policy authority", "production autonomy", "evidence-based superiority"],
                "decision_corpus_required": True,
            },
        ],
        "training_boundaries": {
            "permitted_datasets_if_amendment_approved": [
                "license/privacy-cleared observational economic datasets for LP01-LP03 only",
                "randomized intervention datasets for explicitly program-level methodology, not operator-decision claims",
                "synthetic fixtures for software validation only",
            ],
            "not_permitted": [
                "raw CAUSEE/PSED/World Bank rows before source-specific license and privacy clearance",
                "personal data or participant recruitment before ethics/consent approval",
                "inferred activities relabeled as decisions",
                "simulated or counterfactual outcomes relabeled as observed",
            ],
            "production_isolation": "all artifacts remain offline research artifacts; no production model, planner, ranker or external action path may consume them",
            "commercial_use": "no commercial downstream claim or distribution unless the applicable license and operator approval explicitly permit it",
        },
        "evaluation_requirements": [
            "venture-level and chronological partitions",
            "predeclared endpoints, horizons, baselines and resource budgets",
            "proper probabilistic scoring and calibration where predictive claims are made",
            "missingness, censoring, repeated-measure and reporting-delay analyses",
            "protected evaluation and independent replication before qualification claims",
        ],
        "privacy_constraints": [
            "data minimization and no participant reidentification",
            "no row-level publication or redistribution",
            "withdrawal/deletion design must be independently reviewed before real participant collection",
            "immutable hash chains may contain only non-identifying commitments, not erasable personal payload data",
        ],
        "model_artifact_handling": [
            "record training-data license/version/hash and split manifest for every artifact",
            "treat weights/embeddings as potentially derived data until license review says otherwise",
            "do not distribute artifacts before license/privacy review",
            "retain rollback/delete procedure for artifacts trained on data later found unauthorized",
        ],
        "revocation_and_rollback": {
            "revocation_triggers": [
                "custodian or legal review denies the intended use",
                "privacy/ethics reviewer identifies unacceptable reidentification or consent risk",
                "independent replication fails materially",
                "scope creep into decision/policy claims",
            ],
            "rollback_procedure": [
                "stop training/evaluation immediately",
                "quarantine affected data, checkpoints, logs and exports",
                "record the revocation event and reason",
                "delete or return data/artifacts as required by license/privacy instructions",
                "restore production isolation; production must never have consumed the artifact",
            ],
        },
        "frozen_gate_preservation": {
            "decisions_with_outcomes_required": 500,
            "ventures_required": 20,
            "applies_to": [
                "operator decision intelligence",
                "causal claims about operator choices",
                "autonomous economic policy learning",
                "architecture qualification as a superior decision-support system",
            ],
            "unchanged": True,
        },
        "independent_review_checklist": [
            {"id": "IR01", "question": "Is the amendment limited to nondecision observational representation/dynamics/forecasting research?", "required_evidence": "exact permitted/prohibited objective list"},
            {"id": "IR02", "question": "Does every permitted dataset have source-specific license, privacy and overlap review before row-level use?", "required_evidence": "dataset permission matrix and reviewer signoff"},
            {"id": "IR03", "question": "Are causal inference, decision intelligence and policy learning explicitly outside the activation scope?", "required_evidence": "capability boundary table"},
            {"id": "IR04", "question": "Are evaluation partitions entity-disjoint and chronological with reporting-delay/censoring treatment?", "required_evidence": "split/evaluation protocol"},
            {"id": "IR05", "question": "Are simple non-neural baselines mandatory and matched-resource comparisons specified?", "required_evidence": "frozen experiment contract"},
            {"id": "IR06", "question": "Are model weights/embeddings treated as potentially derived artifacts until license review resolves them?", "required_evidence": "artifact handling procedure"},
            {"id": "IR07", "question": "Are privacy, withdrawal, deletion and incident-response procedures adequate before real participant data?", "required_evidence": "security/ethics review"},
            {"id": "IR08", "question": "Does activation preserve the frozen 500-decision/20-venture gate for decision intelligence and policy learning?", "required_evidence": "unchanged gate statement"},
            {"id": "IR09", "question": "Are revocation, rollback and artifact-quarantine procedures executable?", "required_evidence": "named rollback steps and owners"},
            {"id": "IR10", "question": "Is the reviewer independent of the author/implementer and free of conflicting incentives?", "required_evidence": "reviewer identity/role and conflict declaration"},
        ],
        "acceptance_criteria": [
            "IR01 through IR10 all pass with written evidence",
            "no acceptance criterion is waived by the implementer",
            "the operator explicitly authorizes activation in writing after the independent decision",
            "activation text names datasets/objectives rather than granting blanket neural training authority",
        ],
        "rejection_criteria": [
            "any checklist item fails or remains insufficiently evidenced",
            "the amendment would weaken or reinterpret the frozen decision gate",
            "license or privacy rights remain ambiguous for a dataset intended for immediate training",
            "production isolation or rollback cannot be enforced",
        ],
        "review_record_template": {
            "reviewer_role": None,
            "reviewer_independence_declaration": None,
            "review_date_utc": None,
            "checklist_results": {f"IR{i:02d}": "pass|fail|insufficient_evidence" for i in range(1, 11)},
            "decision": "accept|reject|require_changes",
            "conditions": [],
            "signature_or_hash": None,
        },
    })
    return doc


def reference_feasibility_designs() -> dict:
    """Exact analytical reference configurations used for elimination review.

    These are sizing references, not implementation approval. Parameter counts
    are exact consequences of the stated dimensions; runtime and memory ranges
    remain estimates until an authorized implementation is measured.
    """
    return {
        "candidate_a_structured_probabilistic_world_model": {
            "identifiable_learning_objective": "LP02/LP03 observational multistep probabilistic state forecasting with explicit measurement, censoring and reporting-delay processes; no causal or decision-intelligence claim",
            "required_evidence_and_permissions": [
                "license-cleared longitudinal entity-level observations with timestamps/intervals and known-at metadata",
                "written permission for machine-learning training and derived model artifacts or a legal determination that no such permission is required",
                "privacy/confidentiality, overlap, schema and leakage review",
                "independent amendment approval if nondecision observational neural training is relied upon",
                "censoring, survival, missingness and reporting-delay metadata sufficient for identifiability diagnostics",
            ],
            "tensor_dimensions": {
                "batch_entities": 16,
                "history_steps_T": 24,
                "horizon_steps_H": 6,
                "particles_P": 32,
                "observed_fields_y": [16, 24, 19],
                "missingness_mask_m": [16, 24, 19],
                "latent_state_z": [16, 32, 24],
                "forecast_state_rollout": [16, 32, 6, 24],
                "predictive_observation_parameters": [16, 32, 6, 19, 2],
                "action_inputs": "excluded from the initial observational contract",
            },
            "state_representation": "z_t=(cash/receivables,demand,funnel,operations,stakeholder latent factors) with explicit accounting constraints, measurement noise, missingness and censoring state",
            "reference_parameter_count": {
                "neural_residual_transition_parameters_exact": 7152,
                "amortized_inference_network_parameters_exact": 7152,
                "neural_emission_missingness_parameters_exact": 2054,
                "neural_total_exact": 16358,
                "structured_statistical_parameters_exact": 1622,
                "combined_reference_total_exact": 17980,
                "formula": "two 62->64->48 MLPs (2*7152), one 24->32->38 emission MLP (2054), plus transition matrix/intercept/covariance, measurement matrix/covariance and missingness coefficients (1622)",
                "fp32_parameter_bytes_exact": 71920,
            },
            "computational_complexity": "filtering O(T*z^3 + T*P*mlp) and rollout O(H*P*mlp); exact operation count is data/model dependent, but the reference is millions rather than billions of multiply-adds per entity batch",
            "cpu_inference_requirement": "EST practical on CPU for small batches if P<=32 and H<=6; exact latency unmeasured because implementation is not authorized",
            "cpu_training_requirement": "EST bounded within the frozen 8 CPU-hour initial screen for small pilots; structured statistical fitting must precede any neural residual training",
            "memory_and_storage_consumption": "EST tens of MB including batch particles, activations and Adam state; raw evidence storage dominates as entities/history grow",
            "strong_baselines_required": [
                "persistence",
                "EWMA/ridge lag-feature regression",
                "linear or hierarchical state-space model",
                "survival/censoring-aware regression",
                "deterministic cash-flow accounting",
                "reservoir computing as a cheap nonlinear temporal control",
                "compact recurrent network as the neural sequence control",
            ],
            "falsifiable_hypothesis": "After entity-disjoint chronological splitting, the structured probabilistic model improves proper multistep score and calibration by at least the frozen margin over the best non-neural control without material tail-loss regression",
            "explicit_rejection_criteria": [
                "identifiability diagnostics fail",
                "persistence/ridge/state-space or reservoir control matches or beats it",
                "neural residual improvement is not reproducible across seeds/entities",
                "interval coverage or tail loss materially worsens",
                "authorized evidence, compute or privacy gates are absent",
            ],
            "archived_nonqualifying_synthetic_evidence": {
                "awi_mech_v5_basis": "MEASURED historical synthetic settlement-delay screen, not real evidence and not architecture qualification",
                "structured_constructor_cash_mae_mean_across_3_seeds_d3_p20": 0.04656,
                "persistence_cash_mae_mean": 0.05706,
                "interpretation": "explicit cash-flow mechanism construction is a strong simple/structured control; no neural residual bottleneck is demonstrated by this result",
            },
        },
        "candidate_b_compact_recurrent_latent_world_model": {
            "identifiable_learning_objective": "LP02/LP03 continuous observational multistep forecasting of nonlinear temporal dependencies not represented by structured statistical models; no action-conditioned causal claim",
            "required_evidence_and_permissions": [
                "the same license/privacy/amendment permissions as Candidate A",
                "continuous non-saturated endpoints with enough temporal variation to test recurrence",
                "a passing predeclared identifiability screen demonstrating recoverable temporal dependence",
                "reporting-delay, censoring and entity-overlap metadata adequate for leakage control",
            ],
            "tensor_dimensions": {
                "batch_entities": 16,
                "history_steps_T": 24,
                "input_features_per_step": [16, 24, 38],
                "hidden_state_h": [16, 128],
                "horizon_steps_H": 6,
                "output_mean_logvar": [16, 6, 19, 2],
                "action_inputs": "excluded from the initial observational contract",
            },
            "state_representation": "fixed-width recurrent latent vector h_t summarizing observed continuous fields and missingness masks; hidden state is not interpreted as an economic causal state",
            "reference_parameter_count": {
                "gru_parameters_exact": 64512,
                "horizon_head_parameters_exact": 29412,
                "layernorm_parameters_exact": 256,
                "neural_total_exact": 94180,
                "formula": "GRU input38 hidden128: 3*128*38 + 3*128*128 + 2*3*128 = 64512; shared 128->228 horizon head = 29412; layernorm = 256",
                "fp32_parameter_bytes_exact": 376720,
            },
            "computational_complexity": "O(B*T*(input*hidden + hidden^2) + B*H*output_width); reference is roughly 1.6 million recurrent multiply-adds per unbatched input sequence plus head cost",
            "cpu_inference_requirement": "EST low latency on CPU for small batches; memory-heavy lock and batch caps required on the current workstation",
            "cpu_training_requirement": "EST feasible only for small pilot screens because BPTT, multiple seeds and replication multiply cost; full training is not justified without a measured bottleneck",
            "memory_and_storage_consumption": "EST tens of MB for reference batches plus Adam state; larger histories/batches are not currently justified",
            "strong_baselines_required": [
                "persistence",
                "EWMA/ridge lag-feature regression",
                "linear state-space model",
                "Candidate A structured probabilistic model",
                "reservoir computing",
                "existing neural world-model failure record as a negative control",
            ],
            "falsifiable_hypothesis": "The recurrent model improves continuous multistep proper score over statistical controls and Candidate A after residualizing persistence/linear structure, with replication across seeds and no simple-field regression",
            "explicit_rejection_criteria": [
                "the continuous identifiability screen fails or reuses the saturated exact-bin hidden-lag endpoint",
                "it learns persistence/reporting artifacts rather than nonlinear temporal structure",
                "Candidate A or any simpler baseline matches it under matched resources",
                "seed instability or calibration failure is material",
                "evidence authorization or compute budget is absent",
            ],
            "archived_nonqualifying_synthetic_evidence": {
                "awi_mech_v5_basis": "MEASURED historical synthetic settlement-delay screen, not real evidence and not architecture qualification",
                "gru_configuration": "hid128, 1500 optimization steps, train seeds 40-42, held-out evaluation seeds 52000-52003",
                "gru_pooled_cash_mae_mean_across_3_seeds_d3_p20": 0.06617,
                "gru_probe_cash_mae_mean_across_3_seeds_d3_p20": 0.08338,
                "persistence_cash_mae_mean": 0.05706,
                "structured_constructor_cash_mae_mean": 0.04656,
                "interpretation": "even a 10x optimization-budget GRU remained worse than persistence and much worse than explicit construction on continuous cash MAE; this closes further settlement-lag sequence tuning unless a materially different continuous residual bottleneck passes the identifiability gate",
            },
        },
        "candidate_c_neuro_symbolic_economic_intelligence": {
            "identifiable_learning_objective": "time-valid evidence retrieval/ranking and constrained residual reasoning; economically valuable decision use remains blocked until decision evidence exists",
            "required_evidence_and_permissions": [
                "license-cleared documents/evidence rows and permission for learned embeddings/derived artifacts",
                "time-valid relevance labels or typed weak supervision protected from leakage",
                "privacy review for evidence text and metadata",
                "decision-outcome evidence and independent approval before any decision-intelligence objective",
            ],
            "tensor_dimensions": {
                "batch_queries": 16,
                "token_sequence_L": [16, 128],
                "token_embedding_d": [16, 128, 128],
                "evidence_candidates_E": [16, 64, 128],
                "symbolic_state": [16, 32],
                "retrieval_scores": [16, 64],
                "vocab_size_reference": 1024,
            },
            "state_representation": "symbolic validated evidence graph plus neural query/evidence embeddings; neural vectors are retrieval aids, not authoritative facts",
            "reference_parameter_count": {
                "token_embedding_parameters_exact": 131072,
                "two_transformer_layers_parameters_exact": 396544,
                "pool_projection_parameters_exact": 16512,
                "retrieval_scorer_parameters_exact": 129,
                "symbolic_residual_mlp_parameters_exact": 28864,
                "neural_total_exact": 573121,
                "formula": "1024*128 embedding + 2*(12*128^2+13*128=198272) transformer layers + 128*128+128 projection + 128+1 scorer + 160->128->64 residual MLP",
                "fp32_parameter_bytes_exact": 2292484,
            },
            "computational_complexity": "transformer encoding O(B*L^2*d + B*L*d^2) per layer plus retrieval O(E*d) with an index; exact-scan fallback is O(N*d)",
            "cpu_inference_requirement": "EST moderate but batch/systematic corpus encoding is expensive on CPU; inference may be feasible only with caching and small candidate sets",
            "cpu_training_requirement": "EST high because contrastive retrieval training repeatedly encodes evidence; not justified without a measured deterministic-retrieval failure",
            "memory_and_storage_consumption": "EST hundreds of MB during batch training due attention activations and optimizer state, plus evidence index storage",
            "strong_baselines_required": [
                "typed deterministic retrieval",
                "BM25/rules",
                "exact ledger lookup",
                "ridge/statistical outcome predictor",
                "non-neural symbolic workflow baseline",
            ],
            "falsifiable_hypothesis": "Neural retrieval improves time-valid grounded recommendation quality over deterministic retrieval/rules at matched latency and memory with zero provenance or approval violations",
            "explicit_rejection_criteria": [
                "deterministic retrieval or rules remain sufficient",
                "future evidence leaks into retrieval or evaluation",
                "neural components bypass symbolic provenance/approval constraints",
                "decision labels or licenses are unavailable",
                "training/inference cost exceeds the value of the measured retrieval bottleneck",
            ],
        },
        "candidate_d_memory_augmented_economic_reasoning": {
            "identifiable_learning_objective": "time-valid retrieval, compression and continual-use of exact evidence memory; not a substitute for database integrity or deletion propagation",
            "required_evidence_and_permissions": [
                "license/privacy-cleared evidence memory with deletion and withdrawal propagation rights",
                "time-valid retrieval/relevance labels or a measured deterministic retrieval failure",
                "decision-outcome evidence before downstream decision claims",
                "backup/export/model-artifact deletion procedure before real participant data",
            ],
            "tensor_dimensions": {
                "batch_queries": 16,
                "query_token_sequence_L": [16, 64],
                "memory_entries_N_reference": 10000,
                "memory_keys": [10000, 128],
                "memory_values": [10000, 256],
                "retrieved_top_k": [16, 8, 256],
                "query_embedding": [16, 128],
            },
            "state_representation": "exact append-only evidence memory keyed by validated embeddings; neural query/compression is subordinate to time/license/privacy filters",
            "reference_parameter_count": {
                "token_embedding_parameters_exact": 131072,
                "one_transformer_layer_parameters_exact": 198272,
                "query_projection_parameters_exact": 16512,
                "compressor_parameters_exact": 24768,
                "outcome_predictor_parameters_exact": 29606,
                "neural_total_exact": 400230,
                "formula": "1024*128 embedding + (12*128^2+13*128=198272) transformer layer + 128*128+128 query projection + 128->128->64 compressor + 192->128->38 outcome predictor",
                "fp32_parameter_bytes_exact": 1600920,
                "reference_key_value_storage_fp32_bytes_exact": 15360000,
            },
            "computational_complexity": "indexed retrieval approximately O(log N) plus O(k*d), exact fallback O(N*d); memory storage grows O(N) independent of neural parameter count",
            "cpu_inference_requirement": "EST feasible for small indexed retrieval; exact scans and re-encoding are not feasible as routine CPU operation at large N",
            "cpu_training_requirement": "EST high and unjustified until exact retrieval demonstrably fails; deletion-aware continual training adds further cost",
            "memory_and_storage_consumption": "reference neural parameters about 1.3 MB but key/value memory alone about 15.4 MB for 10k entries before raw evidence, indexes, backups and optimizer state",
            "strong_baselines_required": [
                "append-only exact ledger",
                "typed deterministic retrieval",
                "BM25/inverted index",
                "frozen checkpoint plus periodic revalidation",
                "non-memory recurrent baseline where temporal prediction is the endpoint",
            ],
            "falsifiable_hypothesis": "Memory augmentation improves time-valid evidence use or reduces forgetting versus exact deterministic retrieval/replay at matched storage and latency while preserving deletion semantics",
            "explicit_rejection_criteria": [
                "the problem is solved by database/index improvements",
                "deletion or withdrawal cannot propagate",
                "retrieval leaks post-decision evidence",
                "no measured forgetting/retrieval bottleneck exists",
                "compressed memory loses provenance or contradicting evidence",
            ],
        },
        "candidate_e_hierarchical_world_decision_model": {
            "identifiable_learning_objective": "long-horizon action-conditioned world modeling and bounded option/value learning; this is decision intelligence/policy research and therefore remains behind the frozen gate",
            "required_evidence_and_permissions": [
                "the frozen decision-outcome corpus and independent qualification path",
                "causal or experimentally valid action/outcome identification",
                "license/privacy/ethics approval for decision and outcome data",
                "operator authorization for compute-intensive bounded planning experiments",
                "measured long-horizon bottleneck not solved by shallow validated rollouts",
            ],
            "tensor_dimensions": {
                "batch_entities": 8,
                "low_level_history_steps_T": 24,
                "low_level_input_per_step": [8, 24, 54],
                "low_level_latent_z": [8, 64],
                "high_level_input_features": [8, 72],
                "high_level_input_interpretation": "64 low-level latent features plus 8 option features",
                "high_level_state_g": [8, 128],
                "option_logits": [8, 8],
                "planning_branching_b": 5,
                "planning_depth_H": 12,
                "planner_nodes": "implementation must cap evaluated nodes; naive b^H expansion is computationally impossible",
            },
            "state_representation": "fast operational latent state z_t plus slower strategic/option state g_t, separated only where long-horizon structure is measurable",
            "reference_parameter_count": {
                "minimum_diagnostic_low_level_gru_exact": 23040,
                "minimum_diagnostic_high_level_gru_exact": 77568,
                "option_policy_head_exact": 1032,
                "value_head_exact": 129,
                "low_level_output_head_exact": 2470,
                "minimum_diagnostic_neural_total_exact": 104239,
                "formula": "low GRU input54 hidden64 = 23040; high GRU input72 hidden128 = 77568; 128->8 option head = 1032; 128->1 value head = 129; 64->38 output head = 2470",
                "full_scale_parameter_requirement": "EST likely >500k once richer encoders, uncertainty ensembles and planner/value heads are included; not bounded enough for current workstation",
                "fp32_minimum_diagnostic_parameter_bytes_exact": 416956,
            },
            "computational_complexity": "recurrence cost is moderate, but planning dominates: naive O(b^H) rollouts; any CPU experiment must cap depth, breadth, node count and wall-clock time",
            "cpu_inference_requirement": "not currently practical for nontrivial closed-loop planning under the workstation memory/CPU posture",
            "cpu_training_requirement": "not justified; decision labels, causal validation and measured long-horizon bottleneck are all absent",
            "memory_and_storage_consumption": "EST hundreds of MB under nontrivial search even if the minimal diagnostic networks are small; search trees and replay/history storage dominate",
            "strong_baselines_required": [
                "rules plus shallow validated rollouts",
                "Candidate A structured probabilistic model",
                "Candidate B compact recurrent model",
                "reservoir computing and state-space forecasting controls where forecasting is compared",
                "compact non-hierarchical recurrent neural control",
                "deterministic operating baseline",
            ],
            "falsifiable_hypothesis": "Hierarchy improves long-horizon calibrated outcomes and decision utility over shallow/rule/non-hierarchical controls under matched compute only when a measurable long-horizon bottleneck exists",
            "explicit_rejection_criteria": [
                "no valid decision corpus or causal identification exists",
                "shallow rules/structured models match it",
                "deep-rollout error compounds or uncertainty is miscalibrated",
                "planner cost exceeds the frozen CPU/resource budget",
                "reward hacking, leakage or benchmark overfitting cannot be excluded",
            ],
        },
    }


def feasibility_package(commit: str) -> dict:
    doc = _common("neural-candidate-feasibility-elimination-v1", commit)
    candidates = [
        {
            "candidate_id": "candidate_a_structured_probabilistic_world_model",
            "rank": 1,
            "initial_screening_status": "shortlisted_conditional_not_authorized_not_implemented",
            "parameter_requirement": "EST 25k-250k neural residual/inference parameters plus structured statistical parameters",
            "training_complexity": "low_to_moderate; structured estimation first, neural residual only after baseline residuals justify it",
            "inference_complexity": "low_to_moderate on CPU for small horizons/particles",
            "memory_requirement": "low tens of MB expected for bounded models",
            "sample_complexity_assumption": "lowest among candidates because economic structure and uncertainty are explicit; still vulnerable to small samples",
            "identifiability": "moderate if observation/censoring/measurement processes are explicit; must pass predeclared diagnostics",
            "dependence_on_unavailable_labels": "low for observational dynamics; high only for interventional decision claims, which are excluded initially",
            "likely_failure_modes": ["structural misspecification", "small-sample posterior instability", "neural residual overfit", "false calibrated confidence"],
            "compatibility_with_approved_datasets": "highest after license clearance because it can use longitudinal observations without decision labels",
            "potential_economic_utility": "useful forecasting/uncertainty aid if it beats strong baselines; not decision authority",
            "competitive_baseline_requirements": ["persistence", "EWMA/ridge", "linear/hierarchical state-space", "survival regression", "deterministic cash accounting"],
            "why_shortlisted": "attacks measured uncertainty/state bottleneck with the least unnecessary neural complexity and can use observational evidence if license-cleared",
            "not_superior_without_evidence": True,
        },
        {
            "candidate_id": "candidate_b_compact_recurrent_latent_world_model",
            "rank": 2,
            "initial_screening_status": "shortlisted_conditional_not_authorized_not_implemented",
            "parameter_requirement": "EST 100k-500k for bounded CPU diagnostics",
            "training_complexity": "moderate; sequence training, multistep calibration and seed replication required",
            "inference_complexity": "low_to_moderate for compact recurrence",
            "memory_requirement": "tens to low hundreds of MB depending history/batch",
            "sample_complexity_assumption": "higher than Candidate A because temporal structure is learned rather than encoded",
            "identifiability": "uncertain; prior exact-bin hidden-lag result is negative evidence and requires a redesigned continuous endpoint",
            "dependence_on_unavailable_labels": "low for forecasting; high for action-conditioned causal use, which is excluded initially",
            "likely_failure_modes": ["learns persistence/reporting artifacts", "repeats hidden-lag failure", "seed instability", "uncertainty miscalibration"],
            "compatibility_with_approved_datasets": "potentially compatible with observational longitudinal data after license/privacy clearance",
            "potential_economic_utility": "only useful if it captures nonlinear structure missed by Candidate A/statistical baselines",
            "competitive_baseline_requirements": ["persistence", "EWMA/ridge", "linear state-space", "Candidate A", "existing neural failure record as negative control"],
            "why_shortlisted": "it is the simplest learned temporal challenger and can be tested against the same observational endpoint as Candidate A",
            "not_superior_without_evidence": True,
        },
        {
            "candidate_id": "candidate_c_neuro_symbolic_economic_intelligence",
            "rank": 3,
            "initial_screening_status": "eliminated_from_initial_experimental_screen_not_permanently_falsified",
            "parameter_requirement": "EST 150k-700k depending retrieval encoder",
            "training_complexity": "high because retrieval/relevance leakage controls and decision labels are difficult",
            "inference_complexity": "moderate",
            "memory_requirement": "moderate plus evidence index",
            "sample_complexity_assumption": "high for learned retrieval/reasoning; labels are scarce",
            "identifiability": "moderate for retrieval, poor for decision utility before decision evidence",
            "dependence_on_unavailable_labels": "high for its economically valuable claims",
            "likely_failure_modes": ["neural bypass of symbolic constraints", "retrieval leakage", "rules remain sufficient"],
            "compatibility_with_approved_datasets": "weak under current evidence because no measured retrieval bottleneck and no decision corpus exist",
            "potential_economic_utility": "high later, but currently unjustified by bottleneck evidence",
            "competitive_baseline_requirements": ["typed deterministic retrieval", "BM25/rules", "existing founder operating-system baseline"],
            "elimination_reason": "the immediate bottleneck is legitimate temporal evidence/forecasting, not neural retrieval; deterministic symbolic controls have not been shown insufficient",
        },
        {
            "candidate_id": "candidate_d_memory_augmented_economic_reasoning",
            "rank": 4,
            "initial_screening_status": "eliminated_from_initial_experimental_screen_not_permanently_falsified",
            "parameter_requirement": "EST 200k-1M plus exact memory storage",
            "training_complexity": "high; retrieval and deletion semantics dominate",
            "inference_complexity": "moderate; exact index is often sufficient",
            "memory_requirement": "grows with evidence store; neural component is not the dominant cost",
            "sample_complexity_assumption": "high and dependent on outcome/retrieval labels",
            "identifiability": "unclear because exact retrieval already solves much of the memory problem",
            "dependence_on_unavailable_labels": "high",
            "likely_failure_modes": ["solving a database problem with neural machinery", "future leakage", "withdrawal propagation failure"],
            "compatibility_with_approved_datasets": "not currently justified",
            "potential_economic_utility": "unclear until deterministic retrieval/replay fails",
            "competitive_baseline_requirements": ["exact append-only ledger", "BM25/typed retrieval", "frozen checkpoint plus revalidation"],
            "elimination_reason": "no measured memory/forgetting bottleneck justifies neural memory now; exact retrieval is the mandatory control and likely sufficient",
        },
        {
            "candidate_id": "candidate_e_hierarchical_world_decision_model",
            "rank": 5,
            "initial_screening_status": "eliminated_from_initial_experimental_screen_not_permanently_falsified",
            "parameter_requirement": "likely >500k plus planner/search memory; not bounded enough for current workstation",
            "training_complexity": "very high",
            "inference_complexity": "high due hierarchical rollout/search",
            "memory_requirement": "hundreds of MB under nontrivial planning; exceeds prudent current posture",
            "sample_complexity_assumption": "highest; requires decision/outcome evidence and long-horizon structure",
            "identifiability": "poor at current data scale",
            "dependence_on_unavailable_labels": "very high; directly depends on the frozen decision corpus",
            "likely_failure_modes": ["complexity without bottleneck", "compounding deep-rollout error", "reward hacking", "resource crowding out evidence acquisition"],
            "compatibility_with_approved_datasets": "low; no authorized decision corpus exists",
            "potential_economic_utility": "potential but speculative",
            "competitive_baseline_requirements": ["rules plus shallow validated rollouts", "Candidate A", "Candidate B", "deterministic operating baseline"],
            "elimination_reason": "evidence, compute and causal prerequisites are missing; hierarchy is not justified before a measured long-horizon bottleneck",
        },
    ]
    reference_designs = reference_feasibility_designs()
    for row in candidates:
        reference = reference_designs[row["candidate_id"]]
        row.update(reference)
        row["analysis_boundary"] = (
            "reference dimensions and parameter counts are analytical sizing assumptions, not implementation, training or authorization; no superiority is claimed")
    doc.update({
        "status": "analysis_only_no_training_no_candidate_selected_as_superior",
        "method": "analytical elimination under current CPU-only/resource/evidence constraints; no training was run",
        "candidates": candidates,
        "shortlisted_candidates": [
            "candidate_a_structured_probabilistic_world_model",
            "candidate_b_compact_recurrent_latent_world_model",
        ],
        "shortlist_limit": 2,
        "eliminated_unjustified_components": [
            "action-conditioned decision heads are removed from initial Candidate A/B experiments until the frozen decision gate is satisfied",
            "end-to-end neural bypasses around symbolic provenance/approval constraints are disallowed in Candidate C",
            "learned memory compression is deferred in Candidate D until exact deterministic retrieval demonstrably fails",
            "deep hierarchy/planning in Candidate E is deferred until a measured long-horizon bottleneck and adequate evidence/compute exist",
        ],
        "mandatory_control": {
            "name": "strongest simple baseline",
            "required_controls": [
                "persistence",
                "EWMA/ridge",
                "linear or hierarchical state-space model",
                "survival/censoring-aware non-neural model where applicable",
                "typed deterministic evidence/rules operating baseline",
            ],
            "rule": "a neural candidate that cannot beat the best simple baseline under matched resources is rejected regardless of architecture novelty",
        },
        "current_compute_context": {
            "hardware": "operator workstation, CPU-only posture observed in prior resource reports",
            "memory_pressure": "high; bounded experiments only",
            "paid_compute": "not authorized",
        },
    })
    return doc


def _contract_common(contract_id: str, candidate_id: str, title: str) -> dict:
    return {
        "contract_id": contract_id,
        "candidate_id": candidate_id,
        "title": title,
        "status": "frozen_for_future_review_not_authorized_not_executed",
        "versioning_rule": "any material change requires a new contract_id before results are inspected",
        "training_evidence_gate": [
            "lawful acquisition and license permission for the exact intended use",
            "privacy/confidentiality review",
            "schema/overlap/leakage review",
            "independent approval of the amendment if nondecision observational training is relied upon",
            "operator authorization",
        ],
        "predeclared_hypothesis": title,
        "identifiability_assessment_required": True,
        "partitions": {
            "entity_level": "zero venture/entity overlap across train/validation/test",
            "temporal": "all features must be known before the forecast origin; forward outcomes use explicit horizons only",
            "reporting_delay": "known_at/availability timestamps rather than event end dates alone",
            "repeated_observations": "cluster or hierarchical uncertainty handling; no independent-sample claim",
        },
        "mandatory_baselines": [
            "persistence",
            "EWMA/ridge",
            "linear or hierarchical state-space baseline",
            "survival/censoring-aware non-neural baseline where applicable",
            "the other shortlisted candidate as a competitor after both are authorized",
        ],
        "matched_resources": {
            "parameter_budget_reported": True,
            "training_time_reported": True,
            "memory_reported": True,
            "no_extra_compute_advantage": True,
        },
        "primary_metrics": [
            "proper probabilistic score at predeclared horizons (CRPS or negative log predictive density as appropriate)",
            "interval calibration/coverage",
            "continuous outcome error after persistence/ridge residualization where applicable",
        ],
        "secondary_metrics": [
            "survival/censoring-aware discrimination or calibration where applicable",
            "tail error/downside risk",
            "defer/abstention behavior",
            "seed stability",
        ],
        "acceptance_criteria": [
            "at least 5 percent relative improvement in the primary proper score over the best non-neural baseline on protected held-out ventures",
            "lower one-sided 95 percent confidence bound for improvement is greater than zero using clustered/bootstrap uncertainty",
            "no regression greater than 2 percent on simple/persistence-dominated fields",
            "interval coverage within 3 percentage points of nominal on the primary horizon or explicit recalibration without test-set tuning",
            "independent replication on fresh seeds and a held-out replication partition",
        ],
        "rejection_criteria": [
            "improvement is explained by leakage, entity overlap, reporting delay misuse or benchmark overfitting",
            "simple baselines match or beat the candidate",
            "calibration failure or tail loss worsens materially",
            "resource use exceeds the frozen budget",
            "identifiability diagnostics fail",
        ],
        "ablation_requirements": [
            "neural component removed or replaced by linear/simple component",
            "missingness indicators removed/disabled to test artifact exploitation",
            "history-length sensitivity",
            "uncertainty head/calibration ablation",
        ],
        "out_of_distribution_evaluation": [
            "held-out ventures from later periods where available",
            "sector/context shift evaluation where metadata permits",
            "reporting-delay/missingness stress evaluation",
        ],
        "independent_replication_required": True,
        "termination_criteria": [
            "stop if evidence access authorization is missing",
            "stop if identifiability fails before training",
            "stop after frozen compute budget even if results are incomplete",
            "stop and reject if leakage or license/privacy violation is detected",
        ],
    }


def experiment_contracts(commit: str) -> dict:
    doc = _common("future-neural-experiment-contracts-v1", commit)
    contract_a = _contract_common(
        "obsforecast-structured-world-model-v1",
        "candidate_a_structured_probabilistic_world_model",
        "Structured probabilistic world models will improve calibrated multistep economic forecasting over strong non-neural controls without using decision labels.",
    )
    contract_a.update({
        "architecture_scope": "structured state-space/accounting model with optional small neural residual only after structured residuals justify it",
        "explicit_exclusions": ["no decision-intelligence claim", "no causal action-conditioned claim", "no production use"],
        "parameter_budget": {"maximum_neural_parameters": 250000, "structured_statistical_parameters_reported": True},
        "compute_budget": {"max_cpu_hours_initial_screen": 8, "max_memory_gb": 4, "paid_compute": False},
    })
    contract_b = _contract_common(
        "obsforecast-compact-recurrent-latent-v1",
        "candidate_b_compact_recurrent_latent_world_model",
        "A compact recurrent latent-state model will improve continuous multistep economic forecasting over statistical controls and Candidate A after passing a redesigned identifiability gate.",
    )
    contract_b.update({
        "architecture_scope": "compact recurrent or low-rank state recurrence with probabilistic horizon heads and persistence/ridge residual comparison",
        "explicit_exclusions": ["no decision-intelligence claim", "no causal action-conditioned claim", "no exact-bin hidden-lag endpoint reuse as sole validation"],
        "parameter_budget": {"maximum_neural_parameters": 500000},
        "compute_budget": {"max_cpu_hours_initial_screen": 8, "max_memory_gb": 4, "paid_compute": False},
        "additional_identifiability_requirement": "continuous/non-saturated endpoint must demonstrate that the temporal dependency targeted by the recurrence is recoverable before training",
    })
    doc.update({
        "status": "contracts_frozen_for_review_no_training_authorized",
        "contracts": [contract_a, contract_b],
        "global_execution_rule": "do not execute neural training before every applicable authorization gate passes; violating results are invalid and must be discarded/quarantined",
        "benchmark_overfitting_controls": [
            "protected evaluation split not used for model selection",
            "predeclared metrics and acceptance thresholds",
            "no repeated test-set inspection/tuning",
            "independent replication partition",
        ],
    })
    return doc


def _effective_independent_decisions(total: int, ventures: int, rho: float) -> float:
    per_cluster = total / ventures
    return total / (1.0 + (per_cluster - 1.0) * rho)


def readiness_package(commit: str) -> dict:
    doc = _common("prospective-security-statistical-review-v1", commit)
    balanced = {str(rho): round(_effective_independent_decisions(500, 20, rho), 1)
                for rho in (0.10, 0.20, 0.50)}
    doc.update({
        "status": "prepared_for_independent_review_not_activated",
        "security_ethics_methodology_checklist": [
            {
                "area": "participant_consent_lifecycle",
                "current_state": "partial_synthetic_backend_only",
                "evidence": "ops/prospective_evidence_system.py records consent/enrollment/withdrawal events and refuses real participants before approvals",
                "gaps": ["no approved consent text", "no ethics approval", "no identity/authority verification", "no re-consent or protocol-version procedure"],
            },
            {
                "area": "reviewer_authorization",
                "current_state": "partial_export_control_implemented",
                "evidence": "ops/prospective_export.py requires Ed25519-signed export authorization and an independent reviewer registry for approved_active workspaces; the authorization is bound to study, workspace, storage/retention configuration, activation-chain head and authority-registry snapshot",
                "gaps": ["no real reviewer ownership", "no key custody/rotation procedure", "no reviewer conflict-of-interest process"],
            },
            {
                "area": "data_minimization",
                "current_state": "partial_synthetic_control_implemented",
                "evidence": "canonical export excludes withdrawn rows and performs fail-closed direct-identifier plus heuristic small-cell scans before writing exports; active separated-storage exports reuse keyed HMAC reference commitments rather than unsalted hashes of local identifiers",
                "gaps": ["payload fields remain free-form", "no approved field-level minimization taxonomy", "small-cell scan is heuristic and does not measure quasi-identifier combination risk", "reviewer payload minimization is enforced only for the separated-storage schema"],
            },
            {
                "area": "secure_storage",
                "current_state": "partial_synthetic_security_boundary_implemented",
                "evidence": "ops/prospective_secure_store.py separates encrypted erasable payloads from non-identifying ledger commitments; random per-payload AES-256-GCM content keys are wrapped by an externally supplied master key and stored separately from ciphertext",
                "gaps": ["no production KMS/HSM or key-custody approval", "no key rotation/retirement procedure", "no hardened server/storage location", "filesystem deletion is best effort and does not erase backups/copies"],
            },
            {
                "area": "access_control",
                "current_state": "not_ready",
                "evidence": "payload files receive best-effort owner-only local permissions; activation and export authorization are signed, but there is no enforced multi-user RBAC boundary or operational protection of local trust anchors",
                "gaps": ["no role-based access control", "no operator/reviewer separation enforcement", "no access logging beyond event ledger", "OS/filesystem ACL configuration must be independently verified"],
            },
            {
                "area": "encryption_requirements",
                "current_state": "partial_design_and_synthetic_validation",
                "evidence": "separated-storage synthetic tests verify ciphertext commitments, wrong-key failure, tamper detection and master-key non-storage in the workspace",
                "gaps": ["approved threat model", "operational key custody/rotation", "transport encryption", "backup encryption", "independent cryptographic review"],
            },
            {
                "area": "data_retention",
                "current_state": "partial_schema_control_only",
                "evidence": "approved_active workspaces now require explicit retention-policy fields before activation readiness can evaluate true",
                "gaps": ["approved retention periods", "review cadence", "legally required-retention analysis", "backup expiry", "independent retention review"],
            },
            {
                "area": "participant_withdrawal",
                "current_state": "partial_synthetic_cryptographic_erasure_implemented",
                "evidence": "withdrawal execution deletes wrapped content keys and ciphertext files, writes non-identifying deletion certificates, leaves only commitments and makes existing exports stale/unusable",
                "gaps": ["physical deletion is not guaranteed", "exports/backups/derived datasets/model artifacts require external propagation", "no participant-facing deadline/confirmation procedure", "no independent verification"],
            },
            {
                "area": "incident_response",
                "current_state": "partial_local_quarantine_only",
                "evidence": "workspace quarantine blocks exports until a referenced recovery review is recorded in local state",
                "gaps": ["breach detection", "containment authority", "participant/custodian notification", "artifact quarantine outside the local workspace", "post-incident independent review", "state-file tamper resistance"],
            },
            {
                "area": "outcome_verification",
                "current_state": "partial_schema_only",
                "evidence": "outcome events can carry provenance references and independent review status",
                "gaps": ["no verifier protocol", "no source hierarchy", "no discrepancy resolution"],
            },
        ],
        "hash_chained_ledger_privacy_assessment": {
            "what_hash_chaining_can_establish": [
                "tamper evidence for the local event sequence when verification is performed",
                "ordering and replay detection for committed event hashes",
                "non-identifying integrity commitments if payloads are properly separated",
            ],
            "what_hash_chaining_does_not_establish": [
                "authenticity of the original facts",
                "confidentiality",
                "lawful basis or regulatory compliance",
                "correct reviewer identity or authorization by itself",
                "secure deletion",
            ],
            "deletion_obligation_assessment": (
                "An immutable hash-chained ledger is not compatible with storing erasable personal data directly as payload. "
                "The software-validation backend now implements a separated mode in which encrypted participant-bearing payloads and their wrapped keys "
                "are erasable while the ledger stores only random payload references, ciphertext commitments and keyed pseudonymous identifiers. "
                "This is a mitigation, not proof of compliance: filesystem deletion is best effort, backups/derived artifacts are outside the local ledger, "
                "and independent privacy/security review is required before real collection."
            ),
            "implemented_in_software_validation": [
                "participant-bearing plaintext is separated from the commitment ledger in separated-storage mode",
                "payloads are encrypted at rest with random AES-256-GCM content keys wrapped by an external master key",
                "ledger references use keyed HMAC pseudonymous identifiers rather than raw participant/venture/decision identifiers",
                "active secure exports reuse those keyed references rather than unsalted hashes of local identifiers",
                "activation approvals are Ed25519-signed, strictly Boolean, timezone-aware and bound to the exact workspace/storage/retention/chain configuration",
                "export authorization is signed by an active export authority and bound to the activation chain and workspace security configuration",
                "export staleness includes protocol, activation trust-anchor and secure payload/key/certificate control-plane changes",
                "independent review payloads are signed, target-hash-bound and rejected when they predate the reviewed event",
                "withdrawal execution removes wrapped keys and ciphertext files and writes non-identifying deletion certificates",
                "export performs direct-identifier and heuristic small-cell scans before writing rows",
            ],
            "required_before_real_participants": [
                "independent privacy/security review of the separated design and implementation",
                "approved external KMS/HSM key custody with key separation, rotation and retirement procedures",
                "operational protection of trust anchors and registry snapshots against replacement or rewriting",
                "enforced role-based access control, access logging and verified OS/filesystem ACLs",
                "approved deletion propagation to exports, backups, derived datasets and model artifacts",
                "direct-identifier scanner precision/recall evaluation and expert small-cell/disclosure review",
                "approved transport encryption, backup encryption and incident-response plan",
            ],
        },
        "statistical_adequacy_assessment": {
            "minimum_gate_is_not_statistical_proof": True,
            "illustrative_balanced_case": {
                "total_decisions": 500,
                "ventures": 20,
                "assumed_decisions_per_venture": 25,
                "effective_independent_decisions_by_intraventure_correlation": balanced,
                "formula": "n_eff = N / (1 + (N/K - 1) * rho), before additional losses for repeated outcomes, autocorrelation, missingness and censoring",
                "warning": "these are illustrative values, not measured correlations",
            },
            "additional_variance_reductions": [
                "repeated outcomes for the same decision/venture",
                "temporal autocorrelation across waves",
                "selection and survivorship bias",
                "missing or delayed outcomes",
                "heterogeneous venture quality and context",
                "multiple comparisons across architectures/endpoints",
            ],
            "objective_assessments": [
                {
                    "objective": "LP01 observational representation",
                    "assessment": "potentially useful for low-dimensional representation diagnostics if license-cleared, but adequacy depends on feature dimensionality and missingness; the minimum gate is irrelevant because decision labels are not required",
                },
                {
                    "objective": "LP02 probabilistic world model",
                    "assessment": "500/20 may support simple structured low-parameter models but is unlikely to establish complex neural dynamics without strong priors or external data",
                },
                {
                    "objective": "LP03 temporal forecasting",
                    "assessment": "may support narrow horizon/simple outcome forecasting after clustering corrections; complex sequence models are likely underpowered",
                },
                {
                    "objective": "LP04 causal inference",
                    "assessment": "500 observational decisions do not establish causal adequacy; identification design and treatment variation matter more than count",
                },
                {
                    "objective": "LP05 decision intelligence",
                    "assessment": "the frozen minimum is a governance floor, not proof of training adequacy; effective sample may be far below 500 after clustering and missingness",
                },
                {
                    "objective": "LP06 autonomous policy learning",
                    "assessment": "not adequate by itself; requires causal validation, safety constraints and substantially stronger evidence",
                },
                {
                    "objective": "LP07 continual learning",
                    "assessment": "cannot be established from one static minimum corpus; requires longitudinal update streams and forgetting/calibration batteries",
                },
                {
                    "objective": "LP08 economic coordination",
                    "assessment": "not adequate; requires multi-entity interaction evidence not represented by the minimum decision count",
                },
            ],
            "required_prospective_design_measurements": [
                "pilot-estimated intraventure correlation",
                "outcome missingness/censoring rates",
                "decision-type distribution and treatment variation",
                "venture heterogeneity and clustering structure",
                "power/precision analysis for the exact endpoint before collection scale-up",
            ],
        },
        "activation_decision": "do_not_activate_collection_or_recruitment_before_all_security_ethics_methodology_gaps_are_resolved",
    })
    return doc


def all_packages(commit: str = BASELINE_COMMIT) -> dict[str, dict]:
    return {
        str(ACCESS_OUT): access_action_package(commit),
        str(AMENDMENT_OUT): amendment_review_package(commit),
        str(FEASIBILITY_OUT): feasibility_package(commit),
        str(CONTRACTS_OUT): experiment_contracts(commit),
        str(READINESS_OUT): readiness_package(commit),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--commit", default=BASELINE_COMMIT)
    args = ap.parse_args(argv)
    outputs = {}
    for path, payload in all_packages(args.commit).items():
        outputs[path] = atomic_write_json(path, payload)
    print(json.dumps(outputs, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
