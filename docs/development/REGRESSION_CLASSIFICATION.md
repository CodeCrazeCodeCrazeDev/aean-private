# Regression classification — UCR remediation package

Date: 2026-12-01. Branch: `devin/megaplan-v2`.

## Commands

Focused and full suites use the repository isolation convention:

```powershell
$env:PYTHONPATH='.'
$env:OMP_NUM_THREADS='1'; $env:MKL_NUM_THREADS='1'; $env:OPENBLAS_NUM_THREADS='1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
python -m pytest tests -q -p pytest_timeout --timeout 900
```

## Measured results

| Run | Result | Classification |
|---|---|---|
| Focused outcome/evidence selection | 31 passed | `[MEASURED]` passing |
| Focused canonical ownership / bridge / staleness selection | 62 passed | `[MEASURED]` passing |
| Focused cognitive-runtime / UCR / protected-action selection | 341 passed | `[MEASURED]` passing |
| Contract/architecture focused selection | 17 passed | `[MEASURED]` passing after UCR artifacts were indexed |
| First full offline suite after remediation | **2824 passed, 2 failed, 1 skipped in 1122.97s** | `[MEASURED]` two introduced frozen-receipt tripwires |
| Marketplace brain-drill focused suite after receipt re-pin | **7 passed in 3.54s** | `[MEASURED]` failure repaired |
| Second full offline suite | **2826 passed, 1 skipped in 1079.03s** | `[MEASURED]` passing mandatory baseline |
| Business-state owner full offline suite | **2847 passed, 1 skipped in 1313.93s** | `[MEASURED]` passing regression for the bounded owner package; not a new UCR qualification measurement |
| Business-state contract + real-source integration selection | **37 passed in 7.88s** | `[MEASURED]` passing bounded reader/failure-recovery gate |
| Business-state ownership/program focused selection | **70 passed in 17.23s** | `[MEASURED]` passing final focused regression before the integration-review full suite |
| Business-state source-reader integration full offline suite | **2863 passed, 1 skipped, 0 failed in 1145.76s** | `[MEASURED]` passing regression for the bounded reader/failure-recovery package; pytest exited 0 despite the documented Windows `pyarrow` access-violation trace, so this is not production or real-world qualification |
| Post-annotation ownership/program focused selection | **70 passed in 18.95s** | `[MEASURED]` passing focused verification after the regression-result documentation annotation; documentation-only delta, not a new qualification measurement |
| Economic-normalization implementation tests | **20 passed in 2.15s** | `[MEASURED]` active bounded draft-reducer semantic gate; synthetic-rehearsal only, no write/external authority |
| Economic-normalization implementation focused selection | **90 passed in 32.65s** | `[MEASURED]` focused contract/business-state/ownership/program regression for the bounded normalizer package |
| Economic-normalization design tests | **5 passed, 10 xfailed in 1.37s** | `[MEASURED]` historical strict-xfail design gate before implementation; superseded by active implementation tests below |
| Economic-normalization forced red phase | **10 failed, 5 passed in 1.86s** | `[MEASURED]` intended historical pre-implementation failures because `ops.business_state_normalization` was absent; not a regression failure |
| Economic-normalization design focused selection | **75 passed, 10 xfailed in 38.13s** | `[MEASURED]` historical focused verification while the reducer gate was unimplemented |

## Failure protocol record for the two full-suite failures

Failures:

- `tests/test_marketplace_brain_failure_drill.py::test_frozen_receipt_validates_bounded_surfaces_only`
- `tests/test_marketplace_brain_failure_drill.py::test_replay_matches_frozen_receipt`

Observed error: source hash drifted for `ops/org_identity.py`, `ops/package_registry.py`, `ops/quotes.py`, `ops/work_orders.py`, and `ops/settlement.py`.

Severity: mandatory functional/frozen-receipt compatibility failure introduced by the current stale-write hardening diff. It was not a pre-existing baseline failure and not a behavioral drill failure.

Reproduction: exact command above; both tests failed deterministically.

Root cause: the frozen `marketplace-brain-failure-drill-v1` receipt deliberately pins source hashes. The work package intentionally modified those five store implementations to add stale-writer detection, fsynced replacement and directory synchronization. The drill receipt correctly detected the source drift.

Correction selection: the minimal correction is the repository's documented re-pin precedent, not weakening the test. `build_receipt()` regenerated the receipt; comparison showed the drill payload and all non-hash receipt fields byte-equivalent, with only the five intentional source hashes changed. The regenerated receipt validates with zero errors and replay passes.

Regression evidence: the existing frozen drift tests were preserved. No threshold, test expectation, surface list, drill behavior or authority flag was changed.

Decision after focused verification: `FIX_VERIFIED`: the second full offline suite completed with 2826 passed, 1 skipped and zero failed/setup-error outcomes.

## Environment note

The first full suite and the later business-state owner full suite emitted the already-documented Windows `pyarrow` import-chain access-violation trace around the neural/model import region and pytest continued. This is inventory item O-9, an environment/runtime issue. It is not counted as a repository test pass/fail beyond pytest's own test outcomes.
