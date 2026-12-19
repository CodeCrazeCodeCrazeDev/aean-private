# AEAN observable-state contract template v1.0 — 2026-12-19

Status: PROPOSED TEMPLATE ONLY. Not an operator-approved economic schema, not implemented in the runtime, not tested, not qualified. This document intentionally defines required metadata and validation semantics without inventing domain field names, units, values, or action meanings.

## Purpose and scope

Define the minimum point-in-time observation boundary required before the existing AEAN K3/EFM typed-decision pathway may consume economic observations. The adapter must be a deterministic, side-effect-free transformation from a versioned source record set into a typed tensor plus explicit validity/abstention metadata.

## Operator-owned schema fields

The operator must supply and freeze, for every field:

- stable `field_id` (immutable across schema versions; no positional identity);
- display name and semantic definition;
- declared data type and canonical unit;
- valid domain/range and any permitted transform;
- source identifier, source licence/admissibility class, source record key and content checksum policy;
- event/observation timestamp (`observed_at`);
- first system-availability timestamp (`known_at`), including timezone and precision;
- revision/vintage policy and supersession relationship;
- missingness policy and allowed status values;
- freshness/staleness threshold and whether stale values may be used;
- normalization reference version and fitted-statistics provenance, if normalization is permitted.

Schema-level metadata must include schema ID/version, ordered field-ID list, effective interval, owner/approver identity in the operator's private governance record, and a cryptographic digest. Do not place private identities or correspondence in this repository.

## Observation record

Each record must carry schema ID/version, field ID, source record ID, source digest, value (nullable only under an explicit status), canonical unit, observed_at, known_at, status, and optional supersedes/revision ID. Unknown extra fields are rejected, not silently ignored.

Allowed status vocabulary (semantics must be approved by the operator):

- OBSERVED: valid value available at decision time;
- MISSING: source explicitly indicates no value;
- NOT_COLLECTED: source did not collect this field;
- UNKNOWN: value/status cannot be established;
- STALE: last value exceeds approved freshness limit;
- INVALID: parse, unit, range, provenance or integrity failure.

A numeric zero is a value, never a missingness sentinel. MISSING, NOT_COLLECTED, UNKNOWN, STALE and INVALID must remain distinguishable through the adapter. Only OBSERVED values may enter numeric value channels. Other statuses must use explicit status/mask channels and policy-defined abstention or missing-data handling.

## Decision-time admissibility

For a decision cutoff (t_d), a record is admissible only if:

1. `known_at <= t_d`;
2. its schema and source versions are admissible for the task;
3. it is not superseded by a revision that was already known by (t_d);
4. observed_at/known_at are timezone-aware and parseable;
5. its status and freshness policy permit use.

Never substitute a latest-revised value into a historical decision if that revision became known after (t_d). Training labels and outcome follow-up must be versioned separately from predictor availability.

## Action catalog

The action catalog is separately operator-owned and versioned. Each action requires stable action ID, semantic definition, units/constraints, preconditions, stakeholder/authority scope, availability interval, and catalog digest. Unknown, reordered, stale or mismatched action catalogs fail closed. The adapter must not infer action semantics from array positions.

## Adapter acceptance contract (future executable tests)

A future implementation is rejected if any test below fails:

1. **Schema exactness:** wrong schema ID/version, missing field, extra field, duplicate ID or dimension mismatch raises a typed validation failure; no truncation, clamping, aliasing or silent reorder.
2. **Permutation invariance by ID:** reordering source records while preserving field IDs yields exactly the same canonical output.
3. **As-of non-leakage:** any value with known_at after decision cutoff is excluded and cannot affect tensor values, masks, normalization statistics, state, logits or decoded action.
4. **Revision replay:** a later revision is invisible before its known_at and visible only after its admissibility time.
5. **Status separation:** zero, MISSING, NOT_COLLECTED, UNKNOWN, STALE and INVALID produce distinct typed states.
6. **Mask noninterference:** changing the payload bytes/value of any non-OBSERVED field cannot change the numeric observed-value channel or downstream output except through explicitly approved status channels.
7. **Provenance integrity:** altered source digest or unapproved source/license class fails closed.
8. **Catalog exactness:** action ID/order/version/digest mismatch is rejected.
9. **Numerical safety:** NaN, infinity, invalid units, overflow and out-of-range values cannot silently reach model inputs; produce INVALID and abstain unless an explicitly approved deterministic transform applies.
10. **Deterministic replay:** same approved records, cutoff, schema, catalog and adapter version yield byte-identical canonical serialization and numerically identical tensors.
11. **No train/test fitting leakage:** normalization/imputation parameters are fit only on authorized training partitions and their artifact hashes are bound to the run manifest.
12. **Resource gate:** tests execute with one CPU thread, target peak RSS below 1 GiB, and record actual runtime and peak memory.

## Pre-registration before any scientific evaluation

Do not train or optimize neural weights under this document. Any later scientific evaluation requires a separate frozen contract with:
- explicit authorization and data admissibility for each source;
- positive prospective identifiability preflight;
- operator and independent reviewer signoff;
- ethics determination and applicable data agreements;
- immutable train/validation/test entity and time split definitions;
- matched-information controls (rules/VoI, ridge, pooled ERM, context-conditioned MLP, reservoir where applicable);
- convergence-warning handling and baseline retuning budget;
- primary endpoint, decision relevance, uncertainty/calibration and abstention metrics;
- distribution-shift and leakage tests;
- 500/20 and FinNLI gates where applicable;
- independent adjudicator and no test-set model selection.

## Literature record — deduplicated

Che, Zhengping; Purushotham, Sanjay; Cho, Kyunghyun; Sontag, David; Liu, Yan. “Recurrent Neural Networks for Multivariate Time Series with Missing Values.” Scientific Reports 8, 6085 (17 Apr 2018). DOI: 10.1038/s41598-018-24271-9. Earlier preprint: arXiv:1606.01865 (2016; version history should be checked before replication). Peer-reviewed journal article. Full text inspected at https://pmc.ncbi.nlm.nih.gov/articles/PMC5904216/ .

Exact relevant claim: GRU-D jointly uses per-variable observation masks and elapsed-time deltas, with trainable decay of inputs toward training-set means and decay of hidden state; authors report improved classification over imputation/RNN and other baselines on clinical and synthetic datasets. Limitations for AEAN: predictive clinical classification is not causal economic identification, does not establish stakeholder decision value, and its learned informative-missingness mechanism can exploit collection policy/selection effects. Decay toward an empirical mean is not universally valid for economic variables. It does not solve point-in-time vintage/revision leakage or source licensing.

License: article states CC BY 4.0, subject to third-party material exceptions. This licenses the article under attribution/indication-of-changes conditions, not automatically the datasets, code, or any derived model weights. Code repository licensing must be independently verified; do not assume a licence from public availability. Reproduction requires exact data versions, preprocessing, masks/deltas, split protocol, baseline tuning and compute details; original datasets may have separate access/licensing terms.

Project hypothesis (unvalidated): explicit status masks and elapsed-time metadata may improve economic state estimation only when missingness is admissible and stable under source-policy shifts. Compare value-only, mask-only, time-delta-only, combined, and status-ablation controls at matched information. Fail if gains disappear under missingness-policy shift, if mask-only controls dominate because of collection leakage, or if decision regret/calibration/abstention do not improve. No experiment is authorized or run in this cycle.

## Current blockers and next action

- ARC-0046 raw incremental evidence and frozen contract not recovered; prior targeted path attempt returned 404. Do not substitute a registry summary.
- Devin branch head and current preflight document paths remain unverified.
- Operator-owned schema/action catalog is missing.
- Neural training remains paused; positive prospective preflight, operator/reviewer authorization, data licensing, ethics and independent adjudication remain mandatory.
- CAUSEE/PSED and FinNLI requirements remain unresolved; no restricted data accessed.

Next action: obtain and privately reconcile the operator-approved schema/action catalog and current Devin preflight/ARC-0046 provenance. Then implement only a strict deterministic adapter and execute the acceptance tests above in an authorized CPU runner. If the schema remains unavailable, continue only with evidence recovery or independently authorized data-readiness work; do not guess fields or fabricate benchmark data.

## Execution ledger

- Run ID: aean-observable-contract-prereg-20261219
- Repository: CodeCrazeCodeCrazeDev/aean-private (ID 1454963945)
- Base commit: db0c4063bd3a5b88154ee9a63902bef4171bda37 (prior worker checkpoint)
- Branch: research/swarm-aean/obs-contract-prereg-20261219
- Status: contract template proposed; no runtime code changed; no tests or training executed; no dataset used; $0 spend.
- Independent qualification: not performed.
