# Store Bridge v1 — read-only cross-store dependency boundary

Date: 2026-11-25. Contract: `store-bridge-v1`. Machine record:
`audit/store_bridge_v1.json`. Verifier: `scripts/store_bridge.py`.
Executable checks: `tests/test_store_bridge.py`.

Constitution gap **G07** (P2, D-I): venture/business state is split
across SQLite, JSON and JSONL without one atomic ownership/dependency
boundary. `store-consistency-v1` (docs/68) declared the systems of
record and audits structure; `store-adapters-v1` (docs/51) gives one
read contract surface. What was still missing is the **dependency**
half: which records reference which across stores, and whether those
references resolve. This contract adds exactly that, read-only.

## 1. Identity and claim boundary

The bridge answers one question per supplied store set: *do the
cross-store references that already exist resolve?* It checks four
declared edge types and reports everything else as `not_checked`
rather than guessed:

| Edge type | Kind | Declared reference |
|---|---|---|
| `venture_identity` | cross-store | kernel `ventures.name` ↔ ledger slug ↔ catalog `venture_id` (matched as text, so both slug and integer-id conventions resolve) |
| `kernel_internal_fk` | within-store | every kernel table's `venture_id` → `ventures.id`; `verifications.report_id` → `reports.id`; `tool_receipts.task_id` → `tasks.id`; `reports.task_id` → `tasks.id` |
| `jsonl_internal_reference` | within-store | `proposal.evidence_ids[]` → evidence ids; `result.proposal_id` → proposal ids; genesis `venture_id` == ledger slug |
| `catalog_venture_binding` | cross-store | catalog entity `venture_id` resolves against the supplied identity universe, or is reported `external_unchecked` when no identity store was supplied |

It is **not** a canonical store, a write router, a migration, a
semantic reconciler or a crash-recovery qualification. All structural
flags (`mutates`, `merges_stores`, `write_routing`,
`atomic_cross_store_commits`, `migration_authorized`,
`semantic_cross_store_reconciliation`, `crash_recovery_qualified`)
are false, and the honesty flags keep `g07_closed: false` and
`ar_005_closed: false`: the atomic ownership boundary still requires
an operator-approved migration with rollback testing (docs/38 open
gap 1), which this WP does not authorize.

## 2. Design principles

1. **Reuse, don't fork.** Ledger chains verify through
   `ops/ledger_read.py`; the systems-of-record declaration stays with
   `store-consistency-v1`; record adaptation stays with
   `store-adapters-v1`. The bridge only adds reference checks.
2. **Schema-driven, never guessed.** Kernel FK checks scan for a
   `venture_id` column (kernel and outcome-orders schemas share the
   kernel venture id space); named checks run only when both tables
   exist. Polymorphic `events.entity/entity_id` and catalog-internal
   relations stay `not_checked`.
3. **Fail closed.** Any dangling declared reference makes the report
   invalid; a broken ledger chain skips that ledger's reference checks
   (references inside a tampered ledger are untrustworthy); missing
   supplied stores are errors; catalogs without any supplied identity
   store report `external_unchecked`, never a guess.
4. **Read-only by construction.** SQLite opens `mode=ro`; JSON/JSONL
   are parsed; the module writes nothing.

## 3. Architecture-review answers (protocol §2)

1. **Economic purpose** — D-I/D-X: trustworthy cross-store evidence is
   the substrate every economic decision record stands on; dangling
   references silently corrupt outcome attribution.
2. **Ecosystem relevance** — indirect but real: per-participant ledgers
   (eco-supply-v1) and venture outcomes must join across stores to be
   evidence at all.
3. **Evidence** — G07 in the 2026-11-25 alignment audit; docs/38 open
   gap 1; store-consistency-v1's declared `cross_store_atomicity:false`.
4. **Architectural fit** — pure read-only module beside
   `store_consistency.py`/`store_adapters.py`; no new coupling, stdlib
   + existing `ops.ledger_read` only.
5. **Simpler alternative** — doing nothing leaves G07's dependency
   half unverified; a full canonical store is blocked on
   `migration_authorized:false`. The read-only boundary is the smallest
   justified step.
6. **Validation** — `tests/test_store_bridge.py` (11 tests): happy
   path, dangling kernel FK, dangling ledger references, tampered
   chain, catalog unmatched/external-unchecked, missing stores,
   genesis mismatch, contract drift, and the real tracked venture
   ledgers (`data/ventures/*.jsonl`) bridge clean.
7. **Economic consequences** — none directly; prevents false outcome
   joins that would corrupt economic measurement.
8. **Governance** — no permissions, no writes, no authority; verifier
   fails closed on flag drift.
9. **Failure modes** — malformed catalog/ledger/db → error, never a
   crash of the audit; broken chain → references skipped and reported.
10. **Maintainability** — one small module; edge semantics live in the
    contract JSON where the verifier pins them.

## 4. What this does not do

- No atomic cross-store commits, no write routing, no migration, no
  rollback qualification — AR-005 stays open and
  `migration_authorized:false` stands.
- No semantic reconciliation (e.g., two stores disagreeing about the
  same fact) — only reference resolution.
- No capability promotion: C01's registry entry keeps its G07 gap
  note; the gap register is unchanged.

## 5. Honest status

- Bridge audit over the real tracked venture ledgers
  (`data/ventures/*.jsonl`): **valid, 0 dangling references**
  `[MEASURED]` (fresh clone, 2026-11-25).
- Kernel/catalog checks are exercised on synthetic fixtures only —
  the real kernel dbs and marketplace catalogs are gitignored and
  absent from a fresh clone (G01), so real-data kernel/catalog runs
  are `[NOT RUN]` here and belong to the operator's machine.
- 11 focused tests pass `[MEASURED]`; contract verifier `verify` →
  `valid:true` `[MEASURED]`.

## 6. Verification commands

```bash
PYTHONPATH=. python scripts/store_bridge.py verify
PYTHONPATH=. python scripts/store_bridge.py audit \
    --ventures-dir data/ventures
python -m pytest tests/test_store_bridge.py -q
```
