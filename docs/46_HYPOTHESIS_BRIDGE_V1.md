# Hypothesis bridge v1 — canonical read-only join (CG-03)

`hypothesis-bridge-v1` implements the CG-03 `next_change` from
`audit/cognitive_architecture_v1.json`: *"HypothesisEngine and
ResearchEngine retain dual hypothesis identifiers and statuses → make
one canonical hypothesis definition and explicit projections rather
than synchronized truth fields."*

## The duality being bridged

- **HypothesisEngine** (`ops/hypotheses.py`) owns `hypotheses2`:
  phenomenon-scoped claims with mechanism/predictions/falsifiers,
  prior/posterior, `hclass`, and a real `status` lifecycle
  (discovered → supported/contested/refuted → deprecated/superseded).
- **ResearchEngine** (`ops/research.py`) owns `hypotheses`: a
  contract-scoped statement board with `attacks`, `claim_links`,
  `boundary_conditions`, `replications`, `research_decisions` — and
  **no status column**.
- `ResearchSystem.propose` writes BOTH and records the pairing in
  `research_component_links` (`kind='hypothesis'`, `ref_id`=<engine
  id>, `detail={"research_hypothesis": <board id>}`).

## What the bridge does

`ops/hypothesis_bridge.py::project_hypothesis_bridge(db_path)` reads
the kernel DB through a SQLite `mode=ro` URI and emits
`canonical_hypotheses[]`: each entry preserves BOTH raw ids
(`hyp:<engine_id>+research:<board_id>`), the engine claim, the board
statement, contract/phenomenon ids, the engine's raw status +
coarse `lifecycle` bucket, and the board's *derived* lifecycle
(`open` / `contested_derivation` / `decided_derivation` — labeled as
derivation because the board stores no status) plus attack/decision
counts.

- **No truth synchronization**: `synchronizes_truth:false` is
  structural; each side keeps its own status vocabulary.
- **Fail-closed pairing**: engine rows with no link, board rows with
  no link, and dangling links (link points at a missing counterpart)
  all land in `unpaired{engine,board}` — never force-joined, never
  silently dropped. Unknown engine statuses map to
  `lifecycle="unmapped"` with `lifecycle_mapped:false`.
- Missing DB/tables → zero rows with `status` reporting why.

## Honest limits

- The bridge is a *projection*, not a migration: it does not merge
  records, backfill statuses, or create a shared write path — per
  docs/38, stores stay untouched until migration+rollback are tested.
- Board lifecycle is a derivation over attacks/decisions counts, not
  stored truth; consumers must read `lifecycle_basis`.
- Links are only visible where `ResearchSystem.propose` ran; hypotheses
  created through other paths appear as unpaired (correct — the link
  is the evidence of pairing).

## Tests

`tests/test_hypothesis_bridge.py` — 3 tests: pairing + dual-status
preservation + unmapped fail-closed, dangling-link/unpaired handling,
missing/empty stores. **3 passed** `[MEASURED]`.
