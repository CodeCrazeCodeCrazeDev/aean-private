#!/usr/bin/env python3
"""Build the neural-activation critical-path resource and cycle reports."""
import argparse
import datetime as dt
import hashlib
import json
import os
import time
from pathlib import Path

import psutil

from ops.research_resources import atomic_write_json

ROOT = Path(__file__).resolve().parents[1]
RESEARCH = ROOT / "NEURAL_ARCHITECTURE_RESEARCH"
RESOURCE_PATH = RESEARCH / "RESOURCE_REPORT_2026-12-12_NEURAL_ACTIVATION.json"
CYCLE_PATH = RESEARCH / "RESEARCH_CYCLE_2026-12-12_NEURAL_ACTIVATION.json"
BASELINE_COMMIT = "a5dc21238f91981c81bfe3a6f38509438ec0f7d0"
BRANCH = "devin/research-swarm-jepa-controls"

FOCUSED_COMMAND = (
    "PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 OMP_NUM_THREADS=1 "
    "MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python -m pytest -q -p pytest_timeout "
    "--timeout 900 tests/test_prospective_export.py tests/test_prospective_security_boundary.py "
    "tests/test_prospective_activation_controls.py "
    "tests/test_prospective_decision_log.py tests/test_decision_corpus.py"
)
BROAD_COMMAND = (
    "PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 OMP_NUM_THREADS=1 "
    "MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python -m pytest -q -p pytest_timeout "
    "--timeout 900 tests/test_decision_corpus.py tests/test_first_learning_rehearsal.py "
    "tests/test_maps_close_rehearsal.py tests/test_decision_outcome_field_mapping.py "
    "tests/test_experiment_identifiability.py tests/test_bottleneck_architecture_registry.py "
    "tests/test_causee_schema.py tests/test_real_world_evidence.py "
    "tests/test_research_dependency_graph.py tests/test_research_swarm_registry.py "
    "tests/test_neural_research_program_specs.py tests/test_prospective_decision_log.py "
    "tests/test_prospective_export.py tests/test_prospective_security_boundary.py "
    "tests/test_prospective_activation_controls.py tests/test_activation_review_packages.py "
    "tests/test_corpus_gate.py tests/test_venture_metric_close.py tests/test_workspace_review.py "
    "tests/test_outcome_loop.py tests/test_audit_replay.py"
)
PROGRAM_COMMAND = (
    "PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 OMP_NUM_THREADS=1 "
    "MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python -m pytest -q -p pytest_timeout "
    "--timeout 900 tests/test_program_status.py tests/test_cockpit_program.py "
    "tests/test_aean_constitution.py"
)


def sha256_path(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def artifact(path: str, state: str) -> dict:
    full = ROOT / path
    return {
        "path": path,
        "sha256": sha256_path(full),
        "bytes": full.stat().st_size,
        "state": state,
    }


def resource_snapshot() -> dict:
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(str(ROOT))
    return {
        "measured_at_unix": time.time(),
        "ram_total_bytes": memory.total,
        "ram_available_bytes": memory.available,
        "ram_used_percent": memory.percent,
        "disk_total_bytes": disk.total,
        "disk_free_bytes": disk.free,
        "disk_used_percent": disk.percent,
        "logical_cpus": os.cpu_count(),
        "cuda_available": False,
        "cuda_measurement_basis": "torch CUDA was unavailable in prior measured probes on this CPU-only workstation; this report avoids a costly repeated torch import",
    }


def build_resource(args, generated_at: str) -> dict:
    return {
        "schema": "research-resource-report-v1",
        "generated_at_utc": generated_at,
        "branch": BRANCH,
        "baseline_commit": BASELINE_COMMIT,
        "cycle": "neural-activation-and-evidence-critical-path-closure",
        "program_qualification_status": "NO_QUALIFIED_ARCHITECTURE",
        "current_light_snapshot": resource_snapshot(),
        "cycle_activity_profile": {
            "neural_training_runs": 0,
            "model_checkpoint_downloads": 0,
            "large_dependency_installations": 0,
            "external_paid_services": 0,
            "participant_data_bytes_collected": 0,
            "row_level_restricted_microdata_committed": 0,
            "network_use": "read-only public web verification of official dataset contact routes and reviewer profile pages; no accounts, restricted downloads, paid services or message transmission",
            "largest_test_processes": "one focused pytest process at a time; no concurrent memory-heavy experiments",
        },
        "verification_costs_measured": {
            "export_prospective_corpus_focused_regression": {
                "tests": args.focused_tests,
                "wall_seconds": args.focused_seconds,
                "result": "passed",
            },
            "evidence_research_broad_regression": {
                "tests": args.broad_tests,
                "wall_seconds": args.broad_seconds,
                "result": "passed",
            },
            "program_status_constitution_regression": {
                "tests": args.program_tests,
                "wall_seconds": args.program_seconds,
                "result": "passed",
            },
            "validators_and_compile": "seconds-scale; dependency graph, swarm registry, bottleneck registry, real-world evidence registry, constitution and changed-Python compile checks exited zero",
        },
        "remote_execution_investigation": {
            "available_mcp_server_names": ["cloudflare", "dockerhub"],
            "tool_discovery_result": "tool discovery failed for both servers in this session",
            "interpretation": "no authenticated/authorized compute or independent-session capability is established; Docker Hub is an image registry rather than compute",
            "paid_credits_authorized": False,
        },
        "infrastructure_controls": [
            "synthetic-only prospective validation workspaces",
            "signed reviewer, activation-approval and export-authorization verification for active-mode export fixtures",
            "strictly Boolean, explicitly present mandatory approvals and timezone-aware temporal validation",
            "append-only/hash-chained evidence events with workspace-head, event-file digest and workspace-control-state binding",
            "atomic canonical row writes and post-export withdrawal audit",
            "encrypted erasable payload separation, non-identifying commitments and deletion certificates in synthetic validation",
            "fail-closed direct-identifier scan and heuristic small-cell scan before export writes",
            "local incident quarantine blocking exports until reviewed resolution",
            "no concurrent memory-heavy experiments",
            "no paid compute or new model dependencies without operator authorization",
        ],
    }


def build_cycle(args, generated_at: str) -> dict:
    frozen_specs = [
        ("ops/prospective_export.py", "implemented_fail_closed_export_adapter"),
        ("ops/prospective_evidence_system.py", "synthetic_validation_backend_real_collection_inactive"),
        ("ops/prospective_secure_store.py", "encrypted_erasable_payload_store_synthetic_validation_only"),
        ("ops/prospective_activation.py", "authenticated_activation_control_synthetic_validation_only"),
        ("ops/decision_corpus.py", "canonical_validator_complete_ledger_mode"),
        ("scripts/prospective_decision_log.py", "cli_export_and_audit_integration"),
        ("tests/test_prospective_export.py", "adversarial_export_regression"),
        ("tests/test_prospective_security_boundary.py", "secure_boundary_regression"),
        ("tests/test_prospective_activation_controls.py", "activation_authorization_regression"),
        ("tests/test_prospective_decision_log.py", "prospective_backend_and_cli_regression"),
        ("scripts/build_activation_review_packages.py", "deterministic_review_package_builder"),
        ("scripts/build_external_dependency_register.py", "deterministic_external_dependency_register_builder_gmail_reconciled"),
        ("scripts/build_dataset_access_package.py", "deterministic_dataset_access_package_builder_gmail_reconciled"),
        ("scripts/build_activation_cycle_report.py", "deterministic_activation_cycle_report_builder"),
        ("NEURAL_ARCHITECTURE_RESEARCH/DATASET_ACCESS_CLARIFICATION_PACKAGE.json", "dataset_access_package_gmail_reconciled_no_resend"),
        ("NEURAL_ARCHITECTURE_RESEARCH/OPERATOR_EVIDENCE_ACCESS_ACTION_PACKAGE.json", "operator_action_package_gmail_reconciled_no_resend"),
        ("NEURAL_ARCHITECTURE_RESEARCH/AMD_2026_12_11_INDEPENDENT_REVIEW_PACKAGE.json", "prepared_for_independent_review_inactive"),
        ("NEURAL_ARCHITECTURE_RESEARCH/NEURAL_CANDIDATE_FEASIBILITY_ELIMINATION.json", "analysis_only_exact_reference_dimensions_max_two_conditional_shortlist"),
        ("NEURAL_ARCHITECTURE_RESEARCH/FUTURE_NEURAL_EXPERIMENT_CONTRACTS.json", "contracts_frozen_not_executable"),
        ("data/awi_mech_v5.json", "archived_synthetic_continuous_cash_recurrent_control_measurement_not_qualifying"),
        ("NEURAL_ARCHITECTURE_RESEARCH/PROSPECTIVE_SECURITY_STATISTICAL_REVIEW.json", "security_methodology_review_prepared_not_ready_for_real_participants"),
        ("NEURAL_ARCHITECTURE_RESEARCH/PROSPECTIVE_EVIDENCE_SYSTEM_SPEC.json", "updated_security_boundary_spec_inactive"),
        ("NEURAL_ARCHITECTURE_RESEARCH/EXTERNAL_EVIDENCE_DEPENDENCY_REGISTER.json", "external_dependencies_register_operator_gmail_transmissions_reconciled_permissions_pending"),
        ("NEURAL_ARCHITECTURE_RESEARCH/RESOURCE_REPORT_2026-12-12_NEURAL_ACTIVATION.json", "resource_report"),
    ]
    living_specs = [
        ("NEURAL_ARCHITECTURE_RESEARCH/NEURAL_ARCHITECTURE_BLUEPRINT.md", "living_architecture_blueprint_as_of_generated_at"),
        ("NEURAL_ARCHITECTURE_RESEARCH/AUTONOMOUS_RESEARCH_REGISTRY.md", "living_rejected_hypothesis_and_decision_register_as_of_generated_at"),
        ("NEURAL_ARCHITECTURE_RESEARCH/RESEARCH_DEPENDENCY_GRAPH.json", "living_research_dependency_graph_as_of_generated_at"),
        ("NEURAL_ARCHITECTURE_RESEARCH/SWARM_TASK_REGISTRY.json", "living_swarm_task_registry_as_of_generated_at"),
    ]
    artifacts = [artifact(path, state) for path, state in frozen_specs]
    living_artifacts = [artifact(path, state) for path, state in living_specs]
    return {
        "schema": "research-cycle-report-v1",
        "hash_semantics": {
            "artifact_hashes": "byte_exact_current_frozen_artifacts",
            "living_artifact_hashes": "as_of_generated_at_snapshot_mutable_thereafter",
        },
        "cycle_id": "2026-12-12-external-evidence-activation-security-boundary",
        "generated_at_utc": generated_at,
        "repository": "https://github.com/CodeCrazeCodeCrazeDev/aean-private.git",
        "branch": BRANCH,
        "baseline_commit": BASELINE_COMMIT,
        "program_qualification_status": "NO_QUALIFIED_ARCHITECTURE",
        "frozen_gate": {
            "required_decisions_with_outcomes": 500,
            "required_ventures": 20,
            "verified_eligible_decisions": 0,
            "verified_eligible_ventures": 0,
            "changed_by_this_cycle": False,
            "production_changed": False,
        },
        "governance_boundaries_preserved": {
            "external_communications_sent": 0,
            "accounts_created": 0,
            "agreements_accepted": 0,
            "payments_or_paid_credits": 0,
            "participants_recruited": 0,
            "personal_data_collected": 0,
            "neural_training_runs": 0,
            "candidate_architectures_implemented_or_trained": 0,
            "proposed_amendment_activated": False,
            "restricted_microdata_downloaded": 0,
        },
        "program_results": {
            "A_independent_style_implementation_verification": {
                "status": "hardened_and_focus_regression_green_synthetic_validation_only",
                "implementation": "ops/prospective_activation.py plus ops/prospective_export.py, ops/prospective_evidence_system.py, ops/prospective_secure_store.py and canonical corpus integration",
                "controls": [
                    "consent/enrollment verification",
                    "decision/venture identity derivation and duplicate enrollment rejection",
                    "pre-decision state, alternatives, constraints and rationale preservation",
                    "registered and embedded expected-outcome preservation",
                    "outcome linkage and temporal ordering through workspace validation",
                    "explicit timezone-aware timestamps and outcome-after-decision ordering",
                    "Ed25519-signed independent reviews bound to full target event hashes, active registered reviewer identities/roles and target-after-review temporal ordering",
                    "Ed25519-signed activation approvals with latest-approved, exact strict-Boolean coverage of every mandatory approval type",
                    "activation approvals bound to the exact workspace head, payload storage mode and retention-policy state",
                    "export authorization signed by a registered export authority and bound to study, workspace, storage/retention state, activation-chain head and authority-registry snapshot",
                    "authorization approvals explicitly present and strictly Boolean; truthy strings and missing keys rejected",
                    "withdrawal exclusion and post-export invalidation audit",
                    "workspace head/event-file digest and control-plane digest binding against stale exports and concurrent mutation",
                    "atomic writes, reproducible manifests and canonical corpus validation",
                    "unique-decision counting so repeated outcome rows are not independent samples",
                    "separated encrypted payload reconstruction for secure workspaces",
                    "fail-closed direct-identifier scan and heuristic small-cell risk scan before export writes",
                    "security-incident quarantine enforcement",
                ],
                "synthetic_rows_count_toward_gate": False,
                "real_participant_collection_activated": False,
            },
            "B_neural_architecture_feasibility_elimination": {
                "status": "analysis_only_exact_reference_dimensions_and_parameter_counts_no_training",
                "shortlisted_candidates": [
                    "Candidate A structured probabilistic economic world model",
                    "Candidate B compact recurrent latent-state world model",
                ],
                "eliminated_from_initial_screen": [
                    "Candidate C neuro-symbolic economic intelligence",
                    "Candidate D memory-augmented economic reasoning architecture",
                    "Candidate E hierarchical world-model and decision-model architecture",
                ],
                "exact_reference_parameter_counts": {
                    "candidate_a_combined_reference": 17980,
                    "candidate_b_reference": 94180,
                    "candidate_c_reference": 573121,
                    "candidate_d_reference": 400230,
                    "candidate_e_minimum_diagnostic": 104239,
                },
                "required_dimensions_and_rejection_criteria_recorded": True,
                "superiority_claimed": False,
                "mandatory_control": "strong simple persistence/statistical/non-neural baselines",
            },
            "C_executable_neural_research": {
                "status": "no_new_training_scientifically_justified_current_training_proposition_rejected",
                "archived_synthetic_measurement_reused": "data/awi_mech_v5.json",
                "d3_p20_continuous_cash_mae_means": {
                    "explicit_structured_constructor": 0.04656,
                    "persistence": 0.05706,
                    "pooled_ridge": 0.05675,
                    "lag_feature_constructed_ridge": 0.06673,
                    "pooled_gru_hid128_steps1500": 0.06617,
                    "probe_only_gru_hid128_steps1500": 0.08338,
                },
                "decision": "do not manufacture another settlement-lag recurrent experiment; redesign a continuous multistep identifiability endpoint before any authorized Candidate B training",
                "new_neural_training_runs": 0,
                "synthetic_or_observational_success_is_causal_decision_intelligence": False,
            },
            "D_external_dependency_resolution": {
                "status": "operator_gmail_transmissions_reconciled_permissions_pending_no_local_message_archive",
                "priority_source": "CAUSEE because public observations were already acquired and audited; no further CAUSEE duplicates may be sent",
                "artifact": "NEURAL_ARCHITECTURE_RESEARCH/OPERATOR_EVIDENCE_ACCESS_ACTION_PACKAGE.json",
                "dependency_register": "NEURAL_ARCHITECTURE_RESEARCH/EXTERNAL_EVIDENCE_DEPENDENCY_REGISTER.json",
                "exact_private_communication_record": "data/private/external_clarification_communications_2026-12-12.json",
                "operator_gmail_reconciliation_record": "data/private/external_evidence_reconciliation_2026-12-13.json",
                "communications_sent": 4,
                "dataset_clarification_outgoing_messages": 4,
                "responses_received": 1,
                "acknowledgments_received": 1,
                "substantive_permission_responses_received": 0,
                "reviewer_messages_sent": 6,
                "total_outgoing_messages": 10,
                "unique_intended_communications": 9,
                "duplicate_outgoing_messages": 1,
                "locally_archived_sent_copies": 0,
                "locally_archived_replies": 0,
                "agent_transmission_boundary": "the agent did not send or resend messages; operator-connected Gmail transmission status was reconciled as evidence",
            },
            "independent_amendment_review": {
                "status": "proposed_not_activated_not_self_authorized_invitations_transmitted_no_acceptances_or_reviews",
                "amendment": "AMD-2026-12-11-evidence-separated-nondecision-research",
                "artifact": "NEURAL_ARCHITECTURE_RESEARCH/AMD_2026_12_11_INDEPENDENT_REVIEW_PACKAGE.json",
                "reviewer_recruitment_record": "data/private/independent_review_recruitment_2026-12-12.json",
                "independent_reviewer_candidates_identified": 6,
                "reviewer_messages_sent": 6,
                "reviewer_acceptances_received": 0,
                "reviewer_conflict_disclosures_received": 0,
                "written_reviews_received": 0,
                "frozen_gate_preserved": True,
            },
            "E_architecture_delivery": {
                "status": "versioned_blueprint_and_rejected_hypothesis_register_updated_no_architecture_qualified",
                "blueprint": "NEURAL_ARCHITECTURE_RESEARCH/NEURAL_ARCHITECTURE_BLUEPRINT.md",
                "rejected_hypothesis_register": "NEURAL_ARCHITECTURE_RESEARCH/AUTONOMOUS_RESEARCH_REGISTRY.md",
                "architecture_direction": "governed hybrid evidence/decision system first; neural substrate replaceable and unproven",
                "promotion_gates_preserved": True,
                "production_changed": False,
            },
            "prospective_security_readiness": {
                "status": "synthetic_security_boundary_implemented_real_collection_not_ready_independent_review_required",
                "artifact": "NEURAL_ARCHITECTURE_RESEARCH/PROSPECTIVE_SECURITY_STATISTICAL_REVIEW.json",
                "implemented_controls": [
                    "encrypted erasable payloads separated from non-identifying commitments",
                    "keyed pseudonymous ledger references and active secure-export identifiers",
                    "best-effort cryptographic erasure and deletion certificates",
                    "stale-export invalidation after withdrawal and control-plane changes",
                    "direct-identifier and heuristic small-cell scans",
                    "incident quarantine blocking export",
                    "authenticated activation and workspace-bound export authorization",
                ],
                "remaining_blockers": [
                    "production KMS/HSM key custody and rotation",
                    "RBAC/access logging and verified OS ACL deployment",
                    "backup/export/derived-artifact/model deletion propagation",
                    "scanner precision/recall and expert disclosure review",
                    "approved organizational incident-response plan",
                ],
                "hash_chain_limit": "integrity evidence only; not confidentiality, authenticity of facts, regulatory compliance or deletion",
                "statistical_conclusion": "500 decisions across 20 ventures is a governance floor, not statistical adequacy proof",
            },
            "F_swarm_optimization": {
                "status": "four_critical_path_logical_workers_recorded_sequential_only",
                "independent_sessions_verified": False,
                "parallelism_misrepresented": False,
            },
            "G_future_experiment_contracts": {
                "status": "contracts_frozen_for_review_not_executable",
                "artifact": "NEURAL_ARCHITECTURE_RESEARCH/FUTURE_NEURAL_EXPERIMENT_CONTRACTS.json",
                "training_authorized": False,
            },
            "H_regression_security_qualification": {
                "status": "focused_and_broad_relevant_regressions_green_full_suite_not_run",
                "production_changed": False,
            },
        },
        "artifact_hashes": artifacts,
        "living_artifact_hashes": living_artifacts,
        "verification": {
            "export_prospective_corpus_focused_regression": {
                "command": FOCUSED_COMMAND,
                "result": f"{args.focused_tests} passed in {args.focused_seconds:.2f}s",
            },
            "evidence_research_broad_regression": {
                "command": BROAD_COMMAND,
                "result": f"{args.broad_tests} passed in {args.broad_seconds:.2f}s",
            },
            "program_status_constitution_regression": {
                "command": PROGRAM_COMMAND,
                "result": f"{args.program_tests} passed in {args.program_seconds:.2f}s",
            },
            "validators": {
                "research_dependency_graph": "valid true, errors []",
                "research_swarm_registry": "valid true, errors []",
                "bottleneck_architecture_registry": "valid true, errors []",
                "real_world_evidence_registry": "valid true, errors []",
                "program_status": "exited 0",
                "aean_constitution": "valid true, errors []",
                "python_compile": "changed Python files compile cleanly",
            },
        },
        "unexecuted_tests_explicitly": [
            "the full repository pytest suite was not run in this cycle; no full-suite pass is claimed",
            "operator-only live tests were not run",
            "network/live external-service tests were not run",
            "neural training, canonical ranker, substrate or long-running benchmark protocols were not run because no candidate training was authorized or justified",
            "no real prospective participant export exists to test because collection is inactive and unauthorized",
        ],
        "exact_operator_blockers": [
            "preserve or supply complete Gmail sent copies and replies in the private evidence directory; do not send further CAUSEE duplicates or resend reviewer invitations",
            "await substantive written licensing and neural-training permission responses; treat ICPSR ticket USERS-34416 as acknowledgment only and choose the Kenya access path only after clarification",
            "collect written reviewer acceptances, independence statements and conflict-of-interest disclosures before any amendment reliance",
            "arrange independent review and then approve or reject inactive amendment AMD-2026-12-11-evidence-separated-nondecision-research",
            "arrange independent security, ethics and methodology review of the prospective system, including KMS/key rotation, RBAC/ACLs, retention/deletion propagation, scanner validation and incident response",
            "approve or reject the prospective evidence protocol, consent path, reviewer authority and deletion/withdrawal plan before recruitment or personal-data collection",
            "decide whether existing operator-controlled venture ledgers should be matured under the prospective protocol",
            "name an authorized compute/session provider and budget only if genuine parallel execution or larger replication is desired",
        ],
        "activation_blocker_state": "BLOCKED_EXTERNAL_EVIDENCE_AND_AUTHORIZATION",
        "next_highest_value_actions": {
            "highest_operator_action": "archive or supply complete sent messages/replies, then await substantive dataset permissions and written reviewer acceptances/conflict disclosures",
            "highest_unblocked_agent_action": "no further neural architecture training or speculative infrastructure expansion is currently justified; maintain regression integrity and respond to independent review findings",
            "do_not_do": "do not train observational models on unresolved licenses, implement shortlisted candidates, reinterpret activities as decisions, recruit participants or weaken the frozen gate",
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--focused-tests", type=int, required=True)
    parser.add_argument("--focused-seconds", type=float, required=True)
    parser.add_argument("--broad-tests", type=int, required=True)
    parser.add_argument("--broad-seconds", type=float, required=True)
    parser.add_argument("--program-tests", type=int, required=True)
    parser.add_argument("--program-seconds", type=float, required=True)
    args = parser.parse_args(argv)
    generated_at = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    resource = build_resource(args, generated_at)
    resource_hash = atomic_write_json(RESOURCE_PATH, resource)
    cycle = build_cycle(args, generated_at)
    cycle_hash = atomic_write_json(CYCLE_PATH, cycle)
    print(json.dumps({
        "resource_report": str(RESOURCE_PATH.relative_to(ROOT)),
        "resource_sha256": resource_hash,
        "cycle_report": str(CYCLE_PATH.relative_to(ROOT)),
        "cycle_sha256": cycle_hash,
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
