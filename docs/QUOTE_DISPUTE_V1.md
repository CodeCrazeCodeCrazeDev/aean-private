# quote-v1 + dispute-v1 — priced offers and post-acceptance safety

Protocol ids: `quote-v1`, `dispute-v1`. Modules: `ops/quotes.py`,
`ops/disputes.py`. Completes the commercial object set sketched in
`docs/21_UNIVERSAL_AEAN_DESIGN.md` §4 (quote → work order → outcome →
settlement candidate → settlement, with dispute/refund branches).

## quote-v1 — the immutable offer

A quote snapshots `price`, `currency`, `authorized_budget`, terms
(`goal`, `acceptance_criteria`, `deadline`) and `valid_until` **at
issuance** — a later package version never mutates an issued offer.
Only a `listed` (and claim-fresh, when a ClaimStore is bound)
package can be quoted; `purchasable()` already enforces both.

States: `issued → accepted | declined | expired | superseded`
(all terminal). `accept()` creates the Work Order pinned to the
quote's package version and stores `work_order_id` on the quote.
Idempotent on `idempotency_key` with kernel-style request-hash
binding. Quotes move no money and contact no one.

## dispute-v1 — objections and refund *recommendations*

`open(work_order_id, reason, evidence_refs)` records a dispute —
one open dispute per work order. Where the work-order state machine
allows (`executing`/`review`/`accepted`/`settlement_candidate`), the
order transitions to `disputed`; post-terminal orders are
record-only (`wo_transitioned=False`), same honesty rule as
`manual_outcome.request_reopen`.

`resolve(dispute_id, resolution, amount?, rationale, evidence_refs)`
records one of `refund_full | refund_partial | reject_claim |
no_action`:

- `refund_partial` requires a positive finite `amount`; other
  resolutions reject `amount`.
- The resolution stores a `refund` recommendation with
  `payment_executed: False` — **always**. There is no code path that
  moves money; settlement/refund execution remains a Kernel action
  requiring applicable authority (21 §4.4).
- Where the order sits in `disputed`, refund resolutions move it to
  `refunded` and claim rejections/no-action back to `review`.

## Non-goals (v1)

- No pricing engine beyond the package's declared `price`/
  `authorized_budget`; no tax, discounts, multi-line items, or
  customer-facing quote delivery (quotes are records, not sent
  offers).
- No payment rails, escrow, or refund execution.
- Dispute evidence is references, not adjudication.
