# AEAN bounded work unit — typed-state encoder contract audit v1
Date: 2026-12-16
Run: aean-state-encoder-contract-audit-20261216-2017
Disposition: EXISTING_ENCODER_CONFIRMED / OBSERVATION_CONTRACT_GAP / NO_TRAINING

## Verified repository identities
- Repository: CodeCrazeCodeCrazeDev/aean-private (GitHub reports public visibility; no repository license field is declared).
- Frozen delivery gate: 7eb4f715cfc493c440e3517c700758004dce0e37.
- Current master base verified before branch creation: d13c1b5b4ac60c2d3623ada91315e3b1f3a19e0b.
- Devin branch head: 7777d80a638eb7f96baa5e883c679a8287d18dac.
- Prior AEAN worker checkpoint branch/head: research/swarm-aean/observable-contract-audit-20261216-1915 @ 502edba6af861cae4e70465295acc3c1e73b3385.
- Stable handoff branch/head observed: research/swarm-aean/handoff-v1 @ eec29ec858fd1cd2495c02512d42fb0132727dc4.
- FNL-001 coordinator branch/head: research/swarm-coordinator/fnl-001-20261213 @ 1a3c16aca8f55e2453a2b28dba4d18ba7a898ace.
- This worker branch was created from the verified master SHA above; no existing branch with this exact name was present in the branch inventory.

## Recovery and binding restrictions
- ARC-0046 is still not recovered. The prior worker's single targeted tree/commit search did not locate its exact artifact/contract. Do not substitute the AWI-MECH-V5 404 or a registry summary for ARC-0046.
- Devin's NEURAL_ARCHITECTURE_RESEARCH/NEXT_ACTION.md and IDENTIFIABILITY_PREFLIGHT_SPEC_V1.md remain binding. The preflight is methodology only, not authorization. The next-action checkpoint explicitly rejects speculative synthetic neural work absent a newly evidenced, predeclared identifiable bottleneck and approvals.
- Preserve 500/20, dataset-specific rights, ethics, reviewer/operator signoff, FinNLI and all frozen gates. CAUSEE correspondence/public metadata is not a general reuse license; PSED remains externally pending per coordinator record.
- No training, optimizer step, data collection/download, external contact, production change, merge, deployment, live execution or spend occurred.

## Important correction to the previous worker audit
The prior 19:15 report stated that the model had no observable economic state adapter. That wording was too broad.

The pinned Devin source DOES contain a typed numeric state path:
- aean/backbone.py blob 49c945faf67afc185642f59c443e4fbd11272ece: KimiK3Backbone._init_state_path() creates TypedStateEncoder and TypedStatePool; backbone.forward accepts optional state tensor shaped (B, state_steps, fields), appends pooled state tokens to token embeddings, and checks batch/sequence shape.
- aean/state_encoder.py blob db94de6d30d3dc78a33ec6e0abeb5b4386baad04: TypedStateEncoder maps normalized floats to value + field + type embeddings; TypedStatePool attention-pools fields.
- aean/model.py blob 66ec74e022ab39aa7b1e3a19321c3477e6176ac0: AEANModel.forward forwards the optional state tensor to the backbone.
- aean/model_v1.py blob 12c95daf852fadde6cc8a443082d362aaf912900: AEANModelV1 adds typed decision head to the shared hidden state.
- aean/typed_decision.py blob ac13f6edd4ed64bb4b2bd1e5dc62b64a43574ed2: schema-constrained recommend/defer/abstain and finite epistemic output.
- aean/config.py blob 0d876fbc1b52eaebe459576b57dcf0e50e57e5a2: tiny CPU preset exists; seed/growth/scale presets are quarantined from real allocation unless explicit override.

The actual gap is narrower and more consequential: the neural state tensor is an unlabelled, normalized float array. The encoder hardcodes positional field types (first 6 stock, next 3 flow, remaining context), clamps field indices above n_fields-1, and has no field-level availability mask, units/schema identifier, source lineage, observed_at/known_at, cutoff enforcement, or action-catalog provenance. Its pooling softmax has no explicit missing-field mask. Consequently, a structurally valid (B,T,F) tensor can still encode future-known, missing-as-zero, mis-scaled, reordered or semantically mismatched economic data. The existing ops/observation_adapter.py is a separate PerceptionFabric-to-observation-v1 projection; it explicitly leaves subject/currency/period/corrections/ownership unknown and does not itself validate or construct the model's normalized 19-field state tensor.

## Existing test evidence — inventory, not fresh execution
- tests/test_typed_decision.py blob 89123840466c07829f0340af58a8f781b873cd3b contains 15 tests: schema construction, decode validity, abstain/defer grammar, deterministic decode, finite handling, tiny K3+typed-head forward/decode, shared EFM hidden state, parameter sizing, and no-network/no-download checks. These tests exercise decision-output structure and tiny model plumbing, not the economic-state provenance/cutoff/missingness contract.
- tests/test_observation_adapter.py blob a3ca3857f39d82785ba324eb7d6fd21e9406c2f8 contains 4 adapter projection tests. docs/45_OBSERVATION_ADAPTER_V1.md records 4 passed, but this is prior repository evidence, not rerun here.
- Existing model test inventory does not establish that state masking, timestamp cutoff, field-order invariance detection, unit conversion or missingness semantics are enforced at the model boundary.
- No project tests were executed in this runtime. No claim of fresh test pass, model smoke, measured parameter count, latency or RSS is made.

## Predeclared adapter contract gates
Do not implement until owner freezes field semantics and signs the schema. A future deterministic state adapter must reject:
1. unknown schema/version, duplicate or reordered field IDs, unknown units, out-of-range/non-finite values;
2. observed_at or known_at later than the decision cutoff (use both clocks; never infer known_at from event time);
3. absent values represented as numeric zero without a separate availability mask;
4. unstable action IDs/order or catalog provenance not bound to the decision record;
5. mask/field cardinality mismatch or all-missing state silently pooled as an ordinary state;
6. lossy serialization round-trip of field ID, unit, value, timestamps, source, lineage or schema version.
7. any path that permits masked values to influence the pooled state.

Pass requires signed schema, explicit units/ranges and field IDs, separate observed/known timestamps, cutoff semantics, source and lineage, availability mask, stable action catalog, deterministic normalization, exact round-trip, adversarial future-leakage tests, and fail-closed unknown/abstain behavior. Tests must run one CPU thread, <1 GiB peak RSS, and without neural optimization. This is engineering interface evidence only, not trained capability or scientific qualification.

## Literature registry — one inspected primary paper
Zeng, Ailing; Chen, Muxi; Zhang, Lei; Xu, Qiang. “Are Transformers Effective for Time Series Forecasting?” AAAI 2023, pp. 11121–11128, DOI 10.1609/aaai.v37i9.26317, arXiv:2205.13504 (submitted 2022-05-26; AAAI proceedings 2023). Peer-reviewed AAAI paper. Full paper text was inspected via the publicly surfaced PDF; not abstract-only. The authors compare direct multi-step one-layer linear models with Transformer long-horizon forecasting models and report the linear baseline outperforming those tested models on nine datasets. Scope limitation: those LTSF datasets/metrics and compared architectures do not establish causal economic state inference, action evaluation, or planning superiority. Official code repo identified as https://github.com/cure-lab/LTSF-Linear; its exact license and dataset-specific licenses were not verified, and no code/data were downloaded or reused. Reproducibility requires exact datasets, splits, normalization, horizons, baseline direct-vs-iterated strategy, and compute/tuning parity; those are not supplied by the AEAN state tensor interface.
Hypothesis: after schema-valid observable state construction, history/backbone complexity must add decision-relevant predictive value over ridge/direct linear and explicit-state/rule/VoI controls on common information. Failure: no stable held-out proper-score/regret improvement after leakage controls, or gain disappears under matched compute/normalization/field-order ablations. No experiment was run because training/preflight is paused and no prospective authorization exists.

## Bounded work performed and resource record
- Read-only source inspection and cross-file contract reconciliation only.
- No CPU training or inference was run; compute time, FLOPs, peak RSS and latency are therefore not measured (not zero-valued performance claims).
- Additional spend: $0.
- No source code changed. This checkpoint records a correction to the architecture inventory and a narrower actionable blocker.

## Next action
Owner must freeze the 19-field (or revised) economic state schema: stable field IDs/order, meaning/type, units/ranges/normalization, missingness and mask semantics, observed_at/known_at precedence, source lineage, decision cutoff and action catalog identity. Then add a pure adapter before TypedStateEncoder and tests proving mask-aware pooling and no post-cutoff leakage. Keep the neural-training pause until the positive prospective identifiability preflight and reviewer/operator authorization are actually evidenced. Separately continue exact ARC-0046 provenance recovery and CAUSEE/PSED admissibility resolution without private correspondence or restricted data in Git.
