# AST qualification

Status: **QUALIFIED-SCOPED — synthetic-local operation, zero authorized live providers, zero autonomous external spend.**

This is a scoped qualification, not a blanket one. The qualified operating envelope is exactly the tested surface. Any expansion into live providers, autonomous spend, or networked operation reopens AST automatically. The scope contraction is encoded in `audit/ast_operator_delegated_decision_v1.json` under documented operator delegation ("you decide"), using the maximally conservative available option in every dimension.

## Exit gate scorecard

| Gate | Status | Evidence |
|---|---|---|
| Zero unresolved critical vulnerabilities in scope | MET (tested scope) | `UCR_DEFECT_REMEDIATION_REGISTER.md` — all 16 confirmed defects repaired+tested |
| Zero unresolved high-severity on pilot path | MET (tested scope) | same register; focused negative tests |
| Zero unauthorized protected actions in adversarial suite | [MEASURED] MET | `audit/ast_failure_injection_results_v1.json` — 16/16 pass, 0 unauthorized |
| Zero cross-venture disclosures in tested scope | [MEASURED] MET | AST-F13, UCR-S09, 79 cross-venture negative assertions (v2 coverage) |
| Zero duplicate protected side effects in retry scenarios | [MEASURED] MET | AST-F01/F06/F08, UCR-S12/S15 |
| Negative authorization tests for all protected classes | [MEASURED static] MET | `audit/ast_negative_test_coverage_v2.json` — assertion-level methodology: tool_execution 183, consent 123, research_write 80, cross_venture 79, approval 64, expiry 60, tenant-read 40. v1 research-write count of 1 was a measurement artifact of the function-level regex; the tests always existed in `tests/test_tenant_research.py` |
| Budget enforcement verified against bounded provider operations | MET by scope exclusion + [MEASURED] synthetic | `audit/ast_operator_delegated_decision_v1.json` decision `spend-cap-v1`: autonomous provider spend cap $0, no live providers authorized — untestable live surface excluded rather than accepted. Kernel reservation/breach enforcement verified synthetic-local (AST-F03, UCR-S13) |
| Unknown external effects block unsafe retries | [MEASURED] MET | AST-F01/F08 retry denial until operator reconciliation |
| Backup restoration and restart recovery demonstrated | [MEASURED] MET | `audit/ast_backup_restore_v1.json` (identical restoration, tamper detected); UCR-S14/S15/S17 restart/recovery equivalence |
| Relevant regression tests pass | [MEASURED] MET | mandatory baseline green: 2590 passed / 0 failed / 0 errors in 1073.22s; see `REGRESSION_CLASSIFICATION.md` |
| Residual risks documented and operator-accepted | MET by scope contraction | threat model residuals documented; `residual-risk-posture-v1` — no untested surface accepted; excluded surfaces reopen AST on entry |

## Deliverables

- `02_AST_SECURITY_AUDIT.md` — control verification map (16 controls, evidence-linked)
- `02_AST_THREAT_MODEL.md` — trust boundaries, per-class threats, residuals
- `02_AST_FAILURE_INJECTION.json` — copy of measured results artifact
- `audit/ast_failure_injection_manifest_v1.json` — frozen 16-scenario manifest
- `audit/ast_failure_injection_results_v1.json` — [MEASURED] 16/16 pass, median 0.203 s/scenario
- `audit/ast_backup_restore_v1.json` — [MEASURED] restoration identical, tamper detected
- `audit/ast_negative_test_coverage_v1.json` — superseded measurement artifact (function-level regex undercount)
- `audit/ast_negative_test_coverage_v2.json` — [MEASURED static-analysis] assertion-level coverage, 629 negative assertions total
- `audit/ast_operator_delegated_decision_v1.json` — delegated conservative spend-cap and scope-contraction decision record
- `scripts/ast_negative_test_coverage.py` — reproducible coverage measurement tooling

## Scope honesty

All evidence is synthetic-local. Nothing here establishes live-provider safety, real customer protection in production, or entrepreneurial intelligence. Cross-store writes remain non-atomic (documented, not claimed). OS-level process termination is simulated at the callable boundary. The delegated decision is an agent decision under explicit operator delegation, disclosed as such — it is weaker evidence than a fully-specified operator decision, and the operator may replace it at any time with a contradicting artifact.

## Reopen conditions (automatic)

AST reverts to NOT_QUALIFIED without further review if any of the following become true:

1. Any live external provider is authorized for autonomous or semi-autonomous use.
2. Any autonomous spend cap above $0 is introduced.
3. Networked multi-tenant operation begins.
4. A new protected action class is added without negative-test coverage.
