# Order projection v1 — canonical read-only view over both order stores

`order-projection-v1` implements the MKT-06 `next_change` from
`audit/marketplace_architecture_v1.json`: *"build a read-only canonical
projection before any migration"* between the two order lifecycles —
`work-order-v1` (JSON catalog, `ops/work_orders.py`) and the audited
outcome-order lifecycle (SQLite `outcome_orders`,
`ops/outcome_orders.py`).

## What it is

`ops/order_projection.py::project()` returns one document containing
every order from both stores, each row carrying:

- `order_id`, `source` (`work_order` | `outcome_order`), `venture_id`
- `canonical_state` — one shared vocabulary (below)
- `raw_state` — the store's own state string, preserved verbatim
- `mapped` — false when the raw state is unknown to the projection
- `created_at` / `updated_at`, `amount`, `currency`, `customer`,
  `package_id`, `package_version`
- `detail.last_transition` for outcome orders (latest
  `outcome_order_transitions` row: to_status, reason, actor, time)

`summary` adds a per-venture canonical-state histogram and an explicit
`unmapped` list. `mutates:false`, `authorizes:false`,
`payment_executed:false` are structural — this is a projection, not a
write path and not a payment rail.

## Canonical lifecycle

```
quoted -> awaiting_consent -> authorized -> executing -> in_review
    -> accepted -> settlement_candidate -> settled
side states: paused, rejected, disputed, refunded, cancelled, expired
```

Mapping notes: both stores say `review` → canonical `in_review`;
outcome-only `paused_evidence_change` → `paused`. Work-order
`awaiting_consent` has no outcome-order counterpart (outcome orders
carry `consent_status` separately). **Unknown raw states never get
guessed** — they surface as `canonical_state="unmapped"` with the raw
value in `summary.unmapped`, which is the schema-drift alarm this
projection exists to provide.

## Read-only guarantees

- Work orders load via `WorkOrderRegistry.load(path)` — contract-checked
  JSON parse; an in-memory registry may also be passed.
- Outcome orders are read through `sqlite3.connect("file:…?mode=ro",
  uri=True)`. `OutcomeOrderService` is deliberately NOT constructed —
  its `__init__` runs schema DDL. Verified: projecting leaves the DB
  file byte-identical (test-pinned).
- Missing DB/table/path → zero rows, not an error.

## Honest limits

- This unifies *state vocabulary and visibility* only. It does not
  merge records, reconcile amounts, or create a shared write
  coordinator — MKT-06 explicitly defers migration until this
  projection proves the mapping.
- `amount` is `budget_cap`/`approved_budget` as declared at quote time,
  not a realized or reconciled figure; `currency` may be absent on
  work orders (reported `null`, never assumed).
- `venture_id` mixes int (kernel DB) and optional tenant/venture fields
  (JSON catalog); rows keep whatever the store recorded.

## Tests

`tests/test_order_projection.py` — 6 tests: both state maps, the
read-only byte-identity check, unmapped fail-closed behavior,
combined projection + structural flags, empty/missing stores,
per-venture histogram. **6 passed** `[MEASURED]`.
