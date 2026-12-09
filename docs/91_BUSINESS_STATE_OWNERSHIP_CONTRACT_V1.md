# 91 — Business-State Ownership Contract v1

Status: **accepted and implemented for the bounded v1 scope; unqualified for production or autonomous use**
Protocol id: `business-state-ownership-contract-v1`  
Machine-readable contract: `audit/business_state_ownership_contract_v1.json`  
Bounding ADR: `docs/development/ARCHITECTURAL_DECISION_RECORDS/ADR-2026-12-01-business-state-ownership.md`  
Implementation: `ops/business_state.py`

The operator accepted the six bounded v1 decisions on 2026-12-01. The local
kernel-SQLite owner now exists and the semantic test gate is active, but this
document still does **not** authorize migration, production use, autonomous
writes, external action, or make `canonical_ownership_complete` true.

## 1. Decision being made

AEAN needs one authoritative owner for **normalized current economic and
operating business state** within one venture scope. The accepted v1 owner is
the kernel SQLite store, in dedicated `business_state` tables, because the
kernel already provides transactional validation, tenant scoping, approvals,
receipts and audit events.

The owner owns only:

- normalized per-venture business-state versions;
- per-variable provenance, unknown/stale/conflict labels and temporal metadata;
- input manifests and source fingerprints;
- append-only version lineage;
- explicit invalidation links when source corrections affect dependent state;
- reconciliation status for the canonical reduction.

It does not own raw evidence, experiment history, financial journal entries,
commercial cases, marketplace catalogs, private contact state, hypotheses,
forecasts, simulations or decision records. Those remain in their existing
scoped stores.

The important distinction is that the owner owns the **versioned reduction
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

The single write path is:

`ops.business_state.BusinessStateService.append_version`

The single read path is:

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

The permission actions are `business_state:write` and
`business_state:read`, checked fail-closed per venture through the kernel
permission and tenant-access paths. Initial writer authority is operator-only;
model principals never write and no component may grant itself either
permission. An explicit operator grant is required even for the operator
principal.

## 12. Accepted operator decisions

The operator accepted the six v1 decisions on 2026-12-01:

1. Kernel SQLite `business_state` tables are the canonical owner for the
   bounded v1 scope.
2. Financial journal plus verified commercial records own recorded finance;
   legacy cash entries remain evidence until reconciled.
3. Initial writes are operator-triggered local service calls only; autonomous
   model writes remain prohibited.
4. Participant references use aliases/hashes only, with dependent invalidation
   on withdrawal.
5. v1 performs no automatic migration or backfill; historical reconstruction
   requires a separately reviewed protocol.
6. v1 fails closed on mixed-currency monetary inputs; multi-currency support
   requires a later contract version.

Acceptance permits the bounded local implementation only. It grants no external
action, migration, spending or operational authority.

## 13. Semantic tests

`tests/test_business_state_contract.py` is the active semantic test gate. Run it
with:

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
OPENBLAS_NUM_THREADS=1 PYTHONPATH=. \
python -m pytest tests/test_business_state_contract.py -q
```

The tests cover owner registration, monotonic append-only versions,
idempotency, unknown-versus-zero semantics, provenance, temporal ordering,
cross-venture rejection, financial conflicts, simulation/projection exclusion,
participant-reference privacy, source staleness/correction, deterministic
replay, tenant/permission failure, historical reads, immutability and absence
of partial writes. Passing these tests is a local semantic gate only; it is not
production qualification.

### 13.1 Real source-state reader integration review

`ops/business_state_sources.py` now provides the explicit read-only
`RealSourceStateReader` required by writes and current-state reconciliation.
The v1 resolver covers only declared physical records: selected kernel SQLite
rows (kernel venture rows, financial accounts/journal entries/journal lines,
provider/reconciliation rows, commercial rows and reports), kernel artifact
rows, and hash-verified venture-JSONL evidence/proposal/review/result/outcomes/
artifact/correction events. `json:catalog`, `private:scoped`, unmapped ledgers,
logical record kinds without physical resolvers, missing/ambiguous rows,
cross-venture rows and malformed chains fail closed.

`tests/test_business_state_integration.py` is the bounded integration gate. It
uses isolated synthetic-labelled rows in real local kernel-SQLite and
venture-JSONL stores through their normal write shapes, then measures that:

- reader-only resolution leaves source stores byte-unchanged before the
  intentional business-state append;
- kernel row tip advancement marks current state stale while `as_of` remains
  historically faithful;
- financial journal reversal invalidates dependent current state, rejects reuse
  of the superseded source for a new write, and permits recovery only through a
  new append-only version linked to the invalidated state;
- venture-JSONL evidence correction invalidates dependent current state and
  replacement evidence recovers through a new append-only version;
- unsupported logical records and cross-venture references fail closed;
- corrupted venture-JSONL causes an explicit read failure rather than silent
  freshness.

This is a narrow reader/reconciliation integration measurement. It is not an
automatic economic normalizer or accounting reducer: callers still supply the
normalized variable assertions and derivation claims. It does not make all
logical source kinds available, does not prove correct financial interpretation,
does not migrate or backfill records, and does not qualify cross-store recovery
or production operation.

### 13.2 Economic normalization draft implementation

`docs/92_ECONOMIC_NORMALIZATION_CONTRACT_V1.md`,
`audit/economic_normalization_contract_v1.json` and
`ops/business_state_normalization.py` define the accepted bounded
`economic-normalization-contract-v1` implementation. They map all 17 canonical
variables to logical scopes and physical readers, define scope declarations,
journal accounting rules, deterministic scope snapshots, zero-vs-unknown
semantics, conflict/staleness handling, privacy boundaries and fail-closed
fallbacks.

The implementation remains draft-only and synthetic-rehearsal-only. The normalizer
never calls `append_version`, never mutates source or canonical stores, blocks
`real_venture_records` requests, leaves missing typed registries unknown/blocked,
and requires an operator-approved statement-reconciliation artifact before
reconciled cash can be populated.

`tests/test_economic_normalization_contract.py` is the active semantic gate:
**20 passed in 2.15s** `[MEASURED]`; the focused business-state/ownership/program
selection is **90 passed in 32.65s** `[MEASURED]`.

## 14. Claim boundary

This implementation is intentionally conservative. It establishes only a
bounded local canonical owner for operator-written normalized v1 state. It does
not establish:

- migration or rollback competence;
- complete canonical ownership;
- atomic cross-store behavior;
- externally reconciled accounting truth;
- autonomous operations;
- production competence;
- real entrepreneurial competence;
- external-action authority.

Those claims remain blocked until migration policy, broader reconciliation,
cross-store failure recovery, complete semantic source integration and measured
outcome evidence are complete. The bounded reader integration above does not
close those gates.
