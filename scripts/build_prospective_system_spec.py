"""Build the implementation-ready prospective evidence system specification."""
from __future__ import annotations

import argparse
import json
import sys

from ops.research_resources import atomic_write_json

OUT = "NEURAL_ARCHITECTURE_RESEARCH/PROSPECTIVE_EVIDENCE_SYSTEM_SPEC.json"


def spec(commit: str) -> dict:
    return {
        "schema": "prospective-evidence-system-spec-v1",
        "generated_at_utc": "2026-12-11T21:50:00Z",
        "baseline_commit": commit,
        "program_qualification_status": "NO_QUALIFIED_ARCHITECTURE",
        "activation_state": {
            "activated": False,
            "participant_recruitment": False,
            "personal_data_collection": False,
            "external_contact": False,
            "required_before_activation": [
                "operator protocol approval",
                "ethics/privacy review",
                "independent schema review",
                "independent qualification-review procedure",
                "secure storage and deletion approvals",
            ],
        },
        "implemented_components": {
            "backend": "ops/prospective_evidence_system.py",
            "cli": "scripts/prospective_decision_log.py",
            "commands": [
                "template",
                "validate-draft",
                "init-validation-workspace",
                "append-validation-event",
                "validate-workspace",
            ],
            "software_validation_mode": "synthetic_fixture events only; real_participant events are refused without complete activation approvals",
            "hash_chain": "sequence/previous_hash/event_id/event_hash chaining detects accidental edits in local JSONL evidence workspaces",
        },
        "event_interface": {
            "consent_recorded": {
                "purpose": "link a consent artifact to a pseudonymous participant alias without storing direct identity",
                "required_payload": ["consent_id", "participant_alias", "status", "document_ref", "recorded_at"],
            },
            "venture_enrolled": {
                "purpose": "register an eligible venture under an approved consent record",
                "required_payload": ["venture_id", "consent_id", "eligibility_check", "enrolled_at"],
            },
            "decision_registered": {
                "purpose": "register the pre-outcome decision state before outcome observation",
                "required_payload": ["venture_id", "decision_id", "decision_timestamp", "actor", "pre_decision_state", "action"],
                "supported_optional_payload": ["alternatives", "constraints", "rationale", "expected_outcomes", "attachments"],
                "non_fabrication_rule": "missing alternatives, constraints, motivations and exact timestamps stay missing; they are never inferred",
            },
            "expected_outcome_registered": {
                "purpose": "preregister metrics, expected values, units and observation windows",
                "required_payload": ["venture_id", "decision_id", "metric", "expected_value", "horizon"],
            },
            "outcome_recorded": {
                "purpose": "record realized outcomes with measurement method and provenance after the decision",
                "required_payload": ["venture_id", "decision_id", "outcome_timestamp", "metrics", "measurement_method"],
            },
            "review_recorded": {
                "purpose": "record reviewer acceptance, rejection, pending state or required changes against an earlier event",
                "required_payload": ["target_event_id", "reviewer_id", "verdict", "reviewed_at"],
            },
            "withdrawal_requested": {
                "purpose": "record participant withdrawal scope without deleting audit facts that are legally required to retain",
                "required_payload": ["participant_alias", "requested_at", "scope"],
            },
            "withdrawal_executed": {
                "purpose": "record deletion/de-linking execution and propagation scope",
                "required_payload": ["participant_alias", "executed_at", "deletion_scope"],
            },
        },
        "workflow": [
            "approval artifacts exist before activation",
            "participant consent is recorded through the approved consent process",
            "venture eligibility is enrolled under pseudonymous identifiers",
            "decision is registered before outcome observation with state, action, alternatives and constraints where honestly available",
            "expected outcomes and observation windows are preregistered",
            "realized outcomes are attached after observation with measurement method and provenance",
            "data-quality validator checks schema, chronology, references, duplication and leakage",
            "independent reviewer records verdicts",
            "accepted rows may be exported to the canonical decision-outcome validator; pending/rejected rows never count",
            "withdrawal/deletion propagates according to law, consent and technical feasibility",
        ],
        "privacy_and_security_design": {
            "pseudonymous_ids": "keyed HMAC-SHA256 derivation helper; identity-linking secret must remain outside the repository",
            "direct_identifiers": "never stored in committed files or evidence workspace",
            "attachments": "content hashes and storage references only; restricted artifacts live outside git",
            "access_control": "operator-defined encryption/access control before activation",
            "audit": "append-only hash-chained local event log plus reviewer events",
            "withdrawal": "deletion/de-linking procedure recorded as its own auditable event",
            "model_erasure_limit": "if a model has trained on withdrawn rows, weight erasure is not claimed without evidence",
        },
        "data_quality_validation": [
            "event schema and required-field checks",
            "hash-chain integrity and duplicate detection",
            "venture/consent/decision reference checks",
            "outcome-after-decision temporal checks",
            "synthetic/real evidence-class separation",
            "canonical downstream validator checks source registry, licensing, privacy, independence, leakage, randomized-assignment separation and time splits",
        ],
        "integration_with_frozen_corpus": {
            "export_path": "approved reviewed events may be transformed into prospective-decision-record rows and validated by ops/decision_corpus.py validate_jsonl_stream",
            "synthetic_fixture_rule": "synthetic fixtures test software only and never count",
            "current_verified_eligible_counts": {"decisions": 0, "ventures": 0},
        },
        "operator_controlled_venture_assessment": {
            "legacy_local_scan_measured": {
                "ledgers_seen": 4,
                "ventures_with_decision_rows": 3,
                "decision_rows": 12,
                "decisions_with_outcomes": 4,
                "forward_window_outcomes": 2,
                "same_day_verification_outcomes": 2,
            },
            "interpretation": "existing operator-controlled records are the strongest prospective evidence path, but current rows have not completed canonical independent review and are far below scale; they do not change the verified zero count",
        },
        "statistical_adequacy_assessment": {
            "conclusion": "500 decisions across 20 ventures is a minimum governance gate, not proof of statistical adequacy",
            "clustering_formula": "for balanced m decisions per venture, approximate effective independent decisions are N / (1 + (m - 1) * rho), where rho is intra-venture correlation",
            "illustrative_balanced_case": {
                "assumptions": {"decisions": 500, "ventures": 20, "decisions_per_venture": 25},
                "effective_decisions_at_rho_0_10": 147.1,
                "effective_decisions_at_rho_0_20": 86.2,
                "effective_decisions_at_rho_0_50": 38.5,
                "label": "EST arithmetic illustration, not measured evidence",
            },
            "implications": [
                "high intra-venture correlation can reduce effective sample size drastically",
                "rare outcomes, many covariates, multi-arm comparisons, ablations and architecture comparisons can require far more than the minimum",
                "venture-level splitting is mandatory; random row splitting would overstate effective sample size",
                "a prospective power/precision analysis must be endpoint-specific and predeclared before qualification claims",
                "the first 500 rows should be treated as a qualification corpus candidate, not automatically as sufficient training data for a large neural model",
            ],
        },
        "implementation_gaps_before_real_use": [
            "operator-approved consent documents and ethics/privacy review",
            "secure restricted attachment store and identity-linkage key management",
            "reviewer identity/authority model",
            "export adapter from validated event stream to canonical decision-outcome rows",
            "retention/deletion schedule and backup propagation procedure",
            "participant-facing interface or operator-mediated data-entry workflow",
        ],
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--commit", default="2b39fea604a625e1e24b2ecba79fd97129a9239d")
    args = ap.parse_args(argv)
    digest = atomic_write_json(OUT, spec(args.commit))
    print(json.dumps({OUT: digest}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
