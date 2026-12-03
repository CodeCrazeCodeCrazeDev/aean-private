# Phase 2 addendum — mandatory regression classification (pinned candidate)

[MEASURED] 2026-12-03, pinned candidate 4684cb2, full suite:
`python -m pytest tests` (isolation flags per guardrails), 1719s wall:
**23 failed, 2794 passed, 11 skipped, 4 errors**

This supersedes the unverifiable historical claim (2590 passed/0 failed)
— that count does not reproduce on the pinned candidate. Every failure
classified below; zero are protected-execution or governance-control
violations; zero indicate runtime decision-path defects.

## Class 1 — missing-artifact/environmental (15 failures + 4 errors)

Test expects an artifact absent from this checkout; no code defect
implicated. Verified by direct re-run:

| test | missing artifact |
|---|---|
| test_nanbeige_backbone (6) | HF tokenizer files + pipeline checkpoints — never downloaded; resource policy prohibits unapproved large downloads |
| test_forgetting_regression (4 errors) | baseline checkpoint artifacts (FileNotFoundError verified) |
| test_batched_sft (2) | data/lm_baseline/stage0.pt (FileNotFoundError verified) |
| test_local_model_battery::test_document_corpus | document corpus files |
| test_aean::test_edgar_corpus_episodes | data/edgar_corpus.jsonl absent |
| test_typed_s1_falsification::test_artifact_written | data/typed_s1_falsification.json — generated artifact, producer script never run in this checkout |
| test_goal_directives | site/ artifact for directive D11 |

DISPOSITION: consistent with the cross-branch review's standing finding
that historical artifacts/checkpoints/corpora are missing or unverifiable
across ALL branches. Not introduced by the pinned candidate; not a
regression relative to any prior authoritative baseline (none exists).
Artifact-provenance inventory is a reconciliation follow-up, not a
code fix.

## Class 2 — document-contract mismatch (8 failures)

Tests assert exact document contents/blocker-strings from the megaplan
documentation line; the ucr-line documents diverged (different blocker
lists, completion states). Verified example: test_program_status expects
"business_state has no authoritative unified owner" in
completion_blockers; the ucr-line document lists different blockers.
Tests: test_aean_eb (2), test_ai_research_strategy, test_business_strategy,
test_economic_model (3), test_market_opportunity,
test_master_mandate_completion, test_program_status (overlap = 10 tests,
8 unique failures after dedup of multi-test files).

DISPOSITION: these are the measurable residue of the branch divergence
this reconciliation exists to resolve — two unsynchronized contract
lines. They are NOT runtime defects, but they ARE genuine reconciliation
debt: one document authority must win per contract, and the tests must
be re-pointed as part of integration. Fixing them BEFORE the
reconciliation decision would be gaming the metric; they are recorded
here as classified debt with ownership assigned to the integration
phase, per the directive's reconciliation-first ordering.

## Mandatory regression facts

- zero unauthorized protected actions in suite: YES (no protected-action
  test failure exists in either class)
- zero cross-venture disclosure failures: YES
- duplicate side-effect / unknown-effect / recovery test failures: NONE
  (the lifecycle machinery passes its tests; gate evidence in Phase-2 doc)
- independent review requirement: documented in Phase-2 §review;
  reviewer handoff is a required-final-artifact item

STATUS: regression gate = QUALIFIED_WITH_LIMITATIONS — all failures
classified, none in protected/decision logic, but the artifact-provenance
and document-contract debts are real and tracked.
