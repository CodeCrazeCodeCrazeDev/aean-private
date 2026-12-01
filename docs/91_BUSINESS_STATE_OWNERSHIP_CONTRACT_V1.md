# 91 — Business-State Ownership Contract v1

Status: **proposed; operator review required**  
Protocol id: `business-state-ownership-contract-v1`  
Machine-readable contract: `audit/business_state_ownership_contract_v1.json`  
Bounding ADR: `docs/development/ARCHITECTURAL_DECISION_RECORDS/ADR-2026-12-01-business-state-ownership.md`  
Implementation status: **not implemented**

This document is a design contract and test gate. It does **not** close the
canonical-ownership gap, authorize migration, create external-action authority,
or make `canonical_ownership_complete` true.

## 1. Decision being made

AEAN needs one authoritative owner for **normalized current economic and
operating business state** within one venture scope. The proposed owner is the
kernel SQLite store, in dedicated `business_state` tables, because the kernel
already provides transactional validation, tenant scoping, approvals, receipts
and audit events.

The owner would own only:

- normalized per-venture business-state versions;
- per-variable provenance, unknown/stale/conflict labels and temporal metadata;
- input manifests and source fingerprints;
- append-only version lineage;
- explicit invalidation links when source corrections affect dependent state;
- reconciliation status for the canonical reduction.

It would not own raw evidence, experiment history, financial journal entries,
commercial cases, marketplace catalogs, private contact state, hypotheses,
forecasts, simulations or decision records. Those remain in their existing
scoped stores.

The important distinction is that the owner would own the **versioned reduction
decision**: which scoped inputs were read, which values remain unknown, which
conflicts blocked normalization, and which fingerprints define the snapshot. It
does not create facts or upgrade evidence. This differs from a read-only
projection, which may be recomputed for convenience but is not an authoritative
temporal snapshot of economic state.

## 2. Explicitly rejected ownership candidates

The rejected donor approach materialized `ops.venture_lifecycle.project_venture`
as a versioned kernel artifact. That is still rejected. Lifecycle position says
where the venture is in a workflow; it does not establish cash, obligations,
customers, inventory, capacity, participants, commitments or operating
constraints.

Also rejected as canonical owners:

- the venture JSONL ledger as a second copy of kernel-owned commercial or
  financial truth;
- store union views, lifecycle/order projections or reports;
- economic-model scenario inputs;
- forecasts, world-model states or simulations.

A versioned artifact is not canonical merely because it is versioned or stored
in SQLite.

## 3. Canonical state meaning

Canonical business state is a **source-backed reduction** of current facts and
operating constraints for one venture at one `valid_at` time. It must preserve
the distinction between:

- observed facts;
- source-reported values;
- operator-declared constraints;
- inferred or proxy values;
- assumptions;
- beliefs;
- forecasts;
- simulated or counterfactual values;
- explicit unknowns.

The contract keeps aggregate state and typed references. It must not duplicate
customer names, emails, phone numbers, private messages, credentials or other
sensitive content.

## 4. Required state envelope

Every canonical version must carry at least:

`contract`, `state_version`, `venture_id`, `kernel_venture_id`, `valid_at`,
`known_at`, `recorded_at`, `supersedes`, `previous_state_hash`, `state_hash`,
`input_fingerprint`, `source_manifest`, `variables`, `belief_distributions`,
`assumptions`, `constraints`, `evidence_refs`, `entity_refs`, `unknowns`,
`conflicts`, `data_basis`, `simulation_basis`, `reconciliation_status` and
`write_receipt`.

This extends the architecture-level `business-state-v1` interface rather than
replacing it.

## 5. Core variable floor

The first narrow B2B software/service venture must expose the following keys,
even when their values are honestly unknown:

- `venture_status`
- `cash_recorded_minor`
- `cash_reconciled_minor`
- `monthly_revenue_recorded_minor`
- `monthly_cost_recorded_minor`
- `cash_reserve_required_minor`
- `operator_capacity_minutes_per_month`
- `committed_operator_minutes_per_month`
- `active_customers`
- `paying_customers`
- `qualified_leads`
- `open_customer_commitments`
- `delivery_capacity_units_per_month`
- `inventory_units`
- `unresolved_obligations_count`
- `contact_allowed`
- `regulatory_status`

`cash_recorded_minor` is internal ledger-derived state only. It is not the same
as externally reconciled available cash. `cash_reconciled_minor` remains unknown
unless there is operator-approved statement or provider reconciliation evidence.

No required key may be omitted merely because the answer is unknown. Unknown is
not zero, false, empty text or a fabricated default.

## 6. Normalization and zero/negative-evidence rules

The machine-readable contract carries a `normalization_rule_contract` for every
core variable. The important semantic rule is that **zero is a positive
measurement, not a default**. A zero count or zero money amount is valid only
when the input manifest declares completeness of the authoritative source scope
for that variable. Otherwise the value remains unknown.

`source_manifest` is therefore part of the semantic contract, not a decorative
list. It must identify ordered source snapshots, source-tip fingerprints,
read times and per-variable completeness entries. Completeness is scoped per
variable; a global "all business data are complete" claim is invalid. Unknown
values do not require completeness, but their reason must remain explicit.

Examples:

- `cash_recorded_minor` may be derived only from immutable posted financial
  journal lines inside a declared complete journal scope. Legacy cash-ledger
  rows are excluded unless reconciled. `cash_reconciled_minor` is copied only
  from scoped provider/statement reconciliation evidence and is otherwise
  unknown.
- Monthly revenue and cost are period-scoped sums of posted journal lines or
  verified commercial records, including posted reversals. Projected, simulated
  or assumed revenue is forbidden.
- Customer, lead, payment, commitment and obligation counts require declared
  coverage of the relevant authoritative scope. Silence in an incomplete store
  is not evidence of zero.
- Capacity values are operator declarations or validated measurements. They are
  never inferred from demand, lifecycle position or optimistic scenario input.
- `contact_allowed` is an action-gating constraint: absence of authority means
  false for permission purposes, but it is not evidence of customer consent.
  `regulatory_status` is never compliant-by-default.

Synthetic/demo/fixture inputs must not populate real venture state. The
envelope and source references carry `data_basis` with values
`real_venture_records`, `synthetic_rehearsal` or `demo_fixture`; mixed fixture
classes are forbidden. A wholly synthetic rehearsal state must be labelled
synthetic end-to-end, can never mix with real venture records and cannot support
real-world claims.

Assumptions, belief distributions, constraints, facts and forecasts are
distinct semantic roles. Assumptions require provenance and review/expiry
metadata; belief distributions require target, calibration scope, model version
and evidence refs; hard constraints fail closed; forecasts remain separate
derived artifacts even when referenced by state.

## 7. Per-variable provenance and time semantics

Every variable value must state:

- value or explicit non-known status;
- `unknown_status`: `known`, `unknown`, `not_applicable`, `conflicted` or
  `stale`;
- units and currency where applicable;
- weakest input `epistemic_basis`;
- verification status;
- source references or an explicit no-evidence basis;
- derivation method and input references;
- `observed_at`, `known_at` and valid accounting/capacity period where
  applicable;
- freshness metadata.

`observed_at <= known_at <= recorded_at` for source-backed values. `valid_at`
must not be future-dated and must not be after the version's `known_at`.
Rates such as monthly revenue/cost/capacity must identify their period.
Monetary variables require integer minor units and an ISO-4217 currency. v1 is
single-currency per monetary variable per venture version: mixed-currency
inputs fail closed rather than being converted, aggregated or silently choosing
a currency. Multi-currency representation requires a later contract version.

Derivation never upgrades provenance. A sum of reported records remains
reported; it does not become observed truth. Simulated and counterfactual values
cannot populate `variables`; they may exist only in labelled assumptions,
beliefs or forecast artifacts.

## 8. Version and write semantics

The proposed single write path is:

`ops.business_state.BusinessStateService.append_version`

The proposed single read path is:

`ops.business_state.BusinessStateService.current` for current reads and
`ops.business_state.BusinessStateService.as_of` for historical reads.
`version_count` and `version_by_hash` are read-only audit/inspection facades;
they grant no write or repair authority.

Required write behavior:

1. validate venture identity, tenant access, actor permission, schema,
   provenance, source scope, temporal ordering, units, conflicts and the input
   manifest before commit;
2. insert the complete version in one SQLite transaction for the canonical
   state tables;
3. use a caller-supplied idempotency key;
4. append positive strictly monotonic per-venture versions, with `valid_at`
   nondecreasing in append order for v1;
5. reject duplicate/reused versions;
6. link `supersedes` and `previous_state_hash` to the immediately preceding
   accepted version;
7. compute `input_fingerprint` over ordered source manifest, contract version
   and normalization-rule version;
   `state_hash` and `input_fingerprint` exclude volatile database row ids and
   wall-clock commit/receipt times; `recorded_at` is metadata outside the
   deterministic content hash;
8. reject mixed-currency aggregation and incompatible units;
9. reject cross-venture references rather than silently dropping them;
10. reject or explicitly represent source conflicts; never choose silently;
11. leave no partial visible version after validation failure or crash before
    commit; implementation tests may use an explicit disabled-by-default
    pre-commit fault-injection seam;
12. never mutate source records or prior accepted state versions.

Retries with the same idempotency key and byte-identical canonical payload must
return the original receipt. Reusing the key with any different payload must
fail closed.

Accepted versions are immutable. Corrections append a new version and create
explicit invalidation/dependency links.

## 9. Cross-store and crash-recovery boundary

Canonical inputs span SQLite, hash-chained JSONL, JSON catalogs and scoped
private stores. This contract therefore does **not** claim atomic cross-store
writes or atomic cross-store crash recovery.

The bounded claim is narrower:

- the canonical version itself is inserted atomically in its SQLite owner;
- a crash before commit exposes no partial canonical version;
- a crash after commit exposes one complete hash-chained version whose input
  manifest can later be reconciled;
- source-store divergence is detected and surfaced as stale/conflicted/failed
  reconciliation rather than hidden.

No migration/backfill protocol is qualified by this document. Existing source
records remain in their current owning stores and are not rewritten or copied
merely because this contract exists. Canonical state starts empty; `current` and
`as_of` before the first accepted version return an explicit absent result,
never a fabricated empty or zero state. Any future backfill requires a separate
reviewed migration protocol, operator approval, dry-run replay counts and
hashes, append-only source-manifest-bound reconstruction, post-migration
reconciliation and rollback-by-invalidation rather than history rewrite.

## 10. Conflict, correction and staleness semantics

There is no automatic source precedence across independent authoritative inputs
for the same variable. Conflicting inputs must either reject the write or be
explicitly recorded as `unknown_status=conflicted` with a durable conflict
record. Copied evidence does not count as independent confirmation.

When source tips advance, current state may remain historically valid but must
be reported as stale rather than fresh. When source evidence is corrected,
withdrawn or superseded, dependent normalized state must be invalidated through
a new append-only version. Historical versions are not rewritten.

## 11. Read and decision boundaries

`current` returns the newest accepted version and recomputes source-tip
freshness through explicit scoped read-only source-state readers. Test readers
may be injected; readers never mutate sources. `as_of` returns the newest
version with `valid_at` not after the requested time, without leaking later
corrections into historical interpretation.

Decision support may consume canonical state only with unknown, stale,
conflicted, provenance and verification labels intact. A canonical state read is
evidence for a decision; it is not approval, authority, causal proof or a
verified outcome. Cognitive, forecasting, learning and executive components may
propose inputs but may not write canonical state directly.

The proposed permission actions are `business_state:write` and
`business_state:read`, checked fail-closed per venture. Initial writer authority
is operator-only; model principals never write and no component may grant itself
either permission. This remains one of the open operator decisions below.

## 12. Open operator decisions

The machine-readable contract records proposed defaults, but these remain open
operator decisions:

1. Accept kernel SQLite `business_state` tables as the canonical owner.
2. Declare the relationship between the financial journal and the legacy cash
   ledger. Proposed default: financial journal plus verified commercial records
   own recorded finance; legacy cash entries remain evidence until reconciled.
3. Declare initial writer authority. Proposed default: operator-triggered local
   service only; no autonomous model writes.
4. Approve retention/deletion semantics for normalized participant references.
   Proposed default: aliases and hashes only, with dependent invalidation on
   withdrawal.
5. Approve a future migration/backfill protocol. Proposed default: no migration
   in v1; historical reconstruction is replay-only after semantic tests pass.
6. Accept the v1 single-currency-per-monetary-variable limitation or require
   multi-currency representation before implementation. Proposed default: fail
   closed on mixed-currency v1 inputs and defer multi-currency support.

Implementation should not begin until these are accepted or amended.

## 13. Pre-implementation semantic tests

`tests/test_business_state_contract.py` is the semantic test gate. The
implementation-facing tests are marked strict `xfail` because no owner exists
yet. They can be forced to run as red-phase tests with:

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
OPENBLAS_NUM_THREADS=1 PYTHONPATH=. \
python -m pytest tests/test_business_state_contract.py --runxfail -q
```

The normal test command keeps the repository regression baseline green while
preserving the pending semantic gate:

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
OPENBLAS_NUM_THREADS=1 PYTHONPATH=. \
python -m pytest tests/test_business_state_contract.py -q
```

When an implementation starts passing those tests, strict xfail becomes XPASS
and the markers must be removed deliberately as part of implementation review.

## 14. Claim boundary

This contract is intentionally conservative. It does not establish:

- a working canonical owner;
- migration or rollback competence;
- complete canonical ownership;
- atomic cross-store behavior;
- externally reconciled accounting truth;
- autonomous operations;
- real entrepreneurial competence;
- external-action authority.

Those claims remain blocked until implementation, migration, reconciliation,
failure recovery and measured semantic tests are complete.
