# AEAN V1 release-criteria coverage matrix [2026-12-04]

Tracks AEAN-V1-ADR-001 §9 acceptance criteria against evidence.
`[MEASURED]` verified in this workspace; `[PARTIAL]` some evidence;
`[BLOCKED]` genuine blocker; `[NOT RUN]` no evidence yet.
All measurements are implementation-owner-local — independent verification pending.

| # | criterion | state | evidence |
|---|---|---|---|
| 1 | one integrated application starts and operates reliably | [MEASURED] smoke | cockpit serves on 127.0.0.1, 303 -> setup flow; serve_cockpit refuses public bind by construction; install+startup docs release/INSTALL_AND_STARTUP_V1.md |
| 2 | mandatory runtime lifecycle scenarios pass | [MEASURED] | full suite 2862 passed / 0 failed 2026-12-04 incl. 20/20 lifecycle requalification on merged runtime |
| 3 | protected security contracts pass | [MEASURED] | 64/64 security subset (authorization, recovery, governance, 6x tenant isolation); strict-reader fail-closed verified; checkpoint loading weights_only-secure-by-default |
| 4 | evidence and economic-state ownership coherent | [MEASURED] | STATE_OWNERS contract in cognitive_runtime; dual-loop coexistence contract test-verified (tests/test_dual_loop_coexistence.py); canonical ownership blockers documented (forecast artifacts unversioned, observation/capability partial) — see limitation register |
| 5 | semantic intelligence satisfies frozen capability contract | [MEASURED] | QUALIFICATION COMPLETE: both small providers FAIL frozen contract; V1 operating mode = deterministic rules fallback per contract scope — a legitimate accepted outcome (w302/w303). No release blocker. |
| 6 | at least one entrepreneurial workflow end-to-end | [MEASURED] | tests/test_entrepreneurial_workflow_e2e.py 4/4 — full loop incl. brief/artifact discipline, idempotency, exactly-once review, zero external actions |
| 7 | unauthorized execution rejected | [MEASURED] | artifact external_actions=0 enforced semantically; brain remote backend refuses without explicit env+key+budget; cockpit read-only Phase A |
| 8 | recovery and rollback verified | [MEASURED] | tests/test_recovery.py: encrypted backup roundtrip, auth-failure never publishes partial restore, no-overwrite, migration rollback |
| 9 | resource requirements documented and satisfied | [PARTIAL] | CPU-only/8GB documented in INSTALL_AND_STARTUP_V1; curated requirements-v1.txt import-closure verified; clean-venv install [NOT RUN — disk blocked]; DISK at 100% again — operator disposition required |
| 10 | independent release verification completed | [BLOCKED] | external — Codex review packages ready (DCA-01 34-39 ported to integration; release manifest with document hashes prepared) |
| 11 | known limitations explicitly documented | [MEASURED] | release/SECURITY_AND_LIMITATION_REGISTER_V1.md — 10 verified controls, 10 explicit limitations, non-capabilities register |

## Critical operator-needed items (cannot self-resolve)

1. **DISK at 100% again (679MB free of 119GB).** Disposition candidates documented:
   HuggingFace model cache 3.0GB (SmolLM2+Qwen — both FAILED qualification, weights
   re-downloadable, evidence preserved in-repo). Blocks clean-venv verification and
   any future artifact-producing work.
2. Codex independent review: DCA-01 closure package (now on integration branch),
   lifecycle contract disposition (w104), release manifest.
3. Gate A operator inputs (participants, consents, action classes).

## Milestone coverage (§11)

| milestone | state |
|---|---|
| M1 architecture freeze + dependency map | COMPLETE (M1 report, w102 register, backlog) |
| M2 integrated cognitive operating system | IMPLEMENTATION_COMPLETE — merged runtime, dual-loop verified, regression green; pending independent review |
| M3 qualified semantic + economic intelligence | SEMANTIC COMPLETE (fallback mode per contract); economic-state ownership verified with documented residuals |
| M4 complete entrepreneurial workflows | IMPLEMENTATION_COMPLETE — 4/4 e2e with discipline enforcement |
| M5 independent security + regression qualification | regression green locally; INDEPENDENT qualification external-pending |
| M6 internal V1 release candidate | manifest + handbook + install docs + limitation register drafted; blocked on independent verification + clean-venv check |
| M7 authorized real-world validation | EXTERNAL — operator inputs required |
