# REL-04 — Mandatory regression scope classification (implementation proposal)

Status: implementation-side classification for independent review, 2026-12-05.
Reconciles the original review's mandatory-sweep failures (33 failed + 4 errors
at `3378d54` on clean Linux) against the remediation tree. Per the review:
"Disclose excluded research tests only through a reviewed scope classification."
This document IS that classification proposal — the independent reviewer decides.

## Evidence base

- Original: `docs/development/independent_review/clean_regression.log` (Linux, clean venv)
- Remediation tree: Windows sweep 2943 passed / 11 skipped / 2 failed-then-restored [MEASURED]
- Platform honesty: Windows passes do NOT qualify Linux. Linux re-verification
  on the final candidate remains mandatory.

## Class A — missing research artifacts (proposed: OPTIONAL research suite)

| tests | root cause | runtime impact |
|---|---|---|
| test_forgetting_regression (3 errors + 1 fail) | baseline checkpoints absent — `data/*` gitignored, never in clean checkout | none — neural research |
| test_nanbeige_backbone (6) | snapshot/tokenizer absent, same cause | none — neural research |
| test_typed_s1_falsification | artifact absent | none — research |
| test_local_model_battery::test_document_corpus | corpus documents absent | none — research |
| test_aean.py::test_edgar_corpus_episodes | EDGAR corpus absent | none — research |
| test_aean_eb (2), test_goal_directives, test_master_mandate_completion, test_ai_research_strategy, test_business_strategy, test_economic_model (3) | frozen audit validators require the same uncommitted `data/*` and `site/` artifacts | none — they validate research-program records, not runtime behavior |

Evidence for isolation: AST scan (2026-12-05) — zero neural-research imports in
the nine operating-path modules; `data/*` artifacts are never read by the runtime.
The review itself notes: "The required runtime install does not include those
research assets."

Proposed disposition: exclude from the restricted-release mandatory gate ONLY IF
(a) runtime exclusion holds — demonstrated, and (b) dependency isolation holds —
torch is not imported by the operating path, demonstrated, and (c) the suite still
runs in the optional research lane with failures honestly reported, never hidden.

## Class B — cross-platform hashing representation (proposed: FIX in validators)

| tests | root cause |
|---|---|
| test_selection_pilot_protocol::test_manifest_hash_matches_protocol | raw-byte sha256 of a text file — CRLF/LF representation dependent; same defect class the review itself resolved as "representation difference" |

Repair applied: canonical LF-normalized hashing (same method as the release
manifest remediation), pinned-value continuity verified before any change.

## Class C — platform-dependent numerical research failures (proposed: OPTIONAL research suite + honest disclosure)

test_batched_sft (2), test_core_components ranker shape/finite (3),
test_looptf_cache parity (4), test_indexer_gate cached-decode parity (1).

Reproduced by the review from local synthetic fixtures on Linux — they are NOT
missing-artifact cases. They PASS on Windows [MEASURED in remediation sweep].
Root cause is platform numerical behavior (BLAS/threading) in neural research
code. Neural planning is suspended; the code is not in the operating path.
Per the goal, expensive neural experiments are not reopened — so the honest
disposition is scope exclusion with disclosure, NOT correction. If the
independent reviewer requires correction instead, that is a research task
requiring separate justification, exactly as the review's P3 row states.

## Class D — runtime qualification failures (FIXED)

| tests | disposition |
|---|---|
| test_ucr16_contract::test_ucr16_runner_reruns_qualified | FIXED — portable memory reporter (fa601f9) + fail-closed obligation assertions (6ec40c8); 20/20 with zero evidence gaps on Windows; Linux re-verification mandatory |
| test_marketplace_brain_failure_drill (2) | RESTORED — frozen receipt detected deliberate brain hardening; behavioral identity verified before re-pin, provenance in audit/drill_repin_provenance_v1.json |

## What this classification does NOT claim

- That Linux passes anything. No Linux execution of the final candidate has
  occurred in this workspace. The original Linux evidence stands as the only
  Linux measurement; re-verification is a release gate.
- That Class C defects are fixed. They are real numerical failures on Linux,
  disclosed, scoped to suspended research code.
- That artifact-dependent tests are invalid — they are valid tests of research
  assets that the restricted release does not ship.
