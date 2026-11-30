# AST qualification

Status: **NOT_QUALIFIED — engineering evidence substantially advanced; exit gates partially blocked.**

This is not a failure verdict: it is the current measured position. AST may not be declared qualified until every exit gate below is met.

## Exit gate scorecard

| Gate | Status | Evidence |
|---|---|---|
| Zero unresolved critical vulnerabilities in scope | MET (tested scope) | `UCR_DEFECT_REMEDIATION_REGISTER.md` — all 16 confirmed defects repaired+tested |
| Zero unresolved high-severity on pilot path | MET (tested scope) | same register; focused negative tests |
| Zero unauthorized protected actions in adversarial suite | [MEASURED] MET | `audit/ast_failure_injection_results_v1.json` — 16/16 pass, 0 unauthorized |
| Zero cross-venture disclosures in tested scope | [MEASURED] MET | AST-F13, UCR-S09, 20 static negative tests |
| Zero duplicate protected side effects in retry scenarios | [MEASURED] MET | AST-F01/F06/F08, UCR-S12/S15 |
| Negative authorization tests for all protected classes | PARTIAL | `audit/ast_negative_test_coverage_v1.json` — tool_execution 32, consent 33, cross-venture 20, expiry 23, approval 14, tenant-read 7, research-write 1 (static conservative count; research-write coverage thin) |
| Budget enforcement verified against bounded provider operations | BLOCKED_EXTERNAL | kernel reservation enforcement [MEASURED] synthetic; live-provider cost caps are provider-dependent and cannot be verified without operator-selected providers |
| Unknown external effects block unsafe retries | [MEASURED] MET | AST-F01/F08 retry denial until operator reconciliation |
| Backup restoration and restart recovery demonstrated | [MEASURED] MET | `audit/ast_backup_restore_v1.json` (identical restoration, tamper detected); UCR-S14/S15/S17 restart/recovery equivalence |
| Relevant regression tests pass | PENDING | full repository suite in progress; affected UCR/operator surface previously 304/304 |
| Residual risks documented and operator-accepted | PARTIAL | `02_AST_THREAT_MODEL.md` documents residuals; operator acceptance is external |

## Deliverables

- `02_AST_SECURITY_AUDIT.md` — control verification map (16 controls, evidence-linked)
- `02_AST_THREAT_MODEL.md` — trust boundaries, per-class threats, residuals
- `02_AST_FAILURE_INJECTION.json` — copy of measured results artifact
- `audit/ast_failure_injection_manifest_v1.json` — frozen 16-scenario manifest
- `audit/ast_failure_injection_results_v1.json` — [MEASURED] 16/16 pass, median 0.203 s/scenario
- `audit/ast_backup_restore_v1.json` — [MEASURED] restoration identical, tamper detected
- `audit/ast_negative_test_coverage_v1.json` — [MEASURED static-analysis] coverage counts

## Scope honesty

All evidence is synthetic-local. Nothing here establishes live-provider safety, real customer protection in production, or entrepreneurial intelligence. Cross-store writes remain non-atomic (documented, not claimed). OS-level process termination is simulated at the callable boundary.

## Remaining work for qualification

1. Complete and classify the full regression run.
2. Close research-write negative-test thinness or document why existing coverage suffices.
3. Operator decision: select providers with hard spend caps or accept the documented residual.
4. Operator review and acceptance of residual risks in the threat model.
