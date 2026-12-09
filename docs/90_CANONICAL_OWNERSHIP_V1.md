# Canonical ownership v1

Date: 2026-11-29. Protocol: `canonical-ownership-v1`.

`canonical-ownership-v1` is the non-destructive ownership boundary for the
fragmented authoritative state described in `docs/38` and `docs/89`. It does
not introduce another database, merge stores, migrate records, or create a
shared write coordinator.

The registry covers the nine founder-loop record families:

- observations
- evidence
- business state
- hypotheses
- forecasts
- decisions
- experiments
- outcomes
- capability measurements

## Ownership rule

A record family may have several **scopes**, but a record in a given scope has
exactly one authoritative owner. Projections, unions and reports are derived
read models and can never overwrite the source record.

Examples:

| Family | Current ownership boundary |
|---|---|
| venture experiment evidence, proposals, reviews and metric results | the owning venture's hash-chained JSONL ledger |
| externally consequential kernel evidence, approvals, protected-action decisions and receipts | the SQLite kernel store |
| canonical hypothesis mechanism/predictions/falsifiers/posterior/lifecycle | SQLite `hypotheses2` through HypothesisEngine |
| research-board hypothesis statements | a working/projection surface joined by `hypothesis-bridge-v1`, not synchronized truth |
| legacy `wo-*` work orders | the `work-order-v1` JSON catalog |
| audited `ord-*` outcome orders and realized outcome-order outcomes | the SQLite outcome-order tables |
| forecasts and simulated futures | derived artifacts only; never observations or truth |
| versioned normalized venture economic/operating business-state assertions | SQLite kernel `business_state` tables through `ops.business_state.BusinessStateService.append_version` |

The full machine-readable map is `ops/canonical_ownership.py::OWNERSHIP`.

The bounded business-state ownership contract is documented separately in
`docs/91_BUSINESS_STATE_OWNERSHIP_CONTRACT_V1.md` and
`audit/business_state_ownership_contract_v1.json`; the local implementation is
`ops/business_state.py`. The owner covers operator-written, versioned normalized
v1 assertions only. It does not perform migration/backfill, does not synchronize
or merge source stores, and is not production-qualified. Forecast ownership and
other family gaps still keep `canonical_ownership_complete:false`.

### Business-state reader integration reassessment (2026-12-01)

`ops/business_state_sources.py` adds explicit read-only real source-state
resolution for a narrow set of physical kernel-SQLite, kernel-artifact and
venture-JSONL records. The integration tests measure freshness, correction,
reversal, unsupported-source and corrupted-ledger behavior without migration.
This reduces one business-state integration defect: provenance claims can no
longer rely on an implicit always-active test reader, and writes reject stale or
superseded source tips.

The draft-only normalization/reduction contract is accepted and implemented in a
bounded first version. `docs/92_ECONOMIC_NORMALIZATION_CONTRACT_V1.md`,
`audit/economic_normalization_contract_v1.json`,
`ops/business_state_normalization.py` and
`tests/test_economic_normalization_contract.py` now define and measure the
read-only draft path. `KernelScopeReader` resolves venture rows and joined
journal scopes; missing typed registries and unsupported logical scopes remain
unknown/blocked rather than fabricated.

The ownership verdict is intentionally unchanged:

- `business_state` remains **scoped**, not complete or production-qualified;
- automatic economic normalization is still incomplete: the v1 reducer can
  emit only a bounded synthetic-rehearsal draft over declared venture/journal
  scopes, and callers still choose whether to write a reviewed payload;
- many logical source kinds still have no physical resolver and fail closed, so
  dependent variables remain unknown rather than fabricated;
- `forecasts` remains `derived_only` because forecast artifacts still have no
  canonical versioned owner;
- `observations` remains `scoped_partial` because PerceptionFabric rows still
  lack the required subject/currency/period/correction/ownership fields;
- `capability_measurements` remains `scoped_partial` because frozen evaluation
  artifacts still are not current capability truth;
- cross-store atomicity, migration/backfill, crash-recovery qualification and
  real-world competence remain unclaimed.

Accordingly `canonical_ownership_complete` remains false.

## Drift checks

`audit_canonical_ownership()` is read-only and fails closed when no
authoritative store is supplied. It currently checks five boundary violations:

1. the same physical store must not be supplied twice as independent
   authority;
2. the research hypothesis board must not acquire truth fields owned by
   `hypotheses2` (`status`, priors/posteriors, mechanism, predictions or
   falsifiers);
3. research-board rows are invalid if the canonical `hypotheses2` owner is
   absent;
4. `wo-*` JSON work orders and `ord-*` SQLite outcome orders must remain in
   disjoint namespaces, catalog keys must match their row ids, and no duplicate
   ids may appear across catalogs or stores;
5. venture ledger evidence/proposal/review/result ids must not be duplicated
   inside or across authoritative JSONL chains — a copied ledger is duplicate
   authority, not independent evidence; each supplied ledger must also pass the
   canonical `VentureWorkspace` integrity and lifecycle-semantic checks.

It also checks that outcome-order outcome rows reference an order in the same
venture and store. Missing optional workflow tables are reported as absent
rather than invented as empty truth.

## Honest limits

`valid:true` means only that the supplied stores satisfy the declared boundary
checks. It does **not** mean state unification is complete.
`canonical_ownership_complete` is structurally false in this protocol because:

- forecast artifacts have no canonical versioned owner;
- observation and capability ownership remain partial;
- cross-store atomic writes, semantic reconciliation, migration, rollback and
  crash-recovery qualification remain absent.

This is a typed ownership registry plus consistency checks, not a migration.
It partially addresses CG-01/CG-03/EOS-04/MKT-06 by making duplicate schema
families explicit and testable. It does not close those architecture gaps.

## Commands

```powershell
$env:PYTHONPATH='.'
python -m scripts.canonical_ownership `
  --kernel-db data/kernel-beta.sqlite `
  --venture-ledger data/ventures/aean-beta.jsonl
```

Add `--work-order-catalog <path>` for each `work-order-v1` JSON catalog. The
command exits nonzero on ownership drift. It performs no external action,
spending, migration or provider call.

Executable checks: `tests/test_canonical_ownership.py`.
