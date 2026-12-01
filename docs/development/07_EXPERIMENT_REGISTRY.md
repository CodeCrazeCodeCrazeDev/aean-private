# Experiment and regression registry

## Clean regression runs

Linux x86-64 with Python 3.12.14, PyTorch 2.14.1 CPU and a 32 GiB memory cgroup. The intended CPU-only Windows laptop remained unmeasured. Clean baseline worktrees had no untracked fixtures supplied. The full available offline selection used this command on each commit.

```sh
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=. \
  PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests \
  -m 'not live and not network' -q -p pytest_timeout -p pytest_asyncio.plugin \
  -p no:cacheprovider --timeout 900 --tb=short
```

| Commit | Passed | Failed | Skipped | Setup errors | Wall seconds |
|---|---:|---:|---:|---:|---:|
| Codex `91a115320864af0857b5e7578bfd7ec5ece8121a` | 2226 | 48 | 8 | 4 | 99.19 |
| Master `d59412b7f539b69845e685332a513acc19bbb973` | 1762 | 46 | 2 | 4 | 69.68 |
| Review source `c125c49e2d43e2a0d73441aedddd148cbfd6906f` | 2227 | 48 | 8 | 4 | 94.34 |

See [sanitized failed test IDs and aggregate skip counts](07_REGRESSION_RESULTS.json) for comparison. The candidate adds one passing test, with the same 48 failures and four setup-error test IDs as the Codex baseline. Failures include missing corpora and checkpoints, Gate A and pilot contract/hash integrity failures and cache-parity assertions. Missing fixtures do not establish algorithm failure. The full selection provides no passing branch verdict. Live or network-marked tests were excluded by selection. Setup errors remain separate from failed assertions.

The first abstention patch caused two additional failures. It assumed a discriminator was always present in pre-existing candidates and changed the frozen status map. The revised fix preserves legacy action-only candidates and the existing fallback. The final targeted suite exercised both paths and preserved the frozen contract.

```sh
python -m pytest -q -p no:cacheprovider \
  tests/test_executive_decision_envelope.py tests/test_decision_envelope.py \
  tests/test_operator.py::test_executive_tick_routes tests/test_decision_spine.py \
  tests/test_decision_trace.py tests/test_recovery.py tests/test_evidence_chain.py \
  tests/test_tenant_access.py tests/test_sleep_cycle.py tests/test_outcome_loop.py
```

## Evidence available for reuse

| Experiment | Evidence and result | Qualification boundary |
|---|---|---|
| Negative candidate abstention | Baseline test reproduces KeyError. Final focused suite 116 passed. | UCR defect repaired. Whole-cycle gate failed. |
| Synthetic proposal to receipt and outcome | `tests/test_decision_trace.py::test_full_chain_reaches_receipt_and_outcome`. Seven explicit correlation stages. | Manual assembly and a mock. No complete runtime replay. |
| Backup and repeat reconciliation | `tests/test_recovery.py` and `tests/test_sleep_cycle.py` focused coverage. | Individual mechanics only. |
| Rules and learned policies | `audit/aean_eb_v1.json`, `scripts/canonical_verdict_v2.py`, `docs/MEGAPLAN_V2.md`. Rules plus value-of-information stayed default. | The clean contract verifier flagged missing artifacts. No new matched rerun. |
| Economic forecasting | `audit/econ_wm_baseline_v1.json` and `audit/research_freeze_v1.json`. Persistence remains default. | Historical simulation. Real-business attribution/calibration open. |
| FounderBench and RHI | `data/founder_bench_v1_qwen_colab.json`, `evaluation/rhi002` to `evaluation/rhi005`. S3 only for the two Qwen arms in FounderBench. | Historical real weights under controlled evaluation. No live pilot evidence. |
| Tiny Loop reference | `python scripts/loop_tf_info.py --smoke --tokens 8`. Finite output at 20.4 ms, 244,244 KiB process peak RSS. | Random reference, one repeat, no quality result. |
| Ecosystem supply | Master `evaluation/eco_supply_v1/results.json`. Selected conventional optimization. | Simulated. EEI gate not evaluated. |
| Gate A and software-selection pilot | `audit/gate_a_status_v1.json`, `evaluation/selection_pilot_001`. Zero consent in tracked status. | External prerequisite open. No economic outcome. |

No normalization of the master intelligence scorecard was frozen. No aggregate score or intelligence improvement claim follows from these runs. Independent review is pending.

Additional focused evidence. The feature branch's long-horizon, self-development, commercial-readiness, software-selection, tenant research, entrepreneurial contract and economic-world-model suites passed 69 tests. The master branch's Constitution, supply-network and store-bridge suites passed 54 tests. Long-horizon crash resume covers that bounded runner; it omits the independent approval/receipt and learning path of UCR.

## Remediation regression series

The same offline selection on Linux CPU yielded the following results. Failure IDs, setup errors, and symptom-level classifications are in [the remediation regression artifact](07_REMEDIATION_REGRESSION.json).

| Source commit | Passed | Failed | Skipped | Setup errors |
|---|---:|---:|---:|---:|
| `2e5435f` review baseline | 2249 | 48 | 8 | 4 |
| `689533c` reconciliation and advisory repairs | 2316 | 49 | 8 | 4 |
| `7e3559a` marketplace compatibility repair | 2317 | 48 | 8 | 4 |
| `20dd1c5` sparse indexer parity repair | 2323 | 43 | 8 | 4 |

Five pre-existing failures cleared and no new failure ID remained. Three ranker exact-equality failures still reproduced. A probe measured a maximum difference of `1.1920928955078125e-07` for identical rows in each ranker with MKLDNN enabled and disabled. The exact assertions remain in place. Existing frozen-contract disagreements require audited source/receipt recovery. The referenced model checkpoints, snapshots, and controlled data artifacts were absent from the reviewed clean checkout. Nothing in this series establishes a green mandatory baseline, and no test was discarded as obsolete.

| Follow-up source commit | Passed | Failed | Skipped | Setup errors |
|---|---:|---:|---:|---:|
| `ae14797` scoped stage updates | 2326 | 43 | 8 | 4 |
| `d8bd15e` scoped Executive records | 2328 | 43 | 8 | 4 |

Both follow-up runs retain the same failure and setup-error IDs as `20dd1c5`. The five added tests cover venture and agent scope, audit rollback, SQLite reopen, legacy state isolation and tenant policy. [Machine-readable runs](07_REMEDIATION_REGRESSION.json)

The limited-stage receipt binding at `a0ce93c` passed 305 focused tests. Its full offline run recorded 2,330 passed, 43 failed, 8 skipped and 4 setup errors in 89.60 seconds. Both new cases passed. The failure and setup-error IDs matched the previous remediation run. [Machine-readable runs](07_REMEDIATION_REGRESSION.json)

The observe-stage report binding at `d94d586` passed 325 focused tests. The full offline run recorded 2,331 passed, 43 failed, 8 skipped and 4 setup errors in 91.07 seconds. The failure and setup-error IDs match the previous published run. [Machine-readable runs](07_REMEDIATION_REGRESSION.json)

The expansion-record binding at `119a737` passed 339 focused tests. The full offline run recorded 2,331 passed, 43 failed, 8 skipped and 4 setup errors in 87.47 seconds. The failure and setup-error IDs match the observation-stage run. [Machine-readable runs](07_REMEDIATION_REGRESSION.json)

The attributed outcome projection at `b96e660` passed 74 focused tests. The full offline run recorded 2,336 passed, 43 failed, 8 skipped and 4 setup errors in 90.87 seconds. Five new cases passed. The failure and setup-error IDs match the expansion-record run. [Machine-readable runs](07_REMEDIATION_REGRESSION.json)

The opt-in decision scenario at `acb2201` passed 75 focused tests. The full offline run recorded 2,337 passed, 43 failed, 8 skipped and 4 setup errors in 90.65 seconds. The failure and setup-error IDs match the prior run. [Machine-readable runs](07_REMEDIATION_REGRESSION.json)

## Master Intelligence program start

| Source commit | Passed | Failed | Skipped | Setup errors |
|---|---:|---:|---:|---:|
| `b54cac7` fresh clean baseline | 2337 | 43 | 8 | 4 |
| `796e863` dated forecast repair | 2338 | 43 | 8 | 4 |

The failure and setup-error IDs match each other and the preceding published run. Both runs used the offline suite command above. The dated forecast fixture failed before the repair and passed afterward. The forecast, trace, outcome and decision-spine focused suite passed 76 tests. No economic gain, confidence interval or end-to-end resource bound was measured. [Machine-readable runs](07_REMEDIATION_REGRESSION.json)

The dated outcome-recommendation repair at `bfe33e5` passed 72 focused tests. The full offline run recorded 2,339 passed, 43 failed, 8 skipped and 4 setup errors in 88.69 seconds. It added one passing case and retained the previous failure and setup-error IDs. [Machine-readable runs](07_REMEDIATION_REGRESSION.json)

The historical live-arm abstention at `7e3c02c` passed 78 focused tests. The full offline run recorded 2,340 passed, 43 failed, 8 skipped and 4 setup errors in 89.82 seconds. The new case passed and the failure and setup-error IDs match the preceding run. [Machine-readable runs](07_REMEDIATION_REGRESSION.json)

The operator-composed success probe at `eee198f` passed with 72 focused tests. The full offline run recorded 2,341 passed, 43 failed, 8 skipped and 4 setup errors in 89.99 seconds. The failure and setup-error IDs match the prior run. The probe is synthetic and does not count toward frozen lifecycle qualification. [Probe receipt](UCR_COMPOSED_SUCCESS_PROBE.json)

The challenged-payload reconciliation at `f0b9e4e` passed 63 focused tests. The full offline run recorded 2,342 passed, 43 failed, 8 skipped and 4 setup errors in 101.68 seconds. The new case passed and the failure and setup-error IDs match the prior run. [Probe results](UCR_CHALLENGE_BINDING_PROBE.json)

## Frozen receipt checkout compatibility

The fresh `core.autocrlf=false` worktree at `d692d50` recorded **2,360 passed, 25 failed, 8 skipped and 4 setup errors** in 96.33 seconds under the full offline command. Eighteen prior failures cleared and no new failure or setup-error ID appeared. The affected groups are Gate A integrity and review, selection protocol, minimum viable implementation and business strategy. A separate fresh worktree under `core.autocrlf=true` ran 42 targeted tests and all passed. Both worktrees ran on Linux. The checkout policy produces the original pinned bytes for this mixed-line-ending receipt chain.

The test and manifest blobs, expected digests and protected authority files stayed intact. The remaining failures include unavailable fixtures, checkpoints and snapshots, ranker precision, and other contract failures. Mandatory regression remains failed. [Case-level results](07_REMEDIATION_REGRESSION.json)

For a reproducible fresh offline run, use a clean checkout with `git -c core.autocrlf=false worktree add --detach <new-path> d692d50` and run the suite command above there. Existing checkouts may still contain pre-policy bytes until the relevant files are checked out again.

The isolated marketplace checkout repair at `6cb2127` cleared two more prior failure IDs. A fresh offline run under `core.autocrlf=false` recorded **2,362 passed, 23 failed, 8 skipped and 4 setup errors** in 91.42 seconds. No new failure or setup-error ID appeared. The targeted marketplace, settlement and Constitution suite passed 39 tests in a fresh `core.autocrlf=true` checkout. [Case-level results](07_REMEDIATION_REGRESSION.json)

## Ranker duplicate-row precision isolation

The three exact-equality tests failed under each verified ATen dispatch profile `DEFAULT`, `AVX2` and `AVX512`. The experiment held source, CPU environment, seed, fixture and thread caps fixed. The repeated normalized feature rows were bit-identical in all three rankers. Eight of the nine examined scalar heads gave different FP32 values for the duplicate row. The maximum difference was `1.1920928955078125e-07`.

An explicit elementwise multiply/sum reference produced identical duplicate outputs on all nine heads. On 32 varied normalized inputs per head, its maximum difference from the existing output was `2.384185791015625e-07`. The median of the nine head-level latency ratios was approximately 1.60 on this host. These are short operator timings, with eight warmups and 40 timed repetitions per head. They do not measure full-ranker or planning latency. The candidate was retained as a diagnostic and was not installed. Existing exact assertions remain active. Any candidate promotion needs matched downstream ranking, reproducibility, cost and non-inferiority evidence.

Reproduce with `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=. python docs/development/RANKER_SCALAR_PROBE.py` on the recorded source and environment. This documentation-only increment did not rerun the full suite. [Measurement artifact](RANKER_SCALAR_PROBE.json)

## Fixture isolation and generated-site control

At `a7c752d`, the strict AEAN-EB frozen-ID negative case passed with a temporary receipt. The full bare offline checkout recorded **2,363 passed, 22 failed, 8 skipped and 4 setup errors**. A separate worktree at the same source, with only the generated local landing draft prebuilt, recorded **2,364 passed, 21 failed, 8 skipped and 4 setup errors**. The first run cleared the negative verifier fixture failure. The second additionally cleared the site-presence dependency. Neither run added a new failure ID. The current-contract AEAN-EB assertion still fails because its original benchmark evidence is missing. The prepared run is a control, while qualification retains the bare-checkout count. [Inputs and exact preparation command](UCR_REGRESSION_INPUTS.md)

The approval-attempt recovery slice at `f0e2b57` passed 51 focused tests. A bare checkout recorded 2,364 passed, 22 failed, 8 skipped and 4 setup errors in 95.39 seconds. The failure and setup-error IDs match the preceding bare checkout. [Resume contract](UCR_RESUME_CONTRACT.md)

The approval chronology check at `7f661bd` passed 53 focused tests. The bare offline suite recorded 2,366 passed, 22 failed, 8 skipped and 4 setup errors in 92.41 seconds. Both new cases passed. Failure and setup-error IDs match the prior run. [Resume contract](UCR_RESUME_CONTRACT.md)

## A/B/C learning confirmation scope

Status **NOT_RUN**. The objective-review checks evaluate advisory integration and authority isolation. They do not measure decision improvement from experience. The learning experiment requires one frozen policy and fresh paired decision cases with identical observations, candidate set, resources and independent scoring. A holds experience fixed. B receives only attributable, dated belief updates. C adds only a retrieval mechanism qualified independently on fresh cases. Before running, freeze the case split, decision and calibration scoring, economic regret and cost units, non-inferiority margins for protected metrics, correction for multiple tests and minimum power. Record rollout and review costs plus safety outcomes. The frozen UCR manifest and program progression remain separate controls. C is currently blocked by the lack of a qualified retrieval mechanism. No comparative result is available.

The bounded objective review at `5aaa3a8` passed 68 focused tests. The bare offline suite recorded 2,368 passed, 22 failed, 8 skipped and 4 setup errors in 90.09 seconds. Both new cases passed. Failure and setup-error IDs match the reviewed source baseline. [UCR evidence](UCR_QUALIFICATION.md)

## Cross-branch replay

The experiment reproduces Devin's lifecycle, AST, evidence-adjustment, outcome-to-decision and learning-transfer suites from its pinned source. The shared offline regression selection also ran against all four pinned tips and the candidate. The original Codex UCR confirmation and fresh paired A/B/C learning comparison remain unexecuted. [Replay evidence and commands](CROSS_BRANCH_REPLAY_RESULTS.json)

## AEAN-GENESIS-001 provider fallback

UCR's existing Decision Spine was tested with an advisory scorer that yields a card before raising. The experiment preserves the unchanged baseline, reproduces the original failure, and replays the corrected fallbacks and mandatory suite. [Genesis experiment evidence](genesis/UCR_PROVIDER_FALLBACK.json)
