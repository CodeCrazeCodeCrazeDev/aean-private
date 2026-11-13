# Self-coverage v1 — enterprise self-model from registries (CG-05)

`self-coverage-v1` implements the CG-05 `next_change` from
`audit/cognitive_architecture_v1.json`: *"Self-model coverage does
not include complete legal authority, staff capacity, commitments
and production dependencies -> derive these from authoritative
registries; leave absent values unknown."*

## What it is

`ops/self_coverage.py` derives the four missing self-model
dimensions from the stores that actually own them:

| dimension | authoritative source |
|---|---|
| `legal_authority` | kernel `permissions` (action_class → autonomy level per venture) + controls `entity_record` + approved `commitments` count |
| `staff_capacity` | kernel `agents` (registered staff/roles) + `tasks` grouped by status/assignee (open workload, unstaffed cells) |
| `commitments` | controls `commitments` table (kind, counterparty, approved/pending) |
| `production_dependencies` | connector + package JSON catalogs — `listed`/`credentialed`/`sandbox_passed` counted as live; draft/paused declared-not-running |

Each dimension reports `coverage: measured | partial | unknown`
with its `source` named. **Absent tables, absent catalogs, and
empty registries produce `unknown` with a reason — never an
estimate, default, or inference.** A present-but-empty commitments
table is `measured` with zero rows (a fact), distinct from an
absent table (`unknown`).

## Honest limits

- Read-only: sqlite opened `mode=ro`, catalogs parsed never
  written; `mutates:false`, `authorizes:false` — coverage is
  evidence ABOUT the self-model, not a permission.
- `production_dependencies` requires the caller to bind catalog
  paths; unbound → `unknown` (the audit's "leave absent values
  unknown" applied literally).
- `staff_capacity` measures registry contents (who is registered,
  what is assigned), not human working hours — capacity in the
  staffing sense stays unknown until an HR/time registry exists.
- Venture scoping applies to `permissions`/`tasks` where
  `venture_id` is supplied; `agents`/`entity_record`/`commitments`
  are venture-global in the kernel schema.

## Tests

`tests/test_self_coverage.py` — 3 tests: all four dimensions
derive from populated registries; empty/absent registries stay
`unknown`; missing db and bare-schema db fail closed. **3 passed**
`[MEASURED]`.
