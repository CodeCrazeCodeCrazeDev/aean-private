# AEAN vNext architecture canonical index

Status: **index established 2026-11-29**; reconciliation only, no qualification or migration decision.

This directory is the canonical vNext entry point. It does not duplicate mature architecture documents. Where an equivalent document already exists, the existing document remains the detailed source and this index records its role. Numbers and claims carry `[MEASURED]`, `[REPO]`, `[USER]`, `[EST]` or `[NOT RUN]` labels.

## Current baseline

| Artifact | Role | Status |
|---|---|---|
| `00_REPOSITORY_BASELINE.md` | branch, evidence, ownership, security, qualification and migration baseline | **created** `[REPO]` |
| `00_REPOSITORY_BASELINE.json` | machine-readable verification/qualification receipt for the baseline | **created** `[REPO]` |

## Required artifact map

| Required vNext artifact | Current canonical/reused source | Status at baseline |
|---|---|---|
| `00_REPOSITORY_BASELINE.md` | this directory | created `[REPO]` |
| `01_ARCHITECTURE_AS_BUILT.md` | `docs/89_FULL_SYSTEM_ARCHITECTURE_V1.md`, `docs/38_COGNITIVE_ARCHITECTURE_AS_BUILT_V1.md` | existing, needs vNext index/reconciliation `[REPO]` |
| `02_TARGET_ARCHITECTURE.md` | user vNext directive + `docs/89_FULL_SYSTEM_ARCHITECTURE_V1.md` target overlays | not yet written `[NOT RUN]` |
| `03_COMPONENT_INVENTORY.md` | `audit/operational_inventory_v1.json`, baseline §8 | existing but stale/incomplete for Decision Spine `[MEASURED]` |
| `04_COMPONENT_RESPONSIBILITIES.md` | baseline §8 + `docs/90_CANONICAL_OWNERSHIP_V1.md` | partial `[REPO]` |
| `05_NEURAL_BACKBONE_ARCHITECTURE.md` | `docs/KIMI_K3_BACKBONE.md`, `docs/LOOP_TRANSFORMER.md`, `docs/CHECKPOINT_INVENTORY.md`, `docs/87_AEAN_MODEL_V1_SPEC.md` | existing experimental inventory, no production qualification `[REPO]` |
| `06_UNIFIED_ECONOMIC_STATE.md` | `docs/90_CANONICAL_OWNERSHIP_V1.md`, store consistency/bridge docs | target contract not implemented `[NOT RUN]` |
| `07_MEMORY_ARCHITECTURE.md` | `docs/LEARNING.md`, memory/x1 experiments, `aean/memory.py`, `ops/memory.py` | fragmented; unified architecture not written `[NOT RUN]` |
| `08_HYBRID_WORLD_MODEL.md` | `docs/80_ECON_WM_BASELINE_V1.md`, `docs/66_WORLD_REPRESENTATION_V1.md`, canonical verdict material | baseline exists; hybrid target unqualified `[REPO]` |
| `09_COGNITIVE_CONTROLLER.md` | `ops/decision_spine.py`, `docs/65_DECISION_ENVELOPE_V1.md`, UCR qualification material | integration seam exists; controller not qualified `[REPO]` |
| `10_SELF_MODEL.md` | `ops/selfmodel.py`, capability-register docs | partial; measured calibration absent `[REPO]` |
| `11_INTELLIGENCE_ROUTER.md` | `aean/hf_route.py`, capability/provider registry experiments | not qualified; deterministic routing baseline required `[NOT RUN]` |
| `12_GOVERNANCE_BOUNDARIES.md` | `docs/51_SECURITY_GOVERNANCE_COMPLIANCE_V1.md`, kernel/approval source | existing partial; production security unqualified `[REPO]` |
| `13_EXECUTION_AND_OUTCOMES.md` | outcome-order lifecycle docs, `scripts/outcome_loop.py`, venture metric close workflows | partial; full trace incomplete `[REPO]` |
| `14_LEARNING_ARCHITECTURE.md` | `docs/LEARNING.md`, `docs/82_AEAN_LEARN_SPEC_V1.md` | existing design; multi-timescale qualification absent `[REPO]` |
| `15_FIVE_LOOP_ARCHITECTURE.md` | baseline §5/§7 plus loop/outcome/self-improvement sources | target mapping not yet written `[NOT RUN]` |
| `16_SELF_IMPROVEMENT.md` | `docs/49_CONTINUOUS_IMPROVEMENT_FRAMEWORK_V1.md`, `docs/85_SELF_DEVELOPMENT_V1.md`, `ops/self_improve.py` | partial; repeated qualified improvement absent `[REPO]` |
| `17_ENTREPRENEURIAL_INTELLIGENCE.md` | `docs/37_ENTREPRENEURIAL_INTELLIGENCE_SPEC_V1.md`, `docs/75_AEAN_ENTREPRENEURIAL_INTELLIGENCE_SYSTEM_V1.md`, capability docs | existing; real-world qualification absent `[REPO]` |
| `18_ECOSYSTEM_INTELLIGENCE.md` | `docs/88_ECOSYSTEM_ARCHITECT_V1.md`, origin/master eco-supply material | simulated/experimental only `[MEASURED]` |
| `19_RUNTIME_CALL_GRAPH.md` | operational inventory + architecture registry | needs regenerated dependency/call graph `[NOT RUN]` |
| `20_MIGRATION_PLAN.md` | baseline §14 | initial plan only `[REPO]` |
| `21_MEASUREMENT_REGISTRY.md` | evaluation docs, audit contracts, architecture registry | needs consolidated machine-readable registry `[NOT RUN]` |
| `22_EXPERIMENT_RESULTS.md` | canonical verdict, checkpoint inventory, evaluation directories | distributed; needs index `[REPO]` |
| `23_SECURITY_AND_FAILURE_REGISTER.md` | UCR qualification docs, security governance docs | partial; needs consolidated register `[REPO]` |
| `24_QUALIFICATION_STATUS.md` | `docs/PLAN_STATUS.md`, program-status output, work-package records | distributed; needs vNext rollup `[REPO]` |
| `25_EXTERNAL_ADVISOR_HANDOFF.md` | baseline §15 | initial handoff only `[REPO]` |

## Interpretation rules

1. Existing detailed documents remain canonical until a vNext document explicitly supersedes them.
2. No target-architecture diagram may be represented as as-built architecture.
3. Operational inventory classifications are component-local and stale where identified; they do not prove system-level qualification.
4. Simulated economic outcomes are experimental evidence only and must not enter real venture evidence counts.
5. New documents should be created only when the mapped sources cannot carry the required contract without duplication or ambiguity.
