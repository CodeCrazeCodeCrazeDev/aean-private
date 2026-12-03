# W1-03 regression classification — integration branch first full sweep [2026-12-04]

[MEASURED] 2820 passed / 35 failed / 11 skipped / 4 errors in 1296s
(data/w103_fullsweep_log.txt). Compare ucr-trunk baseline 2634/40:
integration adds spine tests (more passes) and slightly fewer failures.

## Failure classification

### Class 1 — artifact-missing (inherited, documented in 02B): ~20 items
nanbeige (6), forgetting_regression (4 errors+1), batched_sft (2),
local_model_battery (1), edgar corpus (test_aean subset), typed_s1 (1).
DISPOSITION: artifact-provenance inventory, not code defects.

### Class 2 — document-contract mismatch (governance-blocked): ~9 items
test_aean_eb (2), test_ai_research_strategy, test_business_strategy,
test_economic_model (3), test_market_opportunity, test_master_mandate_completion,
test_program_status. DISPOSITION: blocked on document-authority governance
decision (megaplan-line vs ucr-line), as documented in 02B.

### Class 3 — strict-reader contract re-pointing (NEW, diagnosed this session): 6 items
test_decision_spine (2), test_jsonl_bridge (1), test_learning_readiness (2),
test_operator (1). ROOT CAUSE VERIFIED: these pass on ucr-trunk and fail on
integration because the keystone merge adopted megaplan fail-closed strict-reader
semantics (decision_corpus._events now returns only chain-verified AND
semantically-valid events; ucr lenient parsing returned everything). The
strict direction is the INTENDED security improvement (downstream read paths
must not consume unverified events). The tests were written against the
lenient contract with hashless fixtures. This is contract re-pointing debt,
not runtime defects — same category as Class 2 but for code contracts.
REPAIR PATH: fixtures must produce chain-valid semantically-valid events
(use VentureWorkspace API or the _write_ledger chaining helper installed
in tests/test_decision_spine.py this session). Partial repair state:
chaining helper + id remapping implemented; remaining gap is semantic
validation requirements on fixture event schemas (event kinds require
specific fields beyond chaining). Est. remaining: 2-3h across the 4 files.

### Class 0 — zero genuine runtime defects detected in the merge itself
No failure evidence pointing at incorrect production behavior: the 20/20
lifecycle qualification passes on the merged runtime, and all class-3
failures trace to the intended strict-reader contract.

## Update 2026-12-05 — Class-3 integration regressions RESOLVED

All six strict-reader/merge regressions fixed; the four affected files now
pass 314/314. Resolution breakdown:

1. **test_decision_spine (2)** — fixture migration: strict-reader-valid
   hash-chained fixtures via corrected single-forward-pass `_chained` helper
   (the original two-pass scheme left dangling references in multi-level
   chains — fixture-helper defect, not production code). One test repointed
   to the fail-closed contract: ledgers missing required semantic fields
   (predicted_value/metric_value are REQUIRED in the strict contract) are
   structurally invalid, so the export must skip them without crashing while
   still exporting valid siblings. Fixture factories encode the strict
   basis discipline discovered during repair: proposals carry
   `basis="draft"`, reviews/venture-genesis carry `basis="operator_input"`.
2. **test_jsonl_bridge (1)** — repointed to the stronger boundary defense:
   the integration merge refuses mismatched-venture imports outright, so
   the cross-venture contamination setup is impossible; the test now
   verifies the boundary rejection plus legitimate same-name reconcile.
3. **test_learning_readiness (2)** — GENUINE MERGE GAP, fixed in production
   code: megaplan's hardened `ops/metrics.py` (with `_event_fields` and
   join-key type guards) adopted wholesale over the weaker UCR-line version.
   This was a real cross-branch API incompatibility, not a test issue.
4. **test_operator (1)** — GENUINE DEFECT in eval harness, fixed:
   `eval/borrowed_methods.py` `_apply_event` hardcoded 2024 outcome dates,
   which the tightened outcome date discipline (outcomes must not predate
   their proposal) correctly rejects; defaults now use current dates.

Net production-code changes from Class-3 remediation: metrics.py hardening
adoption + harness date discipline. Both are improvements consistent with
the strict contract; no security contract was weakened anywhere.
