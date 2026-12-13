import json

from scripts.build_evidence_separated_architecture import build_architecture, build_matrix
from scripts.build_dataset_access_package import package as access_package
from scripts.build_neural_candidate_specs import specs as candidate_specs


def load(path):
    return json.loads(open(path, encoding="utf-8").read())


def test_evidence_separated_architecture_covers_eight_programs():
    artifact = load("NEURAL_ARCHITECTURE_RESEARCH/EVIDENCE_SEPARATED_ARCHITECTURE.json")
    assert artifact["program_qualification_status"] == "NO_QUALIFIED_ARCHITECTURE"
    assert artifact["frozen_gate"]["verified_eligible_decisions"] == 0
    programs = artifact["learning_programs"]
    assert len(programs) == 8
    ids = [p["program_id"] for p in programs]
    assert ids == [
        "LP01_observational_representation",
        "LP02_probabilistic_world_model",
        "LP03_temporal_forecasting",
        "LP04_causal_inference",
        "LP05_decision_intelligence",
        "LP06_autonomous_policy_learning",
        "LP07_continual_learning",
        "LP08_economic_coordination",
    ]
    for program in programs:
        for key in [
            "required_evidence", "permitted_training_objectives", "required_labels",
            "available_data_sources", "governance_restrictions",
            "identifiability_requirements", "competitive_baselines",
            "qualification_requirements", "frozen_decision_corpus_dependency",
        ]:
            assert program[key], (program["program_id"], key)
    decision = programs[4]
    assert decision["frozen_decision_corpus_dependency"]["requires_frozen_500_20_corpus"] is True
    assert decision["independent_advancement_assessment"]["can_advance_before_500_20_gate"] == "schema_infrastructure_and_protocol_only"
    amendment = artifact["proposed_governance_amendment"]
    assert amendment["status"] == "proposed_not_activated"
    assert amendment["activation"] == "not activated by this artifact"


def test_learning_dependency_matrix_matches_program_boundaries():
    artifact = load("NEURAL_ARCHITECTURE_RESEARCH/LEARNING_PROGRAM_DEPENDENCY_MATRIX.json")
    rows = {row["program_id"]: row for row in artifact["rows"]}
    assert len(rows) == 8
    assert rows["LP01_observational_representation"]["requires_frozen_decision_corpus"] is False
    assert rows["LP02_probabilistic_world_model"]["requires_frozen_decision_corpus"] is False
    assert rows["LP03_temporal_forecasting"]["requires_frozen_decision_corpus"] is False
    assert rows["LP05_decision_intelligence"]["requires_frozen_decision_corpus"] is True
    assert rows["LP06_autonomous_policy_learning"]["requires_frozen_decision_corpus"] is True
    assert rows["LP05_decision_intelligence"]["qualification_output_allowed_before_gate"] == "none before frozen gate and independent qualification"
    assert rows["LP01_observational_representation"]["qualification_output_allowed_before_gate"].startswith("nonqualifying")


def test_architecture_builders_are_deterministic_and_match_committed_artifacts():
    commit = "2b39fea604a625e1e24b2ecba79fd97129a9239d"
    assert build_architecture(commit) == load("NEURAL_ARCHITECTURE_RESEARCH/EVIDENCE_SEPARATED_ARCHITECTURE.json")
    assert build_matrix(commit) == load("NEURAL_ARCHITECTURE_RESEARCH/LEARNING_PROGRAM_DEPENDENCY_MATRIX.json")
    assert access_package(commit) == load("NEURAL_ARCHITECTURE_RESEARCH/DATASET_ACCESS_CLARIFICATION_PACKAGE.json")
    assert candidate_specs(commit) == load("NEURAL_ARCHITECTURE_RESEARCH/NEURAL_CANDIDATE_ARCHITECTURE_SPECS.json")


def test_dataset_access_package_is_operator_ready_but_inactive():
    artifact = load("NEURAL_ARCHITECTURE_RESEARCH/DATASET_ACCESS_CLARIFICATION_PACKAGE.json")
    assert artifact["status"] == "operator_gmail_transmissions_reconciled_substantive_permissions_pending_not_approved"
    assert artifact["communications_sent"] == []
    assert artifact["accounts_created"] == []
    assert artifact["agreements_accepted"] == []
    reconciliation = artifact["transmission_reconciliation"]
    assert reconciliation["dataset_clarification_outgoing_messages"] == 4
    assert reconciliation["dataset_clarification_intents_covered"] == 3
    assert reconciliation["causee_duplicate_transmissions"] == 1
    assert reconciliation["substantive_permission_responses_received"] == 0
    assert reconciliation["locally_archived_sent_copies"] == 0
    assert reconciliation["icpsr_acknowledgment"]["ticket"] == "USERS-34416"
    assert reconciliation["icpsr_acknowledgment"]["not_neural_training_permission"] is True
    assert reconciliation["do_not_resend"] is True
    assert len(artifact["sources"]) == 4
    ids = {source["source_id"] for source in artifact["sources"]}
    assert ids == {
        "causee-qut-2012",
        "psed-five-cohort-icpsr38154",
        "worldbank-kenya-get-ahead-1985",
        "worldbank-togo-personal-initiative-2860",
    }
    for source in artifact["sources"]:
        assert source["official_access_locations"]
        assert source["exact_unanswered_legal_questions"]
        assert source["clarification_request_draft"]
        assert source["operator_actions_required"]
        matrix = source["permission_matrix"]
        assert any("neural" in key for key in matrix)
        assert any("commercial" in key for key in matrix)
        assert any("derived" in key for key in matrix)


def test_alternative_evidence_registry_counts_nothing():
    artifact = load("NEURAL_ARCHITECTURE_RESEARCH/ALTERNATIVE_DECISION_EVIDENCE_REGISTRY.json")
    assert artifact["frozen_gate_counts"]["verified_eligible_decisions"] == 0
    assert artifact["frozen_gate_counts"]["verified_eligible_ventures"] == 0
    assert len(artifact["entries"]) >= 10
    internal = next(e for e in artifact["entries"] if e["source_id"] == "aean-operator-controlled-venture-ledgers")
    assert internal["scale_metadata"]["legacy_decision_rows"] == 12
    assert internal["scale_metadata"]["legacy_decisions_with_outcomes"] == 4
    for entry in artifact["entries"]:
        assert entry["verified_eligible_decisions_toward_frozen_gate"] == 0
        assert entry["verified_eligible_ventures_toward_frozen_gate"] == 0
        assert entry["verified_zero_reason"]
        assert entry["review_blockers_before_any_count_or_training"]


def test_candidate_architecture_specs_are_hypotheses_only():
    artifact = load("NEURAL_ARCHITECTURE_RESEARCH/NEURAL_CANDIDATE_ARCHITECTURE_SPECS.json")
    assert artifact["implementation_boundary"]["implementation_authorized"] is False
    assert artifact["implementation_boundary"]["training_authorized"] is False
    candidates = artifact["candidates"]
    assert len(candidates) == 5
    required = [
        "mathematical_formulation", "neural_components", "non_neural_components",
        "information_flow", "training_objectives", "required_supervision",
        "parameter_budget", "computational_complexity", "memory_consumption",
        "expected_failure_modes", "competitive_baselines",
        "falsifiable_superiority_hypothesis",
    ]
    for candidate in candidates:
        assert candidate["status"] == "hypothesis_not_approved_not_implemented"
        for key in required:
            assert candidate[key], (candidate["candidate_id"], key)


def test_prospective_system_spec_preserves_activation_and_sample_size_boundaries():
    artifact = load("NEURAL_ARCHITECTURE_RESEARCH/PROSPECTIVE_EVIDENCE_SYSTEM_SPEC.json")
    assert artifact["activation_state"]["activated"] is False
    assert artifact["activation_state"]["participant_recruitment"] is False
    assert artifact["integration_with_frozen_corpus"]["current_verified_eligible_counts"] == {"decisions": 0, "ventures": 0}
    adequacy = artifact["statistical_adequacy_assessment"]
    assert adequacy["conclusion"].startswith("500 decisions across 20 ventures is a minimum")
    case = adequacy["illustrative_balanced_case"]
    assert case["effective_decisions_at_rho_0_20"] == 86.2
    assert artifact["implemented_components"]["backend"] == "ops/prospective_evidence_system.py"
