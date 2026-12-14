"""Executable checks for activation-critical review artifacts."""
import hashlib
import json
from pathlib import Path

from scripts.build_activation_review_packages import (
    ACCESS_OUT,
    AMENDMENT_OUT,
    CONTRACTS_OUT,
    FEASIBILITY_OUT,
    READINESS_OUT,
    all_packages,
)
from scripts.build_external_dependency_register import OUT as DEPENDENCY_OUT
from scripts.build_external_dependency_register import build_register


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def built_by_schema():
    return {payload["schema"]: payload for payload in all_packages().values()}


def test_committed_artifacts_match_reproducible_builder_payloads():
    built = built_by_schema()
    for path in (ACCESS_OUT, AMENDMENT_OUT, FEASIBILITY_OUT, CONTRACTS_OUT, READINESS_OUT):
        disk = load(path)
        assert disk == built[disk["schema"]]


def test_access_package_is_operator_ready_without_self_activation():
    pkg = load(ACCESS_OUT)
    assert pkg["status"] == "operator_gmail_transmissions_reconciled_substantive_permissions_pending"
    assert pkg["priority_order"][0] == "causee-qut-2012"
    assert len(pkg["sources"]) == 4
    for source in pkg["sources"]:
        assert source["exact_operator_action"]
        assert source["ready_to_send_message"]
        assert source["verified_contact_route"]["official_verification_url"].startswith("https://")
        assert source["permission_status"]["neural_training"].startswith("unresolved")
    assert pkg["not_performed"] == [
        "agent sent no communications",
        "agent created no accounts",
        "agent accepted no terms",
        "agent performed no restricted downloads",
        "no training authorized",
    ]
    reconciliation = pkg["transmission_reconciliation"]
    assert reconciliation["total_outgoing_messages"] == 10
    assert reconciliation["unique_intended_communications"] == 9
    assert reconciliation["causee_duplicate_transmissions"] == 1
    assert reconciliation["substantive_permission_responses_received"] == 0
    assert reconciliation["locally_archived_sent_copies"] == 0
    assert reconciliation["icpsr_acknowledgment"]["ticket"] == "USERS-34416"
    assert reconciliation["icpsr_acknowledgment"]["not_neural_training_permission"] is True


def test_amendment_review_preserves_decision_gate_and_requires_independence():
    pkg = load(AMENDMENT_OUT)
    assert pkg["status"] == "proposed_not_activated_not_self_authorized"
    assert pkg["frozen_gate_preservation"]["decisions_with_outcomes_required"] == 500
    assert pkg["frozen_gate_preservation"]["ventures_required"] == 20
    assert pkg["frozen_gate_preservation"]["unchanged"] is True
    capabilities = {row["capability"] for row in pkg["capability_distinctions"]}
    assert capabilities == {
        "observational_representation_learning",
        "probabilistic_economic_forecasting",
        "causal_economic_inference",
        "decision_intelligence",
        "autonomous_economic_policy_learning",
    }
    assert len(pkg["independent_review_checklist"]) == 10
    assert "not be the amendment author" in pkg["independence_requirement"]


def test_candidate_elimination_shortlists_at_most_two_and_preserves_simple_control():
    pkg = load(FEASIBILITY_OUT)
    assert len(pkg["candidates"]) == 5
    assert len(pkg["shortlisted_candidates"]) <= 2
    assert pkg["shortlisted_candidates"] == [
        "candidate_a_structured_probabilistic_world_model",
        "candidate_b_compact_recurrent_latent_world_model",
    ]
    assert all(row["not_superior_without_evidence"] is True for row in pkg["candidates"]
               if row["initial_screening_status"].startswith("shortlisted"))
    assert "persistence" in pkg["mandatory_control"]["required_controls"]
    for row in pkg["candidates"]:
        assert row["identifiable_learning_objective"]
        assert row["required_evidence_and_permissions"]
        assert row["tensor_dimensions"]
        assert row["state_representation"]
        assert row["reference_parameter_count"]
        assert row["computational_complexity"]
        assert row["cpu_inference_requirement"]
        assert row["cpu_training_requirement"]
        assert row["memory_and_storage_consumption"]
        assert row["strong_baselines_required"]
        assert row["falsifiable_hypothesis"]
        assert row["explicit_rejection_criteria"]
    by_id = {row["candidate_id"]: row for row in pkg["candidates"]}
    assert by_id["candidate_a_structured_probabilistic_world_model"]["reference_parameter_count"]["combined_reference_total_exact"] == 17980
    assert by_id["candidate_b_compact_recurrent_latent_world_model"]["reference_parameter_count"]["neural_total_exact"] == 94180
    assert by_id["candidate_c_neuro_symbolic_economic_intelligence"]["reference_parameter_count"]["neural_total_exact"] == 573121
    assert by_id["candidate_d_memory_augmented_economic_reasoning"]["reference_parameter_count"]["neural_total_exact"] == 400230
    assert by_id["candidate_e_hierarchical_world_decision_model"]["reference_parameter_count"]["minimum_diagnostic_neural_total_exact"] == 104239
    assert by_id["candidate_b_compact_recurrent_latent_world_model"]["archived_nonqualifying_synthetic_evidence"]["gru_pooled_cash_mae_mean_across_3_seeds_d3_p20"] == 0.06617
    assert by_id["candidate_a_structured_probabilistic_world_model"]["archived_nonqualifying_synthetic_evidence"]["structured_constructor_cash_mae_mean_across_3_seeds_d3_p20"] == 0.04656


def test_future_contracts_are_frozen_unexecuted_and_leakage_controlled():
    pkg = load(CONTRACTS_OUT)
    assert pkg["status"] == "contracts_frozen_for_review_no_training_authorized"
    assert len(pkg["contracts"]) == 2
    for contract in pkg["contracts"]:
        assert contract["status"] == "frozen_for_future_review_not_authorized_not_executed"
        assert contract["identifiability_assessment_required"] is True
        assert contract["independent_replication_required"] is True
        assert contract["partitions"]["entity_level"].startswith("zero venture")
        assert any("proper probabilistic" in m for m in contract["primary_metrics"])
        assert contract["termination_criteria"]


def test_readiness_review_does_not_overclaim_hash_chain_or_statistical_adequacy():
    pkg = load(READINESS_OUT)
    ledger = pkg["hash_chained_ledger_privacy_assessment"]
    assert "confidentiality" in ledger["what_hash_chaining_does_not_establish"]
    assert "secure deletion" in ledger["what_hash_chaining_does_not_establish"]
    assert any("separated from the commitment ledger" in item
               for item in ledger["implemented_in_software_validation"])
    assert any("independent privacy/security review" in item
               for item in ledger["required_before_real_participants"])
    stats = pkg["statistical_adequacy_assessment"]
    assert stats["minimum_gate_is_not_statistical_proof"] is True
    eff = stats["illustrative_balanced_case"]["effective_independent_decisions_by_intraventure_correlation"]
    assert eff["0.1"] == 147.1
    assert eff["0.2"] == 86.2
    assert eff["0.5"] == 38.5
    assert pkg["activation_decision"].startswith("do_not_activate")


def test_external_dependency_register_is_reproducible_and_preserves_blocked_activation():
    assert load(DEPENDENCY_OUT) == build_register()
    register = load(DEPENDENCY_OUT)
    summary = register["communications_summary"]
    assert summary["transmitted"] == 4
    assert summary["dataset_clarification_outgoing_messages"] == 4
    assert summary["dataset_clarification_intents_covered"] == 3
    assert summary["prepared_not_transmitted"] == 0
    assert summary["prepared_message_bodies_exactly_verified_transmitted"] == 0
    assert summary["prepared_worldbank_individual_messages_superseded_by_combined_request"] == 2
    assert summary["responses_received"] == 1
    assert summary["acknowledgments_received"] == 1
    assert summary["substantive_permission_responses_received"] == 0
    assert summary["reviewer_invitations_transmitted"] == 6
    assert summary["total_outgoing_messages"] == 10
    assert summary["unique_intended_communications"] == 9
    assert summary["duplicate_outgoing_messages"] == 1
    assert summary["locally_archived_sent_copies"] == 0
    assert summary["locally_archived_replies"] == 0
    psed = {row["dependency_id"]: row for row in register["dataset_dependencies"]}[
        "psed-icpsr-access-license"
    ]
    assert psed["acknowledgment"]["ticket"] == "USERS-34416"
    assert psed["acknowledgment"]["kind"] == "support_ticket_acknowledgment_only"
    assert psed["acknowledgment"]["not_neural_training_permission"] is True
    assert register["neural_activation_gates"]["all_required_gates_passed"] is False
    assert all(value is False for value in register["neural_activation_gates"].values())
    assert register["eligible_evidence_counts"] == {
        "verified_eligible_decisions": 0,
        "verified_eligible_ventures": 0,
    }
    text = Path(DEPENDENCY_OUT).read_text(encoding="utf-8")
    assert "@" not in text


def test_activation_cycle_report_hashes_current_artifacts_and_preserves_blocker_state():
    report = load("NEURAL_ARCHITECTURE_RESEARCH/RESEARCH_CYCLE_2026-12-12_NEURAL_ACTIVATION.json")
    assert report["program_qualification_status"] == "NO_QUALIFIED_ARCHITECTURE"
    assert report["frozen_gate"]["verified_eligible_decisions"] == 0
    assert report["frozen_gate"]["verified_eligible_ventures"] == 0
    assert report["activation_blocker_state"] == "BLOCKED_EXTERNAL_EVIDENCE_AND_AUTHORIZATION"
    assert report["governance_boundaries_preserved"]["neural_training_runs"] == 0
    frozen_paths = set()
    for item in report["artifact_hashes"]:
        path = Path(item["path"])
        frozen_paths.add(item["path"])
        assert path.exists(), item["path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]
        assert path.stat().st_size == item["bytes"]
    living_paths = set()
    for item in report["living_artifact_hashes"]:
        path = Path(item["path"])
        living_paths.add(item["path"])
        assert path.exists(), item["path"]
        assert len(item["sha256"]) == 64
        assert item["bytes"] > 0
        assert item["state"].endswith("as_of_generated_at")
    assert not frozen_paths & living_paths
    assert len(frozen_paths | living_paths) == 28
    assert report["hash_semantics"] == {
        "artifact_hashes": "byte_exact_current_frozen_artifacts",
        "living_artifact_hashes": "as_of_generated_at_snapshot_mutable_thereafter",
    }
