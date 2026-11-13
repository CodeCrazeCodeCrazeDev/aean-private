# Lifecycle projection v1 — canonical workflow stage view (EOS-04)

`lifecycle-projection-v1` implements the EOS-04 `next_change` from
`audit/enterprise_os_v1.json`: *"Workflow lifecycles use several
state vocabularies and do not yet project into one orchestration
view -> add read-only lifecycle projections before attempting a
shared write coordinator."*

## What it is

`ops/lifecycle_projection.py` maps each ops store's raw state into
ONE canonical stage vocabulary — the same discipline
`order-projection-v1` applied to the two order lifecycles, extended
to every workflow store:

```
intake -> qualification -> approval -> execution -> review
    -> settlement -> closed_positive / closed_negative
side states: paused, unmapped
```

Raw vocabularies are transcribed verbatim from each store's
`STATES`/`CANDIDATE_STATES`/status constants:

| entity_type | source | raw states |
|---|---|---|
| `package` | `ops/package_registry.py` | draft, structurally_valid, evidence_qualified, operator_review, listed, paused, suspended, retired |
| `connector` | `ops/connectors.py` | registered, contract_valid, sandbox_passed, credentialed, listed, suspended, rejected, retired |
| `onboarding_record` | `ops/onboarding_records.py` | applied, screening, accepted, rejected, withdrawn, paused |
| `quote` | `ops/quotes.py` | issued, accepted, declined, expired, superseded |
| `work_order` | `ops/work_orders.py` | quoted, awaiting_consent, authorized, executing, review, accepted, settlement_candidate, settled, rejected, disputed, refunded, cancelled, expired |
| `outcome_order` | `ops/outcome_orders.py` | quoted, authorized, executing, review, paused_evidence_change, accepted, settlement_candidate, settled, disputed, refunded, cancelled (+rejected/expired) |
| `candidate` | `ops/self_improve.py` | proposed, contracted, experimenting, evaluated, rejected, canary, promoted, rolled_back |
| `dispute` | `ops/disputes.py` | open, resolved, rejected, withdrawn |
| `manual_outcome` | `ops/manual_outcome.py` | unverified, verified_observed, disputed, rejected |

API:

- `canonical_stage(entity_type, raw_state)` -> `(stage, mapped)`;
  unknown type raises `ValueError`, unknown raw state returns
  `("unmapped", False)` — fail-closed, never guessed.
- `project_item(...)` / `project(items)` -> orchestration doc with
  per-stage and per-type summaries plus an `unmapped` alarm list.
- `scan_json_catalog(path)` reads ops-style JSON catalogs
  (`{contract, <collection>: {id: {...}}}`) read-only; the contract
  name maps to entity_type, the first state-bearing collection is
  used, and each item records `detail.collection_key` so a wrong
  guess is visible, never silent.

## Honest limits

- `mutates:false`, `authorizes:false`, `coordinates_writes:false`
  are structural — this is a view, not the shared write
  coordinator EOS-04 explicitly defers.
- No store is mutated or locked; SQLite stores are not opened here
  (order lifecycles remain owned by `order-projection-v1`, which
  this view can ingest as items).
- `unmapped` is the schema-drift alarm: a store gaining a state
  without a MAPS row surfaces immediately in `summary.unmapped`.
- Semantic judgement is deliberately coarse: e.g. `settled` and
  `settlement_candidate` both land in `settlement` — monetary
  finality is `order-projection-v1`/`settlement.py`'s job, not this
  view's.

## Tests

`tests/test_lifecycle_projection.py` — 4 tests: every mapped state
lands in the canonical vocab, unmapped/unknown fail closed, project
aggregation + unmapped alarm, JSON-catalog scan. **4 passed**
`[MEASURED]`.
