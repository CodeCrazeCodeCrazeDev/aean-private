# Package reputation v1

Contract: `package-reputation-v1`. Status: implemented as a
receipt-derived counter; explicitly **not** a reputation score.

## Why a counter, not a reputation

`docs/23_CAPABILITY_GAP.md` (Face 4): "Marketplace reputation is only
as honest as the receipt stream — it inherits Face 3's
outcome-pairing machinery; without real outcomes it is a counter, not
a reputation." This module is that counter: it aggregates what the
operator actually recorded and refuses to invent a quality number.

## Inputs (all optional, all read-only)

| store | contributes |
|---|---|
| `PackageRegistry` | catalog state per package (`listed`, version) — context, not a receipt |
| `WorkOrderRegistry` | work-order totals + state histogram; wo→package map for joins |
| `ManualOutcomeStore` | outcome records (verification status, complaints, owner minutes, observed_at) + reopen requests |
| `DisputeRegistry` | open/resolved disputes + resolution kinds (refund_full / refund_partial / reject_claim / no_action) |

## Output

Per `package_id`, sorted:

- `work_orders_total`, `work_order_states`
- `outcomes_total`, `outcomes_by_verification`,
  `verified_observed_outcomes` (the same count
  `package-search-v1` accepts as `outcome_counts`),
  `complaints_total`, `owner_minutes_total`,
  `latest_outcome_observed_at`
- `reopens_total`, `disputes_open`, `disputes_resolved`,
  `dispute_resolutions`
- `distinct_customers` (customer aliases behind recorded outcomes;
  requires work_orders + outcomes bound) and
  `distinct_outcome_evidence_ids` (distinct evidence IDs cited by
  outcomes)
- `receipts_seen` — false for catalog-only entries with zero records

Top level: `basis: "operator_recorded_receipts"`,
`calibrated: false`, `is_score: false`.

## Honesty rules

1. A **bound** store with no records for a package reports honest
   zeros; an **unbound** store leaves its dimensions `null`
   (unmeasured) — absent data is never zero.
2. Dispute/reopen records join to packages through the work-order
   registry; records that cannot be mapped are counted in
   `unmapped_records`, never silently dropped or guessed.
3. No score, rank, rating or weighting is computed anywhere. Adding
   one requires real outcome data and a preregistered calibration
   protocol — a future gate, not a default. `distinct_customers` and
   `distinct_outcome_evidence_ids` are source-dependence clues only;
   they do not prove identity resistance, independence or absence of
   collusion.
4. Read-only: no registry mutations, no external actions, no money.
