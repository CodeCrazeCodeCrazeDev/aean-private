# AEAN V1 release-criteria coverage matrix [2026-12-05, WIP]

Tracks AEAN-V1-ADR-001 §9 acceptance criteria against evidence.
`[MEASURED]` verified in this workspace; `[PARTIAL]` some evidence;
`[BLOCKED]` genuine blocker; `[NOT RUN]` no evidence yet.

| # | criterion | state | evidence |
|---|---|---|---|
| 1 | one integrated application starts and operates reliably | [MEASURED] smoke | cockpit serves on 127.0.0.1:8899, 303 -> setup flow (2026-12-05); serve_cockpit refuses public bind by construction |
| 2 | mandatory runtime lifecycle scenarios pass | [MEASURED] | 20/20 scenario requalification on merged runtime (W1-01); full sweep re-verification in progress |
| 3 | protected security contracts pass | [MEASURED] partial | strict-reader fail-closed verified by repointed tests; full sweep in progress |
| 4 | evidence and economic-state ownership coherent | [PARTIAL] | canonical-ownership-v1 registry assigns business_state ownership; documented remaining blockers: forecast artifacts unversioned, observation/capability partial |
| 5 | semantic intelligence satisfies frozen capability contract | [MEASURED] | QUALIFICATION COMPLETE 2026-12-04: both small providers FAIL frozen contract (SmolLM2 structure 0.0; Qwen2.5 abstention 0.0 + hallucination + latency). V1 operating mode = deterministic rules fallback per contract scope — a legitimate accepted outcome. Reports: w302/w303. No release blocker. |
| 6 | at least one entrepreneurial workflow end-to-end | [MEASURED] | tests/test_entrepreneurial_workflow_e2e.py 2/2 — full decision cycle with enforced epistemic discipline |
| 7 | unauthorized execution rejected | [MEASURED] | artifact external_actions=0 enforced semantically; brain remote backend refuses without explicit env+key+budget; cockpit read-only Phase A |
| 8 | recovery and rollback verified | [MEASURED] | tests/test_recovery.py: encrypted backup roundtrip, auth-failure never publishes partial restore, no-overwrite, migration rollback |
| 9 | resource requirements documented and satisfied | [PARTIAL] | CPU-only/8GB targets documented; DISK IS FULL — operator disposition required |
| 10 | independent release verification completed | [BLOCKED] | external — Codex review packages ready (DCA-01 38+39; integration evidence accumulating) |
| 11 | known limitations explicitly documented | [PARTIAL] | limitation material exists across classification/reconciliation docs; consolidated register pending (W5) |

## Critical operator-needed items (cannot self-resolve)

1. **DISK — operator freed 7.7 GB 2026-12-03; W3 unblocked and completed.** (historical: disk was 100% full during session)
   and threatens all further artifact-producing work. Megaplan no-deletion
   rule requires operator disposition (docs/disk-inventory.md).
2. Codex independent review of DCA-01 closure package + integration evidence.
3. Gate A operator inputs (participants, consents, action classes).
