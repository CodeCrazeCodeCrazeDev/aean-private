# AEAN existing K3/EFM typed-decision engineering audit v1 — 2026-12-20

Status: STATIC SOURCE AUDIT ONLY. No source runtime executed, no code changed, no training, no qualification.

## Provenance

- Repository: CodeCrazeCodeCrazeDev/aean-private
- Repository ID observed in prior durable handoff: 1454963945
- Frozen delivery contract: commit 7eb4f715cfc493c440e3517c700758004dce0e37
- Audit branch base: 82b870a38c69948301f88e79c4277742927bec60
- Prior observable contract: research/swarm-aean/obs-contract-prereg-20261219, commit 82b870a38c69948301f88e79c4277742927bec60
- Devin branch name exists in branch search, but content fetch by branch ref returned 404. Exact source blobs below were recovered through GitHub blob fetch using the blob IDs named by the frozen delivery gate and prior handoff.

## Recovered source identities

| Component | Blob SHA | Evidence |
|---|---|---|
| aean/model_v1.py | 12c95daf852fadde6cc8a443082d362aaf912900 | Recovered; untrained K3 + EFM + typed decision composition |
| aean/typed_decision.py | ac13f6edd4ed64bb4b2bd1e5dc62b64a43574ed2 | Recovered; finite verdict/catalog/scalar schema and epistemic channel |
| typed state encoder source | db94de6d30d3dc78a33ec6e0abeb5b4386baad04 | Recovered; source path not established from blob alone |
| compact backbone source | 49c945faf67afc185642f59c443e4fbd11272ece | Recovered; source path not established from blob alone |
| typed decision tests | 89123840466c07829f0340af58a8f781b873cd3b | Recovered; source path not established from blob alone |

## Static findings

1. The typed decision surface is materially more constrained than free-form output: verdicts are recommend/defer/abstain, catalog candidate IDs are validated, scalar channels are binned, and non-finite states decode to abstain with a finite high epistemic value. This is useful output-grammar protection, not calibrated uncertainty or correctness evidence.
2. The existing test blob covers schema construction, decode validity, verdict/candidate constraints, scalar bins, epistemic output, deterministic greedy decoding, malformed typed outputs, parameter counting, tiny-model smoke, EFM substrate sharing, size accounting, no-network surface and non-finite handling. These tests are present in source evidence; they were NOT executed in this audit.
3. The recovered TypedStateEncoder accepts state shaped (B,T,F), embeds field identity and a hard-coded stock/flow/context type assignment. It does not accept an observation mask, source provenance, known_at/observed_at, revision/vintage metadata or an action catalog.
4. It clamps field indices with clamp(max=n_fields-1). Therefore excess input fields alias the final embedding rather than raising a schema-dimension error. This conflicts with the proposed contract's exact-schema/no-clamping rule.
5. The field-type map is positional and hard-coded: indices 0–5 stock, 6–8 flow, 9+ context. It is not a versioned operator-owned field-ID mapping.
6. TypedStatePool softmax-pools all field embeddings without a validity mask. A non-observed payload can therefore influence the pooled state unless a strict upstream adapter replaces/sanitizes it. No evidence in these recovered blobs establishes such an adapter.
7. The typed-decision head's epistemic scalar is a learned nonnegative output with a non-finite fallback. The recovered code does not establish calibration, coverage guarantees, selective risk, or decision-theoretic abstention thresholds.

## High-value gap and failure criteria

The justified missing component is not another backbone. It is a strict, deterministic, point-in-time observable-state adapter plus mask-aware pooling boundary. Do not implement until the operator freezes field IDs/order, units/types/ranges, source admissibility, observed_at/known_at, revision rules, missingness semantics, normalization policy and action catalog.

Once that schema exists, reject the adapter if any of the following occur:
- excess/missing/duplicate/unknown field IDs are silently clamped, aliased, dropped or reordered;
- changing a non-OBSERVED payload changes the numeric value channel or downstream state;
- any record with known_at later than the decision cutoff changes state or output;
- a later revision leaks into an earlier historical replay;
- unknown source/license/catalog version does not fail closed;
- NaN/Inf or invalid units reach the model as ordinary observations;
- same approved input/cutoff/schema does not replay deterministically.

## Remedy comparison

- Remedy A: add a generic positional mask to the existing encoder immediately. Rejected: it would preserve invented field semantics, fail to establish source/vintage admissibility and could hide the current clamping defect.
- Remedy B: wait for frozen operator schema, then add an ID-keyed adapter and mask-aware pooling with exact-dimension rejection and as-of replay tests. Selected: it closes the demonstrated interface gap without guessing economic semantics.

## Training and scientific status

The recovered model and tests explicitly describe untrained machinery. Devin's neural-training pause remains binding. No weights were optimized. No data were loaded. No ARC-0046 experiment was adjudicated. No GRU/ridge/reservoir/MLP comparison was run. No synthetic substitute was created. CAUSEE/PSED, FinNLI, ethics, positive prospective identifiability preflight, operator/reviewer signoff, independent adjudicator and 500/20 requirements remain open.

## Execution record

- Method: GitHub connector fetch_blob for the exact SHA values above; static source inspection only.
- CPU tests executed: 0 (no repository execution runner exposed in this invocation).
- CPU threads / peak RSS: not measured.
- Spend: $0.
- Implemented: no runtime code.
- Tested: no.
- Qualified: no.

## Next action

Recover the Devin branch head via a working GitHub commit/ref endpoint and fetch the full preflight plus test/config files. Separately obtain the operator-frozen observable schema and action catalog. Then implement the adapter and masked pool on an isolated branch and execute existing typed-decision tests plus new exact-schema, mask-noninterference, as-of leakage, revision replay and invalid-input tests under one CPU thread and <1 GiB target RSS. Keep training paused.
