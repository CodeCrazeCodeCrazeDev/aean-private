# NS01-NS15 numerical integrity audit + SCLA-01 frozen protocol [2026-12-04]

## Finding classification (implementation at this commit)

| finding | status | disposition |
|---|---|---|
| NS01 finite loss != finite grads | CONFIRMED | separate grad-norm check per step |
| NS02 clipping must reject nonfinite norms | CONFIRMED-FIXED | gn isfinite check, step rejected |
| NS03 validate params after updates | CONFIRMED-FIXED | per-step validation + mid-training abort |
| NS04 optimizer state/buffers | PARTIAL | fresh AdamW per call (no persistent state to corrupt); buffers not yet validated - OPEN |
| NS05 isolation/recoverability | CONFIRMED-FIXED-by-design | training raises -> candidate discarded; reference immutable (never mutated in-place in SCLA design) |
| NS06 reject zero-successful-step runs | CONFIRMED-FIXED | RuntimeError when steps_ok==0 |
| NS07 input/target/weight validation | CONFIRMED-FIXED | pre-training isfinite gate, both routes |
| NS08 inference-side logvar consequences | PARTIAL | loss-side clamp only; sampled_imagination uses raw exp(0.5 logvar) - inference clamp NOT applied to preserve trained-checkpoint semantics; recorded as accepted residual risk with monitoring |
| NS09 skipped batches/reasons/coverage | PARTIAL | counts recorded (last_train_skipped_nonfinite/steps_ok); per-reason breakdown OPEN |
| NS10 unrolled route audit | CONFIRMED-FIXED | same guards applied to train_pairs_unrolled |
| NS11 RNG encapsulation | OPEN | seed param not yet implemented - training remains unseeded; REQUIRED before confirmation, listed as protocol prerequisite |
| NS12 variance-clamp saturation | OPEN | measurement pending - stress battery item |
| NS13 failure-rate beyond 5 trials | OPEN | stress battery required; 5/5 finite + 1/1 pre-fix NaN documented |
| NS14 validate inference/planner outputs | OPEN | contract item: post-training held-out inference validation required before any eval |
| NS15 common integrity contract | PARTIAL | this audit is the contract draft; formalization pending Codex review |

## SCLA-01 FROZEN PROTOCOL v1 (frozen before any confirmation measurement)

Prerequisites (hard gates, all must pass before any arm trains):
P1 seeded training implemented (NS11) with seed recorded per run
P2 candidate isolation: training on deepcopy only; reference immutable
P3 stress battery executed with failure-rate estimates (NS12/NS13)
P4 post-training validation chain: finite params + held-out inference
   outputs finite + intended-params-changed + frozen-unchanged
P5 eval noise floor measured: repeated FROZEN eval (n>=3 repetitions,
   paired envs) BEFORE cross-arm comparison; minimum practical effect
   and power analysis derived from measured variance, not assumed n=27

Arms (Task 7): A frozen / B memory-only / C ridge-MPC / D heads-only /
E recent-experience / F balanced replay - all neural arms stabilized,
identical frozen experience dataset, independent seeds, paired eval.

Confirmation gates: candidate must beat BOTH frozen neural and ridge-MPC
on survival with protected-metric non-inferiority; unchanged behavior is
a null result, not success; lower loss is inadmissible evidence.

Termination (Task 10): stability failure -> terminate candidate; no
incremental capability -> retain statistical/frozen; behavior-irrelevant
world model -> architectural bottleneck classification, measure first.

## Status honestly recorded

DONE this session: NS remediation implementation (both routes), audit
classification, protocol freeze. NOT RUN: stress battery (T4), noise
floor (T6), controlled comparison (T7) - all heavy compute requiring
the seeded-training prerequisite first. Codex independent review of
the NS implementation is required before confirmation per Task 9.
