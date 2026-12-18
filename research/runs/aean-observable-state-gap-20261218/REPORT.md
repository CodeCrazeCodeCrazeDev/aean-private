# AEAN observable-state boundary audit — 2026-12-18

## Identity and provenance
- Repository: CodeCrazeCodeCrazeDev/aean-private (repository ID 1454963945).
- Frozen delivery gate: commit 7eb4f715cfc493c440e3517c700758004dce0e37; file blob 118f134043a1a0dd9e0c3132e62a325977909641.
- Prior worker checkpoint: branch research/swarm-aean/worker-20261217-observable-audit, commit db0c4063bd3a5b88154ee9a63902bef4171bda37.
- Devin branch name confirmed: devin/research-swarm-jepa-controls. Its head SHA was not obtained; do not infer it from file fetches.
- New isolated branch: research/swarm-aean/observable-state-gap-20261218, created from the prior worker checkpoint commit above.
- No existing research branch was modified.

## Targeted recovery
- FNL stable handoff pointer read from research/swarm-aean/handoff-v1; existing blob SHA 6b34268740647fcb9f95f889b533ccedfb273b47.
- Pointer identifies current owner blocker as OBSERVABLE_STATE_SCHEMA_OWNER_INPUT_BLOCKED_NO_TRAINING and says the feature/action catalog schema must be frozen by the operator.
- One recovery attempt for Devin NEXT_ACTION.md and IDENTIFIABILITY_PREFLIGHT_SPEC_V1.md at the branch root returned 404. Repository code search also returned no indexed matches. No alternative path or ARC-0046 identity was inferred.
- ARC-0046 contract and incremental evidence remain unrecovered. This run did not substitute AWI-MECH-V5 registry summaries for raw results.

## Source audit — concrete new finding
Fetched directly from devin/research-swarm-jepa-controls:
- aean/state_encoder.py blob db94de6d30d3dc78a33ec6e0abeb5b4386baad04
- aean/backbone.py blob 49c945faf67afc185642f59c443e4fbd11272ece
- aean/model.py blob 66ec74e022ab39aa7b1e3a19321c3477e6176ac0
- tests/test_typed_decision.py blob 89123840466c07829f0340af58a8f781b873cd3b
- aean/model_v1.py blob 12c95daf852fadde6cc8a443082d362aaf912900
- aean/typed_decision.py blob ac13f6edd4ed64bb4b2bd1e5dc62b64a43574ed2

The typed decision tests already cover schema validity, deterministic greedy decode, candidate grammar, bounded bins, epistemic floor, non-finite abstention, row isolation, and tiny forward/decode smoke. These are source-level tests, not evidence that they passed in this run.

The actual state encoder is not a provenance-aware observable-data adapter:
1. Input contract is only a float tensor (B,T,F); no field IDs, source lineage/hash, units, observed_at/known_at, decision cutoff, or catalog version are represented.
2. Fidx uses clamp(max=n_fields-1), so any feature count above configured n_fields silently aliases all extra fields to the final field embedding rather than rejecting schema mismatch.
3. Field type assignment is hard-coded by position: 0–5 stock, 6–8 flow, 9+ context. Reordering or changing field schema can silently change semantics.
4. There is no availability mask or explicit distinction among missing, unobserved, unknown, stale, and numeric zero in this module.
5. Non-finite numeric values are not rejected or mapped to abstention at this input boundary; downstream typed-decision abstention only guards non-finite hidden/channel states, not semantic data validity.
6. The model concatenates encoded state after token embeddings; the state path has no independent as-of/known-at cutoff enforcement.

This is a demonstrated interface-contract gap, not evidence that the learned backbone is inferior. It is also not permission to define economic feature semantics without operator input.

## Failure/acceptance criteria for the next adapter
Reject an adapter if any of the following occurs:
- F differs from the frozen schema and is silently accepted, reordered, truncated or clamped.
- Missing/unobserved/unknown/stale are conflated with zero.
- Any field lacks stable ID, declared type/unit, source lineage, observation time and availability semantics.
- A value with known_at after the decision cutoff reaches the encoder.
- Catalog ID/order/version differs from the task contract.
- NaN/Inf or invalid ranges can reach the model without an explicit invalid/abstain status.
- Permuting masked values changes the encoded state; changing masked values must be non-interfering.
- Same valid ordered observations and fixed weights fail deterministic replay.
- CPU tests exceed one thread or 1 GiB target peak process memory.

## Remedy comparison and decision
A. Immediately implement a generic adapter with guessed feature names/types/units. Rejected: would encode invented economics and conflict with the existing owner-input blocker.
B. Preserve exact source evidence and require a frozen operator-owned schema before writing the adapter. Selected: lower semantic risk and supports a precise executable test contract.
No code change is justified until the owner provides the feature/action schema. This is a design/approval dependency, not an infrastructure failure.

## Reproducibility and execution
- Read-only GitHub source retrieval and new isolated branch creation were executed.
- GitHub connector exposed file contents but no checkout/test runner; no Python command was run.
- Tests executed: 0. Training: 0. Datasets used: 0. Latency/memory/throughput: not measured.
- Spend: $0. No restricted data, private correspondence, credentials, external contact, production changes, merges or deployments.
- The typed-decision test file is present and comprehensive for structural output behavior; its runtime pass status is unknown.
- No independent qualification or release-gate promotion is claimed.

## Literature-to-hypothesis registry
Deduplicated prior entry: Che et al., “Recurrent Neural Networks for Multivariate Time Series with Missing Values,” Scientific Reports 8, 6085 (2018), DOI 10.1038/s41598-018-24271-9; arXiv:1606.01865. Peer-reviewed; publisher full text was inspected in the prior worker checkpoint. GRU-D uses masks and elapsed-time deltas with learned decay. Its clinical predictive results do not establish economic causal identification; authors note missingness may be non-informative. Article CC BY 4.0 subject to third-party exceptions; code/data reuse licenses not verified.
Project hypothesis: preserve field-wise masks and elapsed-time metadata at the input boundary, but test mask-only/value-only/permuted-mask controls only after schema and training authorization. Fail if held-out decision regret/calibration does not improve at matched information or if missingness causes overconfident decisions. No experiment/training authorized here.

## Exact next action
Operator must freeze a versioned observable economic schema and action catalog: stable field IDs/order, type, unit, valid range, source lineage, observed_at, known_at, missingness/unknown/staleness semantics, decision cutoff, and catalog ID/version. Then implement a pure deterministic adapter with strict dimensional rejection, as-of leakage checks, mask noninterference and explicit invalid/abstain propagation. Obtain the current Devin branch head and actual preflight documents; recover ARC-0046 immutable source/contract separately. Keep neural training paused pending positive prospective preflight, operator/reviewer authorization, licensing, ethics and independent adjudication; preserve 500/20 and FinNLI gates.
