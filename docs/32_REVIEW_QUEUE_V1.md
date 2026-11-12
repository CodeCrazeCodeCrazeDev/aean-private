# Review queue v1

Contract: `review-queue-v1`. Status: implemented; read-only aggregation
over existing registries — the catalog-side "needs a decision" inbox
named in `docs/21` §11 Stage 3 ("human review queues").

## Scope

`ops/review_queue.py::review_queue(...)` collects items already waiting
in bound registries and returns one deterministic queue. It does not
create states, approve anything, or replace `ops/approvals` — approval
items keep their own queue; this is the work/catalog view beside it.

## Queues (fixed urgency order, oldest first within each)

| queue | source state |
|---|---|
| `dispute_open` | `DisputeRegistry` status `open` |
| `wo_disputed` | work order state `disputed` |
| `reopen_requested` | `ManualOutcomeStore` kind `reopen` |
| `stale_evidence` | listed package with invalidated claim deps |
| `package_review` | package state `operator_review` |
| `wo_review` | work order state `review` |
| `settlement_pending` | work order state `settlement_candidate` |
| `quote_awaiting_response` | quote status `issued` |

Every item carries `queue`, `id`, `since`, `detail`, `refs` (the ids it
joins on). Output reports `sources` (which stores were bound),
`counts`, `advisory_only: true`, `mutates: false`,
`authorizes: false`.

## Honesty rules

1. Read-only derivation — a queue entry is evidence of a pending
   state, never a new claim or permission.
2. Unbound stores contribute nothing and are reported under `sources`.
3. Ordering is deterministic: queue rank, then `since` ascending, then
   id — same inputs, same queue, every run.
4. No scoring, prioritization-by-ML, or auto-action: the operator (or
   a future approved adapter) decides; this module only lists.
