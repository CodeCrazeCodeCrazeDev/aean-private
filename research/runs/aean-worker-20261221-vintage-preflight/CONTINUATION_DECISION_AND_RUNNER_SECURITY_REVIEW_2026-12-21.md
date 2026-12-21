# Continuation decision and runner security review — 2026-12-21

**Status:** Read-only audit and research-scope decision. No merge, dispatch, rerun, test execution, checkout, data acquisition, training, production change, credential action, or spend.

## 1. Research population decision

The initial study is a **single-venture pilot**, followed by a separately designed cross-venture validation cohort.

This is a scope decision, not an assertion that one venture is statistically sufficient to qualify a general economic neural architecture.

The pilot may validate:
- source ownership and admissibility;
- field semantics, units, missingness and vintage handling;
- point-in-time observation assembly;
- accounting/state-transition invariants;
- data quality and forecast endpoint feasibility;
- non-neural baseline implementation and operational resource use.

The pilot must not be used to claim cross-venture generalisation or qualify a general-purpose economic world model. The frozen candidate evaluation references held-out ventures; that requirement remains in force for architecture qualification. The single-venture pilot cannot satisfy entity-disjoint generalisation by itself.

The actual venture identity is not selected in this record. No data source or licence is inferred.

## 2. Schema disposition

The 17 business-state fields remain a candidate inventory copied from the existing ownership contract. They are not promoted to the forecasting tensor schema.

Still unresolved:
- actual venture identity and population boundary;
- target variable, forecast origin, horizon and outcome period;
- closure/censoring and inactive-period semantics;
- per-field source, licence, source-record identity and checksum policy;
- observed_at / known_at, timezone, vintage and revision handling;
- freshness and missingness rules, valid ranges and transformations;
- predictor versus target versus derived/constraint role;
- whether the task is observational forecasting only or includes actions.

No action catalogue is required for the initial observational forecasting pilot unless the frozen task is explicitly changed through governance. No causal/action-effect claim is permitted.

**Gate:** `SCHEMA_NOT_OPERATOR_APPROVED`; endpoint remains `NOT_ASSESSABLE_ENDPOINT_INVALID`. The user's delegated decision selects the pilot population shape only; it does not supply the missing venture identity, endpoint, source permissions, or field-level metadata.

## 3. PR #13 current-head review

Repository: `CodeCrazeCodeCrazeDev/aean-private`  
PR: https://github.com/CodeCrazeCodeCrazeDev/aean-private/pull/13  
Head: `b933a65ded8f5a397700c1eb88e19ff1d8afb7cb`  
Workflow blob: `f568f90a7fbf699b3906704be39c02fa56528d12`

### Controls verified in current file
- `permissions: contents: read`;
- both jobs use GitHub-hosted `ubuntu-latest`;
- checkout and setup-python actions are pinned to immutable action SHAs;
- checkout uses `persist-credentials: false`;
- task type is an enum and selects a fixed test-command branch;
- target SHA is syntax-checked, resolved as a commit, and required to be an ancestor of fetched `master`;
- no secrets, broker credentials, deployment access or repository write permission are declared;
- job and pytest timeouts are bounded;
- user-supplied task text is not executed as shell.

### Remaining blockers
1. **Pre-merge validation gap:** the ancestry check accepts only commits already on `master`. The runner cannot validate an unmerged PR head before merge, which defeats normal pre-merge qualification. A safer useful design is a default-branch dispatcher accepting a PR number and exact expected head SHA, verifying that the PR belongs to this repository, remains open, and still has that exact head SHA, then checking out only that immutable SHA. Keep all execution read-only, with no secrets and fixed test routing.
2. **Dependency reproducibility:** direct package versions are pinned, but there is no hash-locked dependency set; transitive dependencies can float. The use of `--extra-index-url` broadens package-resolution trust. Use a reviewed hash-locked requirements/constraints file and a controlled index or prebuilt wheelhouse. Record Python, pip and installed-package inventory.
3. **Evidence completeness:** current artifact captures a small manifest and worktree status, not a machine-readable test summary, command result, dependency inventory or complete environment manifest. Add immutable evidence for those outputs.
4. **No successful execution:** the current head has only a Governance and Contract CI run associated with it, run `50778523863`, which ended `startup_failure` with zero jobs. It is not an execution of the new runner. No successful `workflow_dispatch` exists.

A non-approval COMMENT review was posted to PR #13, review ID `6446920881`, recording these findings. The PR remains draft and unmerged.

## 4. Actions startup diagnosis

Current-head run `50778523863` and preceding run `50778168450` both return empty job arrays. There are no job logs because no job was created. The connected GitHub API surface does not expose the required check-suite startup annotations or administrator-side Actions policy/runner diagnostics.

Therefore:
- failure phase: **pre-job startup**;
- root cause: **unknown**;
- no evidence supports blaming billing, repository policy, runner capacity or GitHub service;
- do not change permissions, billing, branch protections, secrets or security boundaries speculatively.

Required external evidence: GitHub Actions run-summary startup annotation/request ID and repository administrator checks for Actions policy, hosted-runner eligibility and billing/usage restrictions.

## 5. Execution route

The current environment still cannot resolve `github.com` for a complete git checkout. Individual GitHub connector reads do not provide an executable checkout.

Preferred route is an independently controlled, ephemeral, network-enabled CPU runner with:
- read-only repository access;
- exact pinned commit checkout;
- no secrets, broker credentials or production network access;
- fixed committed test commands;
- resource/time limits;
- captured stdout/stderr, exit code, environment inventory and immutable artifact manifest.

The GitHub-hosted runner may be reconsidered only after its pre-merge validation boundary, dependency lock and evidence manifest are corrected and Actions startup failure is diagnosed. No merge is authorized by this record.

## 6. Research candidate policy

- Primary: `obsforecast-structured-world-model-v1`.
- Conditional challenger: `obsforecast-compact-recurrent-latent-v1`, only after Candidate A out-of-sample residuals demonstrate reproducible incremental temporal information beyond persistence, EWMA, ridge and linear/state-space controls.
- The one-venture pilot is a schema/data/endpoint feasibility stage. It is not sufficient for cross-venture architecture qualification.
- No neural training until schema, endpoint, current empirical identifiability, exact data permissions, privacy/ethics, leakage/split audit, resource preflight, independent reviewer/adjudicator and exact experiment authorization all pass.

## 7. Verdict

- Single-venture pilot scope: selected as the initial programme stage.
- Actual venture identity: not selected.
- Forecast schema/endpoint: not approved/frozen.
- Current identifiability: `NOT_ASSESSABLE_ENDPOINT_INVALID`.
- Runner PR #13: statically reviewed; not approved, not merged, not dispatched, not qualified.
- Complete checkout and committed tests: not completed.
- Data permissions, ethics and independent review: unresolved.
- Candidate A: primary, not authorized, not executed.
- Candidate B: conditional, recurrence entry not demonstrated, not authorized, not executed.
- Overall: `NO_QUALIFIED_ARCHITECTURE`.


## 8. Frozen contract registry cross-check

Re-fetched `NEURAL_ARCHITECTURE_RESEARCH/FUTURE_NEURAL_EXPERIMENT_CONTRACTS.json` at source commit `847562c927f82dcc7d6105e3490226602a2a6bdb`, blob `a153ba15de6b44f133e929e49dbf2ec0fc369d0e`.

The registry explicitly records:
- `verified_eligible_ventures: 0`;
- `verified_eligible_decisions: 0`;
- both candidates `frozen_for_future_review_not_authorized_not_executed`;
- entity-level split requirement: zero venture/entity overlap across train/validation/test;
- Candidate A acceptance on protected held-out ventures, clustered/bootstrap uncertainty and independent replication;
- global rule prohibiting neural training before every applicable authorization gate passes.

This confirms that the single-venture pilot can validate measurement and feasibility but cannot create the entity-disjoint evidence required for architecture qualification. The programme must identify and lawfully admit a sufficiently sized multi-venture cohort before any neural qualification experiment. The exact minimum cohort size must be justified by a preregistered power/precision analysis; it must not be guessed here.


## 9. AlphaAlgo runner PR #572 cross-system review

Repository: `CodeCrazeCodeCrazeDev/tradingbot`  
PR: https://github.com/CodeCrazeCodeCrazeDev/tradingbot/pull/572  
Head: `3e9208c9b8be6d21a38013b9f440ced503ba7e49`  
Workflow blob: `2a16384f01996d57731d91a6f6535318933241f1`

Current workflow review confirms fixed task-type routing and target-commit ancestry validation. It retains read-only permissions, immutable action SHAs, disabled persisted checkout credentials, no broker secrets, fixed test commands and bounded timeouts.

Remaining blockers mirror AEAN #13:
- target ancestry restricted to `master`, so the runner cannot validate an unmerged PR head before merge;
- direct test dependencies are pinned, but transitive dependencies are not hash-locked;
- evidence artifact lacks a machine-readable test outcome, exit code and environment/package inventory;
- no successful manual dispatch exists;
- the workflow is only a bounded Linux test runner, not Windows isolation, credential-scan, broker/capital-path, emergency-halt, signing, live-trading or release qualification.

A COMMENT-only review was posted to AlphaAlgo PR #572, review ID `6446933842`. PR #572 remains draft/unmerged. The existing AlphaAlgo CI jobs that failed before recorded steps remain a separate unresolved startup/logging issue. No rerun, merge, dispatch, deployment or live-trading action occurred.


## 10. Runner implementation update and live startup isolation

The two draft runner PR branches were updated without merging either PR.

### AEAN PR #13
- Current head: `400b59ab078c4fd300478afb05666103888d183d`
- Workflow: `.github/workflows/agfii-secure-runner.yml`
- Lock: `.github/runner-requirements.lock`
- Dispatch inputs now identify an open same-repository PR number and an exact 40-character expected head SHA. Validation checks the PR is open, both head and base repositories match the target repository, base ref is `master`, and the current PR head SHA exactly equals the expected SHA.
- A push-triggered bootstrap path is restricted to branch `agfii/secure-runner-bootstrap` and fixed PR #13; it validates `GITHUB_SHA` against the live PR head.
- Test commands remain fixed allowlists. The execution job has read-only contents permission, checkout credentials are not persisted, and no secrets or broker credentials are passed.
- Dependency installation uses `pip --require-hashes --only-binary=:all:`; the CPU PyTorch wheel is pinned by direct URL SHA-256 and PyPI test dependencies are pinned by wheel hashes.
- Evidence capture includes install/test logs, JUnit XML, JSON result/exit codes, Python/pip/platform manifest, package inventory, lock checksum, commit metadata and worktree status.

### AlphaAlgo PR #572
- Current head: `bdf603d27f71940ea28ff399428f57a78ca6ab9d`
- Same exact-PR-head checks and secretless push bootstrap path, fixed to PR #572.
- Lock file contains only the hash-pinned pytest/pytest-timeout dependency closure for the static architecture-invariant test.
- The test scope was narrowed to `tests/architecture/test_architecture_invariants.py` plus `compileall`; this is intentionally not the full unit/integration/security suite. It avoids claiming the minimal lock covers the project's much larger pyproject dependency set.

Both PRs remain open, draft and unmerged. The runner workflow changes are committed but not qualified.

## 11. Live runner startup isolation result

A separate `runner-smoke` job was added to each workflow. It has `permissions: {}`, performs no checkout, receives no token or secret, and runs only echo/date/uname. This isolates runner startup from PR validation, repository checkout, dependency installation and project code.

Observed:
- AEAN push workflow run `50882530852`, head `400b59ab078c4fd300478afb05666103888d183d`: `runner-smoke` job `157057574277` failed with zero steps; `validate-pr` job `157057574920` failed with zero steps; `execute` was skipped.
- AlphaAlgo latest push workflow run `50883104405`, head `bdf603d27f71940ea28ff399428f57a78ca6ab9d`: `runner-smoke` job `157059587103` failed with zero steps; `validate-pr` job `157059587805` failed with zero steps; `execute` was skipped.
- Check-run API metadata reports one annotation on each failed smoke/validation check run. The connector can read annotation counts and annotation URLs but its allowlist blocks the annotations subresource, so the annotation body and Actions startup correlation ID remain unavailable.
- AEAN annotation URLs:
  - `https://api.github.com/repos/CodeCrazeCodeCrazeDev/aean-private/check-runs/157057574277/annotations`
  - `https://api.github.com/repos/CodeCrazeCodeCrazeDev/aean-private/check-runs/157057574920/annotations`
- AlphaAlgo annotation URLs:
  - `https://api.github.com/repos/CodeCrazeCodeCrazeDev/tradingbot/check-runs/157059587103/annotations`
  - `https://api.github.com/repos/CodeCrazeCodeCrazeDev/tradingbot/check-runs/157059587805/annotations`

Log downloads for those jobs return `BlobNotFound`. Recovered Azure log-storage request IDs:
- AEAN smoke: `8e5c3f44-701e-00f8-0a82-91f2ea000000` (2026-12-21T19:38:30.3313202Z).
- AEAN validation: `7cf71fea-201e-0108-1a82-91033f000000` (2026-12-21T19:38:34.9921484Z).
- AlphaAlgo smoke: `5b641c97-d01e-00bc-5883-916dbc000000` (2026-12-21T19:41:53.1835269Z).
- AlphaAlgo validation: `e75102c8-f01e-0062-2a83-919838000000` (2026-12-21T19:41:55.0147397Z).

These are Azure log-blob request IDs, **not** GitHub Actions runner startup request/correlation IDs. The independent smoke job failing before its first step establishes that the immediate blocker is upstream of workflow logic and project tests, but it does not identify the root cause (hosted-runner provisioning, policy, account eligibility, or service-side failure remain unproven). Administrator-side annotation bodies and Actions runner/service diagnostics were requested in AEAN issue #14 and AlphaAlgo PR #572.

## 12. Real venture source and frozen pilot endpoint

A real operator-connected source was obtained from Whop owner metrics. The selected venture is Veltrivo, with product **Cleveland Real Estate Market Reports**. The account reports zero payment records, zero sales volume and zero product members. The product has no default variant; its description says paid purchases are not yet open. Revenue is therefore not a valid target at this stage.

The pilot endpoint is frozen in `VENTURE_DATA_SOURCE_AND_FORECAST_ENDPOINT_V1.md`:
- Target: daily `page_view` event count for exact storefront root `whop.com/veltrivo-2868`.
- Source query: Whop owner mode, `traffic_events`, `event_type=page_view`, exact `page` filter, daily UTC buckets.
- Forecast issue time: 06:00 UTC; target: following UTC calendar-day bucket.
- Returned observations: 2026-12-08 = 4, 2026-12-09 = 2, 2026-12-10 = 4.
- Only three points were returned for the queried fourteen-day range. Missing buckets remain unknown; no zero-fill is allowed.
- Historical point-in-time vintages are unavailable. Prospective append-only snapshots with extraction timestamps, exact query parameters and response hashes are required before leakage-safe backtesting.
- This is a storefront-demand proxy, not revenue or a general economic endpoint. The existing B2B software/service business-state contract's compatibility with this digital research service remains unresolved.

The endpoint is frozen for measurement feasibility only. The final forecasting tensor is not designed, training is not authorized, and the one-venture pilot cannot satisfy frozen entity-disjoint held-out-venture qualification.

## 13. Checkout and committed-test execution

Container DNS was rechecked for `github.com`, `api.github.com` and `codeload.github.com`; all fail with temporary name-resolution errors. GitHub API archive/tarball and raw-file access are not available through the current connector/runtime path. Individual file and tree metadata reads are possible, but they do not create an executable checkout.

The two hosted runner branches now contain bounded test workflows, but the independent smoke jobs fail before any step. Therefore:
- no complete executable checkout was obtained;
- no committed test command ran;
- no dependency install was attempted by a runner;
- no JUnit or test-result artifact exists;
- no neural training or data ingestion occurred.

**Next external prerequisite:** retrieve the exact check-run annotation bodies at the URLs above and the corresponding Actions service/runner startup correlation IDs from repository administrator diagnostics. Do not alter Actions policy, billing, permissions or security settings until the annotation text identifies the failing layer.


### Addendum — latest AEAN runner head and retry

AEAN PR #13 advanced to head `d21b96749886d3c5221cb801be63644fdcc974e1` after documenting the CPU wheel hash provenance limitation. It remains open, draft and unmerged. Push run `50883382619` again failed before any step: smoke job/check run `157060554542` and validation job/check run `157060554943` both failed with zero steps; execution was skipped. Each failed check run has one annotation, but the annotation subresource is inaccessible through the connected GitHub tool. Annotation URLs are `https://api.github.com/repos/CodeCrazeCodeCrazeDev/aean-private/check-runs/157060554542/annotations` and `https://api.github.com/repos/CodeCrazeCodeCrazeDev/aean-private/check-runs/157060554943/annotations`. Azure log-storage RequestIds: `aa3c69fc-801e-004d-3283-910751000000` and `6cb9603b-801e-004c-7183-9178a4000000`; these are not Actions startup IDs. Latest admin evidence request comment on issue #14: `7924303349`.
