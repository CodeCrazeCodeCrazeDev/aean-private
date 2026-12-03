# W1-04 — 16-stage lifecycle contract disposition [2026-12-04]

Status: ANALYSIS COMPLETE — submitted as contract-governance question for independent review.
Not a code defect. No unilateral contract amendment made.

## Facts [REPO]

1. The implemented lifecycle runtime (`ops/cognitive_runtime.py`) executes exactly 12 stages:
   observe, ground, understand, predict, generate_alternatives, evaluate, challenge,
   authorize, execute, observe_outcomes, learn, improve_or_terminate.
2. The frozen scenario manifest `audit/ucr_lifecycle_scenarios_v1.json`
   (manifest_id `ucr-lifecycle-scenarios-v1`, protocol `ucr-1`) requires exactly those
   12 stages in `required_stages` — the frozen contract artifact and the implementation agree.
3. The codex `ucr-lifecycle-confirmation-v1` 16-stage contract exists only as a prose
   reference in reconciliation documentation. **No frozen artifact in any branch contains its
   exact 16-stage decomposition** — it was never operationalized (NOT_RUN in its own
   manifest), only a success-path slice test ever existed.
4. The scenario themes map 1:1 exactly: codex S01-S20 ↔ implemented E2E-01..20
   (success, missing/conflicting evidence, negative value, invalid utility, unsupported
   constraint, denied/expired, isolation, model failure, resource exhaustion, duplicate,
   concurrent reservation, crash-before/after, unknown result, restart, correction, learning,
   termination) — documented in `docs/development/architecture_reconciliation/02` §1.
5. Compression mapping per reconciliation doc 02 §3: the four named operations absent from
   the 12-stage decomposition — objective-compile, state management, executive decision,
   outcome attribution — are receipted inside neighbouring stages: objective-compile and
   executive decision inside `challenge`; attribution inside `learn`; state threading inside
   `observe`/`ground`. No operation is unexecuted; the compression is of receipt granularity,
   not of function.

## Measurements [MEASURED]

- 20/20 lifecycle scenarios pass on the merged integration-branch runtime (2026-12-03,
  re-verified after the megaplan/UCR three-way merge).
- Full regression suite 2862 passed / 0 failed / 11 skipped on integration branch
  (2026-12-04, data/full_sweep_v1.log).
- Resource envelope from original qualification: median 1.05s, P95 4.69s, peak wset 215MB.

## Governance question for independent review (Codex)

The 16-stage contract cannot be operationalized as-written because its exact decomposition
was never frozen in any artifact — there is nothing to build against. The actionable decision:

**Option A (recommended)**: ratify the frozen 12-stage contract as the canonical lifecycle
contract for V1, on grounds that (i) it is the only contract with a frozen artifact,
(ii) scenario coverage is 1:1 with the original intent, (iii) all four compressed operations
are executed and receipted, (iv) it passes 20/20 with full regression green.

**Option B**: author a new 16-stage decomposition contract (v2) with exact stage definitions
and build the runner against it. This is new contract authorship, not restoration — scope
expansion requiring explicit justification per AEAN-V1-ADR-001 §10, since no evidence exists
that the 12-stage receipt granularity fails a mandatory release requirement.

Devin position: Option A. Building a redundant decomposition without evidence of inadequacy
violates the prohibited-scope-expansion rule. If review identifies a specific capability the
compression hides (e.g. unauditable decision provenance inside `challenge`), the correct
remedy is targeted receipt enrichment within the existing stages, not a parallel contract.
