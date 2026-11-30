# Master program status

| Program | Status | Evidence |
|---|---|---|
| UCR | QUALIFIED — synthetic-local control plane only | `audit/ucr_lifecycle_qualification_results_v1.json` (20/20) |
| AST | NOT_QUALIFIED — engineering evidence substantially advanced; exit gates partially blocked | `docs/development/AST_QUALIFICATION.md`; `audit/ast_failure_injection_results_v1.json` (16/16); `audit/ast_backup_restore_v1.json` |
| ECA | BLOCKED_EXTERNAL | operator/provider/external evidence still required |
| NBI | NOT_RUN | not started |
| WMI | NOT_RUN | not started |
| CSI | NOT_RUN | not started |
| EEI | NOT_RUN | not started |

UCR qualification is narrow: bounded lifecycle control, replay, recovery and evidence separation in synthetic-local mode. AST measurements cover kernel/authority/evidence-plane controls only. Neither establishes real-world entrepreneurial intelligence, neural benefit, causal validity or external execution competence.

Requirement matrix: migrated to `00_REQUIREMENT_MATRIX_V2.json` — 1010 entries classified (579 informational, 351 binding, 43 external dependency, 18 measurable, 16 governance invariant, 3 research hypothesis). Measurable entries: 6 evidence-linked, 12 explicit open obligations. Line-item counts are classification metadata, not intelligence measurements.

Next authorized independent work: complete full regression classification; close AST test-coverage thinness. Operator-dependent: provider spend-cap decision, residual-risk acceptance, ECA evidence.
