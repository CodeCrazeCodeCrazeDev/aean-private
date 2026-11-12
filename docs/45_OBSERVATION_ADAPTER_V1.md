# Observation adapter v1 — PerceptionFabric → observation-v1 (CG-02)

`observation-adapter-v1` implements the CG-02 `next_change` from
`audit/cognitive_architecture_v1.json`: *"PerceptionFabric's numeric
observation schema is narrower than observation-v1 → add a
non-destructive adapter preserving subject, currency, period,
corrections and access."*

## What it is

`ops/observation_adapter.py::project_observations(db_path)` reads the
`observations` + `sources` tables through a SQLite `mode=ro` URI and
emits one `observation-v1` record per row. PerceptionFabric is never
constructed (its `__init__` runs schema DDL); the DB file is verified
byte-identical after projection.

Each record carries the contract fields that DO exist upstream —
`metric_kind`, `value_state` (`observed`/`unknown`), `value`, `units`,
`event_time`/`arrival_time`/`recorded_at`, `latency_ms`,
`source{name,reliability}`, `quality{value,noise,missingness}`,
`flags`, `lineage{event_id,origin_id,copied_evidence}`, `provenance` —
and marks every absent field with an explicit `{state:"unknown"}`
object rather than inventing it.

## The gap, exposed not hidden

`SOURCE_GAPS` names the five contract fields with no upstream column:
`subject`, `currency`, `period`, `corrections`, `ownership`. Every
record reports all five as unknown unless a `subject_resolver`
callable supplies subject from an authoritative mapping (default:
unknown — the store has no venture/entity column). `units` is
preserved verbatim and is deliberately NOT parsed as currency.

## Honest limits

- `corrections.state=unknown` means "the store does not track
  supersession", not "no corrections happened".
- `copied_evidence` in `lineage` reflects the existing `flagged`
  marker — repetition is flagged, not verified.
- This is a projection for downstream consumers (kernel-scoped
  evidence, hypothesis bridge per docs/38 §"next safe change"). It
  does not write back, migrate, or promote anything.

## Tests

`tests/test_observation_adapter.py` — 4 tests: field mapping +
unknown-state preservation, unknown value + subject resolver +
copied-evidence lineage, read-only byte-identity + missing stores,
direct `adapt_row`. **4 passed** `[MEASURED]`.
