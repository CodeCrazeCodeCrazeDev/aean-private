# AEAN bounded research checkpoint — COSMIC/observable contract audit v1

Date: 2027-01-02
Status: PAPER_INSPECTED; CONTRACT_DESIGN_ONLY; ARC0046_UNAVAILABLE; NO_MODEL_EXECUTION; NO_TRAINING; NOT_QUALIFIED.
Repository: CodeCrazeCodeCrazeDev/aean-private (GitHub repository ID 1454963945).
Verified base commit: d13c1b5b4ac60c2d3623ada91315e3b1f3a19e0b.
Frozen delivery gate: 7eb4f715cfc493c440e3517c700758004dce0e37; file blob 118f134043a1a0dd9e0c3132e62a325977909641.
Stable handoff branch: research/swarm-aean/handoff-v1; pre-update LATEST.json blob 72d1a084dca93375fd42deacd8b93c9465f794e6.
Prior worker checkpoint: research/swarm-aean/worker-20270101-observable-adapter-contract, commit ad423d3247980a9b291a9560eca552c37e95e242.

## Work unit and gates

Objective: perform one bounded ARC-0046 recovery attempt, then pivot to a paper-driven, no-training critical-path analysis of the economic world-model contract. Failure criteria: (1) no exact raw ARC-0046 payload and frozen contract; (2) no reproducible split/seed/checkpoint identity for the GRU; (3) any proposal conflates observational prediction with intervention response; (4) schema omits units, availability, provenance or time cutoff; (5) unsupported causal claims are not mapped to unknown/abstain. No architecture is promoted by this work.

## ARC-0046 recovery outcome

A targeted fetch of the previously cited exact raw blob SHA b90700f52a8305b11cae3053de0afe1bc1782e25 via the GitHub blob endpoint returned HTTP 404 NOT_FOUND. This is one recovery attempt in this cycle; no further guessed paths were tried. The current handoff's ARC-0046 record remains BLOCKED_UNAVAILABLE. Missing evidence remains: incremental raw results, frozen acceptance contract, split/seed provenance, frozen GRU checkpoint identity, and ridge/reservoir/MLP convergence-warning logs. Therefore the requested GRU adjudication was NOT PERFORMED. No baseline ranking or convergence interpretation is inferred.

## Paper actually inspected

Arnau Quera-Bofarull, Sebastian Towers, Sophia Davies, Maarten Scholl, José Moran, François Lafond, Luca Mungo, Anton Pichler, Dan Eichelsdoerfer, Eric Beinhocker, J. Doyne Farmer. “A scalable architecture for learning economic world models.” arXiv:2612.31123v1, dated 18 Dec 2026; PDF title page dated 21 Dec 2026. Full 21-page PDF inspected: https://arxiv.org/pdf/2612.31123. DOI not stated in the inspected record. Peer review: no peer-reviewed venue established; treat as arXiv preprint/vision paper, not a validated benchmark result.

Exact paper claims inspected:
- COSMIC proposes five elements: economic ontology, perception layer, reusable mechanism library, composed simulators, and inference engines.
- It proposes three nested loops: control, within-family learning, and meta-learning/structural revision.
- The authors argue that known institutional/physical rules should be encoded while uncertain behavioral mechanisms are inferred; they describe the economy as a “gray box”.
- They illustrate with a Texas electricity-market simulator and state that their hand-built simulator's price predictions beat foundation models; this is an author-reported application claim, not an independently verified result in this work.
- They emphasize partial observability, slow data generation, nonstationarity, policy/agent adaptation (Lucas critique), and the difference between historical prediction and response to interventions.
- Their ontology example enforces typed entities, units, relations and constraints before simulation.

Limitations and applicability:
- This is primarily a methodology/vision paper; it does not supply a frozen public AEAN-compatible benchmark, independent replication, or evidence that the proposed architecture outperforms simple controls in AEAN tasks.
- Electricity-market mechanisms and dense operational records do not establish transfer to household, firm, labor or policy domains.
- Simulator-trained inference can inherit simulator misspecification. Agreement with the simulator is not evidence that the simulator represents the real economy.
- A mechanism library risks encoding expert assumptions as facts; each mechanism needs provenance, scope, versioning, uncertainty and an explicit unknown alternative.
- Stakeholder objectives, distributional effects, strategic adaptation and causal identification remain domain-specific; a scalar aggregate reward is insufficient.
- License: the inspected PDF did not state a code, model-weight or dataset license. No paper assets or data were downloaded/reused. Do not infer an open-source license from arXiv availability.

## Literature-to-hypothesis registry addition

Dedup key: arXiv:2612.31123v1.
H-AEAN-COSMIC-01 (PROPOSED): represent known economic rules as versioned, typed, provenance-bearing mechanisms, and represent uncertain mechanisms as explicit competing hypotheses with posterior/uncertainty and an unknown state. The inference interface must not silently turn simulator assumptions into empirical facts.
H-AEAN-COSMIC-02 (PROPOSED): separate three evaluation targets: (a) predictive fit under observed policy, (b) response to supported interventions, and (c) stakeholder-aware decision quality under declared objectives/constraints. A win on (a) cannot qualify (b) or (c).
Falsifiers: if mechanism version changes cannot be traced to a source; if held-out real outcomes are used to revise the simulator before evaluation; if unsupported actions receive confident counterfactual predictions; or if stakeholder constraints are collapsed into an undocumented scalar objective, reject the design.

Comparison with existing CausalArena registry (arXiv:2609.11897v1, recorded in 2027-01-01 worker checkpoint): CausalArena argues for broad causal benchmark families and reports family-dependent rank shifts; COSMIC emphasizes domain ontologies, simulator composition and model revision. Neither establishes AEAN superiority. They imply complementary tests: diverse causal mechanism families plus domain-grounded, versioned mechanisms and an explicit simulator-to-real discrepancy loop. Avoid benchmark contamination and do not adopt either benchmark without source/license and evaluation-contract review.

## Critical-path design finding

The existing pinned K3/EFM/typed-decision machinery (Devin source commit 7777d80a638eb7f96baa5e883c679a8287d18dac; blobs model_v1.py 12c95daf852fadde6cc8a443082d362aaf912900 and typed_decision.py ac13f6edd4ed64bb4b2bd1e5dc62b64a43574ed2) is explicitly untrained. It has a finite recommend/defer/abstain grammar and a generic tensor/state surface, but not an approved economic ontology or adapter contract. The 2027-01-01 worker audit found missing operator-approved field identities/units, time and cutoff semantics, missingness, source provenance/admissibility, action preconditions, intervention status, and reason-coded unknown-mechanism status. This work did not alter that source.

Proposed contract delta (design only):
1. Versioned ontology registry: entity/relationship/field IDs, units, admissible ranges, constraints, source provenance, validity intervals and deprecation rules.
2. Observation envelope: event time, ingestion time, decision cutoff, horizon, value, availability mask, quality/uncertainty, source and transformation lineage.
3. Mechanism envelope: mechanism ID/version, domain and context, assumptions, required observables, action scope, evidence class, calibration/validation history, known failure regimes, and unknown alternative.
4. Action envelope: stable ID, typed parameters/units, preconditions, reversibility, affected stakeholders, constraints, and observed-versus-proposed intervention marker.
5. Claim envelope: predictive/associational/interventional class, support/overlap diagnostics, assumption-set ID, mechanism posterior/unknown probability, uncertainty and reason-coded abstention.
6. Evaluation separation: entity-disjoint chronological prediction; intervention tests only on admissible supported interventions; stakeholder objectives reported separately with regret/fairness/constraint-violation measures.

This is not an approved schema and must not be implemented against invented field definitions. The operator-approved schema/action catalog and authoritative Devin adapter contract are still required.

## Experiment decision

No training or synthetic benchmark was run. The existing Devin pause and positive prospective identifiability preflight plus operator/independent reviewer authorization remain binding. CAUSEE/PSED remain inadmissible until source-specific permission and ethics determinations are documented. FinNLI remains gated on two financial reviewers and an adjudicator. Independent reviewers and the 500/20 gate remain unchanged.

Potential future ARC-0046 adjudication requires the exact raw result and frozen contract, including model/checkpoint hash, split IDs, seeds, objective, preprocessing, all baseline logs and convergence warnings. The comparison must preserve matched information and original split/seed; inspect convergence and numerical conditioning before interpreting ridge/reservoir/MLP results. Do not retrain the frozen GRU or substitute new data under the old contract.

## Execution and resource record

Executed GitHub connector source retrieval and full PDF inspection only. No local Python process, CPU tests, forward pass, model inference, benchmark, training, dataset acquisition, CPU/RSS/latency/throughput measurement, or branch checkout occurred. Resource measurements are NOT MEASURED. Additional spend: USD 0. No production, deployment, merge, AGFII or external side effects.

## Blockers and remedies

- Evidence blocker: ARC-0046 raw blob unavailable (404), contract and checkpoint/split identities absent from accessible handoff.
- Scientific/governance blocker: approved observable schema/action catalog and authoritative adapter contract absent.
- Authorization blocker: neural-training pause; positive prospective preflight and operator/reviewer authorization absent.
- Data/legal/ethics blocker: restricted economic datasets lack completed source-specific admissibility/ethics record.
- Review blocker: independent reviewers/adjudicator and FinNLI two-reviewer-plus-adjudicator process incomplete.

Remedy A: infer the GRU result from summary or recreate it on guessed data — rejected, because it destroys frozen-contract fidelity.
Remedy B: invent an ontology and adapter schema — rejected, because semantic defaults would be unauthorized and could silently corrupt data.
Remedy C: preserve the exact blockers, add paper-derived falsifiable contract hypotheses, and request the missing authoritative inputs before any implementation or training — selected.

## Resume pointer

1. Coordinator/operator supplies exact ARC-0046 raw object/contract references and frozen GRU checkpoint/split/seed metadata; then perform the original adjudication only, including convergence diagnostics.
2. Supply approved observable schema, action catalog, source admissibility matrix and authoritative Devin adapter contract.
3. Only then implement a pure deterministic adapter and its missingness, cutoff, field-order, provenance, intervention-label and unknown/abstention tests. No weight optimization until all preflight, data, ethics and reviewer gates are positively satisfied.
