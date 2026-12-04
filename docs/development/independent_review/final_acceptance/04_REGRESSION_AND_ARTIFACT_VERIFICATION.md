# Regression and artifact verification

| Run | Passed | Failed | Errors | Skipped |
|---|---:|---:|---:|---:|
| Original independent clean Linux | 2,887 | 33 | 4 | 10 |
| Frozen candidate full clean Linux | 2,919 | 30 | 4 | 10 |
| Restricted-profile selected sweep | 671 | 1 | 0 | 0 |
| Implementation reported sweep on populated worktree | 2,952 | 0 | 0 | 11 |

The clean full sweep collected 2,963 cases and completed in 121.57 s. There were no deselections reported. Ten skips were explicitly reported for absent research artifacts. The selected restricted-profile sweep took 16.70 s and uses a published positive list of acceptance surfaces, leaving 2,291 collected tests outside that run. It is not a blanket exclusion or a substitute for the frozen full sweep. Peak full-suite memory was not captured. Native lifecycle peak memory is recorded separately.

The full logs show that four original failure IDs now pass (marketplace drill twice, selection-pilot pin, portable lifecycle) and one new mandatory failure appears. All other original failed or errored IDs recur. The per-test reconciliation retains all 37 original issues and the new issue. The prior 2,952 headline uses the same total count of 2,963. Differences concern result, fixture and platform conditions. The clean Linux result cannot reproduce the populated-worktree verdict.

**REL-01**. Canonical LF and exact binary hashing work in focused tests. Independent recalculation verifies 24/25 document pins. The remediation register expected `ab0ebfa39595ad1ab930919c5d02904bba21690be7cfa8cabdb5ef76e8362a52`, actual `3e547646485aa5f1dbb504c2d5f4e78b6881049bfed12b9597281bf777967882`. The official verifier exits 1. A detached attestation can identify the shared executable tree and exact final evidence. The existing manifest does not bind the final evidence package or reproducibly supply all mandatory inputs.

**REL-04**. SFT, legacy/cache/indexer parity, ranker shape, EDGAR, Nanbeige, forgetting checkpoints and research corpora are outside the narrow default routes as traced. Preserve their full-suite failures and allow them to remain separate research work. No root-cause finding attributes the numerical failures to BLAS alone. Historical business, economic, benchmark and mandate validators still fail on unavailable or mismatched evidence. Their optional status is acceptable only for documentary research claims that the restricted profile explicitly excludes. A complete versioned mandatory inventory and provenance for any assets it needs are still missing. The manifest test stays mandatory and fails the selected sweep.

Independently verified the archived marketplace receipt equals the original parsed receipt and the changed receipt differs only in the Brain source pin. Frozen offline replay and receipt checks pass. The selection-pilot source blob is identical. Its prior CRLF pin and new LF pin independently reproduce from those bytes. No frozen outcomes were regenerated.

[Full log](evidence/full.log) · [Restricted log](evidence/mandatory.log) · [Test-by-test reconciliation](evidence/regression_reconciliation.json) · [Manifest](evidence/manifest.log) · [Re-pins](evidence/repins.json)

## Reproduction

Use the pinned worktree and a fresh Python 3.11.15 venv. Install the declared requirements from the project and CPU package index, then install pytest 9.1.0 and pytest-timeout 2.4.0. Point `AEAN_REVIEW_PYTHON` to the clean interpreter. The [reproduction script](evidence/reproduce_acceptance.sh) runs the verification lanes and records individual exit codes in a separate output directory. The original binding comparison copied the candidate's `tests/test_execution_binding.py` to a separate temporary tests directory and ran it with `PYTHONPATH=.` from detached `3378d54`. This exercised only synthetic fixtures.

```sh
uv venv --python 3.11.15 /tmp/aean-review-venv
uv pip install --python /tmp/aean-review-venv/bin/python --extra-index-url https://download.pytorch.org/whl/cpu -r release/requirements-v1.txt pytest==9.1.0 pytest-timeout==2.4.0
export AEAN_REVIEW_PYTHON=/tmp/aean-review-venv/bin/python
bash /absolute/path/to/final_acceptance/evidence/reproduce_acceptance.sh /tmp/aean-review-output
```

The restricted-profile resource rerun reproduced the same pass/fail counts. [Resource profile](evidence/mandatory_resources.json) · [Rerun log](evidence/mandatory_resource_rerun.log)
