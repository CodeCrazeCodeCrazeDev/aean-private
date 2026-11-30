# Experiment registry

| Experiment | Status | Artifact | Interpretation |
|---|---|---|---|
| ucr-lifecycle-scenarios-v1 | COMPLETED synthetic-local | `audit/ucr_lifecycle_qualification_results_v1.json` | control/replay/recovery only |
| ast-failure-injection-v1 | COMPLETED synthetic-local | `audit/ast_failure_injection_results_v1.json` | 16/16 kernel/authority controls; not live-provider evidence |
| ast-backup-restore-v1 | COMPLETED synthetic-local | `audit/ast_backup_restore_v1.json` | quiesced-pair backup integrity; no hot-write atomicity claim |
| ast-negative-test-coverage-v1 | COMPLETED static-analysis | `audit/ast_negative_test_coverage_v1.json` | conservative test-existence count, not runtime proof |
| requirement-matrix-migration-v2 | COMPLETED classification | `docs/development/00_REQUIREMENT_MATRIX_V2.json` | heuristic-rules-v1; honesty contract embedded |
| full-regression | IN_PROGRESS | pending | mandatory baseline classification |
| AST qualification | NOT_QUALIFIED | `docs/development/AST_QUALIFICATION.md` | external/operator gates open |
| ECA external qualification | BLOCKED_EXTERNAL | none | operator/provider evidence required |

No frozen or unsuccessful neural/ecosystem experiment was deleted or overwritten.
