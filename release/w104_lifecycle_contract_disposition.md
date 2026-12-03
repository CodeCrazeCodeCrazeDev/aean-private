# W1-04 — 16-stage lifecycle contract disposition [updated 2026-12-05]

Status: **OPERATIONALIZED — original contract qualified 20/20; compression fidelity
submitted for independent review.**

> **Correction to the 2026-12-04 version of this document.** That version stated
> (fact 3) that "no frozen artifact in any branch contains its exact 16-stage
> decomposition." **That claim was wrong.** The exact contract artifact exists on
> `origin/codex/master-intelligence-ucr` at
> `docs/development/UCR_LIFECYCLE_MANIFEST.json` — the earlier search had not
> examined the codex branch tree. The artifact is now preserved on the
> integration branch at `audit/ucr_lifecycle_confirmation_v1_manifest.json`.
> The error is corrected here rather than edited away.

## Facts [REPO]

1. The original contract `ucr-lifecycle-confirmation-v1` names 16 mandatory lifecycle
   operations: objective, observation, evidence, state, hypothesis, forecast,
   candidate_generation, evaluation, adversarial_challenge, decision, authorization,
   receipt, outcome, attribution, learning, termination — plus 20 confirmation cases
   (UCR-E2E-01..20) and acceptance criteria (full success trace coverage, zero
   unauthorized effects, zero duplicate effects, replay equivalence, interrupted-case
   reconciliation). Original status: NOT_RUN.
2. The implemented runtime (`ops/cognitive_runtime.py`) executes the identical lifecycle
   compressed into 12 receipted stages; the compressed operations (objective-compile,
   executive decision, attribution, state threading) are executed inside neighbouring
   stages rather than receipted under separate names.
3. The case themes correspond 1:1: UCR-E2E-01..20 ↔ implemented case types
   (success, missing/conflicting evidence, negative value, invalid utility, unsupported
   constraint, denied/expired, isolation, model failure, resource exhaustion, duplicate,
   concurrent reservation, crash-before/after, unknown result, restart, correction,
   learning, termination).

## Operationalization [MEASURED, 2026-12-05]

`scripts/ucr16_lifecycle_runner.py` now runs the original contract end-to-end:

- **20/20 cases pass** with per-case expectations verified through the runtime.
- **All 16 mandatory operations evidenced** in the success-case trace, per an explicit
  operation→evidence extraction mapping recorded in the result artifact itself
  (`data/ucr16_confirmation_results.json`, field `stage_operation_coverage`) so the
  compression is auditable rather than asserted. Examples of recorded evidence:
  objective → `challenge.objective_id`; forecast → preregistered `prediction_id`;
  decision → executive verdict `act`; authorization → `review_id` with
  `system_action_authorized=false`; receipt → 12 ordered hash-chained receipts with
  valid replay; termination → terminal status with `automatic_promotion=false`.
- **All six acceptance criteria true**: ≥20 distinct cases, success trace coverage 1.0,
  zero unauthorized effects, zero duplicate effects, replay equivalence across all
  cases, interrupted cases (crash-before/after, unknown-result, restart) reconcile
  without duplicate execution.
- Regression pin: `tests/test_ucr16_contract.py` re-runs the full contract in-tree.
- Median 1.2s per case; evidence label `[MEASURED synthetic-local]` throughout.

## Remaining governance question for independent review (Codex)

The contract is now RUN and qualified at the implementation-verification level. What
remains for independent review is **compression fidelity**: whether evidencing the 16
mandatory operations inside the 12 receipted stages (rather than renaming/renumbering
receipts) constitutes faithful operationalization of the original contract. Devin
position: yes — every operation is executed, operator-facing gates are intact
(authorization remains human, `system_action_authorized` is false everywhere), and the
extraction mapping makes the compression machine-auditable. If review requires literal
16-receipt granularity, the correct remedy is receipt enrichment within the existing
runtime, not a parallel runner; no evidence exists that receipt granularity affects any
release requirement.

Independent verification of this qualification has NOT occurred; nothing here is claimed
as independently verified.
