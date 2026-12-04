# Regression and release qualification

Source `3378d54f5fe0bea7300877697b5904ede6d1fe23`. CPU Linux, one compute thread per library, pinned runtime requirements and test runner installed into a physically clean Python 3.11.15 environment. Dependency installation resolved 47 packages and the environment occupied about 1001 MiB on disk before adding test dependencies. No model download, external inference or real effect was initiated.

| Check | Independent result |
|---|---|
| Clean install and startup | PASS. Public bind refused, loopback first request returned HTTP 303 to login. |
| Focused runtime, policy, governance, tenant, recovery and optional modules | 102 passed in 8.46 seconds in clean venv. |
| Mandatory full sweep | 2,887 passed, 33 failed, 10 skipped, 4 errors. Pytest 118.91 seconds; elapsed process 121.52 seconds; CPU 104.47 seconds; peak RSS 1,676,248 KiB. |
| Existing Python 3.12 environment cross-check | Same counts and failing test IDs. |
| Focused failure replay | 11 failed, 49 passed. Includes batched-SFT numerical assertions, ranker output contract, cache parity and the Linux UCR reporter. |
| Native UCR frozen runner | FAIL. Windows-only process statistic. Linux diagnostic exercised all 20 mapped scenarios. |
| DCA closure component tests | 13 passed at separate candidate commit, referenced in [DCA review](07_DCA01_INDEPENDENT_CLOSURE.md). |

## Failure triage

- **Artifact availability and authority.** EDGAR corpus, baseline forgetting checkpoints, Nanbeige snapshot/tokenizer, typed falsification output, corpus documents, and referenced economic and benchmark artifacts are missing or fail their expected pin. Preserve them as failed/errored/skipped according to their test results. Recover authentic assets or document a signed release-scope exclusion. The required runtime install does not include those research assets.
- **Hashes and source receipts.** Manifest CRLF behavior is independently resolved as a representation difference. Selection-pilot, research strategy, business strategy, marketplace Brain receipt and mandate contract failures have specific frozen references in the full log. The cause of every historical byte mismatch has not been established.
- **Reproduced implementation or assertion failures.** Do not group SFT gradients, cached decode parity and ranker shape/finite tests under missing checkpoints. The focused replay reproduces these from local synthetic fixtures. Root-cause isolation and correction remain open. The Linux lifecycle reporter error is directly localized.
- **Supported target gap.** The Linux result does not qualify Windows or the declared 8 GB reference hardware. Neither positive startup nor hundreds of passing adjacent tests override mandatory failures.

## Reproduction

From the reviewed checkout, with the review files available:
```sh
export PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python -m pytest tests -p pytest_timeout --timeout 900 -q -ra
python -m pytest -q -ra tests/test_batched_sft.py tests/test_core_components.py tests/test_indexer_gate.py tests/test_looptf_cache.py tests/test_ucr16_contract.py
python docs/development/independent_review/lifecycle_diagnostic.py docs/development/independent_review
bash docs/development/independent_review/startup.sh
python scripts/gate_a_status.py status
```

[Install](install.log) · [Clean startup](startup_clean.log) · [Full sweep](clean_regression.log) · [Resource and dependency profile](clean_regression_resources.json) · [Focused check](clean_focused.log) · [Failure replay](focused_failure_replay.log) · [Gate A status](gate_a_status.json)

Clean setup used `uv venv --python 3.11.15 <isolated-path>`, then `uv pip install --python <isolated-path>/bin/python --extra-index-url https://download.pytorch.org/whl/cpu -r release/requirements-v1.txt` and a separate install of `pytest==9.1.0 pytest-timeout==2.4.0`.
