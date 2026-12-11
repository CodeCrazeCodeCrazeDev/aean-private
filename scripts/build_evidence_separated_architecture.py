"""Build the evidence-separated architecture and learning dependency artifacts.

The artifacts are specifications only. They do not activate training, weaken the
frozen neural re-entry gate or authorize use of any dataset whose license is
unresolved.
"""
from __future__ import annotations

import argparse
import json
import sys

from ops.research_resources import atomic_write_json

OUT_ARCH = "NEURAL_ARCHITECTURE_RESEARCH/EVIDENCE_SEPARATED_ARCHITECTURE.json"
OUT_MATRIX = "NEURAL_ARCHITECTURE_RESEARCH/LEARNING_PROGRAM_DEPENDENCY_MATRIX.json"


def _program(
    program_id,
    name,
    function,
    required_evidence,
    permitted_training_objectives,
    required_labels,
    available_data_sources,
    governance_restrictions,
    identifiability_requirements,
    competitive_baselines,
    qualification_requirements,
    decision_corpus_dependency,
    independent_advancement,
    current_state,
    prohibited_claims,
):
    return {
        "program_id": program_id,
        "name": name,
        "function": function,
        "required_evidence": required_evidence,
        "permitted_training_objectives": permitted_training_objectives,
        "required_labels": required_labels,
        "available_data_sources": available_data_sources,
        "governance_restrictions": governance_restrictions,
        "identifiability_requirements": identifiability_requirements,
        "competitive_baselines": competitive_baselines,
        "qualification_requirements": qualification_requirements,
        "frozen_decision_corpus_dependency": decision_corpus_dependency,
        "independent_advancement_assessment": independent_advancement,
        "current_state": current_state,
        "prohibited_claims": prohibited_claims,
    }


def programs():
    common_license = [
        "source license must explicitly permit the intended use or the operator must obtain clarification",
        "privacy/confidentiality review precedes row-level use",
        "venture-level and chronological partitions are mandatory",
        "no simulated, inferred or proxy outcome may be relabeled as observed",
    ]
    return [
        _program(
            "LP01_observational_representation",
            "Economic observational representation learning",
            "Learn compact representations of economic/venture observations while preserving provenance, entity identity and time validity.",
            [
                "timestamped or wave-stamped venture/economic observations",
                "source identity/version, entity identifier, observation period and known-at metadata",
                "missingness indicators and license/privacy clearance",
            ],
            [
                "masked-variable reconstruction on historically available fields",
                "next-observation or next-wave representation prediction",
                "contrastive entity/state discrimination only where labels are genuinely pre-outcome",
                "missingness prediction and uncertainty calibration",
            ],
            [
                "observed future measurements for prediction targets",
                "no decision, causal-effect or superiority labels required",
            ],
            [
                "CAUSEE candidate activity/outcome observations only after license clearance",
                "PSED or World Bank rows only after authorized access and terms review",
                "CC-BY/public replication files only after privacy and overlap review",
                "repository synthetic fixtures for software validation only",
            ],
            common_license + [
                "representations trained without decision outcomes carry no decision authority",
                "no commercial downstream claim while license status is unresolved",
            ],
            [
                "target must be measurable from information available before the prediction time",
                "entity overlap across train/evaluation must be zero",
                "reporting delays and censoring must be represented",
            ],
            [
                "type-aware mean/mode and persistence imputation",
                "PCA/linear autoencoder or ridge baselines",
                "tabular gradient-boosted or simple baseline where dependencies permit",
                "the existing typed evidence ledger without learned compression",
            ],
            [
                "held-out proper-score or calibration improvement over matched simple baselines",
                "ablation for leakage and missingness indicators",
                "protected evaluation and independent replication before any operational claim",
            ],
            {
                "requires_frozen_500_20_corpus": False,
                "reason": "representation learning does not require decision labels, but it also cannot qualify decision intelligence",
            },
            {
                "can_advance_before_500_20_gate": "yes_nonqualifying_observational_research_only",
                "current_executable_blocker": "no license-cleared row-level source is currently approved for training; metadata/schema and synthetic software fixtures may advance",
            },
            "design_and_governance_specified; no training authorized on unresolved-license microdata",
            [
                "must not claim entrepreneurial decision intelligence",
                "must not claim causal or commercial-use rights from observational embeddings",
            ],
        ),
        _program(
            "LP02_probabilistic_world_model",
            "Probabilistic economic world modeling",
            "Model joint evolution of venture/economic state variables, uncertainty, missingness and measurement processes.",
            [
                "longitudinal entity-level observations with timestamps or intervals",
                "measurement method, censoring, survival/exit and reporting-delay metadata",
                "license and privacy clearance for row-level training",
            ],
            [
                "proper-scored probabilistic next-state prediction",
                "multi-step continuous outcome prediction",
                "survival/censoring-aware likelihood",
                "state-space smoothing or filtering under explicit measurement models",
            ],
            [
                "future observed states/outcomes",
                "censoring/survival indicators where measured",
                "no operator-decision labels required for purely observational dynamics",
            ],
            [
                "CAUSEE after license clarification; activities remain observations, not decisions",
                "PSED/World Bank after authorized access",
                "authorized operator-controlled venture ledgers after protocol review",
                "synthetic controlled economies for diagnostics only",
            ],
            common_license + [
                "interventional or counterfactual use requires separate causal identification",
                "decision-conditioned rollouts are downstream of the frozen corpus",
            ],
            [
                "hidden-state lags must be recoverable from observed histories at the planned granularity",
                "censoring/attrition process must be explicit",
                "exact-bin artifacts must not dominate the endpoint",
            ],
            [
                "persistence/EWMA/ridge baselines",
                "linear or hierarchical state-space models",
                "survival-analysis baselines",
                "deterministic cash-flow identities",
            ],
            [
                "calibrated multistep held-out improvement and no regression on simple fields",
                "out-of-distribution evaluation and uncertainty intervals",
                "independent replication before operational use",
            ],
            {
                "requires_frozen_500_20_corpus": False,
                "reason": "observational dynamics can be learned without decision records, but interventional world-model claims cannot",
            },
            {
                "can_advance_before_500_20_gate": "yes_nonqualifying_observational_dynamics_only",
                "current_executable_blocker": "license/access gates; only methodological design and synthetic identifiability checks are immediately executable",
            },
            "bottleneck specified; hidden-lag negative evidence preserved",
            [
                "must not claim causal response to actions from observational fit",
                "must not erase the prior exact-bin negative result",
            ],
        ),
        _program(
            "LP03_temporal_forecasting",
            "Temporal economic forecasting",
            "Predict future revenue, profit, survival, cash, process outcomes or activity sequences under explicit horizons.",
            [
                "ordered entity-level observations and outcomes",
                "horizon-specific as-of datasets",
                "reporting lag, missingness, repeated measures and censoring metadata",
            ],
            [
                "continuous quantile/proper-score forecasting",
                "survival or time-to-event prediction",
                "sequence prediction for startup activities as activities, not decisions",
                "calibrated classification for binary outcomes",
            ],
            [
                "future observed numeric or categorical outcomes",
                "censoring indicators",
                "horizon labels constructed without future leakage",
            ],
            [
                "CAUSEE candidate observations after license clearance",
                "World Bank/AEA replication data after license and privacy review",
                "public process/operations datasets for process forecasting rather than venture decisions",
                "operator-controlled ledgers after protocol approval",
            ],
            common_license + [
                "startup activity sequences must not be renamed as operator decisions",
                "horizon-specific snapshots must be frozen before evaluation",
            ],
            [
                "forecast target must be statistically learnable from pre-horizon information",
                "survivorship and outcome reporting delays must be modeled",
                "entity-level split must prevent repeated-measure leakage",
            ],
            [
                "persistence, historical mean and seasonal baselines",
                "ridge/elastic-net or survival regression",
                "simple Markov/sequence statistics",
                "no-model deterministic accounting rules",
            ],
            [
                "proper-score improvement with confidence intervals at fixed horizons",
                "calibration and decision-relevant utility evaluation",
                "independent replication before operational use",
            ],
            {
                "requires_frozen_500_20_corpus": False,
                "reason": "forecasting can use observational outcomes, but accurate forecasting alone does not establish decision superiority",
            },
            {
                "can_advance_before_500_20_gate": "yes_nonqualifying_forecasting_research_only",
                "current_executable_blocker": "no row-level source is both license-cleared and schema-reviewed for training",
            },
            "candidate research track identified; no rows counted",
            [
                "must not equate forecast accuracy with causal decision quality",
                "must not count repeated outcome associations as independent decisions",
            ],
        ),
        _program(
            "LP04_causal_inference",
            "Causal inference",
            "Estimate effects of explicit actions or interventions under a declared identification strategy.",
            [
                "documented intervention/action assignment or operator choice",
                "pre-action covariates, alternatives/constraints and post-action outcomes",
                "randomization or credible observational identification assumptions",
            ],
            [
                "randomized experiment estimation under predeclared analysis",
                "difference-in-differences or panel adjustment where assumptions are explicit",
                "causal representation learning only after identification is established",
            ],
            [
                "intervention/action labels and timestamps",
                "outcomes and measurement windows",
                "compliance/adherence and missingness labels",
            ],
            [
                "World Bank/AEA randomized entrepreneurship studies after access/license review",
                "documented business experiments if alternatives and assignment mechanism are preserved",
                "prospective operator-approved venture experiments",
            ],
            common_license + [
                "randomized treatment assignment is not itself a venture-operator decision",
                "causal claims require explicit identification and cannot be inferred from predictive associations",
            ],
            [
                "treatment assignment mechanism must be known or defended",
                "confounding, interference, censoring and delayed outcomes must be addressed",
                "decision-time information set must be separated from post-treatment data",
            ],
            [
                "predeclared intention-to-treat estimators",
                "covariate-adjusted regression or matching baselines",
                "transparent structural/statistical models before neural causal models",
            ],
            [
                "validated causal effect estimates with uncertainty and sensitivity analysis",
                "independent review of identification and leakage controls",
                "no neural causal architecture claim without a demonstrated limitation of simpler methods",
            ],
            {
                "requires_frozen_500_20_corpus": "for_operator_decision_causal_claims",
                "reason": "experimental program effects can be studied independently, but causal inference about operator decisions requires the frozen decision corpus or an approved amendment",
            },
            {
                "can_advance_before_500_20_gate": "limited_methodology_and_randomized_program_analysis_only",
                "current_executable_blocker": "licensed row-level access and independent review",
            },
            "methodology specified; no causal architecture authorized",
            [
                "must not turn treatment assignment into operator choice",
                "must not claim causal proof from do() in an unvalidated model",
            ],
        ),
        _program(
            "LP05_decision_intelligence",
            "Economic decision intelligence",
            "Model operator decision contexts, alternatives, constraints, expected outcomes and realized economic outcomes.",
            [
                "the frozen decision-outcome corpus: explicit operator decisions at documented times with later outcomes",
                "pre-decision information state, alternatives, constraints, actor and provenance",
                "license/privacy/independent-review clearance",
            ],
            [
                "decision-outcome prediction conditioned on action and pre-decision state",
                "alternative ranking under proper scoring/calibration",
                "counterfactual outcome prediction only with causal identification",
                "deferral prediction under uncertainty",
            ],
            [
                "explicit action taken and documented alternatives",
                "decision timestamp or interval",
                "later observed outcome and measurement method",
                "review/provenance labels",
            ],
            [
                "prospective approved operator-controlled venture records",
                "legitimate business decision logs if they satisfy the frozen definitions",
                "no currently verified public source",
            ],
            common_license + [
                "this is the core frozen-gated program; no reinterpretation or weakening is permitted",
                "random assignments, transactions, activities and economic events are not decisions by default",
            ],
            [
                "the action must be a real operator choice rather than an inferred event",
                "the outcome must be measured after the decision information set",
                "correlated repeated rows require cluster-aware evaluation",
            ],
            [
                "operator rules and deterministic decision procedures",
                "simple statistical outcome models",
                "human/expert baseline where ethically available",
                "current deterministic founder-operating-system baseline",
            ],
            [
                "500 verified decisions with outcomes across 20 ventures remains necessary but not automatically sufficient",
                "predeclared superiority criteria, protected evaluation, matched resources and independent replication",
                "statistical adequacy analysis beyond merely reaching the minimum count",
            ],
            {
                "requires_frozen_500_20_corpus": True,
                "reason": "this is exactly the evidence domain the frozen gate protects",
            },
            {
                "can_advance_before_500_20_gate": "schema_infrastructure_and_protocol_only",
                "current_executable_blocker": "0 verified eligible decisions across 0 ventures",
            },
            "blocked for training; validator and protocol infrastructure active",
            [
                "must not count CAUSEE activities as decisions",
                "must not use synthetic fixtures as evidence",
            ],
        ),
        _program(
            "LP06_autonomous_policy_learning",
            "Autonomous policy learning",
            "Learn or improve policies that select economic actions under constraints, approvals and downside controls.",
            [
                "validated decision-outcome corpus",
                "validated causal/world model or controlled experimental environment",
                "operator authorization boundary and action risk class",
            ],
            [
                "offline policy evaluation with logged propensities or randomized exploration",
                "model-based policy optimization in validated environments",
                "constrained optimization with deferral and approval gates",
            ],
            [
                "action, decision context, outcome, cost, constraints and propensity/assignment metadata",
                "harm/stop-rule and approval labels",
            ],
            [
                "prospective authorized venture experiments",
                "validated simulator only for diagnostic policy research",
            ],
            common_license + [
                "no external action may be executed by the agent without action-specific operator approval",
                "offline policy improvement is gated by causal identification and protected evaluation",
            ],
            [
                "logging policy/action support must be adequate",
                "unobserved confounding must be bounded or randomized variation present",
                "harm constraints must be measurable",
            ],
            [
                "current rules plus approval/defer controls",
                "contextual bandit/off-policy baselines where logging supports them",
                "model-predictive control with simple validated transition models",
            ],
            [
                "forward-tested economic benefit without increased tail loss or violations",
                "independent replication and robustness/security testing",
                "operator-approved scoped autonomy only after measured performance",
            ],
            {
                "requires_frozen_500_20_corpus": True,
                "reason": "policy claims are stronger than decision-outcome prediction and inherit the frozen corpus requirement plus additional causal/authorization gates",
            },
            {
                "can_advance_before_500_20_gate": "governance_interface_and_simulator_diagnostics_only",
                "current_executable_blocker": "decision corpus, causal validation and operator authorization all missing",
            },
            "not open for neural qualification",
            [
                "must not convert sandbox approval into real-world permission",
                "must not claim autonomy from synthetic performance",
            ],
        ),
        _program(
            "LP07_continual_learning",
            "Continual learning",
            "Update representations/models as new longitudinal evidence arrives without forgetting, leakage or uncontrolled self-modification.",
            [
                "versioned longitudinal datasets and checkpoints",
                "time-ordered update stream with known-at metadata",
                "outcome feedback and calibration history",
            ],
            [
                "sequential proper-score evaluation",
                "replay/regularization comparisons under fixed update budgets",
                "forgetting and forward-transfer measurement",
            ],
            [
                "future observations and outcomes after each update",
                "frozen regression battery labels",
            ],
            [
                "operator-approved venture evidence stream after activation",
                "licensed longitudinal public datasets after review",
                "synthetic continual-learning fixtures for methodology only",
            ],
            common_license + [
                "no self-promotion or production update without operator/independent gate",
                "withdrawn or deleted data requires documented handling; weight erasure is not claimed without evidence",
            ],
            [
                "forgetting must first be measured in the strongest existing baseline",
                "update-time information boundaries must be enforceable",
                "data deletion/provenance constraints must be representable",
            ],
            [
                "frozen checkpoints plus periodic retraining",
                "replay buffers and versioned datasets",
                "deterministic ledger/evidence retrieval",
            ],
            [
                "measured forward improvement without unacceptable regression on frozen tasks",
                "resource cost and rollback evaluation",
                "independent replication before operational use",
            ],
            {
                "requires_frozen_500_20_corpus": "for_decision_relevant_updates",
                "reason": "continual-learning methods can be benchmarked independently, but continual decision-intelligence updates require the frozen corpus",
            },
            {
                "can_advance_before_500_20_gate": "yes_methodology_and_benchmark_infrastructure_nonqualifying",
                "current_executable_blocker": "need a measured forgetting bottleneck before new architecture complexity",
            },
            "infrastructure exists; no demonstrated neural continual-learning bottleneck",
            [
                "must not treat online adaptation as evidence of superior decision intelligence",
                "must not silently train on withdrawn or post-outcome data",
            ],
        ),
        _program(
            "LP08_economic_coordination",
            "Economic coordination",
            "Model interactions among ventures, customers, competitors, suppliers, workers and other stakeholders for coordination-aware decisions.",
            [
                "multi-entity interactions with timestamps, roles and outcomes",
                "market-level or network linkage and consent/privacy review",
                "decision corpus when coordination policy is the target",
            ],
            [
                "multi-agent transition forecasting in controlled environments",
                "market-level outcome forecasting",
                "mechanism-aware coordination diagnostics",
            ],
            [
                "entity interaction outcomes and roles",
                "decision/outcome labels for decision claims",
            ],
            [
                "synthetic economies for diagnostics",
                "public market/process data where licenses permit",
                "prospective authorized venture network evidence",
            ],
            common_license + [
                "simulated citizens or agents are not evidence of human behavior",
                "multi-agent coordination policy is downstream of decision/causal evidence",
            ],
            [
                "entity roles and network interference must be explicit",
                "substrate mismatch must be measured rather than assumed",
                "stakeholder outcomes must not collapse to one hidden utility",
            ],
            [
                "independent single-agent or market aggregate baselines",
                "game-free/statistical interaction models",
                "current deterministic coordination/approval workflow",
            ],
            [
                "generalization across demand/opponent substrates",
                "stakeholder-aware harm and calibration evaluation",
                "independent replication before operational claims",
            ],
            {
                "requires_frozen_500_20_corpus": "for_coordination_policy_claims",
                "reason": "observational interaction modeling can proceed separately, but coordination decisions are decision intelligence",
            },
            {
                "can_advance_before_500_20_gate": "limited_observational_and_synthetic_diagnostic_research_only",
                "current_executable_blocker": "no measured bottleneck justifying a new neural coordination architecture",
            },
            "substrate mismatch documented; no new coordination architecture selected",
            [
                "must not advertise simulated-agent count as real-world scale",
                "must not treat opponent-specific synthetic advantage as general entrepreneurial intelligence",
            ],
        ),
    ]


def build_architecture(commit: str) -> dict:
    ps = programs()
    return {
        "schema": "evidence-separated-architecture-v1",
        "generated_at_utc": "2026-12-11T21:15:00Z",
        "baseline_commit": commit,
        "program_qualification_status": "NO_QUALIFIED_ARCHITECTURE",
        "frozen_gate": {
            "decisions_with_outcomes_required": 500,
            "ventures_required": 20,
            "verified_eligible_decisions": 0,
            "verified_eligible_ventures": 0,
            "unchanged": True,
        },
        "architecture_principles": [
            "separate observational, interventional and decision-authority evidence",
            "representations do not inherit rights or authority from the data they compress",
            "each module has its own evidence dependency, baseline and qualification gate",
            "simple deterministic/statistical mechanisms remain controls at every layer",
            "module interfaces carry provenance, time validity, uncertainty, license and review status",
            "no architecture candidate is selected by novelty, popularity or parameter count",
        ],
        "module_interface_contract": {
            "state_representation_output": ["entity_id", "as_of", "features", "missingness", "provenance_refs", "license_refs", "uncertainty"],
            "world_model_output": ["state_distribution", "horizon", "assumptions", "calibration_status", "counterfactual_validity"],
            "causal_output": ["estimand", "identification_assumptions", "effect_estimate", "uncertainty", "sensitivity"],
            "decision_output": ["recommended_action_or_defer", "alternatives", "expected_outcomes", "downside", "approval_required", "evidence_refs"],
            "policy_output": ["action_class", "risk_tier", "budget", "stop_conditions", "rollback", "operator_approval_scope"],
        },
        "learning_programs": ps,
        "programs_that_can_advance_before_decision_gate": [
            {
                "program_id": p["program_id"],
                "assessment": p["independent_advancement_assessment"]["can_advance_before_500_20_gate"],
                "boundary": p["independent_advancement_assessment"]["current_executable_blocker"],
            }
            for p in ps
            if not str(p["independent_advancement_assessment"]["can_advance_before_500_20_gate"]).startswith("schema_infrastructure")
        ],
        "proposed_governance_amendment": {
            "amendment_id": "AMD-2026-12-11-evidence-separated-nondecision-research",
            "status": "proposed_not_activated",
            "current_ambiguity": "whether license-cleared observational non-decision data may be used to train representation/forecasting components before the frozen 500-decision/20-venture decision corpus exists",
            "proposed_rule": "permit explicitly non-qualifying observational representation, dynamics and forecasting research on license-cleared data, while keeping causal decision intelligence, autonomous policy learning and formal neural re-entry gated by the frozen corpus",
            "scientific_justification": "state representation and forecasting are identifiable without action labels; prohibiting them entirely couples orthogonal measurement work to decision-evidence scarcity, while allowing decision claims from them would be invalid",
            "risks": [
                "observational performance could be misrepresented as decision intelligence",
                "license/privacy mistakes could contaminate downstream models",
                "representation leakage could affect later decision evaluations",
                "compute could be consumed by low-value training instead of evidence acquisition",
            ],
            "controls_required": [
                "separate dataset/evaluation namespace",
                "license and privacy approval per source",
                "predeclared leakage controls and protected evaluation",
                "no integration into decision policy without the frozen gate or a separately approved amendment",
                "independent review before any claim beyond diagnostic non-qualifying research",
            ],
            "independent_review_requirements": [
                "legal/license reviewer confirms training and derived-model rights",
                "privacy reviewer confirms reidentification/confidentiality controls",
                "methodology reviewer confirms leakage and identifiability controls",
                "operator explicitly approves activation in writing",
            ],
            "activation": "not activated by this artifact",
        },
        "negative_evidence_preserved": [
            "JEPA input-integrity detection has no measured detection-power advantage and remains deprioritized",
            "SSM/GRU hidden-lag exact-bin endpoint remains a bounded negative result; identifiability audit is PASS_WITH_WARNINGS and does not erase it",
        ],
    }


def build_matrix(commit: str) -> dict:
    rows = []
    for p in programs():
        dep = p["frozen_decision_corpus_dependency"]
        rows.append({
            "program_id": p["program_id"],
            "requires_frozen_decision_corpus": dep["requires_frozen_corpus"] if "requires_frozen_corpus" in dep else dep["requires_frozen_500_20_corpus"],
            "dependency_reason": dep["reason"],
            "can_advance_before_500_20_gate": p["independent_advancement_assessment"]["can_advance_before_500_20_gate"],
            "required_upstream_programs": _upstream(p["program_id"]),
            "required_evidence_summary": p["required_evidence"],
            "primary_current_blocker": p["independent_advancement_assessment"]["current_executable_blocker"],
            "qualification_output_allowed_before_gate": _qualification_output(p["program_id"]),
        })
    return {
        "schema": "learning-program-dependency-matrix-v1",
        "generated_at_utc": "2026-12-11T21:15:00Z",
        "baseline_commit": commit,
        "program_qualification_status": "NO_QUALIFIED_ARCHITECTURE",
        "rows": rows,
        "hard_dependencies": {
            "decision_intelligence": ["LP05_decision_intelligence"],
            "autonomous_policy_learning": ["LP04_causal_inference", "LP05_decision_intelligence", "LP06_autonomous_policy_learning"],
            "formal_neural_reentry": ["LP05_decision_intelligence", "protected_evaluation", "independent_replication", "operator_compute_authorization"],
        },
        "interpretation": "some observational learning programs can advance as non-qualifying diagnostics or methodology, but none may claim causal decision intelligence, autonomous policy authority or superior architecture qualification before the frozen evidence and governance gates",
    }


def _upstream(program_id):
    return {
        "LP01_observational_representation": [],
        "LP02_probabilistic_world_model": ["LP01_observational_representation"],
        "LP03_temporal_forecasting": ["LP01_observational_representation"],
        "LP04_causal_inference": ["LP02_probabilistic_world_model"],
        "LP05_decision_intelligence": ["LP02_probabilistic_world_model", "LP03_temporal_forecasting", "LP04_causal_inference"],
        "LP06_autonomous_policy_learning": ["LP04_causal_inference", "LP05_decision_intelligence"],
        "LP07_continual_learning": ["LP01_observational_representation", "LP03_temporal_forecasting"],
        "LP08_economic_coordination": ["LP02_probabilistic_world_model", "LP05_decision_intelligence"],
    }[program_id]


def _qualification_output(program_id):
    if program_id in {"LP01_observational_representation", "LP02_probabilistic_world_model", "LP03_temporal_forecasting", "LP07_continual_learning"}:
        return "nonqualifying diagnostic/methodology evidence only"
    if program_id == "LP04_causal_inference":
        return "program-effect or methodology evidence only; no operator-decision architecture claim"
    return "none before frozen gate and independent qualification"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--commit", default="2b39fea604a625e1e24b2ecba79fd97129a9239d")
    args = ap.parse_args(argv)
    outputs = {}
    for path, payload in [
        (OUT_ARCH, build_architecture(args.commit)),
        (OUT_MATRIX, build_matrix(args.commit)),
    ]:
        outputs[path] = atomic_write_json(path, payload)
    print(json.dumps(outputs, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
