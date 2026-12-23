# AEAN bounded research checkpoint — causal value / ARC-0046 recovery v1
Date: 2026-12-23
Status: DOCUMENTARY_RESEARCH_CHECKPOINT; NO_RUNTIME_EXECUTION; NOT_QUALIFIED

## Repository and frozen identity
- Repository: CodeCrazeCodeCrazeDev/aean-private (repository ID 1454963945; public; default branch master).
- Base SHA used for this isolated branch: d13c1b5b4ac60c2d3623ada91315e3b1f3a19e0b. This SHA was previously verified as master head in the 2026-12-21 worker checkpoint; no claim is made that it is the current master head on 2026-12-23.
- New isolated branch: research/swarm-aean/worker-20261223-value-causal-contract.
- Frozen NAD delivery gate: 7eb4f715cfc493c440e3517c700758004dce0e37. Its acceptance distinctions remain engineering-ready / trainable / trained / evaluated / qualified. It explicitly preserves Devin's training pause and requires operator schema, positive prospective identifiability preflight, reviewer/operator signoff and existing external gates.
- Existing handoff branch: research/swarm-aean/handoff-v1. The fetched pointer blob at this run had SHA 27f8f7f95b1a5e9486fe107b5752a15f9c094c08 and recorded the 2026-12-21 vintage-preflight checkpoint. This run did not modify the handoff branch.

## ARC-0046 recovery — one targeted attempt this cycle
- GitHub repository code search for ARC-0046: zero results.
- GitHub commit search for ARC-0046: zero results.
- Fetch of the expected 2026-12-22 worker path research/runs/aean-worker-20261222-arc0046-recovery/ARC0046_RECOVERY_V2.md on research/swarm-aean/worker-20261222-arc0046-recovery: 404.
- The 2026-12-21 checkpoint independently records missing ARC-0046 raw incremental results/contract and a prior 404 for raw AWI-MECH-V5 path. These are not substitutes for ARC-0046.
- Result: GRU versus ridge/reservoir/MLP adjudication remains impossible. No metrics have been reconstructed. No additional blind retries this cycle.

## Paper inspected and deduplicated literature record
Biwei Huang, Kun Zhang, Mingming Gong, Clark Glymour, “Causal Discovery and Forecasting in Nonstationary Environments with State-Space Models,” arXiv:1905.10857, submitted 2019-05-26; arXiv record/preprint and supplementary material inspected in full-text HTML at https://arxiv.org/abs/1905.10857. Version: arXiv version displayed by the accessible record; the record does not expose a DOI or peer-reviewed venue in the inspected metadata, so peer-review status is unverified and no DOI is asserted. License: no explicit reuse license established from the inspected record; do not redistribute source or data.
- Exact claim: under an acyclic instantaneous causal graph, time-varying causal coefficients with the specified autoregressive evolution and stationary additive errors, the authors prove identifiability of causal order/parameters for sufficiently long series; their model also allows changing noise variance and edge appearance/disappearance in its broader formulation. Forecasting is formulated as Bayesian inference using the learned time-varying causal model.
- Limitations: identifiability is conditional on strong structural assumptions (acyclicity, independent coefficient evolution and specified noise conditions); latent confounding or simultaneous mechanism co-movement can invalidate the interpretation. The paper's claims do not imply identification in observational economic panels generally. Full reproduction requires exact simulator/estimator settings, data and implementation; none were executed here.
- Literature-to-hypothesis update: an AEAN mechanism-inference candidate should not emit a unique causal graph merely because a context-conditioned latent state improves forecast fit. It should expose assumption checks and an unresolved/abstain state when mechanism variation is not sufficiently independent or graph acyclicity is not supported. Candidate evidence must compare against pooled ERM, ridge, context-conditioned MLP and rules/VoI on the same observable information, with entity-disjoint chronological holdout and explicit mechanism-change tests. This is a proposed test contract, not an experiment result.
- Related recent decision-theory item located: Olav Benjamin Vassend, “A Causal Markov Condition for Value,” UAI 2026, PMLR 337:6862–6884. Publisher abstract inspected, not full paper. It proposes value-independence and a Bellman-type recursion on causal DAGs. This supports separating causal outcome uncertainty from stakeholder utility/value structure, but is not yet a verified implementation or empirical result. https://proceedings.mlr.press/v337/vassend26a.html

## Bounded work unit decision
Highest-value feasible action was evidence recovery plus a literature-grounded falsifiable design, because no raw ARC-0046 result/contract or approved executable environment is available. Training remains prohibited by the binding pause. Synthetic replacement experiments were not created.
Predefined failure criteria for any future context-conditioned mechanism inference:
1. Causal graph claims persist when mechanism/context changes violate the stated identifiability assumptions.
2. The model's uncertainty/abstention fails to rise on non-identifiable or out-of-support contexts.
3. Forecast gains vanish against matched-information ridge/pooled ERM/context-MLP controls on entity-disjoint chronological holdout.
4. Changing post-cutoff revisions alters an earlier replay.
5. Counterfactual outputs are emitted without an explicit identification basis.
6. Stakeholder utility is conflated with factual outcome probabilities, or action rankings change under a utility-only change when they should be invariant at the outcome-model layer.
No test was run against these criteria in this cycle.

## Blockers and remedy comparison
- Evidence/provenance: ARC-0046 artifact and frozen contract locator unavailable. Remedy A (reconstruct from summaries) rejected because it fabricates evidence; remedy B (obtain immutable artifact/commit locator from coordinator/operator, then fetch exact bytes) selected.
- Authorization: Devin current neural checkpoint/preflight and operator-frozen observable schema/action catalog not verified. Remedy A (invent a generic schema or train synthetic endpoint) rejected; remedy B (wait for frozen schema/preflight and external signoffs) selected.
- Execution: no repository checkout/CPU test runner is exposed through the connected GitHub tools in this run. Remedy A (claim connector reads as tests) rejected; remedy B (use an authorized CPU runner when made available) selected.
- Dataset and governance: CAUSEE/PSED/FinNLI permissions, ethics, independent reviewer/adjudicator and 500/20 requirements remain unresolved as previously recorded. No restricted data was accessed and no outreach was made.

## Execution accounting
- GitHub reads: repository metadata, branch inventory, frozen delivery gate, handoff pointer, 2026-12-21 checkpoint and existing K3/EFM audit.
- ARC-0046 targeted recovery: 2 searches + 1 expected-path fetch; no artifact.
- Runtime tests: 0. Training: 0. Dataset access: 0. CPU thread/RSS: not measurable because no runtime. Spend: $0.
- Implemented: documentation checkpoint only. Tested: no runtime tests. Qualified: no.

## Resume pointer
1. Obtain exact ARC-0046 artifact/contract commit or path from its owner; then perform one exact fetch and adjudicate the frozen GRU against ridge, reservoir and MLP using original split/seeds and resolving convergence warnings.
2. Obtain verified Devin neural checkpoint + preflight and operator-frozen schema/action catalog.
3. Obtain authorized CPU execution environment; only then execute existing regression tests and preregistered observable mask/as-of/vintage replay tests.
4. Preserve all frozen 500/20, licensing, ethics, FinNLI, reviewer/adjudicator and independent qualification gates. No model training or architecture promotion before authorization.
