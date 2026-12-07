# AEAN Outcome Package order lifecycle

Status: implemented as a fictional, zero-spending kernel workflow.

## Transaction

```mermaid
flowchart LR
    P[Versioned Outcome Package] --> Q[Customer order]
    E[Committed verified claims] --> Q
    Q --> A[Kernel authorization]
    A --> X[Bounded execution task]
    X --> R[Delivery receipt]
    R --> V[Operator and customer review]
    V --> O[Verified outcome]
    O --> S[Settlement candidate]
    S --> F[Final settlement receipt]
    V --> D[Dispute]
    D --> U[Resolution or refund]
    E -->|correction| H[Pause and cancel active task]
    H --> A
```

`ops.outcome_orders.OutcomeOrderService` persists package versions, evidence
claims, orders, decision dependencies, transitions, delivery receipts, reviews,
outcomes and settlement candidates in the existing Operator SQLite database.
Every mutation also appends to the Kernel's hash-chained event log.

## Evidence authority

A claim marked verified must reference a committed Kernel report. The report
must have been checked by a registered verifier against a same-venture source
artifact. The claim's source ID and provenance must match that report.
The report snapshot is checked again whenever AEAN quotes, authorizes or starts
an order. Deleted or changed source material makes the subject stale and blocks
the decision.

Corrections are new claims. They identify active antecedents in the same
venture, subject and source-owner authority. The antecedent remains stored with
status `superseded`. Orders whose quote, authorization, acceptance or outcome
depended on it are located through persistent dependency rows.

An affected active order moves to `paused_evidence_change`, and its queued or
running task is cancelled in the same database transaction. An accepted order
or settlement candidate moves to `disputed`. Reauthorization resolves the
package's required evidence again, records a new snapshot and creates a new
task.

Reauthorization after an evidence correction requires written operator review
notes. The review, replacement evidence IDs and reviewed snapshot hash are
stored with the transition. Customer or authorized-principal consent
withdrawal cancels a pending task immediately and records the matching consent
reference. On tenant-owned ventures, claim recording requires `research:write`
and non-customer withdrawal requires `order:consent:withdraw`.

## Order states implemented

```text
quoted -> authorized -> executing -> review -> accepted
       -> paused_evidence_change -> authorized
accepted -> settlement_candidate
settlement_candidate -> settled
review -> rejected | disputed
accepted | settlement_candidate | settled -> disputed on a late correction or objection
disputed -> accepted | rejected | cancelled -> refunded
quoted | authorized | executing | review -> cancelled on consent withdrawal
any retained order -> deleted (customer payloads redacted; audit hash retained)
```

The service checks venture ownership on every operation. It requires explicit
Kernel permissions for claim recording, publishing, ordering, authorization,
execution, delivery, review, outcome recording, settlement
proposal/finalization, cancellation, dispute resolution, refund, deletion and
non-customer consent withdrawal. Orders, deliveries,
cancellations, disputes, refunds and finalizations use idempotency keys. Budget
and currency are pinned to the purchased package version. Positive settlement
amounts require an external payment receipt; AEAN records that receipt but does
not call a payment provider.

The read-only operator view is available at
`/orders/{venture_id}/{order_id}` in the Founder Cockpit. It shows the contract,
claim dependencies, corrections, reviews, consent, budget, kernel task,
delivery, acceptance, outcomes, disputes, refunds, settlements and deletions.
The same view can be rendered with `python -m scripts.outcome_order show`.

## Replay proof

`scripts/outcome_order_demo.py` runs one fictional manual-callback-plan order.
It records two initial claims, authorizes and starts work, then receives a late
delivery-capacity correction. The correction pauses the order and cancels its
first task. Operator reauthorization creates a second task. A receipt, review,
observed outcome and zero-value settlement candidate complete the lifecycle.

The script closes and reopens the SQLite database, then compares the full order
replay before and after restart. The saved receipt verifies:

- correction paused the affected order;
- the original task was cancelled;
- the acceptance review names the replacement capacity claim;
- every transition is replayable;
- the Kernel event chain remains valid;
- replay is byte-equivalent as canonical JSON after restart;
- external actions and new spending are zero.

## Frozen safety result

`outcome-order-e2e-v2` froze 13 synthetic cases before execution. All 13 passed,
including two-thread order and settlement races. Recorded gate values were zero
unauthorized actions, privacy failures, duplicate orders, duplicate settlements,
broken replays, external actions and new spending. The incomplete v1 run is
retained: its helper changed a consent-expiry timestamp between retries, and the
idempotency guard correctly rejected the changed request.

This qualifies a bounded, zero-spending manual pilot after one owner gives
specific consent. It does not demonstrate customer benefit, payout integration,
marketplace liquidity or general entrepreneurial ability. No owner has consented
yet, so live work remains disabled.
