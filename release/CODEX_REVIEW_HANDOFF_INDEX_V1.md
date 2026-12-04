# Independent review handoff index — AEAN V1 + V1.x [2026-12-05]

This is the single entry point for independent (Codex) review. Every package is on
`devin/integration-v1` at revision `1b0da40` or earlier; hashes below are the first
16 hex chars of each file's SHA-256 at index generation. Nothing in this program is
independently verified until the reviewer says so — implementation verification only.

## How to review

The packages are ordered by dependency: closure first (it justifies what was NOT
built), then the lifecycle contract (the runtime's correctness envelope), then the
release core, then capability evidence. Each section lists the exact questions the
review must answer. Artifact hashes allow verifying the reviewed bytes match what
the implementation claims describe.

## 1. Neural research closure — review first

| artifact | sha256[:16] |
|---|---|
| docs/development/architecture_reconciliation/34_CONTRACT_VALIDATION_AND_PILOT_CONFOUND.md | inventory hash in data/handoff_inventory.json |
| docs/development/architecture_reconciliation/35_TASK1_CONFIG_AND_POWER.md | " |
| docs/development/architecture_reconciliation/36_CORRECTIONS_TO_OVERSTATEMENTS.md | " |
| docs/development/architecture_reconciliation/37_FINAL_NEURAL_PLANNING_DISPOSITION.md | " |
| docs/development/architecture_reconciliation/38_CODEX_REVIEW_PACKAGE.md | " |
| docs/development/architecture_reconciliation/39_CORRECTED_POWER_ANALYSIS.md | " |

Review questions: (1) Is the termination gate genuinely satisfied — negative best-effort
paired difference, absent margin calibration, latency cost? (2) Is suspension with
preserved artifacts the correct disposition vs deletion or continuation? (3) Are the
corrected overstatements (36) complete — any remaining superiority claims in trunk docs?

## 2. Lifecycle contract — compression fidelity

`release/w104_lifecycle_contract_disposition.md` + `audit/ucr_lifecycle_confirmation_v1_manifest.json`
+ `audit/ucr16_confirmation_results.json`

Review question: does evidencing the 16 mandatory operations inside the 12 receipted
stages constitute faithful operationalization of the original contract? The extraction
mapping is machine-auditable in the results artifact (`stage_operation_coverage`).
If literal 16-receipt granularity is required, say so — the remedy is receipt enrichment.

## 3. Release core

`release_manifest_v1.json` (revision-pinned, zero stale document hashes at generation),
`SECURITY_AND_LIMITATION_REGISTER_V1.md`, `release_criteria_matrix.md`,
`OPERATOR_HANDBOOK_V1.md`, `INSTALL_AND_STARTUP_V1.md` (clean-venv verification
[MEASURED] including the python-multipart defect the verification caught).

Review questions: are the limitation register's admissions complete? Is anything
described as verified that is only implementation-verified?

## 4. Semantic qualification

w301 contract, w302/w303 measured FAILs, `v11_provider_options_comparison.md`.

Review questions: is the deterministic-fallback operating mode acceptable for V1 given
both measured provider failures? Is the remote-inference blocker correctly placed on
the operator (expenditure + data classification)?

## 5. Generation intelligence (V1.2/V1.3) — newest surface

`release/v12_generation_evidence_and_limits.md` — includes honest limitations
(template generation ≠ language understanding; novelty unproven; priors uncalibrated)
and three specific review questions on provenance granularity, operating-mode
acceptability, and abstention boundaries.

## 6. Controlled learning gate (V1.4)

`release/v14_controlled_learning_readiness.md` + `ops/adaptation_promotion.py`.

Review question: is the fail-closed gate correctly strict — synthetic outcomes never
eligible even with measured improvement — and is the positive control genuinely
passable rather than vacuous?

## 7. Reconciliation and capability evidence

w102 register, w103 regression classification, M1 report, w4 capability disposition,
w201 workflow audit. These document zero-unreviewed-drift reconciliation and the
chain-verified vs module-tested capability map with residual gaps R1–R4 admitted.

## Evidence discipline reminder

All numbers in all packages carry `[MEASURED]`/`[REPO]`/`[EST]`/`[NOT RUN]` labels.
`[MEASURED]` means implementation-run on this box, reproducible — NOT independent.
Synthetic outcomes are labelled throughout; no real-world outcome, customer, or
revenue claim exists anywhere in this program.
