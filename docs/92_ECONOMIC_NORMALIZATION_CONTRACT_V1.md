# Economic Normalization Contract v1 — bounded draft implementation

**Status:** accepted; **bounded draft implementation exists; scoped/unqualified**
**Machine-readable contract:** `audit/economic_normalization_contract_v1.json`
**Protocol id:** `economic-normalization-contract-v1`
**Canonical owner it feeds:** `sqlite:kernel.business_state` / `business-state-ownership-contract-v1`
**Date:** 2026-12-02

This document defines the bounded contract for turning explicit source scopes
into a draft `BusinessStateService.append_version` payload. It is intentionally
a **normalization contract**, not an accounting package, production rollout,
or authorization change.

The contract answers: *given one venture, one `valid_at`, one known period, and
one currency, how may local source records be read and reduced into the 17
canonical business-state variables?*

## 1. Boundary

The implemented path is read-only and draft-only:

- The normalizer reads explicit source scopes and emits a draft payload plus a
  source manifest.
- It never calls `BusinessStateService.append_version`.
- It never mutates source stores or canonical state.
- It never migrates, backfills, repairs, normalizes source history, or merges
  stores.
- It never authorizes spending, deployment, publication, outreach, or any other
  external action.
- It never upgrades simulations, forecasts, lifecycle-position projections,
  scenario inputs, beliefs, or economic-model parameters into actual state.
- It never closes `canonical_ownership_complete`.

`ops.business_state.BusinessStateService.append_version` remains the only
write boundary, and it remains operator-triggered.

## 2. Implemented interface

Implemented module:

```text
ops.business_state_normalization
build_business_state_payload(
    request,
    *,
    source_state_reader,
    source_scope_reader,
)
```

Inputs:

- `source_state_reader`: existing point-record resolver implementing
  `business-state-source-reader-v1`.
- `source_scope_reader`: a read-only resolver implementing
  `economic-source-scope-reader-v1`. `KernelScopeReader` currently supports
  `venture_row` and `journal_lines`; an injected reader may support bounded
  `latest_numeric` scopes. Unsupported scope kinds fail closed.

Output:

```text
status: ready_for_operator_review | blocked | failed_closed
payload: append_version-compatible argument mapping or null/incomplete-safe
source_manifest: business-state source manifest
scope_snapshots: deterministic scope membership + tip fingerprints
unresolved_scopes / conflicts / warnings
mutates=false, writes_business_state=false, authorizes=false
```

A draft is a candidate for operator review only. Its existence does not imply
that it can or should be written.

## 3. Request and scope declarations

Every normalization request must carry:

- `venture_scope` and `kernel_venture_id`;
- `valid_at`, `known_at`, and `accounting_period`;
- `currency` — exactly one ISO-4217 currency for all monetary inputs;
- `business_model` — needed for `not_applicable` inventory semantics;
- `data_basis` — `real_venture_records`, `synthetic_rehearsal`, or
  `demo_fixture`; no mixing;
- operator `actor` and `idempotency_key`;
- `scope_declarations`.

A scope declaration is an operator-provided statement that a named enumerable
scope is complete for a variable, selector, and period. It must cite an active
`basis_ref` through the explicit reader. Allowed v1 carriers are:

- `kernel_artifact`,
- `kernel_report`,
- `venture_evidence_event`,
- or a future `operator_scope_declaration`.

A declaration is evidence about the named enumerable scope only. It is not a
global "all business data complete" claim. The normalizer may not generate
scope declarations for itself, and it may not infer completeness from the fact
that a table query returned rows.

## 4. Scope snapshots and deterministic replay

Each physical reader scope must return a snapshot containing:

- `scope_id`, `variable`, `selector`;
- ordered `record_refs`;
- `record_count`;
- deterministic `tip_fingerprint`;
- `read_at`;
- `complete_scope` and `reader_status`.

The scope fingerprint is a SHA-256 over canonical JSON containing the contract
id, selector, ordered source identities/locators, and ordered per-source tips.
Record refs sort by canonical JSON before hashing, so database row order cannot
change a fingerprint.

Replay is deterministic in the bounded sense: the same source tips plus the
same canonical request must produce the same normalization run id and payload
hashes. Wall-clock read times are provenance metadata, not replay inputs.

## 5. Temporal and provenance invariants

The contract preserves the business-state owner's temporal fields rather than
collapsing them into one timestamp:

- `occurred_at` is source-record business time;
- `valid_at` is the business truth boundary for balances and status;
- `known_at` is the source-knowledge cutoff;
- `read_at` is retrieval/fingerprint metadata only.

`valid_at` must not be later than `known_at`. Revenue and cost reductions use
`occurred_at` inside the explicit accounting period `[start, end)`, never the
retrieval date. Historical `as_of` semantics remain faithful: later correction,
withdrawal, supersession or source-tip advancement cannot rewrite an earlier
version.

Every emitted variable must preserve the owner contract's provenance envelope:
`source_refs`, `checked_refs`, `unknown_status`, `unknown_reason`,
`epistemic_basis`, `verification_status`, `confidence`, `observed_at`,
`known_at`, `fresh_until`, and matching `derivation.method`/`derivation.inputs`.
Financial refs preserve `independence_token`; copied evidence can corroborate
but cannot vote as independent evidence. Every source used by the payload must
appear in `source_manifest.sources` with its tip fingerprint and `read_at`, and
completeness rows remain per variable/scope rather than global.

## 6. Shared accounting rules

- Monetary values are integer minor units only.
- One currency per normalized version. Mixed-currency inputs fail closed; v1
  has no FX conversion or cross-currency aggregation.
- Journal lines own recorded finance arithmetic. Provider records, commercial
  records, llm/tool receipts and provider counters reconcile or corroborate;
  they are not added on top of journal lines.
- Balance scope: cash assets use `debit_minor - credit_minor` through
  `valid_at`.
- Revenue scope: revenue accounts use `credit_minor - debit_minor` within the
  declared period.
- Expense scope: expense accounts use `debit_minor - credit_minor` within the
  declared period.
- Posted reversal entries are included as posted journal movements. A
  superseded or corrected source reference still invalidates freshness for a
  new version.
- Journal entries must reconcile to their lines; unbalanced or incomplete
  journal scopes fail closed.
- Known zero requires complete enumerable scope evidence plus a matching scope
  declaration. Empty query results alone are not evidence of zero.
- Financial scopes that have no relevant accounts are `unknown`, not zero.

## 7. Variable map

The full map is in `audit/economic_normalization_contract_v1.json`. A listed
physical reader may provide authoritative evidence, corroborating scope
evidence, or scope-declaration support; only record kinds admitted by the
business-state ownership contract may appear in `variable.source_refs`. The
design summary is:

| Variable | Authoritative logical scope | Reduction | Current physical coverage |
| --- | --- | --- | --- |
| `venture_status` | kernel venture identity | copy active ventures row; mandatory | point reader exists |
| `cash_recorded_minor` | posted cash-account journal lines | signed balance sum through `valid_at` | `KernelScopeReader.journal_lines` implemented |
| `cash_reconciled_minor` | explicit provider/statement balance + matched reconciliation | copy reconciled balance | blocked: no statement-balance record kind |
| `monthly_revenue_recorded_minor` | posted revenue-account journal lines in period | credit-minus-debit period sum | `KernelScopeReader.journal_lines` implemented |
| `monthly_cost_recorded_minor` | posted expense-account journal lines in period | debit-minus-credit period sum | `KernelScopeReader.journal_lines` implemented |
| `cash_reserve_required_minor` | declared account minimum/operator/contractual reserve constraints | max active constraint | missing typed constraint registry |
| `operator_capacity_minutes_per_month` | active operator capacity declarations | newest active declaration; conflict if independent declarations diverge | bounded `latest_numeric` scope via injected reader; no kernel typed registry |
| `committed_operator_minutes_per_month` | typed open work commitments | sum open committed minutes | blocked: no commitment registry |
| `active_customers` | customer relationship registry + transition evidence | distinct active customer aliases | blocked: no canonical relationship registry |
| `paying_customers` | matched provider↔journal reconciled customer payments | distinct verified customer aliases | scope reader needed |
| `qualified_leads` | consented lead aliases + typed qualification criteria | distinct qualified aliases; suppression wins | private bridge + qualification registry missing |
| `open_customer_commitments` | typed open customer obligations | distinct open obligations | blocked: no complete commitment registry |
| `delivery_capacity_units_per_month` | declared/measured delivery capacity | newest active declaration or validated measurement | bounded `latest_numeric` scope via injected reader; no kernel typed registry |
| `inventory_units` | saleable inventory records, when business model says inventory applies | count saleable units or `not_applicable` | request business-model `no_inventory` binding implemented; inventory registry still missing |
| `unresolved_obligations_count` | complete union of financial/commercial/outcome/risk/compliance/escalation obligations | distinct open obligations | blocked: no complete obligation union |
| `contact_allowed` | affirmative permission scope + complete suppression checks | `true` only with affirmative authority and clean checks; explicit denial gives `false`; otherwise `unknown` | private bridge and permission snapshot needed |
| `regulatory_status` | current operator/qualified-human regulatory review | copy review status; silence is not compliance | missing review registry |

### Customer, lead, commitment and obligation counting

- Counts use canonical aliases/hashes and scoped obligation ids only.
- Copied evidence never creates a second vote.
- Commercial events can support a relationship, payment, commitment or
  qualification claim, but they do not manufacture an authoritative state by
  themselves.
- Private contact details stay in `private:scoped`; canonical values carry only
  aliases/hashes and source refs.
- Suppression and withdrawal win over affirmative contact or lead evidence.

### Operator capacity

- `operator_capacity_minutes_per_month` is a declared capacity figure for a
  period.
- `committed_operator_minutes_per_month` is an open typed commitment total.
- `ops/operator_time.py` records work actually performed; those actuals are
  evidence for review/capacity claims but do not replace a commitment registry.

### Inventory and delivery capacity

- `inventory_units` may be `not_applicable` only when venture genesis or
  operator business-model evidence explicitly says the venture carries no
  inventory. Otherwise missing inventory scope is `unknown`.
- `delivery_capacity_units_per_month` may come from an active declaration or a
  validated measured capability record. It may not be inferred from demand,
  workload, or lifecycle stage.

### Contact and regulatory status

- `contact_allowed` is canonical state, not authorization. `true` requires
  affirmative scoped permission and complete suppression checks. Explicit
  denial/suppression gives known `false`. Missing permission scope gives
  `unknown`; downstream action gates must still default-deny.
- `regulatory_status` copies the latest active operator/qualified-human review.
  Silence is not compliance, and `not_reviewed` is meaningful only when a
  complete review registry exists.

## 8. Failure and recovery semantics

The draft must preserve the existing owner semantics:

- `unknown` remains distinct from `0`, `false`, and `not_applicable`.
- A missing scope, missing reader, missing record kind, missing nonempty
  anchor, stale tip, malformed declaration, private-scope bridge absence, or
  mixed currency yields `unknown`, `blocked`, or `failed_closed` — never a
  plausible-looking value.
- Independent source conflicts remain `conflicted` or reject the draft under
  the variable's conflict policy.
- Same source identity + same value deduplicates; same source identity +
  divergent content fails closed.
- Corrected, withdrawn, or superseded source records cannot remain active
  evidence. Recovery is append-only: the operator causes a newer version to be
  written with fresh valid sources.
- Source-tip advancement between draft normalization and canonical append
  means the draft is stale and cannot become a fresh version.
- Historical `as_of` reads remain unchanged; corrections do not rewrite prior
  versions.

## 9. Explicitly unresolved source gaps

The contract is deliberately honest about missing semantic sources. Current
physical reader coverage does **not** prove authority. In particular, v1 has no
durable resolver for all of:

- provider statement balances;
- typed cash-reserve constraints;
- operator capacity declarations;
- typed work commitments;
- customer relationship registry;
- typed qualification criteria;
- open customer commitment registry;
- typed delivery-capacity records;
- inventory records;
- complete financial/commercial/outcome/risk/compliance obligation union;
- tenant contact-scope binding and affirmative contact scope;
- regulatory review registry.

Until those scopes exist or are declared through an approved mechanism, the
corresponding variables must remain `unknown`/`blocked`; this is a feature of
the contract, not a bug to smooth over.

## 10. Qualification boundary

Even if a later implementation follows this contract perfectly, it proves only
that local, explicit scopes can be deterministically reduced into a draft.
It does **not** prove:

- externally reconciled accounting truth;
- complete logical-source coverage;
- semantic source qualification;
- crash recovery or cross-store atomicity;
- production operation;
- autonomous action;
- real customer usefulness;
- real-world economic competence.

## 11. Acceptance and implementation boundary

The operator accepted the draft-only contract and bounded v1 defaults on
2026-12-02. The first implementation remains `synthetic_rehearsal`-only by
default; `real_venture_records` requests return `blocked` until a separate
operator decision widens that boundary. Provider statement balances require an
operator-approved statement-reconciliation artifact; provider records alone do
not populate reconciled cash. Missing typed registries are not fabricated and
corresponding variables remain `unknown` or `blocked`.

The implementation-facing semantic gate is
`tests/test_economic_normalization_contract.py`. The current bounded gate is
green: **20 passed in 2.15s** `[MEASURED]`. The focused
contract/business-state/ownership/program selection is **90 passed in 32.65s**
`[MEASURED]`.

Remaining operator-dependent boundaries include real-record draft eligibility,
missing typed registries, migration/backfill, production use, autonomous writer
expansion, multi-currency representation and operational reliance on normalized
economic state.
