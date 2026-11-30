# Experiment registry

| Experiment | Status | Artifact | Interpretation |
|---|---|---|---|
| ucr-lifecycle-scenarios-v1 | COMPLETED synthetic-local | `audit/ucr_lifecycle_qualification_results_v1.json` | control/replay/recovery only |
| ast-failure-injection-v1 | COMPLETED synthetic-local | `audit/ast_failure_injection_results_v1.json` | 16/16 kernel/authority controls; not live-provider evidence |
| ast-backup-restore-v1 | COMPLETED synthetic-local | `audit/ast_backup_restore_v1.json` | quiesced-pair backup integrity; no hot-write atomicity claim |
| ast-negative-test-coverage-v1 | COMPLETED static-analysis | `audit/ast_negative_test_coverage_v1.json` | conservative test-existence count, not runtime proof |
| requirement-matrix-migration-v2 | COMPLETED classification | `docs/development/00_REQUIREMENT_MATRIX_V2.json` | heuristic-rules-v1; honesty contract embedded |
| full-regression | IN_PROGRESS | pending | mandatory baseline classification |
| AST qualification | QUALIFIED-SCOPED | `docs/development/AST_QUALIFICATION.md` | scope: synthetic-local, zero live providers, $0 autonomous spend; reopens on expansion |
| ECA external qualification | BLOCKED_EXTERNAL | `docs/development/ECA_PROTOCOL.md` (preparation complete) | operator must supply action class, participants, per-action approvals |

| AST negative coverage v2 | [MEASURED static] | `audit/ast_negative_test_coverage_v2.json` | assertion-level: 629 negative assertions across 7 protected classes; research-write 80 not 1 |
| stage0 fixture training | [MEASURED] | `data/lm_baseline/stage0.pt` | 300 steps, synthetic-only corpus, operator-delegated review; no quality claim; enables parity verification |
| batched-SFT numerical parity | [MEASURED] PASS | `tests/test_batched_sft.py` | gradient-equivalence assertions execute and pass within fp tolerance; padding inert |
| forgetting-regression machinery | [MEASURED] PASS 5/5 | `tests/test_forgetting_regression.py` | identical passes, corrupted regresses; fixture provenance disclosed as regenerated |

No frozen or unsuccessful neural/ecosystem experiment was deleted or overwritten.
