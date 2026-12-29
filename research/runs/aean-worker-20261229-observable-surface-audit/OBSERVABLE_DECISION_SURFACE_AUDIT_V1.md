# AEAN observable decision-surface source audit v1

Date: 2026-12-29
Status: SOURCE_AUDITED; ISOLATED PROPERTY HARNESS EXECUTED; NOT MODEL_TESTED; NOT TRAINED; NOT QUALIFIED.

## Identity and recovery

- Repository ID: 1454963945; repository: CodeCrazeCodeCrazeDev/aean-private.
- Current master verified by fetch_commit(master): d13c1b5b4ac60c2d3623ada91315e3b1f3a19e0b.
- Frozen delivery contract: research/nad_delivery/DELIVERY_GATE.md at 7eb4f715cfc493c440e3517c700758004dce0e37; blob 118f134043a1a0dd9e0c3132e62a325977909641.
- Stable handoff fetched at research/swarm-aean/handoff-v1; pre-update blob 365e8cd76a01b9ae8af13ecab976f1a3592f7f60.
- New isolated branch research/swarm-aean/worker-20261229-observable-surface-audit, created from exact master SHA above after collision search returned zero.
- Devin source commit recovered by exact SHA 7777d80a638eb7f96baa5e883c679a8287d18dac. Previously reported 404 is not a current blocker for the two model files: fetch_file now succeeded.

## Exact source identities recovered

| File | Blob SHA | Observation |
|---|---|---|
| aean/model_v1.py | 12c95daf852fadde6cc8a443082d362aaf912900 | K3 backbone + EFM heads + typed-decision head |
| aean/typed_decision.py | ac13f6edd4ed64bb4b2bd1e5dc62b64a43574ed2 | finite schema, verdict/candidate/field logits, epistemic channel, nonfinite abstention |
| aean/config.py | 0d876fbc1b52eaebe459576b57dcf0e50e57e5a2 | tiny/mid/seed presets; compact K3-like config |
| aean/model.py | 66ec74e022ab39aa7b1e3a19321c3477e6176ac0 | EFM heads, typed state path, action-conditioned world-model heads |
| tests/test_typed_decision.py | 89123840466c07829f0340af58a8f781b873cd3b | schema, decode, nonfinite, parameter count and tiny forward tests |

At the recovered Devin SHA, aean/observable_state.py, aean/decision_adapter.py and tests/test_model_v1.py were not found. This is a path-level observation, not proof that no equivalent adapter exists elsewhere.

## Architecture audit

Existing v1 is an untrained K3/EFM structured decision surface. It accepts token IDs plus an optional state tensor through the inherited backbone API; the typed decision head consumes last_hidden. It emits recommendation/defer/abstain, a catalog candidate, bounded categorical fields and an epistemic scalar. EFM heads also expose beliefs, actions, value, regret, calibration, death-mode and next-state-bin predictions.

The current typed head is not a complete economic observable-state adapter. The fetched API does not establish:
- explicit per-field observation availability/missingness masks;
- event timestamps, as-of cutoffs and source provenance propagation;
- schema-checked mapping from economic stocks/flows/context and action catalog to the token/state interface;
- a typed unknown-mechanism output distinct from generic epistemic magnitude;
- identification status for counterfactual or intervention requests.

Do not infer those capabilities from the presence of a state tensor or belief head. The next legitimate engineering gap is a contract/interface audit, not another backbone.

## Bounded property harness

A small independent PyTorch harness reimplemented the documented typed-head decode contract (it did NOT import or execute the repository source). CPU environment: torch 2.10.0+cpu, one torch thread.

- 800 random finite hidden-state rows checked for schema-valid outputs.
- 6 nonfinite hidden-state rows checked for forced abstention and no candidate.
- 3 invalid epistemic-floor values rejected.
- Total 809 row/assertion cases; elapsed 0.151782 s; process peak RSS 305,280 KiB.
- All harness assertions passed.

This validates only the reimplemented local property logic. It is not a repository test run, not a source-equivalence proof, not an end-to-end K3 forward test and not model qualification. No training, optimization or dataset access occurred. Resource target met in this isolated harness.

## Preregistered failure criteria for a future adapter test

Do not implement an adapter until the operator-approved observable schema/action catalog and source provenance contract are available. Once authorized, fail the adapter if any of the following occur:
1. A missing or stale observation can be represented as a measured zero without an explicit mask/provenance marker.
2. An event newer than the as-of cutoff enters the encoded state.
3. A malformed or unknown action identifier reaches the model as a valid catalog candidate.
4. An unsupported mechanism is silently converted into a confident causal/counterfactual answer instead of unknown/abstain.
5. Batch padding or unavailable fields alter a row's decision relative to its single-row evaluation.
6. Any tensor is nonfinite without row-local abstention and auditable reason code.
7. The adapter changes existing statistical controllers or frozen release-gate behavior.

Controls: deterministic schema/rules adapter; pooled/ridge statistical baseline where the authorized endpoint supports it; current typed-decision head; missingness and time-cutoff negative controls. Use source/entity-disjoint partitions only after dataset rights and endpoint authorization. No synthetic benchmark is proposed here.

## Paper-driven hypothesis update

Primary paper inspected at abstract/metadata level only:
- Xinyuan Song and Zekun Cai, "When Do Causal World Models Help Modular LLM Agents", arXiv:2610.00012, v1 2026-07-12; search metadata reports v2 revised 2026-10-29.
- URL: https://arxiv.org/abs/2610.00012
- DOI: not established from retrieved record.
- Peer review: not established; treat as preprint.
- Abstract claim: observational world models can retain irreducible intervention-time error under unblocked back-door paths; local intervention-response coverage is argued to improve cross-module causal-interface recovery; causal interfaces are most useful when identifiable and exposed in an action-relevant form.
- Limitations: abstract-only inspection; no independent replication; modular LLM/tool environment scope, not evidence for macroeconomic or stakeholder equilibrium models.
- Code/model/data licenses: not established from inspected metadata; no code, weights or data acquired.
- Reproducibility: requires full paper, pinned code/data versions, intervention coverage protocol and matched observational-only baselines; not available in this cycle.

Falsifiable AEAN hypothesis H-AEAN-INT-01: an action-conditioned causal interface should abstain on intervention effects outside the support of identified intervention-response evidence; it should improve held-out intervention prediction/regret over an observational-only state predictor only when coverage and identifiability conditions are met. Falsifier: no gain over observational-only/rules controls, gains disappear on entity/time-disjoint holdout, or unsupported interventions receive overconfident outputs. This is proposed only.

## ARC-0046 and governance

One ARC-0046 search on this cycle was not repeated: prior handoff already records a targeted zero-result attempt on 2026-12-28. Raw incremental results, frozen contract, split/seed provenance, GRU checkpoint and baseline convergence warnings remain unavailable. No GRU/ridge/reservoir/MLP adjudication.

Devin training pause, positive prospective preflight, operator/reviewer signoff, CAUSEE/PSED licensing and ethics, FinNLI reviewers/adjudicator and 500/20 gate remain in force. No dataset downloaded, no training, no production changes, no merge/deployment, no AGFII changes, spend USD 0.

## Next action

Coordinator should request the operator-approved observable schema/action catalog and identify the exact Devin branch/commit containing any current adapter contract. Then create a schema-only adapter contract with provenance, availability masks, timestamp cutoff, unknown-mechanism and abstention semantics. Execute repository tests only after a permitted checkout/runtime is available. ARC-0046 remains a separate critical path and must not be reconstructed from summaries.
