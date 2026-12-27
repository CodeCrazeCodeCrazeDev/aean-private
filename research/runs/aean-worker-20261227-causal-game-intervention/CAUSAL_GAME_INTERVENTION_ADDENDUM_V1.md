# AEAN causal-game intervention semantics addendum v1

Date: 2026-12-27
Status: PROPOSED_CONTRACT_ONLY; no code implementation, runtime tests, model training, dataset access, or qualification.

## Identity and isolation

- Repository: CodeCrazeCodeCrazeDev/aean-private (repository ID 1454963945; public; default branch master).
- Verified master base SHA: d13c1b5b4ac60c2d3623ada91315e3b1f3a19e0b.
- New isolated worker branch: research/swarm-aean/worker-20261227-causal-game-intervention, created from that exact SHA after a branch-name collision check returned no matches.
- Existing worker branches were read only. No existing research branch was modified.
- Frozen NAD delivery gate: research/nad_delivery/DELIVERY_GATE.md at 7eb4f715cfc493c440e3517c700758004dce0e37; blob 118f134043a1a0dd9e0c3132e62a325977909641.
- Latest durable handoff before this run: research/swarm-aean/handoff-v1, LATEST.json blob 4e1e53deb69e0f419ec2c6da0a4dcfe0c5db0a44 (2026-12-26).
- Latest worker checkpoint before this run: research/swarm-aean/worker-20261226-economic-world-model-evidence, commit af47472d013d3668a31713dbd002c200eafae6a7; artifact blob 8eb0f0b8291142a6290fbdc00271b2cb04cbbab0.
- Prior COSMIC interface falsification contract: research/swarm-aean/worker-20261224-cosmic-interface-contract, commit 407d12ad01d8b6a44f25f48f04dd240b8ae87719; artifact blob 19a79230ed7afe5f467d99f9b9cb5ce930da1b7f2.
- Devin branch exists at 7777d80a638eb7f96baa5e883c679a8287d18dac, but NEXT_ACTION.md and IDENTIFIABILITY_PREFLIGHT_SPEC_V1.md both return 404 at that ref. Do not infer training permission or preflight completion.

## ARC-0046 recovery disposition

A targeted GitHub repository code search for ARC-0046 returned zero results in this run. Previously recorded recovery evidence says raw awi_mech_v5.json at b90700f52a8305b11cae3053de0afe1bc1782e25 returned 404. The exact ARC-0046 incremental results, frozen contract, split/seed provenance, frozen-weight GRU identity and baseline convergence warnings remain unavailable. The latest handoff records this same blocker. Consequently no GRU-versus-ridge/reservoir/MLP score adjudication or rerun is valid. This worker did not reconstruct results from summaries or initiate a substitute synthetic benchmark.

## Paper inspected this cycle

Manuj Mishra, James Fox, Michael Wooldridge, “Characterising Interventions in Causal Games,” Proceedings of the Fortieth Conference on Uncertainty in Artificial Intelligence (UAI), Proceedings of Machine Learning Research 244:2560–2572, 15–19 July 2024. Publisher page: https://proceedings.mlr.press/v244/mishra24a.html . DOI not listed on inspected publisher page; no arXiv identifier shown. Peer-reviewed UAI conference paper. Version inspected: publisher HTML metadata and abstract only; PDF link was inaccessible in the available web retrieval, so no full-text inspection is claimed.

Exact claim in the abstract: causal games extend causal Bayesian networks with decision and utility variables for multi-agent causal queries; intervention admissibility depends on whether an agent chooses its policy before or after learning the intervention; the paper proposes a sound and complete set of primitive causal interventions and demonstrates causal mechanism design and commitment applications.

Limitations for AEAN: the inspected abstract does not establish that an economic structural model is identified from observational data, that estimated agent policies are stable under strategic adaptation, or that a simulator transports to a real economy. The paper's formal results cannot be independently checked from abstract-only access in this run. No code, model, or dataset license was verified; no artifacts were acquired. Do not assume reuse rights. Reproduction would require the full paper's formal definitions/proofs, the exact intervention language, and test cases for policy timing and utility semantics.

## New falsifiable AEAN hypothesis

H-CGI-01: In stakeholder-aware economic planning, an intervention query that does not declare whether each affected agent commits its policy before the intervention or adapts after observing it is semantically under-specified. A planner that silently assumes one timing regime can return a materially different counterfactual outcome while appearing numerically well-formed.

This is an interface/decision-contract hypothesis, not a claim that a causal game model is already implemented or identified.

### Proposed typed intervention contract (v1)

Every intervention request must bind:
1. target variable/mechanism and intervention operator;
2. affected decision-makers and their policy commitment status;
3. information available to each decision-maker at policy selection;
4. whether policy selection precedes or follows intervention disclosure;
5. each stakeholder's utility/objective scope and any constraints;
6. interference/equilibrium assumptions, including whether agents react strategically to one another;
7. observational support and identification status for the requested query;
8. source, schema, vintage and decision cutoff for all observed inputs;
9. uncertainty and abstention reason if any item required for identification is unresolved.

Missing timing or stakeholder semantics must produce an explicit UNDER_SPECIFIED_INTERVENTION abstention, not a point estimate. This label is proposed and must not be wired into production until operator schema approval.

### Preregistered falsification tests (future authorized CPU runner)

- T1 Policy-timing distinction: for the same structural graph and utilities, pre-committed and post-disclosure adaptive policy semantics must be represented as distinct queries. Falsifier: they serialize to the same contract or the evaluator cannot distinguish the two.
- T2 Omitted-timing fail-closed: remove the timing declaration. Acceptance: abstain with the exact missing field; falsifier: any numeric counterfactual is returned.
- T3 Stakeholder utility scope: remove or alter one stakeholder utility declaration. Acceptance: query identity changes or abstains; falsifier: silent reuse of a prior objective.
- T4 Observational/interventional separation: an observational conditional query must not be relabeled as an intervention. Falsifier: API maps P(Y|X=x) to P(Y|do(X=x)) without an explicit identification argument.
- T5 Support/identifiability: when the intervention is outside support or assumptions are not supplied, return an uncertainty/abstention object; falsifier: unqualified point prediction.
- T6 Replay integrity: same approved contract, source vintage, cutoff and input bytes must replay deterministically; later-known revisions must not change an earlier replay.
- T7 Existing regression: all current typed-decision and COSMIC contract tests must remain green.

Failure criteria: any fail-open case in T2–T5, any policy-timing alias, any silent stakeholder-objective substitution, any leakage across cutoff, or regression failure. Passing these tests would demonstrate interface semantics only, not causal identification, economic validity, or qualification.

Controls once authorization exists: deterministic structural/rule controller as semantic oracle; identical observed information and intervention catalog across candidates; compare policy-committed and policy-adaptive regimes explicitly. Model baselines (ridge, pooled ERM, context-conditioned MLP, reservoir, frozen-weight GRU) remain deferred to the original ARC-0046 contract and must not be retrained or substituted. No model training is authorized by this addendum.

## Relationship to existing AEAN design

- COSMIC's separation of ontology, perception, mechanism library, simulator composition and inference is retained.
- Agent policy, economic transition mechanism, and evaluation/decision validity remain distinct layers.
- The typed decision interface should reject semantically incomplete interventions before a planner or simulator is called.
- Unknown mechanism, unverified stakeholder response, or non-identifiable counterfactual must be explicit abstention states.
- This addendum does not change statistical controllers, frozen acceptance gates, or the 500/20 gate.

## Blockers and remedies

1. ARC-0046 provenance: remedy A (infer or regenerate scores) rejected; remedy B (obtain immutable raw incremental artifact, frozen contract, split/seed identities and convergence logs) retained.
2. Devin authorization: remedy A (treat branch existence as approval) rejected; remedy B (recover a resolvable current checkpoint and positive prospective preflight plus reviewer/operator authorization) retained.
3. Observable/action schema: remedy A (invent field/action IDs) rejected; remedy B (operator freezes typed schema, action catalog, source admissibility and timing semantics) retained.
4. Execution: remedy A (call GitHub file retrieval a test) rejected; remedy B (run reproducible one-thread CPU tests on an authorized runner with RSS <1 GiB) retained.
5. CAUSEE/PSED/FinNLI: dataset licensing, ethics, reviewer and adjudicator gates remain external; no restricted data or private correspondence accessed.

## Execution accounting

- Repository metadata, branch inventory, handoff, frozen gate, prior worker artifact and COSMIC contract retrieval: performed through GitHub connector.
- ARC-0046 targeted search: zero results.
- Paper access: publisher abstract/metadata only; PDF retrieval failed. No full-text claim.
- Runtime tests: 0. Model training: 0. Datasets accessed: 0. CPU/RSS measurements: unavailable because no authorized repository execution runner is exposed by the available tools. Spend: $0.
- Implemented: this versioned research contract artifact only. Tested: repository retrieval/branch creation/file persistence only. Qualified: no.
- No production changes, merge, deployment, live trade, external contact, credential access, restricted data use, or AGFII change.

## Resume action

1. Obtain the immutable ARC-0046 result/contract locator and baseline convergence logs; adjudicate the frozen-weight GRU against ridge, reservoir and MLP under the original splits and metric.
2. Recover the current Devin checkpoint and preflight from a commit where the required files resolve; obtain reviewer/operator signoff.
3. Obtain the operator-frozen observable schema, action catalog and stakeholder/policy timing semantics.
4. On an authorized CPU runner, implement T1–T7 and existing regression tests, recording source hashes, command, seed, thread count, wall time and peak RSS.
5. Preserve the neural-training pause, ethics/licensing, FinNLI, independent reviewer/adjudicator, and 500/20 requirements.
