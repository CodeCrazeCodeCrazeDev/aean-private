# package-registry-v1 + work-order-v1 — Stage-1 marketplace objects

Protocol ids: `package-registry-v1`, `work-order-v1`. Implements the
persistence and state-machine half of `docs/21_UNIVERSAL_AEAN_DESIGN.md`
§4.1–4.2 / §11 Stage 1, on top of the existing contract layer
`ops/outcome_package.py` (validate / eligibility / settlement
candidate). Modules: `ops/package_registry.py`,
`ops/work_orders.py`. Tests: `tests/test_package_work_orders.py`.

These objects track commercial state. They move no money, send
nothing, and grant no authority — settlement execution remains a
Kernel action requiring applicable authority (21 §4.4), exactly as
`settlement_candidate()` already returns a recommendation, never a
payment instruction.

## 1. package-registry-v1

A versioned, immutable catalog of Outcome Package declarations.

### States (21 §4.1, plus one documented addition)

```text
draft -> structurally_valid -> evidence_qualified -> operator_review
      -> listed -> paused -> retired
listed -> suspended -> listed | retired        (suspended reversible)
paused -> listed | retired
draft -> retired                               (ADDED: abandonment)
retired: terminal
```

- `structurally_valid` runs `validate_outcome_package` — invalid
  declarations cannot advance.
- `evidence_qualified` runs `package_eligibility` and requires
  `eligible: true` for every declared evidence subject; the check
  detail is recorded in the transition history. `authority_granted`
  stays `False` — eligibility is review-readiness, not permission.
- `operator_review -> listed` is the only path to the shelf; every
  transition requires `by="operator"`.
- Only a **new version** changes a listed contract: `(package_id,
  version)` is immutable, versions must increase, and work orders pin
  the version they were quoted against.

### Persistence

JSON catalog (`{"contract": "package-registry-v1", ...}`), same pattern
as `ops/connectors.py`. On load every package is re-validated with
`validate_outcome_package`; an invalid entry is **demoted to `draft`**
(fail-closed — it must re-earn qualification) with a `catalog-load`
history note. There is no `rejected` state in 21 §4.1, so demotion is
the honest analog of the connector registry's forced rejection.

## 2. work-order-v1

A customer-specific purchase and authority boundary pinning one
package version (21 §4.2).

### Required quote fields

`customer`, `goal`, `acceptance_criteria`, `approved_budget`,
`deadline`, `idempotency_key` — plus optional `tenant`, `venture_id`,
`evidence_snapshot`, `permissions`, `capacity`. `quote()` resolves the
package through the registry and **requires state `listed`**; the
resolved `(package_id, version)` is pinned forever — later package
versions never mutate an existing work order.

`idempotency_key` is required (21 §9). Replaying the same key returns
the existing work order instead of creating a duplicate.

### States (21 §4.2)

```text
quoted -> awaiting_consent -> authorized -> executing -> review
       -> accepted -> settlement_candidate -> settled
       -> rejected | disputed | refunded | cancelled | expired
```

Legal transitions (implementation of the 21 diagram):

| From | To |
|---|---|
| quoted | awaiting_consent, cancelled, expired |
| awaiting_consent | authorized, cancelled, expired |
| authorized | executing, cancelled, expired |
| executing | review, disputed, cancelled |
| review | accepted, rejected, disputed |
| accepted | settlement_candidate, disputed |
| settlement_candidate | settled, refunded, disputed |
| disputed | review, refunded |
| rejected / refunded / settled / cancelled / expired | terminal |

### Gates (the parts that are not just bookkeeping)

- `awaiting_consent -> authorized` requires `consent_ref` — consent is
  recorded before authority, matching the package's
  `consent_required: true` invariant.
- `authorized -> executing` requires `kernel_receipt_id` — the 21 rule
  "no transition into executing is valid without a Kernel
  authorization receipt". v1 interprets that receipt as a
  `tool_receipts` row: when the registry is bound to an `Operator`,
  the receipt must exist and (when the work order names a
  `venture_id`) belong to that venture — `receipt_verified` is recorded
  in history either way, so a declared-but-unverified receipt is
  labeled, never hidden. A dedicated authorization-receipt type is
  future work.
- `review -> accepted` requires an `acceptance` record (who accepted,
  when, on what evidence) — stored verbatim.
- `accepted -> settlement_candidate` requires an `outcome` record and
  re-runs `ops.outcome_package.settlement_candidate`: it must return
  `settlement_candidate: true` (verified observed outcome +
  operator approval) or the transition is refused. The candidate
  result is stored in history.
- `settlement_candidate -> settled` requires `settlement_ref` — an
  authorization reference. The registry records the reference; it
  never executes payment (`payment_executed` stays `False` by
  construction — there is no code path that moves money).

## 3. Explicit non-goals (v1)

- No quote/pricing engine, no search, no disputes workflow beyond the
  state, no refund execution, no settlement rails, no tenant
  isolation beyond recorded fields.
- The shared claim/dependency graph invalidation (21 Stage 1 bullet
  1) is not in this slice — `ops/memory.py` correction/dependency
  utilities exist but are not yet wired to package eligibility.
- `paused`/`suspended`/`expired` carry no automatic timers; `expired`
  is an explicit operator transition in v1.
