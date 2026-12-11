# Store adapters v1 — contract surface over three backends, no merge (CG-01)

`store-adapters-v1` implements the CG-01 `next_change` from
`audit/cognitive_architecture_v1.json`: *"SQLite, JSON and JSONL
business state lack one atomic ownership and dependency boundary
-> introduce adapters into the kernel-scoped evidence and outcome
contracts; do not bulk-merge stores."*

## What it is

`ops/store_adapters.py` adapts each backend into the audit's
`evidence-record-v1` and `outcome-record-v1` interface contracts —
a read-side union where **every record names its owning store**:

| backend | adapter | emits |
|---|---|---|
| sqlite kernel | `adapt_kernel(db)` | reports→evidence (claim/provenance/confidence→uncertainty/evidence-ids→dependent_conclusions, verification status joined from `verifications`); verifications→outcome (`verification_outcome` metric) |
| venture JSONL | `adapt_jsonl(path)` | `kind=evidence`→evidence-record-v1, `kind=result`→outcome-record-v1 (proposal_id→experiment_ref); the canonical `VentureWorkspace` parser/verifier owns trust — malformed rows are `unreadable`, integrity failures mark records `chain_unverified`, and hash-valid semantic violations mark records `semantics_unverified` |
| JSON catalogs | `adapt_catalog(path)` | entities→evidence as `registry_assertion` claims (a catalog entry is a claim by its registry, not verified truth); catalogs hold no outcomes → `[]` |

`union_view(*adapted)` merges the read side ONLY — it refuses
duplicate ownership labels, keeps `merges_stores:false`, and every
record retains its own `ownership` (`sqlite:kernel`,
`jsonl:<name>`, `json:<name>`).

## The boundary, enforced

- **Ownership**: `ownership` on every evidence AND outcome record
  (the first test run caught outcomes missing it — fixed).
- **Dependency**: `dependent_conclusions` carries artifact ids
  (kernel) / citing proposal ids (jsonl); `experiment_ref` links
  outcomes to their proposal.
- **Unknown ≠ zero**: absent fields emit `"unknown"`/None, never 0.
- **No bulk merge**: adapters never write; `union_view` is a view.
  `mutates:false` structural.

## Honest limits

- Kernel `artifacts`/`tasks`/`events` are not yet evidence-mapped
  (reports already carry artifact refs via `dependent_conclusions`);
  `business-state-v1` and other `adapter_required` contracts are
  separate packages.
- `adapt_catalog` treats the first state-bearing collection only —
  same visible-provenance rule as `scan_json_catalog`.
- JSONL `review`/`proposal`/`artifact` kinds are not yet contract-
  mapped (evidence+result cover the evidence/outcome pair CG-01
  names); unknown kinds are skipped, never coerced.

## Tests

`tests/test_store_adapters.py` — 7 tests: kernel contract shape +
verified-status join, real `reply-time.jsonl` integrity/semantic
verification + proposal linkage, broken-chain `chain_unverified`
marking, hash-valid semantic `semantics_unverified` marking, malformed
row `unreadable` reporting, catalog registry-assertion marking, and
union-view ownership preservation + duplicate-owner refusal.
**7 passed** `[MEASURED]`.
