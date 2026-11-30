# AST security audit — control verification map

Evidence labels: `[MEASURED]` artifact-backed in this branch; `[REPO]` verified by reading code; `OPEN` no qualified evidence.

## Control verification matrix (program section 2.2)

| Control | Status | Evidence |
|---|---|---|
| Authentication (operator vs agent identity) | [MEASURED] | `tests/test_approvals.py::test_only_operator_decides`; kernel grants operator-only |
| Tenant isolation | [MEASURED] | `tests/test_tenant_access.py` (10+ denial tests); AST-F13; UCR-S09 |
| Venture ownership | [MEASURED] | cross-venture negative tests (20 statically counted, `audit/ast_negative_test_coverage_v1.json`) |
| Action-specific authorization | [MEASURED] | AST-F05 invalid authorization; kernel `require` per action class |
| Permission expiry | [MEASURED] | AST-F10; 23 expiry negative tests statically counted |
| Revocation | [MEASURED] | kernel completion-after-revocation flagging tests in evidence-chain suite |
| Consent withdrawal | [MEASURED] | 33 consent negative tests statically counted; kernel rechecks consent at execution |
| Exact-payload approval binding | [MEASURED] | `test_approvals.py::test_payload_tamper_detected`; approval payload hash chain |
| Budget enforcement | [MEASURED] synthetic / OPEN for live providers | AST-F03 concurrent reservation; kernel reservation-before-effect; live provider caps are external |
| Evidence validity | [MEASURED] | AST-F04 corrupted evidence detection; AST-F11 stale/expired binding denial |
| Dependency enforcement | [MEASURED] | AST-F09 cancelled-task cascade denial |
| Trusted tool registration | [MEASURED] | AST-F15 unregistered/swapped callable denial |
| Execution receipts | [MEASURED] | receipt lifecycle in all AST-F execution scenarios |
| Idempotency | [MEASURED] | AST-F06 duplicate requests; UCR-S12/S15 |
| Unknown-effect reconciliation | [MEASURED] | AST-F01/F08 retry blocked until operator reconciliation |
| Audit-log integrity | [MEASURED] | AST-F02 chain validity under contention; tamper detection in `ast_backup_restore_v1.json` |
| External actions cannot bypass kernel | [REPO] | `TrustedToolRegistry.execute` routes through `Operator.execute_tool` only; no other invocation path in ops/ |

## Audit-finding classification (program section 2.1)

All 18 investigated findings were classified in the prior review. The 16 confirmed critical defects are repaired and tested — see `UCR_DEFECT_REMEDIATION_REGISTER.md`. No finding remains CONFIRMED-but-unrepaired in the reviewed scope. Residual partially-confirmed items: cross-store atomicity (explicitly not claimed), live-provider spend bounds (external dependency).

## Scope honesty

This audit covers the kernel/authority/evidence plane in synthetic-local mode. It does not cover live provider behavior, OS-level process isolation, network attackers, or malicious operator scenarios.
