# AEAN model input-boundary engineering audit — 2026-12-21

## Status

**STATIC SOURCE AUDIT ONLY.** Exact Git blobs were recovered through the GitHub connector and inspected. No repository checkout was executed, no tests were run, and no runtime code was changed. This is not a qualification report.

## Provenance

Audit source branch: `research/swarm-aean/observable-adapter-audit-20261220`  
Audit branch head: `4642d97ed3274587e0f497f82ec5809272d27431`

Recovered source identities:
- `aean/model_v1.py`: `12c95daf852fadde6cc8a443082d362aaf912900`
- `aean/typed_decision.py`: `ac13f6edd4ed64bb4b2bd1e5dc62b64a43574ed2`
- `aean/state_encoder.py`: `db94de6d30d3dc78a33ec6e0abeb5b4386baad04`
- `aean/backbone.py`: `49c945faf67afc185642f59c443e4fbd11272ece`
- `tests/test_typed_decision.py`: `89123840466c07829f0340af58a8f781b873cd3b`

The same state-encoder blob also appears in `evaluation/next-four-v1/frozen/source/aean/state_encoder.py`; no path-level difference was observed in the recovered tree.

## Findings

### 1. Input semantics are positional, not schema-governed

`TypedStateEncoder` defaults to `n_fields=19`. It uses a positional type map:
- indices 0–5: stock;
- indices 6–8: flow;
- indices 9 onward: context.

The field identities and stock/flow/context assignments are hard-coded. The encoder does not receive stable operator-owned field IDs or a schema version. The current code therefore cannot prove that a given tensor column retains the same economic meaning across source versions or adapters.

### 2. Excess input dimensions are silently aliased

The encoder constructs field indices using:

```python
Fidx = torch.arange(Fn, device=state.device).clamp(max=self.n_fields - 1)
```

For `Fn > n_fields`, every extra field aliases the final configured field embedding and type embedding rather than causing a typed validation error. This is an exact-schema violation. It can silently reinterpret an input tensor rather than reject an incompatible schema.

### 3. Pooling has no observation-validity mask

`TypedStatePool` applies a softmax across every field embedding and sums the projected values. There is no mask or status channel for OBSERVED, MISSING, NOT_COLLECTED, UNKNOWN, STALE or INVALID. Consequently, a field not valid at the decision cutoff is not excluded by this pooling layer. Depending on upstream sanitization, placeholders or invalid payloads can affect the pooled token. The recovered source does not establish an upstream adapter that safely prevents this.

### 4. Point-in-time provenance is absent from the recovered encoder contract

The recovered encoder accepts only a float tensor shaped `(B,T,F)`. It does not consume:
- `observed_at` or `known_at`;
- source identity, source licence class or source digest;
- revision/vintage or supersession metadata;
- per-field status/missingness;
- a versioned action catalogue.

The point-in-time filtering, revision replay and provenance obligations therefore have to be enforced before tensors enter this encoder. They cannot be inferred from the model's hidden state.

### 5. The typed decision head guarantees output grammar, not calibrated epistemic uncertainty

The typed-decision head constrains output to finite verdicts, catalog candidate IDs, and bounded scalar bins. Non-finite rows decode to abstain with a finite high epistemic marker. This is useful output-grammar containment. The recovered source does not establish calibration, coverage, selective risk, or decision-theoretic thresholds. Its epistemic scalar is a learned nonnegative output, not a demonstrated uncertainty guarantee.

### 6. The backbone is a local untrained reference, not a pretrained Kimi implementation

The recovered `model_v1.py` labels the composition untrained reference machinery. The local backbone source describes itself as Kimi-K3-inspired, not a verified reproduction of the complete implementation or a pretrained Moonshot model. It records no pretrained Moonshot weights and says a new model starts randomly initialized. Context validation is configuration-bound; long-context quality and throughput are not established.

## Remediation decision

**Do not patch the encoder with an invented positional mask or field list.** The previous audit correctly rejected that approach: it would leave field meaning, source admissibility, timestamp precedence, revision policy and action semantics undefined, while potentially hiding the clamping problem.

After the operator freezes the versioned observable schema and action catalogue, the implementation should:
1. map fields by immutable field ID, never by caller-supplied array position;
2. reject unknown, missing, duplicate, extra or reordered IDs according to the frozen schema contract;
3. enforce timestamp-aware `known_at <= decision_cutoff`, approved source/license and revision/supersession rules before tensor construction;
4. maintain separate numeric-value, validity-mask and status channels;
5. exclude all non-OBSERVED payload values from numeric channels and prove mask noninterference;
6. mask pooling explicitly, with a fail-closed all-invalid-row behavior;
7. bind normalization parameters to approved training-split and artifact hashes;
8. prove deterministic as-of replay and run adversarial tests for schema mismatch, later revisions, stale/missing values, NaN/Inf, unit errors and reordered inputs.

These are interface and evidence-integrity requirements, not a claim that a particular neural backbone is superior.

## Related experiment evidence recovered

The 2026-12-20 branch contains the following prior results:
- DIL12: the 64-episode full EconomyEnv history pilot remains pending. A source/lifecycle probe found cross-episode history contamination in an extracted ranker path; 11 lifecycle controls passed, but the full simulator pilot did not run. The weight probe was a synthetic token-fixture sensitivity diagnostic, not an economic decision test.
- DIL13: the fixed-weight persistence/PUCT arithmetic diagnostic passed its internal controls but reused 32 synthetic histories under an identity transition. It is not simulator or economic utility evidence.
- DIL14/DIL15: tests used a separate TanksEnv, not EconomyEnv. The candidate missed its promotion gate; the safety filter did not reduce breaches in the delayed regime.
- DIL16/DIL17: the structured accounting/mechanism controller beat the neural hybrid on the tested simulator regimes; selective neural correction had zero test effect and failed its gate.
- DIL18: a known fixed-delay synthetic ledger generator favored the structural accounting predictor; the neural blend supplied zero incremental gain and failed its gate.
- DIL19: a conditional identification-set result held only under a bounded corruption contract; an adversarial out-of-contract witness excluded the true delay. It is not a general OOD guarantee.
- DIL20: a synthetic allocation-proxy protocol is present. Its own protocol says no neural training and no architecture promotion. A DIL21 protocol file is present, but no current raw incremental result for it was recovered in this audit.
- ARC-0015: the synthetic recurrent diagnostic's GRU gate passed 0/10 seed-regime cells against ridge with a privileged generator interaction feature. This is a bounded synthetic falsification, not a real-economic comparison.

These studies are not interchangeable: DIL14–DIL17 use TanksEnv, while DIL12/DIL18–DIL20 concern different simulator or synthetic ledger scopes. No result transfers qualification to another environment.

## Current disposition

- Model input boundary: **NOT READY**.
- Existing typed decision output grammar: structurally constrained, but not calibrated or qualified.
- Current K3-style backbone: untrained local reference; no pretrained weights; no demonstrated architecture superiority.
- Empirical real-data identifiability: not executed; current preflight desk disposition remains `NOT_ASSESSABLE_ENDPOINT_INVALID`.
- Training and promotion: not authorized.
- Programme status: `NO_QUALIFIED_ARCHITECTURE`.

## Execution record

- Source runtime executed: no.
- Tests executed: 0.
- Checkpoint or model weights changed: no.
- Data downloaded: no.
- Production or security authority changed: no.
- Spend: $0.
