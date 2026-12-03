# CEA-01 final verdict and qualification report [MEASURED 2026-12-04]

Commit range: devin/pinned-candidate-v1 through HEAD. Contracts:
18_CEA01_FROZEN_CONTRACT.md (frozen pre-outcome). Codex independent
review: PENDING — all artifacts in data/ + this documentation set.

## The causal chain, fully closed

1. harness replica of REPLAY cycle-1 (exact: 8 collection episodes,
   192 transitions — same count as original) trains transition with
   epochs=2 lr=1e-3 unseeded — train_loss = NaN
2. resulting model: 29/33 transition tensors pure NaN
   (data/replay_c1_core.pt)
3. paired eval under the exact harness protocol: replica inD 1.0 /
   sh 0.22 — EXACTLY reproducing the original REPLAY artifact's
   cycle-1 values; original model on identical envs: 1.0 / 1.0
4. NaN model decisions diverge 100% (34/34 states, actions AND params)
   from original on eval trajectory states; the stable lightly-adapted
   model diverges 0% (95/95 agreement incl. params)
5. mechanism: use_nll loss 0.5*(err/exp(logvar)+logvar) unbounded +
   no gradient clipping (observed spikes to 261 in finite training) +
   unseeded torch.randperm batch order = stochastic divergence lottery
6. once NaN: gradients NaN, training vacuous, parameter hashes constant
   — previously misread as "convergence to fixed point"

## Verdicts on the directive's hypotheses

- H1 ranker-WM incompatibility: REJECTED_WITH_EVIDENCE — stable
  adaptation produced zero decision divergence anywhere; the ranker
  was never the problem. Task-5 co-adaptation NOT justified.
- H2 critical-state prediction damage: CONFIRMED for stable light
  adaptation (ratio 1.155/1.205/1.47 counterfactual paired) but shown
  to be decision-irrelevant at tested intensity (0% behavioral
  divergence) — a real but harmless prediction-quality effect.
- H3 search exploitation: REJECTED_WITH_EVIDENCE — divergence is
  prior-dominated and arm-independent in all probe modes.
- catastrophic forgetting: REJECTED_WITH_EVIDENCE as the destruction
  mechanism. The destruction was numerical, full stop.
- TRUE mechanism: stochastic numerical divergence to NaN in training,
  silently unevaluated (no finiteness validation anywhere in the
  pipeline), then degenerate imagination collapsing shifted survival.

## Correctness fix implemented and validated

ops/unified_core.py train_pairs: logvar clamped inside loss (inference
semantics unchanged), non-finite loss steps skipped, gradient norm
clipped to 1.0, post-training finiteness validation that RAISES rather
than silently returning nan. Validation: 5/5 seeded trials finite,
losses healthy (-3.47..-3.55, consistent with pre-fix finite runs);
training-correctness battery re-run (see data artifact).

## Corrections to the record (negative results preserved)

- REPLAY/HEADS destruction: valid measurement of a numerical-stability
  failure; INVALID as evidence about continual learning. Artifacts
  preserved, reinterpretation documented, no deletion.
- convergence-to-fixed-point explanation: demoted to unproven.
- H2-frame forecasting-degradation rejection (CSI-1 doc 17): was itself
  based on on-buffer evaluation; corrected by counterfactual measurement
  in doc 20. Both documents retained for provenance.

## What remains genuinely open

1. Does STABILIZED continual adaptation add useful economic capability?
   Unknown — no valid measurement has ever been taken. All prior
   continual-learning evidence is either numerical-failure artifact or
   behaviorally null. Requires fresh frozen protocol: seeded training,
   divergence probability quantified, eval noise floor measured by
   repeated FROZEN evals, adequate power (n>=27 paired).
2. Even stable light adaptation measurably degrades counterfactual
   prediction (worst in crisis states) while leaving behavior unchanged
   — whether heavier stable training crosses into behavioral damage
   remains untested.
3. Eval noise floor at n=9 unquantified — FROZEN cycle swings suggest
   environment-difficulty variance dominates cycle-to-cycle changes.

## Qualification statuses

- neural continual learning: NO_ADVANCE — no valid positive evidence
  exists; the research direction is NOT suspended on negative learning
  evidence (there is none) but remains gated on a powered stabilized-
  retraining experiment under a fresh frozen protocol
- frozen neural + statistical baselines: retained as operating reference
- ranker co-adaptation: REJECTED_WITH_EVIDENCE (unnecessary)
- Task 9 engineering items: unchanged status (D3 conversion gated on
  authorization; D5 integration open; Gate A BLOCKED_EXTERNAL)

## Reproduction

python scripts/cea01_critical_state_diag.py   # probes + counterfactual
python scripts/cea01_trajectory_diag.py       # closed-loop divergence
python scripts/cea01_replica_test.py          # exact harness replica
python scripts/training_correctness_battery.py # post-fix regression
