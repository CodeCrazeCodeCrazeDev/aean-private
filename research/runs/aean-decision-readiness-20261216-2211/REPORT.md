# AEAN bounded work unit — K3 delivery readiness and missingness contract review
Date: 2026-12-16
Run: decision-readiness-20261216-2211
Status: SOURCE_IDENTITIES_RECOVERED / INPUT_SCHEMA_BLOCKED / NO_TRAINING

## Identity and frozen constraints
- Repository: CodeCrazeCodeCrazeDev/aean-private
- Branch base: master commit d13c1b5b4ac60c2d3623ada91315e3b1f3a19e0b (verified via GitHub commit search).
- Frozen delivery gate: 7eb4f715cfc493c440e3517c700758004dce0e37; file blob 118f134043a1a0dd9e0c3132e62a325977909641.
- Devin branch head recorded by the stable handoff: 7777d80a638eb7f96baa5e883c679a8287d18dac.
- K3/EFM model_v1.py blob 12c95daf852fadde6cc8a443082d362aaf912900; typed_decision.py blob ac13f6edd4ed64bb4b2bd1e5dc62b64a43574ed2; config.py blob 0d876fbc1b52eaebe459576b57dcf0e50e57e5a2; tests/test_typed_decision.py blob 89123840466c07829f0340af58a8f781b873cd3b.
- Latest stable handoff observed on research/swarm-aean/handoff-v1; prior status OBSERVABLE_STATE_SCHEMA_OWNER_INPUT_BLOCKED_NO_TRAINING. Existing worker audit on research/swarm-aean/observable-contract-audit-20261216-1915 already records 15 test cases by source inspection, not fresh execution.
- Frozen gates: positive prospective identifiability preflight, operator/reviewer signoff, 500/20 gate, dataset licensing, ethics, FinNLI and independent reviewer/adjudicator. Devin training pause remains binding. $0 spend.

## ARC-0046 recovery disposition
One targeted recovery attempt this cycle: inspected pinned delivery contract and exact Devin source identities, searched repository file index and branch artifacts for ARC-0046. No ARC-0046 incremental result/contract surfaced. The previously cited awi_mech_v5.json 404 is a different artifact and is not treated as ARC-0046. Stop further archival retries in this cycle; do not infer results from registry metadata.

## Engineering source adjudication
- model_v1 composes local AEANModel/K3 + EFM heads + TypedDecisionHead. Its module docstring explicitly calls it random-init, untrained machinery.
- aean_v1_tiny() selects kimi_k3_compact("tiny"); config describes this as CPU-safe. Larger seed/growth/scale presets are inappropriate for this CPU/8GB worker envelope; no large construction attempted.
- typed_decision.py enforces finite schema-constrained verdict/candidate/field outputs and abstains on non-finite rows. This is output grammar safety only.
- tests/test_typed_decision.py includes tests for schema construction, decode validity, abstain/defer candidate rules, scalar bins, epistemic floor, determinism, parameter count, tiny forward/decode, shared EFM substrate, size budget, no-network and non-finite handling. Inventory count in the prior audit is 15.
- Critical gap remains upstream: no canonical economic observation/action adapter defining feature IDs/order, types/units/ranges, availability semantics, observed_at vs known_at precedence, source lineage, decision cutoff, and stable action catalog. Inventing any of these would define economic semantics and could introduce look-ahead leakage. Existing typed schema is not an observable-state schema.
- No source modification is justified until owner freezes those fields. No local checkout/CPU runtime was available in this connector-only work unit, so no tests, parameter counts, latency, RSS, held-out metrics or model smoke are claimed. The existing test inventory is not a pass.

## Predeclared adapter rejection criteria
Reject implementation if any input lacks type/unit/source and timestamp semantics; if known_at exceeds decision cutoff; if observed_at is confused with known_at; if missingness collapses into zero; if masked values influence output; if catalog IDs/order lack provenance/version; if invalid rows do not fail closed; or if serialization round-trip changes schema/value/order/time. A future pure adapter test suite must cover adversarial future timestamps, masked-value noninterference, provenance mismatch, missingness-vs-zero, duplicate/unknown feature IDs, catalog drift and exact round-trip. Passing those tests would establish plumbing only.

## Paper inspected and hypothesis
Che, Zhengping; Purushotham, Sanjay; Cho, Kyunghyun; Sontag, David; Liu, Yan. “Recurrent Neural Networks for Multivariate Time Series with Missing Values.” Scientific Reports 8, 6085 (17 Apr 2018). DOI 10.1038/s41598-018-24271-9; arXiv:1606.01865. Full publisher HTML and PDF text inspected (not abstract-only); peer-reviewed final version.
- Claim actually supported: GRU-D explicitly uses per-variable masks and elapsed-time deltas, with trainable input decay toward a default/mean and hidden-state decay. The paper compares against mean/forward imputation and mask/time concatenation baselines on clinical time-series classification and synthetic missingness settings.
- Crucial limitation: authors state the method can fail or add irrelevant information when missingness is not informative or its relationship to the target is unclear. The experiments are clinical classification, not economic causal inference, decision regret or economic forecasting.
- Article license: CC BY 4.0, subject to third-party-material exceptions. No code or data reused; their code/data licenses were not independently verified and no external artifacts were downloaded.
- Project hypothesis: preserve per-field observation mask and elapsed-time metadata in the state boundary, but do not assume missingness is predictive or adopt learned decay. Missingness may encode reporting/selection policy. Test its incremental value only after lawful data access and prospective authorization, with mask-only and value-only ablations plus a missingness-permutation negative control.
- Source: https://doi.org/10.1038/s41598-018-24271-9 ; https://arxiv.org/abs/1606.01865

## Work performed / results
- Recovered and read pinned delivery gate, K3/EFM model source, typed-decision source, CPU-safe config and current test source.
- Reconciled existing handoff and earlier audit to avoid duplicate implementation and avoid falsely claiming fresh tests.
- Adjudicated: the typed decision head is schema-valid by construction, but its random outputs have no decision validity. The upstream economic state adapter remains the actual missing contract.
- No experiment trained or evaluated. No synthetic data manufactured. No neural weights changed. No live/production action. $0 spend.

## Next action
Operator/AEAN owner must freeze a versioned observable-state and action-catalog schema: stable field IDs/order, types, units/ranges/normalization, source lineage, observed_at/known_at semantics, cutoff policy, missingness and mask rules, and catalog version. Then implement a deterministic pure adapter and leakage/noninterference/round-trip tests. Only after positive identifiability preflight and reviewer/operator authorization can any training question be revisited. ARC-0046 needs an exact source path or immutable commit supplied by its owner; do not substitute AWI-MECH-V5 registry data.
