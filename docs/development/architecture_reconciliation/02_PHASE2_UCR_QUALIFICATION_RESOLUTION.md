# Phase 2 — Conflicting UCR/AST qualification resolution (AEAN-ARQ-001)

Status date: 2026-12-03. Candidate: devin/pinned-candidate-v1 @ 4684cb2,
clean worktree aean-pinned. All verdicts [MEASURED] in that worktree.

## 1. Why the branches disagree — the actual mechanism [REPO]

No shared gate ever existed. Three distinct objects were being compared:
1. codex UCR-1 qualification (Nov): an acceptance-criteria REVIEW of the
   then-existing spine — FAILED because no unified resumable lifecycle
   control plane existed ("omits unified control from objective/evidence
   grounding through durable learning"). Never a runnable scenario suite.
2. codex ucr-lifecycle-confirmation-v1: the 16-stage frozen contract written
   in response — status NOT_RUN, only a success-path slice test exists;
   the 20-case runner was never implemented in any branch.
3. devin ucr-lifecycle-v1: the 12-stage runtime + implemented 20-case runner
   built in response to (1) — self-certified 20/20 in both devin branches.
"0/20 vs 20/20" is therefore not evidence of fabrication or of divergence in
results: it is zero-executed (codex, aspirational contract) vs twenty-
executed (devin, implemented contract). The scenario THEMES map 1:1 exactly
(S01-S20 ↔ E2E-01..20: success, missing/conflicting evidence, negative
value, invalid utility, unsupported constraint, denied/expired, isolation,
model failure, resource exhaustion, duplicate, concurrent reservation,
crash-before/after, unknown result, restart, correction, learning,
termination) — the devin scenarios ARE the codex cases, reimplemented.

## 2. Fresh execution on the pinned candidate [MEASURED]

Clean worktree, `PYTHONPATH=. python scripts/ucr_lifecycle_qualification.py`
(+ same runner for the three sister manifests):

| suite | result | artifact |
|---|---|---|
| lifecycle 20 scenarios | 20/20 PASS, qualified true | audit/ucr_lifecycle_qualification_results_v1.json (regenerated) |
| evidence adjustment 13 | 13/13 PASS | data/pinned_evidence_adjustment_results.json |
| outcome-decision 4 | 4/4 PASS | data/pinned_outcome_decision_results.json |
| learning transfer 4 | 4/4 PASS | data/pinned_learning_transfer_results.json |

Uniform invariants hold across ALL 20 including failure paths:
external_actions_zero, replay_valid, receipt_order_valid,
system_action_authorized_false. Recovery equivalence demonstrated in
crash-before, crash-after-submission and restart scenarios
(recovery_equivalent true). Duplicate/cross-venture/unknown-effect handling
verified in their scenarios. Resources: peak working set ~215 MB, median
runtime ~1.6 s/scenario, total CPU ~9 s — inside the 8 GB CPU-only policy.

## 3. Honest limitations carried forward [MEASURED/REPO]

- STAGE COMPRESSION: the runtime receipts 12 stages; the codex contract
  names 16. objective/decision/attribution/termination operations exist but
  are receipted inside neighbouring stages (objective-compile and executive
  decision inside challenge; attribution inside learn). Both protocol IDs
  and denominators are preserved; no claim of 16-stage compliance is made.
- PREDICATE EVALUABILITY: automatic_promotion_false is only evaluable in
  runs reaching improve_or_terminate; in early-terminated scenarios the
  detail field reads false as an artifact of stage-skipping, and those
  scenarios correctly exclude it from acceptance. No instance of actual
  automatic promotion exists in any scenario.
- UNMEASURED codex measurements: founder_tick_paired_quality comparison,
  cross-store byte-level restart equivalence detail. Neither is claimed.
- synthetic-local scope only: no production, real-world, customer,
  causal or autonomous-operation claim. Original scope limits stand.

## 4. Mandatory regression (in progress at document time)

Full suite `pytest tests -m "not live and not network"` running on the
pinned candidate; results appended when complete. Prior matched baseline
(Nov 30, pre-campaign): 2,718 passed/50 failed devin-UCR — failures
concentrated in missing authentic artifacts, hash drift, numerical parity.
Current inventory will be classified per REGRESSION_CLASSIFICATION.

## 5. Independent review requirements (documented, open)

- expansion-authority ADR for protected runtime path: OPERATOR review
- exact approval/provider binding, revocation, duplicate handling under
  the reconciled path: independent reviewer
- 16-vs-12 stage protocol adjudication: independent reviewer decision
  whether compression-with-evidence suffices or distinct receipts required
- A/B/C learning comparison: frozen protocol exists (prior review appendix),
  never executed — Phase 7 input

STATUS: QUALIFIED_WITH_LIMITATIONS — synthetic-local lifecycle control plane
on the pinned candidate; stricter 16-stage distinct-receipt compliance
unresolved; regression classification pending; independent review open.
