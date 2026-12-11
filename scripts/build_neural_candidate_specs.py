"""Build competing neural architecture candidate specifications.

These are preimplementation hypotheses. They do not authorize implementation,
training, integration or formal neural re-entry.
"""
from __future__ import annotations

import argparse
import json
import sys

from ops.research_resources import atomic_write_json

OUT = "NEURAL_ARCHITECTURE_RESEARCH/NEURAL_CANDIDATE_ARCHITECTURE_SPECS.json"


def candidate(
    candidate_id,
    name,
    thesis,
    mathematical_formulation,
    neural_components,
    non_neural_components,
    information_flow,
    training_objectives,
    required_supervision,
    parameter_budget,
    computational_complexity,
    memory_consumption,
    expected_failure_modes,
    competitive_baselines,
    falsifiable_superiority_hypothesis,
    evidence_dependencies,
    current_priority,
):
    return {
        "candidate_id": candidate_id,
        "name": name,
        "status": "hypothesis_not_approved_not_implemented",
        "thesis": thesis,
        "mathematical_formulation": mathematical_formulation,
        "neural_components": neural_components,
        "non_neural_components": non_neural_components,
        "information_flow": information_flow,
        "training_objectives": training_objectives,
        "required_supervision": required_supervision,
        "parameter_budget": parameter_budget,
        "computational_complexity": computational_complexity,
        "memory_consumption": memory_consumption,
        "expected_failure_modes": expected_failure_modes,
        "competitive_baselines": competitive_baselines,
        "falsifiable_superiority_hypothesis": falsifiable_superiority_hypothesis,
        "evidence_dependencies": evidence_dependencies,
        "current_priority": current_priority,
    }


def specs(commit: str) -> dict:
    common_gates = [
        "license/privacy-cleared training data",
        "mandatory identifiability gate before training",
        "frozen hypothesis, baselines, resource budget and acceptance criteria before results",
        "no formal neural re-entry before the frozen decision-outcome evidence and governance gates",
        "independent replication before qualification",
    ]
    entries = [
        candidate(
            "candidate_a_structured_probabilistic_world_model",
            "Candidate A — structured probabilistic economic world model",
            "Use explicit economic structure and uncertainty first; add small neural residuals only where linear/state-space structure demonstrably fails.",
            {
                "latent_state": "z_t = (cash, receivables, demand_state, funnel_state, operations_state, stakeholder_state)",
                "transition": "p_theta(z_{t+1} | z_t, a_t, x_t) factorized into accounting identities, survival/censoring processes and residual nonlinear dynamics",
                "measurement": "p_phi(y_t | z_t, m_t) models observation noise, reporting delay and missingness m_t",
                "decision_use": "maximize expected utility E[U(z_{t+1:t+H}, a_{t:t+H})] subject to cash/risk/approval constraints; defer when posterior uncertainty or model mismatch is high",
            },
            [
                "small residual transition network for nonlinear effects not represented by the structured model",
                "optional neural emission/missingness model",
                "optional amortized inference network for latent-state filtering",
            ],
            [
                "typed evidence ledger and provenance labels",
                "cash-flow accounting identities",
                "hierarchical Bayesian/state-space estimation",
                "survival/censoring model",
                "deterministic approval, budget and stop-rule gates",
            ],
            "ledger evidence -> typed state construction -> posterior filtering -> factorized transition rollout -> uncertainty-aware scenario evaluation -> rules/approval-gated recommendation",
            [
                "proper-scored probabilistic multistep state forecasting",
                "survival/censoring-aware likelihood",
                "calibration of predictive intervals",
                "neural residual objective only after structured baseline residual structure is demonstrated",
            ],
            [
                "observed longitudinal states/outcomes and censoring indicators",
                "decision-conditioned outcomes only for interventional claims",
                "no decision labels needed for observational-dynamics pretraining",
            ],
            {
                "total_parameters": "EST 25k-250k neural residual/inference parameters; structured statistical parameters outside neural count",
                "cpu_fit": "intended to fit CPU-only constraints",
            },
            "O(T * H * P) filtering/rollout cost for T history, H horizon and P particles/trajectories; linear or low-rank factors preferred",
            "EST tens of MB for small state-space/neutral residual models; particle count is the dominant memory knob",
            [
                "wrong structural assumptions dominate neural residual learning",
                "measurement/censoring misspecification creates false confidence",
                "small data makes posterior estimates unstable",
                "neural residual overfits noise and destroys interpretability",
            ],
            [
                "persistence/EWMA/ridge forecaster",
                "linear/hierarchical state-space model",
                "deterministic cash-flow accounting model",
                "survival regression",
                "rules-plus-defer operating baseline",
            ],
            "On temporally valid held-out longitudinal data, the structured probabilistic model improves multistep proper score/calibration and downside-aware decision evaluation over persistence/ridge/linear state-space controls by a predeclared margin without worse tail loss; if not, neural structure is rejected.",
            common_gates + ["longitudinal outcome data with censoring/reporting-delay metadata"],
            "high methodological priority because it attacks uncertainty/state bottlenecks with minimal neural complexity; not yet implementable on unresolved-license microdata",
        ),
        candidate(
            "candidate_b_compact_recurrent_latent_world_model",
            "Candidate B — compact recurrent latent-state world model",
            "Test whether a bounded recurrent latent state captures nonlinear temporal dependencies that structured linear/statistical models miss.",
            {
                "latent recurrence": "h_t = f_theta(h_{t-1}, x_t, a_{t-1}, delta_t)",
                "prediction": "y_{t+k} ~ q_theta(. | h_t, k) for horizons k",
                "uncertainty": "predictive mean/quantiles or mixture parameters are learned directly; hidden-state uncertainty is not assumed calibrated",
                "decision_use": "forecast-only input to constrained planner unless causal/decision evidence separately validates action-conditioned predictions",
            },
            [
                "compact GRU, low-rank recurrent cell or diagonal state-space recurrence",
                "quantile/probabilistic prediction heads",
                "optional reversible compression of typed evidence fields",
            ],
            [
                "entity/time split and leakage filters",
                "persistence/ridge residualization",
                "calibration and defer logic",
                "resource-capped inference wrapper",
            ],
            "time-valid observations -> typed encoder input -> recurrent latent update -> horizon-specific predictive distributions -> calibration/defer layer -> planner input only where permitted",
            [
                "continuous multistep quantile or proper-score prediction",
                "survival/censoring-aware horizon loss where outcomes are censored",
                "calibration penalty evaluated but not tuned into false confidence",
                "anti-persistence residual improvement objective",
            ],
            [
                "future observed continuous or categorical outcomes",
                "reporting/censoring metadata",
                "action labels only when action-conditioned prediction is being evaluated",
            ],
            {
                "total_parameters": "EST 100k-500k for CPU diagnostics; no scale-up without demonstrated bottleneck",
                "cpu_fit": "small controlled diagnostics only",
            },
            "O(T * d^2) or O(T * d) depending recurrence/state-space form; multistep rollout adds factor H",
            "EST tens to low hundreds of MB depending batch/history; memory-heavy lock required",
            [
                "repeats the hidden-lag endpoint failure under a new name",
                "learns persistence or reporting artifacts instead of dynamics",
                "poorly calibrated uncertainty increases automation bias",
                "small-sample overfitting and seed instability",
            ],
            [
                "persistence/EWMA/ridge",
                "linear state-space model",
                "structured probabilistic Candidate A",
                "existing neural world model failure record as a negative control",
            ],
            "After ridge/persistence residualization and a passing identifiability gate, the recurrent model improves continuous multistep proper score on genuinely nonlinear structure by a predeclared margin across seeds and does not regress on simple fields; otherwise sequence-model work remains closed.",
            common_gates + ["mandatory endpoint redesign away from the saturated exact-bin hidden-lag test"],
            "conditional exploratory priority; do not implement until a new measurable temporal bottleneck is predeclared",
        ),
        candidate(
            "candidate_c_neuro_symbolic_economic_intelligence",
            "Candidate C — neuro-symbolic economic intelligence with learned representations",
            "Keep evidence, constraints and accounting symbolic/deterministic while using neural components for retrieval, compression and nonlinear residual reasoning.",
            {
                "evidence_graph": "G_t = (entities, evidence, provenance, time validity, license/review labels)",
                "symbolic_state": "s_t = R(G_t) where R is deterministic validation/accounting/constraint extraction",
                "neural_residual": "r_t = g_theta(E_theta(x_{1:t}), s_t)",
                "decision": "pi(a|s_t,r_t) = constrained_decode(rules, uncertainty, neural_scores) with explicit defer/approval action",
            },
            [
                "learned retrieval/ranking encoder over evidence snippets and typed fields",
                "small nonlinear residual reasoner",
                "learned outcome predictor only after evidence gate",
            ],
            [
                "append-only evidence ledger",
                "schema/type validator",
                "causal/provenance constraints",
                "cash/risk/approval rules",
                "symbolic retrieval and deterministic arithmetic",
            ],
            "evidence ingestion -> symbolic validation/grounding -> neural retrieval/compression where useful -> deterministic constraint filtering -> calibrated outcome/decision scoring -> operator approval path",
            [
                "retrieval recall/ranking against time-valid evidence",
                "supervised residual outcome prediction only on qualified rows",
                "calibrated abstention/defer classification",
                "no end-to-end objective that bypasses provenance constraints",
            ],
            [
                "evidence relevance/support labels derived from typed records",
                "decision-outcome labels for decision intelligence after frozen gate",
                "negative leakage/tampering cases for robustness",
            ],
            {
                "total_parameters": "EST 150k-700k depending retrieval encoder; deterministic layer has no neural parameter cost",
                "cpu_fit": "plausible for bounded CPU inference; training gated",
            },
            "retrieval O(log N) with index or O(N) exact scan; neural residual O(d^2) small; symbolic validation linear in evidence fields",
            "EST tens of MB plus evidence index; exact ledger storage dominates over long horizons",
            [
                "neural component becomes an unaccountable bypass around symbolic constraints",
                "retrieval contamination leaks future evidence",
                "rules remain sufficient, making neural complexity unjustified",
                "semantic compression loses provenance or uncertainty",
            ],
            [
                "deterministic founder operating system baseline",
                "BM25/typed retrieval plus rules",
                "ridge/statistical outcome predictor",
                "structured probabilistic Candidate A",
            ],
            "The hybrid improves evidence-grounded recommendation quality or calibration over deterministic retrieval/rules under matched latency and memory while preserving zero provenance/approval violations; failure means neural components are removed.",
            common_gates + ["immutable fixture-based audit trail tests", "protected evaluation for retrieval leakage"],
            "high architectural plausibility but implementation should follow Gate-0/Gate-1 workflow needs rather than neural novelty",
        ),
        candidate(
            "candidate_d_memory_augmented_economic_reasoning",
            "Candidate D — memory-augmented economic reasoning architecture",
            "Use exact external memory for evidence and episodic outcomes, with neural components only for querying/compression if simple retrieval is insufficient.",
            {
                "memory": "M_t = {(k_i, v_i, time_i, provenance_i, license_i, review_i)} exact typed records",
                "write": "append-only writes governed by evidence schema, not learned free-form overwriting",
                "read": "q_t = q_theta(s_t); retrieved R_t = topk(sim(q_t,k_i)) subject to time/license filters",
                "prediction": "p(y|s_t,R_t) or decision score pi(a|s_t,R_t) with defer option",
            },
            [
                "query/key encoder",
                "optional compressor for long evidence spans",
                "small outcome/decision predictor",
            ],
            [
                "append-only exact evidence store",
                "hash chain/audit trail",
                "time/license/privacy retrieval filters",
                "ordinary inverted/vector indexes",
                "versioned deletion/withdrawal handling",
            ],
            "new evidence -> validated append-only memory -> time-safe retrieval -> neural/query compression only where useful -> predictor/recommender -> full provenance report",
            [
                "time-valid retrieval recall/precision",
                "downstream proper score or decision outcome loss after gate",
                "calibrated abstention",
                "forgetting regression battery under sequential updates",
            ],
            [
                "exact evidence relevance and outcome labels",
                "decision-outcome corpus for decision claims",
                "longitudinal update stream for continual-learning claims",
            ],
            {
                "total_parameters": "EST 200k-1M; exact memory is non-neural storage",
                "cpu_fit": "inference plausible; training and large memory scans constrained",
            },
            "retrieval approximately O(log N) indexed or O(N) fallback; predictor cost small; memory storage grows O(N)",
            "exact memory can grow unbounded; neural component EST tens/hundreds MB plus index storage",
            [
                "solves a database problem with unnecessary neural machinery",
                "retrieval leaks post-decision evidence",
                "memory deletion/withdrawal is not actually propagated",
                "semantic compression fabricates continuity or loses contradictory evidence",
            ],
            [
                "append-only ledger plus deterministic retrieval",
                "BM25/typed filtering",
                "frozen checkpoint plus periodic revalidation",
                "non-memory recurrent baseline",
            ],
            "Memory augmentation improves time-valid evidence-grounded outcomes or reduces forgetting versus exact deterministic retrieval/replay controls at matched storage/latency; if exact retrieval is sufficient, neural memory is rejected.",
            common_gates + ["measured forgetting or retrieval bottleneck", "withdrawal/deletion semantics"],
            "low-to-medium priority because no surviving decision-relevant neural-memory bottleneck has been demonstrated",
        ),
        candidate(
            "candidate_e_hierarchical_world_decision_model",
            "Candidate E — hierarchical world-model and decision-model architecture",
            "Separate slow strategic abstraction from fast operational dynamics so planning capacity is spent only where long-horizon structure exists.",
            {
                "high_level": "g_t = f_hi(g_{t-1}, z_t, a^high_{t-1}) strategic/option state",
                "low_level": "z_{t+1} ~ p_lo(. | z_t, a^low_t, g_t)",
                "option_policy": "pi_hi(o|z_t,g_t) selects bounded options; pi_lo(a|z_t,o) selects operational actions",
                "value": "V(z,g,o) estimates multi-horizon economic utility and downside with defer/approval constraints",
            },
            [
                "small recurrent or transformer encoder for high-level state",
                "low-level transition/prediction networks",
                "option/value/reward heads",
            ],
            [
                "hierarchical constraint/approval rules",
                "cash-flow accounting identities",
                "planner/search wrapper with strict depth limits",
                "statistical uncertainty/defer controls",
            ],
            "evidence/state -> low-level dynamics posterior -> high-level option abstraction -> bounded simulation/planning -> risk/approval filter -> action recommendation or defer",
            [
                "multistep world-model proper score",
                "option/outcome prediction",
                "offline policy evaluation only with valid propensities/identification",
                "calibration and downside-sensitive objectives",
            ],
            [
                "longitudinal states/outcomes",
                "explicit decisions/actions for decision/policy layers",
                "cost/constraint/harm labels",
            ],
            {
                "total_parameters": "EST 300k-1.5M; not CPU-appropriate for full-scale training without authorization",
                "cpu_fit": "specification only locally; tiny diagnostic possible only after bottleneck evidence",
            },
            "high/low inference O(T_hi + T_lo) plus planner O(b^H); worst cost dominated by search breadth/depth",
            "EST hundreds of MB under nontrivial planning; violates current resource posture unless severely bounded",
            [
                "hierarchy adds complexity without measurable long-horizon bottleneck",
                "compounding model error invalidates deep plans",
                "reward hacking/myopic price-aggression style artifacts recur",
                "resource use crowds out evidence acquisition",
            ],
            [
                "rules-plus-shallow-validated rollouts",
                "structured probabilistic Candidate A",
                "non-hierarchical compact world model Candidate B",
                "current deterministic operating baseline",
            ],
            "A hierarchical model improves long-horizon calibrated outcomes and decision quality over shallow structured/rule baselines under matched compute only where measurable long-horizon structure exists; otherwise hierarchy is rejected.",
            common_gates + ["validated long-horizon bottleneck", "real decision-outcome corpus", "operator compute authorization"],
            "low current priority despite conceptual appeal because evidence and compute prerequisites are missing",
        ),
    ]
    return {
        "schema": "neural-candidate-architecture-specs-v1",
        "generated_at_utc": "2026-12-11T21:40:00Z",
        "baseline_commit": commit,
        "program_qualification_status": "NO_QUALIFIED_ARCHITECTURE",
        "candidate_selection_rule": "maintain competing hypotheses; select only after measured bottleneck, passing identifiability gate, legitimate evidence and matched-resource baseline comparison",
        "implementation_boundary": {
            "implementation_authorized": False,
            "training_authorized": False,
            "integration_authorized": False,
            "reason": "formal neural re-entry remains gated; these are specifications not approved implementation targets",
        },
        "negative_evidence_preserved": [
            "JEPA input-integrity failure/deprioritization remains in force",
            "hidden-lag SSM/GRU negative result remains in force",
            "ordering-endpoint ranker advantage is artifact-scoped and not entrepreneurial intelligence",
        ],
        "candidates": entries,
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--commit", default="2b39fea604a625e1e24b2ecba79fd97129a9239d")
    args = ap.parse_args(argv)
    digest = atomic_write_json(OUT, specs(args.commit))
    print(json.dumps({OUT: digest}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
