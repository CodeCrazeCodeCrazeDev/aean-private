# Codex independent-review package [2026-12-04] — Task 8
Branch: devin/pinned-candidate-v1. Everything below is committed.

## Artifact identities
- Checkpoint export: audit/ens_core_6003_export_v1.pt
  (weights_only=True load verified; binary committed for direct access)
  manifest: audit/ens_core_6003_export_v1.manifest.json
  Original data/ens_core_6003.pt verified locally: 7,025,722 bytes,
  sha256 4691373ac7a849cc92280bb0c1741345f7b81c58f4aec121e64a8d7a482c0457
- Independent audit artifacts: docs/development/genesis/scla01_independent/
  (extracted verbatim from ae14c0d0d5e49bb261e500f955702d9d1f7128ce)

## Reproduction commands
python -m pytest tests/test_planner_correctness_dca01.py tests/test_unified_core.py -q   # 13/13
python scripts/dca01_margin_calibration.py   # counterfactual collection (~15min CPU)
python scripts/dca01_margin_analysis.py      # calibration/gate analysis
python docs/development/genesis/scla01_independent/reproduce.py  # audit replay vs HEAD

## Documents in review order
1. 32_DCA01_FROZEN_PROTOCOL.md + 32b_PROTOCOL_ADDENDUM_v1_1.md — frozen contract + amendment
2. 33_INDEPENDENT_CLOSURE_REGISTER.md — findings, reclassified
   CLOSED_IMPLEMENTATION_VERIFIED (independence requires YOUR reproduction)
3. 34_CONTRACT_VALIDATION_AND_PILOT_CONFOUND.md — pilot confound; deferral reality
4. 36_CORRECTIONS_TO_OVERSTATEMENTS.md — C1-C4 interpretive corrections
5. 37_FINAL_NEURAL_PLANNING_DISPOSITION.md — margin calibration + SUSPEND verdict
6. 35_TASK1_CONFIG_AND_POWER.md — versioned config, variability, power analysis

## Data manifests
- data/dca01_margin_calibration.json — 46 states, full predictor receipts, paired outcomes
- data/dca01_margin_analysis.json — correlations, gate comparisons, calibrated threshold
- data/dca01_variability.json — env sd 3.55; planner variance zero under fallback
- data/dca01_contract_validation.json / dca01_budget_scan.json / dca01_margin_scan.json
  (NOTE: these three are gitignored artifacts — raw JSONs available on request or
  regenerable via scripts; consider this a provenance gap to close if review needs them)

## Specific review questions
1. Do you reproduce the eligibility/deferral/ordering behavior from the
   pinned revision (zero committed unvisited/invalid/deferred payloads)?
2. Is the counterfactual pairing methodology (RNG-state snapshot restore,
   rules continuation, horizon 15) valid for the calibration question?
3. Is the suspension verdict justified given noise-centered mean delta,
   or should a powered unconditional-acceptance confirmation still run?
   (Our position: no selective mechanism exists; unconditional has harmful
   tail 0.11-0.17; confirmation is unjustifiable within resource budget.)
4. Is the visit-margin criterion worth preserving at all (addendum item 5)?
5. Protocol amendment question (Task 7): should any future confirmation use
   utility superiority + protected survival NI instead of survival superiority?
   (Moot unless resurrection conditions are met.)
