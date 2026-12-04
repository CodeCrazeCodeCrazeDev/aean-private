# AEAN V1 release-criteria coverage matrix [2026-12-04]

Tracks AEAN-V1-ADR-001 §9 acceptance criteria against evidence.
`[MEASURED]` verified in this workspace; `[PARTIAL]` some evidence;
`[BLOCKED]` genuine blocker; `[NOT RUN]` no evidence yet.
All measurements are implementation-owner-local — independent verification pending.

| # | criterion | state | evidence |
|---|---|---|---|
| 1 | one integrated application starts and operates reliably | [MEASURED] | cockpit serves HTTP 200 on 127.0.0.1 in clean venv; refuses public bind by construction; startup+install docs verified against physical clean install 2026-12-05 |
| 2 | mandatory runtime lifecycle scenarios pass | [MEASURED] | full suite 2862 passed / 0 failed 2026-12-04 incl. 20/20 lifecycle requalification on merged runtime |
| 3 | protected security contracts pass | [MEASURED] | 64/64 security subset (authorization, recovery, governance, 6x tenant isolation); strict-reader fail-closed verified; checkpoint loading weights_only-secure-by-default |
| 4 | evidence and economic-state ownership coherent | [MEASURED] | STATE_OWNERS contract in cognitive_runtime; dual-loop coexistence contract test-verified (tests/test_dual_loop_coexistence.py); canonical ownership blockers documented (forecast artifacts unversioned, observation/capability partial) — see limitation register |
| 5 | semantic intelligence satisfies frozen capability contract | [MEASURED] | QUALIFICATION COMPLETE: both small providers FAIL frozen contract; V1 operating mode = deterministic rules fallback per contract scope — a legitimate accepted outcome (w302/w303). No release blocker. |
| 6 | at least one entrepreneurial workflow end-to-end | [MEASURED] | tests/test_entrepreneurial_workflow_e2e.py 4/4 — full loop incl. brief/artifact discipline, idempotency, exactly-once review, zero external actions |
| 7 | unauthorized execution rejected | [MEASURED] | artifact external_actions=0 enforced semantically; brain remote backend refuses without explicit env+key+budget; cockpit read-only Phase A |
| 8 | recovery and rollback verified | [MEASURED] | tests/test_recovery.py: encrypted backup roundtrip, auth-failure never publishes partial restore, no-overwrite, migration rollback |
| 9 | resource requirements documented and satisfied | [MEASURED] | clean-venv install verification PASS 2026-12-05: fresh py3.11.15 venv, 13 pins zero-conflict (python-multipart defect found+fixed), import chain + lifecycle + cockpit verified; CPU-only confirmed |
| 10 | independent release verification completed | [BLOCKED] | external — Codex review packages ready (DCA-01 34-39 ported to integration; release manifest with document hashes prepared) |
| 11 | known limitations explicitly documented | [MEASURED] | release/SECURITY_AND_LIMITATION_REGISTER_V1.md — 10 verified controls, 10 explicit limitations, non-capabilities register |

## Critical operator-needed items (cannot self-resolve) [updated 2026-12-05]

1. ~~DISK~~ — RESOLVED: operator freed the drive (8.4GB+ free); clean-venv verification
   completed. Failed-qualification HF model cache (~3GB) remains a free disposition candidate.
2. Codex independent review: single entry point now at
   release/CODEX_REVIEW_HANDOFF_INDEX_V1.md — 22 artifacts, 7 groups, per-section questions.
3. Remote semantic provider authorization (V1.1): expenditure + data classification
   decision — release/v11_provider_options_comparison.md; ≈$0.012/qualification run.
4. Gate A operator inputs (participants, consents, action classes).

## V1.x acceleration coverage (2026-12-05)

| item | state | evidence |
|---|---|---|
| V1.1 semantic provider qualification path | READY-BLOCKED-AUTH | brainclient battery path verified end-to-end; remote economics ≈$0.012/run; operator authorization is the only blocker |
| V1.2 objective-to-decision generation | [MEASURED] implementation | 12/12 pipeline tests; runtime generation with replay equivalence; frozen 20/20 requalified; honest limits documented (v12_generation_evidence_and_limits.md) |
| V1.3 operator-surface workflow | [MEASURED] implementation | 2/2 CLI workflow tests; generation provenance in hash-chained ledger; falsifiability discipline enforced |
| V1.4 controlled learning | GATE READY / LEARNING BLOCKED | adaptation promotion gate 8/8 incl. positive control; zero genuine outcomes exist — learning cannot start without Gate-A evidence |
| V2 Gate A preparation | [BLOCKED] external | software-complete; all remaining blockers are operator facts/consent/review |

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
