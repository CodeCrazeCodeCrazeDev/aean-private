# AEAN research checkpoint — economic-world-model evidence audit v1
Date: 2026-12-26
Status: LITERATURE_REVIEW_AND_PREREGISTRATION_ONLY; no runtime experiment, training, or qualification.

## Identity and recovery
- Repository: CodeCrazeCodeCrazeDev/aean-private; repository ID 1454963945; public; default branch master.
- Latest visible master commit from connector recent-commit listing: d13c1b5b4ac60c2d3623ada91315e3b1f3a19e0b (2026-12-09T15:58:22Z). No newer master commit was returned.
- New isolated branch: research/swarm-aean/worker-20261226-economic-world-model-evidence, created from exactly d13c1b5b4ac60c2d3623ada91315e3b1f3a19e0b after branch inventory confirmed the name absent. No existing branch changed.
- Frozen NAD delivery gate: research/nad_delivery/DELIVERY_GATE.md at 7eb4f715cfc493c440e3517c700758004dce0e37; current blob SHA 118f134043a1a0dd9e0c3132e62a325977909641.
- Stable handoff branch: research/swarm-aean/handoff-v1; LATEST.json current blob SHA e75f8e799c8842939aec87f48d65a90bec35592d; status remains ARC0046 blocked / documentary pivot / no runtime tests.
- Latest worker artifact: research/swarm-aean/worker-20261225-arc0046-pivot, commit 67c095e2de0ccc276a47c8cf36108fee5bab01c7. Its recovery report fetched and read.
- Latest prior technical contract: research/swarm-aean/worker-20261224-cosmic-interface-contract, commit 407d12ad01d8b6a44f25f48f04dd240b8ae87719; COSMIC_INTERFACE_FALSIFICATION_CONTRACT_V1.md fetched and read.
- Devin branch name exists, but NEXT_ACTION.md and IDENTIFIABILITY_PREFLIGHT_SPEC_V1.md both returned 404. Current binding preflight and branch head are not verified.
- ARC-0046 code search again returned zero matches. This is a single targeted recovery attempt this cycle; no inference from summaries.

## Frozen constraints
The NAD delivery gate requires observable schema, masks/provenance/time cutoff, domain state encoder, interchangeable backbone, typed output heads, uncertainty/abstention, deterministic initialization, objective, inference API, tests and manifest. It explicitly distinguishes engineering-ready, trainable, trained, evaluated and qualified. Neural optimization remains blocked by the Devin pause, identifiability preflight, operator/reviewer authorization and data/ethics gates. Preserve 500/20, FinNLI, independent reviewer and adjudicator requirements.

## Literature-to-hypothesis registry additions

### 1. Economic World Model
Qirui Mi, Yujia Ming, Bo Li, Haifeng Zhang. “Economic World Model.” arXiv:2611.32663v1, submitted 2026-11-24. https://arxiv.org/abs/2611.32663 ; DOI not listed in inspected record.
- Inspection: abstract/metadata HTML only this cycle; no full PDF inspection. Preprint; peer-review status not established.
- Exact reported claims: framework separates agent-behavior simulation, economic-transition learning and systematic micro-to-macro evaluation; abstract reports 94.9% household consumption-distribution overlap, GDP tracking, reproduction of a benchmark life-cycle model's short-run borrowing-to-consumption transmission, and 10.29% higher simulated GDP for LLM-assisted planning in an epidemic shock.
- Limitations: all reported results are within the authors' model/benchmark setting; abstract does not establish external causal identification or transportability. No code/data license verified; no code/data acquired. Reproduction requires exact micro/macro sources and permissions, vintage definitions, calibration details, policy-learning protocol, splits and intervention assumptions.
- Hypothesis: AEAN should expose three independently testable layers (agent policy, transition mechanism, evaluation/decision) and prohibit a forecast or simulator-fit score from serving as a counterfactual-identification score.

### 2. WonderEcon
Jing Qian, Boyu Liu, Wenyuan Gu, Hang Ruan, Cheng Huo, Junjie Yang, Mingyu Deng, Jiale Han, Benyou Wang. “WonderEcon: An Interactive LLM-Agent System for Simulating Economies.” EMNLP 2026 System Demonstrations, pp. 818–829, October 2026. DOI: 10.18653/2026.emnlp-demos.77. https://aclanthology.org/2026.emnlp-demos.77/
- Inspection: ACL Anthology full metadata/abstract and publication record inspected; PDF itself not inspected this cycle. Peer-reviewed conference system-demonstration publication; Best Demo Paper per Anthology record.
- Exact abstract claims: economic-rule-grounded multi-agent loop across households, firms, commercial banks, central bank and government; five markets; observable four-step agent decision pipeline; directional plausibility against six economic principles across four LLMs; 33 participant satisfaction study.
- Code: public repository https://github.com/Planet-300894/WonderEcon ; README identifies code as Apache-2.0 and assets as CC-BY-4.0 with third-party outdoor-scene model exceptions. This licenses reuse of the stated code/assets subject to terms, not the underlying news, data, models or third-party assets.
- Limitations: directional plausibility on one interest-rate hiking scenario and user satisfaction do not establish parameter identification, calibrated uncertainty, out-of-domain counterfactual validity, or macroeconomic predictive superiority. A human replacing one agent is a controlled simulator intervention, not automatically an identified real-world causal effect.
- Hypothesis: use explicit economic invariants and observable agent-decision traces as simulator integrity controls, but compare causal claims against known structural mechanisms and held-out interventions; do not treat LLM-generated behavioural realism as truth.

### 3. ABIDES-Economist (registry comparator)
Kshama Dwarakanath, Svitlana Vyetrenko, Peyman Tavallali, Tucker Balch. “ABIDES-Economist: Agent-Based Simulation of Economic Systems with Learning Agents.” arXiv:2402.09563, submitted 2024-02-14; later revision indicated 2025 in secondary record. https://arxiv.org/abs/2402.09563 ; DOI 10.48550/arXiv.2402.09563.
- Inspection this cycle: abstract-level public result only; no full text, source license or dataset license verified.
- Claim: heterogeneous households, firms, central bank and government with rule-based or learned agents and stylized-fact calibration.
- Limitation: simulator output is not external observational evidence; RL learning may optimize internal objectives while retaining simulator misspecification. Reproduction requires exact simulator version, policy training, calibration and scenario definitions.
- Hypothesis: retain a rule-based agent simulator as a falsification/control environment, but require external data evidence before interpreting simulator outcomes as real economic mechanisms.

## Falsifiable AEAN benchmark proposal — not executed or authorized
Question: Does an explicit separation of (A) observable agent policy, (B) economic transition and (C) evaluation/decision validity reduce false counterfactual confidence relative to a monolithic predictor?

Proposed common-information design, pending authorized benchmark contract:
- Data: only a benchmark with documented redistribution/research terms and explicit release-vintage metadata. No CAUSEE/PSED or other restricted source without written permission and ethics determination.
- Split: entity-disjoint chronological train/validation/test; test locked before model selection; report source/vintage cutoff and overlapping entities.
- Candidate/control: deterministic structural/rule model; pooled ERM; ridge; context-conditioned MLP; reservoir; existing frozen-weight GRU only when its original ARC-0046 artifact/contract is recovered. Do not retrain the frozen GRU.
- Metrics: state/outcome predictive loss, calibration/coverage and abstention, mechanism identification only where structurally identifiable, decision regret under known utility, accounting/invariant violations, and counterfactual error against a pre-specified structural oracle where valid.
- Ablations: remove context; remove mechanism constraints; hide agent heterogeneity; remove as-of vintage controls; collapse policy and transition heads.
- Leakage tests: post-cutoff revisions cannot change replay; entity IDs do not cross splits; future outcomes and labels are absent from features; intervention assignment is not leaked; unknown schema/mechanism must fail closed.
- Failure criteria: any leakage; any invalid intervention presented as identified; material invariant violations; worse calibration/coverage than controls; apparent gains vanish on entity/time holdout; any benchmark source lacks explicit permission. No pass is qualification.
- Resource cap if authorized: one CPU thread, process RSS <1 GiB, no paid compute. Record wall time, peak RSS, CPU thread count, hashes, seed and commands.

## Why no implementation or run was performed
- ARC-0046 raw incremental artifact, frozen acceptance contract, split/seed provenance and baseline convergence logs remain unavailable.
- Devin branch's two required preflight files still 404; no valid training authorization can be established.
- Operator-frozen observable schema/action catalog remains missing.
- Current connector provides GitHub file/branch operations, not an authorized repository checkout and CPU process execution runtime. No tests can honestly be reported from file retrieval.
- Remedy A (infer metrics from summaries or substitute a fresh synthetic endpoint) rejected. Remedy B (obtain exact immutable artifact/contract and verified authorization, then execute original contract) retained.
- No code, weights, data, or training modified. Spend $0. Runtime tests 0. RSS/CPU profiling not available. Qualified: no.

## Next action
1. Coordinator/operator supplies exact ARC-0046 raw artifact + frozen contract commit/path + convergence warnings.
2. Verify current Devin checkpoint and prospective preflight from a commit where files resolve.
3. Obtain operator-frozen observable schema/action catalog and data source admissibility.
4. Obtain authorized CPU runner; then run original frozen GRU/ridge/reservoir/MLP adjudication with original splits/seeds. Do not retrain GRU or weaken frozen gates.
5. Only after those gates, implement strict ID-keyed observable adapter and run COSMIC falsifiers.

## Provenance
- Research date: 2026-12-26.
- Web lookups: arXiv/ArcXiv metadata for arXiv:2611.32663 and 2612.24956; ACL Anthology publication record; WonderEcon GitHub README/license summary; ABIDES-Economist abstract record.
- No paper text, model weights, dataset or private correspondence redistributed in this checkpoint.
- This artifact is a literature/preregistration checkpoint, not experiment evidence.
