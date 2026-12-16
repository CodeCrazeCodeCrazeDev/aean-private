# AEAN bounded work unit — observable-contract readiness audit
Date: 2026-12-16
Run ID: aean-observable-contract-audit-20261216-1915
Status: SOURCE_AUDIT_COMPLETE / IMPLEMENTATION_BLOCKED_BY_SCHEMA_DECISION
Scope: AEAN only. No training, synthetic data generation, restricted-data access, external contact, deployment, merge, or spend.

## Identity and provenance
- Repository: CodeCrazeCodeCrazeDev/aean-private
- Frozen delivery-gate commit: 7eb4f715cfc493c440e3517c700758004dce0e37
- Devin source branch head observed: 7777d80a638eb7f96baa5e883c679a8287d18dac
- FNL-001 branch head observed: 1a3c16aca8f55e2453a2b28dba4d18ba7a898ace
- Stable handoff branch base observed: 6bbd99f421757bac5486337ce8edfc69a0475bcc
- Source identities: DELIVERY_GATE.md blob 118f134043a1a0dd9e0c3132e62a325977909641; NEXT_ACTION.md blob 2844f404a7610117504396adc41d307eb4cfb04c; IDENTIFIABILITY_PREFLIGHT_SPEC_V1.md blob fbb4e7a1bc78a43b8275f724980091a6500e774d; aean/model_v1.py blob 12c95daf852fadde6cc8a443082d362aaf912900; aean/typed_decision.py blob ac13f6edd4ed64bb4b2bd1e5dc62b64a43574ed2; aean/config.py blob 0d876fbc1b52eaebe459576b57dcf0e50e57e5a2; tests/test_typed_decision.py blob 89123840466c07829f0340af58a8f781b873cd3b.
- ARC-0046 recovery attempt: searched pinned Devin recursive tree and repository commit search for ARC-0046. No ARC-0046 artifact/commit surfaced. AWI-MECH-V5 raw path remains a distinct known 404; do not conflate it with ARC-0046.

## Frozen contracts and blockers
- DELIVERY_GATE v1 requires source + actual smoke for engineering-ready; gradient path for trainable; authorized meaningful training for trained; frozen task benchmarks for evaluated; independent review for qualified.
- Devin's identifiability preflight is binding and explicitly does not authorize training. The latest NEXT_ACTION says no new neural training is scientifically justified or authorized; external dataset/reviewer/authorization evidence is still missing.
- Preserve 500/20 gate, operator/reviewer signoff, licensing, ethics, FinNLI and all frozen acceptance contracts. CAUSEE's public record/correspondence is not an unrestricted reuse license. No private correspondence is copied here.
- FNL-001 taste ledger prefers identifiable observable-only mechanisms and strong simple controls; neural pause reversal requires documented frozen evidence and authorization.

## Model engineering audit
- The exact pinned K3/EFM/typed-decision skeleton exists: model_v1 composes local AEANModel + TypedDecisionHead; tiny factory uses kimi_k3_compact("tiny"); model is explicitly random-init/untrained.
- Typed decision schema constrains verdict/candidate/fields and decodes non-finite rows to abstain. Existing test file contains 15 tests covering schema validation, decode, non-finite handling, tiny forward/decode, EFM shared hidden state, parameter sizing and no-network/no-download checks.
- Config provides tiny CPU preset; production/seed presets are far beyond the user's CPU/RAM envelope. Do not instantiate large presets for this worker.
- Important gap: model_v1 accepts token IDs and typed schema; it does not define a canonical observable-economic-state adapter carrying typed feature values, observation/knowledge timestamps, availability masks, action catalog provenance, missingness and cutoff semantics into the shared K3/EFM/decision substrate. Current typed output validity is not evidence that the input state is economically valid.
- This is a justified interface gap, but implementation is not safe until a canonical field schema, units/ranges, missingness semantics, timestamp precedence, and action-catalog contract are frozen by the owner. Inventing them would silently define economic semantics and could leak future information. Therefore no speculative adapter code was added.

## Predeclared disposition
Failure/rejection criteria for any future adapter:
1. Any field lacks declared unit, source, observed_at and known_at semantics.
2. Adapter can accept future-known or post-cutoff values.
3. Missingness is silently imputed or confused with zero.
4. Action catalog IDs/order are not stable and provenance-bound.
5. Batch mask does not isolate invalid/missing rows; invalid rows do not fail closed/abstain.
6. Serialization round-trip changes values, units, ordering, timestamps or schema version.
7. Any adapter test requires neural optimization or restricted data before authorization.
Pass criteria: schema contract signed; deterministic CPU-only mapping; strict cutoff and provenance validation; explicit missingness; stable catalog; adversarial leakage tests; finite/shape tests; exact round-trip; tests pass under one thread and <1 GiB. This would establish interface plumbing only, not training or qualification.

## Literature-to-hypothesis registry entry
Zeng, Ailing; Chen, Muxi; Zhang, Lei; Xu, Qiang. “Are Transformers Effective for Time Series Forecasting?” AAAI 2023, pp.11121–11128, DOI 10.1609/aaai.v37i9.26317; arXiv:2205.13504 v? (AAAI proceedings version inspected; arXiv version metadata not independently pinned). Full text inspected, not abstract-only. Peer-reviewed AAAI 2023. Authors report one-layer direct multi-step linear baselines outperforming tested Transformer LTSF models on nine datasets, with dataset/task-specific limits; not evidence that linear models dominate economic causal planning or AEAN's task. The paper itself notes the result is scoped to those LTSF benchmarks and advocates reassessment on other tasks. Official code repository is cure-lab/LTSF-Linear; code license was not verified in this run. Dataset licenses were not verified; no code/data were downloaded or reused.
Hypothesis derived: once AEAN's observable state is schema-valid and leakage-safe, any temporal backbone claim must beat direct linear/ridge and explicit-state controls on the same observed information and direct multi-horizon outcomes. Do not assume Transformer, GRU or SSM superiority. The paper's finding and the counter-position in the Hugging Face Autoformer post show results are protocol-sensitive; neither transfers directly to AEAN.
Sources: https://doi.org/10.1609/aaai.v37i9.26317 ; https://arxiv.org/abs/2205.13504 ; https://github.com/cure-lab/LTSF-Linear

## Execution record and limitations
- This was a repository/source-contract recovery and architecture-interface readiness audit, not a model benchmark.
- No CPU test suite was executed in this environment. Existing 15-test inventory is source inspection, not a fresh pass.
- No held-out metrics, parameter count recomputation, latency or peak-RSS measurement are claimed.
- No model weights were changed or optimized. No candidate is promoted.
- Resource spend: $0. Compute used for model execution: none.

## Next executable action
Obtain owner-approved canonical observable-state/action-catalog schema and timestamp/missingness rules. Then implement only a pure deterministic adapter with adversarial cutoff, provenance, mask, unit and round-trip tests; run tiny K3 smoke only after source is available in a CPU environment. In parallel, operator-controlled CAUSEE admissibility matrix must resolve dataset-specific rights, ethics, intended use and reviewer signoff; do not contact anyone or download restricted data. ARC-0046 remains unresolved pending exact archive provenance.
