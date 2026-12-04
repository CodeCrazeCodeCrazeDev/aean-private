# Task 4 — Regression Scope Inventory and Fixture Provenance

Status: implementation analysis, 2026-12-05. NOT independent scope review —
the independent reviewer makes the final mandatory/optional determination.

## 1. Mandatory vs optional classification (implementation evidence)

**Mandatory for the restricted operating profile** — tests exercising code in
the operating path: cognitive runtime, kernel, tool registry, memory ledger,
executive, agent loop, founder/economic modules, brain client (fallback mode),
objective pipeline, research loop, adaptation gates, release verification.

**Optional research suite** — tests exercising suspended neural research code
only: `test_batched_sft.py`, `test_looptf_cache.py` (40 cache-parity cases),
`test_econ_wm_baseline.py`, `test_neural_promotion.py`,
`test_training_controls.py`, plus DCA-01 artifacts.

## 2. Runtime isolation evidence [MEASURED 2026-12-05]

AST-level import scan of the eight operating-path modules
(`ops/cognitive_runtime.py`, `ops/kernel.py`, `ops/tool_registry.py`,
`ops/agent_loop.py`, `ops/executive.py`, `ops/objective_pipeline.py`,
`ops/research_loop.py`, `aean/memory.py`, `ops/intelligence_router.py`):
**zero imports of neural research modules** (no torch, no aean.model,
no training/sft/looptf/ranker). A failure in the research suite cannot
propagate to the restricted runtime through any import path.

Dependency isolation: torch is required for the research suite but the
runtime operating path never imports it — verified by the same scan. The
clean-venv install includes torch CPU because the full repository test suite
needs it; a runtime-only deployment profile does not.

## 3. Codex-reported failures (33 failures + 4 errors)

**Status: UNVERIFIED — original evidence unavailable.** No claim of
resolution is made. Local full-suite state on the current revision is being
re-established by sweep after the binding correction; the verdict will be
recorded with the exact revision. Any divergence between local results and
Codex's report is itself a finding requiring the original artifacts to
reconcile — environment differences (Windows vs Linux, dependency versions)
are a plausible class, not an established explanation.

## 4. Deterministic fixture-restoration mechanism

Fixtures with verified provenance already in place:
- `eval/business_cases_v1.json` — hash-pinned caseset; integrity test fails
  loud on any edit (`tests/test_strategy_eval.py`).
- `docs/development/UCR_LIFECYCLE_MANIFEST.json` — frozen 20-case contract,
  re-executed in full by `tests/test_ucr16_contract.py`.
- `release/release_manifest_v1.json` — canonical LF-normalized document
  hashing, cross-platform verification (`scripts/verify_release_manifest.py`).
- Synthetic cycle specs carry fixed dates; runtime replay is deterministic
  and verified per-run (`replay_valid`).

Restoration discipline: fixtures are byte-verified through git object
identity; no fixture is ever regenerated from mutable state. A fixture whose
hash mismatches is a defect signal, never silently refreshed.

## 5. What remains open for the independent reviewer

- Final mandatory/optional scope determination.
- Reconciliation of Codex's 33+4 against current-tree results when the
  original evidence arrives.
- Whether the research suite may be excluded from release gating given the
  demonstrated isolation — implementation evidence supports exclusion;
  the decision is not ours.
