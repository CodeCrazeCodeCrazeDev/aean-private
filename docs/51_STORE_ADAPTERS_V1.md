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
| venture JSONL | `adapt_jsonl(path)` | `kind=evidence`→evidence-record-v1, `kind=result`→outcome-record-v1 (proposal_id→experiment_ref); hash chain verified with the exact `aean/memory.py` construction — broken chain marks every record `chain_unverified` rather than hiding it |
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

`tests/test_store_adapters.py` — 4 tests: kernel contract shape +
verified-status join, real `reply-time.jsonl` chain verification +
proposal linkage, catalog registry-assertion marking, union-view
ownership preservation + duplicate-owner refusal. **4 passed**
`[MEASURED]`.
