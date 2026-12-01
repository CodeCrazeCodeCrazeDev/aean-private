# Master program status

| Program | Status | Evidence |
|---|---|---|
| UCR | QUALIFIED â€” synthetic-local control plane only | `audit/ucr_lifecycle_qualification_results_v1.json` (20/20) |
| AST | QUALIFIED-SCOPED â€” synthetic-local, zero live providers, zero autonomous spend; reopens on scope expansion | `docs/development/AST_QUALIFICATION.md`; `audit/ast_failure_injection_results_v1.json` (16/16); `audit/ast_backup_restore_v1.json`; `audit/ast_operator_delegated_decision_v1.json` |
| ECA | BLOCKED_EXTERNAL | protocol+consent+schemas prepared in ECA_PROTOCOL.md; evidence machinery implemented+tested in `ops/eca.py` (18/18 tests) â€” operator activation needs zero further code; execution gates open â€” operator must supply action class, participants, per-action approvals|
| NBI | QUALIFIED — negative result for operational promotion; all routes classified, research-provider config reproducible | `docs/development/NBI_QUALIFICATION.md`; `data/nbi_inventory_v1.json` (3 ckpts clean, WM 2.15M params 327ms vs ranker 105k 15ms) |
| WMI | PARTIALLY_QUALIFIED — synthetic-local exit-gate measurements met; A4/A7 diagnostic arms NOT_RUN, real-world calibration BLOCKED | `docs/development/WMI_QUALIFICATION.md` |
| CSI | PARTIALLY_QUALIFIED — lifecycle machinery verified, 1 measured improvement cycle (B1+B3); gate needs 3 | `docs/development/CSI_QUALIFICATION.md` |
| EEI | BLOCKED — descoped pending ECA upstream; negative supply-network result preserved | `docs/development/EEI_QUALIFICATION.md` |

UCR qualification is narrow: bounded lifecycle control, replay, recovery and evidence separation in synthetic-local mode. AST measurements cover kernel/authority/evidence-plane controls only. Neither establishes real-world entrepreneurial intelligence, neural benefit, causal validity or external execution competence.

Requirement matrix: migrated to `00_REQUIREMENT_MATRIX_V2.json` â€” 1010 entries classified (579 informational, 351 binding, 43 external dependency, 18 measurable, 16 governance invariant, 3 research hypothesis). Measurable entries: 6 evidence-linked, 12 explicit open obligations. Line-item counts are classification metadata, not intelligence measurements.

AST scoped qualification [MEASURED]: all exit gates met within tested envelope after operator-delegated conservative decision ($0 autonomous spend cap, scope contraction not risk acceptance â€” audit/ast_operator_delegated_decision_v1.json). Research-write coverage thinness resolved as measurement artifact: v2 assertion-level coverage shows 80 negative assertions (was mis-counted as 1).

ECA preparation complete: docs/development/ECA_PROTOCOL.md â€” prerequisite gates, consent framework with disclosure template and record schema, preregistered prediction/receipt/outcome evidence schemas, qualification criteria. Execution remains BLOCKED_EXTERNAL on operator inputs.

Regression classification: COMPLETE [MEASURED] â€” first full baseline (2634 passed / 40 failed / 4 errors) classified by root cause; zero implementation defects found; mandatory baseline verified green (2590 passed / 0 failed / 0 errors / 88 documented unavailable-optional deselections) after deterministic typed-S1 fixture regeneration. See REGRESSION_CLASSIFICATION.md.

Fixture regeneration: COMPLETE where possible [MEASURED] â€” stage0 trained (batched-SFT parity VERIFIED 2/2), EDGAR fetched (validation PASS), bakeoff fixture placed with disclosure (forgetting suite 5/5). Nanbeige: documented SKIP decision (regenerable caches ~505 MB << 4 GB needed; freeing disk would require destructive deletion outside delegated authority; low evidence value for a measured-deprioritized backbone line). Research dossiers non-deterministic (1 test). Gate-A chain: confirmed authored research content, not generatable â€” operator must recover or re-author through the consent-gated pilot process. See REGRESSION_CLASSIFICATION.md and audit/delegated_decisions_self_audit_v1.json.

IBR-1 bottleneck investigation: COMPLETE [MEASURED] â€” docs/research/intelligence_bottlenecks/ artifacts 00-10. Primary finding: integration zero-multiplier (B1) dominates; citizen-regime value-estimation collapse (0.876 oracle gap) is the largest measured decision defect; neural capacity/data/forecasting measured non-bottlenecks. Remediation design frozen in 09; implementation is a separate gated work package.

IBR-1 B1+B3 remediation: COMPLETE [MEASURED synthetic-local] â€” decision-time validated-outcome channel implemented, frozen-confirmed 13/13, zero regression on re-qualified UCR suite 20/20. Results: docs/research/intelligence_bottlenecks/11_B1B3_REMEDIATION_RESULTS.md. The channel has never adjusted a real decision: no validated real-venture outcome history exists. Further independent improvement is now evidence-bound, not machinery-bound.

Next authorized independent work: WMI/CSI/EEI programs and the R001-R100 traceability refresh under the 2026-11-30 master directive. Operator-dependent: ECA execution inputs (action class selection, consenting participants, per-action approvals, legal/privacy review), Gate-A generation pipeline, Nanbeige disk space decision.


## EECLA + GENESIS-II additions (2026-12-01, commits through ae83f3e)

- **EECLA Phases 0-7**: limitation reproduced (no outcome->training link);
  experience contract, attribution classes, time-safe dataset manifests,
  provider registry (certificate-gated swap path) all implemented+tested.
  Corrected eval RETRACTED the exploratory E-arm promotion: no neural arm
  beats zero-predictor on episode-level holdout. Zero qualified positive
  learning cycles.
- **Neural promotion gate**: frozen protocol + fail-closed evaluator;
  preregistered 2-seed 4-table bakeoff RUNNING (seed1 citizens pending).
- **GENESIS-II**: 100 findings reconciled; state A/B/C separation,
  L0-L6 learning levels, residual world-model contract implemented+tested;
  EX-05 measured negative (residual 0.236 vs persistence 0.177).
- Neural evidence summary now: 4 independent negative measurements
  (NBI, corrected A-E, citizen-conditional, EX-05). Statistical
  baselines remain the operating intelligence.
