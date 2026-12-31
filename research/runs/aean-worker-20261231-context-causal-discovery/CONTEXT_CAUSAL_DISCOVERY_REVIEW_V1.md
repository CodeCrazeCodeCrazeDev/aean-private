# AEAN endogenous-context causal discovery review and recovery checkpoint v1

Date: 2026-12-31
Status: PAPER_FULL_TEXT_INSPECTED; HYPOTHESIS_AND_FAILURE_CONTRACT_PROPOSED; NO_MODEL_TEST; NO_TRAINING; NOT_QUALIFIED.
Repository: CodeCrazeCodeCrazeDev/aean-private (GitHub repository ID 1454963945).
Verified base commit: d13c1b5b4ac60c2d3623ada91315e3b1f3a19e0b (fetched commit object; branch created from this exact SHA).
Frozen NAD delivery contract: research/swarm-coordinator/nad-delivery-20261216: research/nad_delivery/DELIVERY_GATE.md; blob 118f134043a1a0dd9e0c3132e62a325977909641.
Stable handoff read-only at start: research/swarm-aean/handoff-v1/research/fnl_handoff/LATEST.json; blob 03048c095e53794ce953f6170e12591da400c111.
No existing branch or artifact modified.

## Selected work unit

Recover the ARC-0046 evidence if possible; on the single targeted attempt failing, pivot to a new primary-paper review that adds a falsifiable causal-mechanism hypothesis without training or fabricating data.

## ARC-0046 recovery result

The handoff's required raw object path was retried exactly once: awi_mech_v5.json at commit b90700f52a8305b11cae3053de0afe1bc1782e25. GitHub contents API returned NOT_FOUND / HTTP 404. The prior handoff also records a zero-result search on 2026-12-28. This run did not recover the ARC-0046 raw incremental results or frozen contract. Therefore the frozen-weight GRU vs ridge/reservoir/MLP adjudication was NOT performed. Still missing: raw results, acceptance contract, split/seed provenance, frozen GRU checkpoint identity, and baseline convergence warnings/logs. No values were reconstructed from summaries.

The two historical branch names worker-20261222-arc0046-recovery and worker-20261225-arc0046-pivot exist, but the guessed path research/fnl_handoff/LATEST.json returned 404 on both. This does not prove their branch histories contain no ARC evidence; only that the guessed pointer path is absent.

## Primary paper inspected

Wiebke Günther, Oana-Iuliana Popescu, Martin Rabel, Urmi Ninad, Andreas Gerhardus, Jakob Runge. “Causal discovery with endogenous context variables.” NeurIPS 2024 Main Conference Track, Advances in Neural Information Processing Systems 37. DOI 10.52202/079017-1143. Full 42-page proceedings PDF inspected, not abstract-only.
- Proceedings landing page: https://proceedings.neurips.cc/paper_files/paper/2024/hash/3fcce87e6df22b2ab6f0be68af3ec714-Abstract-Conference.html
- Full paper: https://proceedings.neurips.cc/paper_files/paper/2024/file/3fcce87e6df22b2ab6f0be68af3ec714-Paper-Conference.pdf
- Peer review: published in NeurIPS 2024 Main Conference Track.
- Exact claims inspected: conditioning on endogenous context can create selection/collider bias; naive context-masked discovery can infer spurious links. Pure pooled discovery can avoid that selection problem but loses context-specific causal structure. The paper proposes an adaptive constraint-based strategy that combines context-specific and pooled conditional-independence tests, with soundness results under explicit context-sufficiency, causal-sufficiency, context-acyclicity and faithfulness-style assumptions. It also discusses support problems: an apparent absence of dependence within a context may reflect lack of support, not a physically disabled mechanism. The method is presented for non-time-series data; the authors leave the time-series extension for future work.
- Limitations for AEAN: assumptions are strong and partly difficult to verify; hidden confounding and insufficient context support defeat causal interpretation; it is not a general unknown-mechanism detector; no evidence here for closed-loop economic planning or stakeholder equilibrium; method's stated scope is non-time-series. Do not transfer its simulation performance to AEAN.
- License/reproducibility: the inspected proceedings/PDF page did not establish a specific code, model, or dataset license. No code, model weights, or datasets were downloaded. Reproduction requires the exact conditional-independence test choices, context definition, graph-search settings, sample-size regime, assumptions, and source implementation; none were independently replicated in this cycle.

## Deduplicated literature-to-hypothesis entry

Key: DOI:10.52202/079017-1143 (NeurIPS 2024; new entry, not the previously recorded arXiv:2605.05404 state-dependent local-projection paper).

H-AEAN-CTX-01 (proposed): For endogenous economic regimes, AEAN's unknown-mechanism detector must not estimate context-specific causal structure by simply filtering observations to a regime. It must retain pooled context-variable dependencies, expose context-specific estimates only under declared sufficiency/support conditions, and return UNKNOWN/ABSTAIN where support or assumptions are not defensible. This is complementary to H-AEAN-STATE-01: state-dependent local-projection identification and endogenous-context graph identification are different tasks and must not be conflated.

Falsifiers for a future authorized benchmark:
1. Under a context variable that is a collider/descendant, naive stratification produces spurious edges and the proposed interface fails to flag the assumption violation.
2. Under a support-only apparent independence, the detector labels a mechanism as physically absent rather than unsupported.
3. Under context-sufficiency or causal-sufficiency violations, the system emits a confident causal edge/intervention claim without an explicit limitation/abstention.
4. Context-specific estimates are not better calibrated or decision-relevant than pooled/rules controls on an identified benchmark.
5. A time-series implementation silently reuses this paper's non-time-series soundness claim without separately proving/testing temporal assumptions.

Candidate matched-information controls, if later authorized: pooled conditional-independence discovery; naive context-stratified discovery; adaptive pooled-plus-context-specific discovery; explicit rules/VoI abstention. All arms must receive identical observed variables and context labels. Use entity-disjoint and chronological holdouts, train-only preprocessing, context support diagnostics, collider and support negative controls, and uncertainty/coverage by context. Do not add a neural architecture merely because the paper is about causal discovery.

## Execution and failure criteria

Failure criterion for this bounded work unit: no exact ARC raw object or frozen contract recovery; paper review must yield a distinct falsifiable hypothesis and explicit scope limits. Result: ARC recovery failed (404); paper review succeeded; no model experiment was authorized or claimed. This is a critical-path evidence/design task, not a scientific performance experiment.

No repository checkout, local CPU test, neural forward pass, training, data acquisition, benchmark, or inference was run. Thus CPU/RSS metrics are not applicable; no resource claim is made. Additional spend $0. No synthetic data generated.

## Existing blockers preserved

- Devin neural-training pause; positive prospective identifiability preflight required.
- Operator-approved observable economic schema/action catalog and authoritative adapter contract absent in current handoff.
- Dataset-specific licensing/ethics and operator authorization unresolved for restricted sources.
- Independent reviewer/operator signoff required; FinNLI requires two reviewers plus adjudicator.
- 500/20 qualification gate unchanged.
- No self-ratification, deployment, merge, production change, AGFII change, restricted-data access or live action.

## Alternatives considered

A. Implement a regime-stratified detector immediately against an invented schema. Rejected: no approved observable schema/action catalog, it risks collider bias and duplicates speculative adapter work.
B. Add a research-only hypothesis/contract record after full-text review, while preserving the no-training pause. Selected: durable, falsifiable, non-authorizing, and does not manufacture evidence.

## Exact next action

Coordinator/operator: supply the approved observable schema/action catalog and authoritative Devin adapter contract. Separately recover ARC-0046's raw incremental result object, frozen acceptance contract, exact split/seed manifest, frozen GRU checkpoint hash and ridge/reservoir/MLP convergence logs. Once both the data/contract and authorization gates are met, preregister an ARC adjudication using the exact frozen weights and identical held-out information; otherwise do not train or adjudicate. For H-AEAN-CTX-01, first specify a lawful benchmark and assumptions, then implement only a no-training diagnostic or untrained adapter whose tests can be tied to that approved contract.
