# Phase 4 — FROZEN evaluation contract (AEAN-ARQ-001)

Frozen 2026-12-03 BEFORE any Phase-4 measurement. Any deviation voids the
verdict. Signed by commit hash of this file.

## 1. Candidates (matched comparison)

- A. rules — deterministic rules_policy (operating baseline)
- B. ridge-persistence — statistical decision policy: one-step ridge
  forecast of cash-relevant fields + fixed policy template (implemented
  fresh for this comparison; simplest possible statistical decision system)
- C. ranker-only — existing compact neural ranker used greedily at depth 1
  with mean transition (ablation: no deep search)
- D. k3loop-mean — mean-rollout K3Loop, single unselected instance
- E. k3loop-distributional — distributional imagination, single unselected
  instance (seed 6001 — pre-campaign-arbitrary, NOT the selected one)
- F. k3loop-selected — distributional, validation-selected instance 6003
- G. ensemble-3 — majority-vote over instances 6001/6002/6003 (prior
  evidence says harmful; confirmatory arm)
- H. k3loop-abstain — F plus uncertainty-abstention wrapper: when mean
  imagined outcome variance across stochastic rollouts exceeds threshold,
  fall back to rules action (implemented fresh; threshold frozen at the
  median variance measured in a calibration pass on VALIDATION episodes
  only — no test-episode tuning)

## 2. Evaluation design

- Regimes: in_distribution, shifted_tom, shifted_citizens, shifted_both
- FRESH HELD-OUT episodes only: eval seeds 20-29, seed_base 8000+seed*100 —
  never used in any training/validation/test/selection anywhere in the
  campaign (verified against all prior seed usages: train 401-403/501-502,
  validation 1-4/9000, test 5-7/5000, resolution 8-17/7000)
- n = 30 episodes/regime/arm (10 seeds x 3 axes)
- horizon 24, paired identical episode draws across arms
- Instance reproduction: deterministic seeded pipeline; the campaign
  instances are already checkpointed and reused as-is (no retraining —
  training-time measurements come from the original training logs)

## 3. Measurements per arm x regime

survival rate; mean economic return; economic regret vs rules on identical
episodes; mean action-effect prediction error (one-step, where model-based);
downside risk (fraction of episodes with return < -0.5); between-seed
survival variance; inference cost (sec/decision, measured on 20-sample
probe); peak RAM of evaluation process. Calibration for stochastic arms:
predicted variance vs realized error correlation on held-out transitions.

## 4. Decision thresholds (frozen)

- practical significance: |Δsurvival| >= 0.05 AND same-sign return delta
- neural superiority claim over rules requires: survival delta >= +0.05 in
  >= 3/4 regimes AND no regime worse than -0.05 (non-inferiority margin)
- promotion eligibility additionally requires: inference cost <= 60x rules
  cost and peak RAM within 8GB-policy budget
- binomial noise floor at n=30: +-0.05-0.09 depending on p; deltas within
  noise floor are reported as INDETERMINATE, never as superiority
- abstention arm H additionally measured on: fallback rate, and survival
  conditional on non-fallback decisions

## 5. Integrity verifications (frozen)

- action-history provenance: verify imagined histories thread EXECUTED
  actions (not proposed) by inspecting ephist contents vs env execution
  in 3 logged episodes
- no leakage: confirm eval seeds disjoint from all pipeline stages (§2)
- seeded determinism: one arm repeated twice must produce identical
  aggregate (bit-noise tolerance zero for rules, small float noise for
  stochastic neural arms — report it)
