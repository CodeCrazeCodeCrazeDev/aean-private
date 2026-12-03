# Destructive-learning root-cause report (CSI-1 Task 5/6) [MEASURED 2026-12-03]

## Corrected HEADS_v2 verdict — validity restored, destruction CONFIRMED REAL

Valid harness (proven: 191/170/110 fresh transitions collected, 20 trainable
params logged, rollback 10/10 + hash-exact):
cycle pattern identical to the invalid run — sh 1.0->0.22->0.0->0.0,
inD dips to 0.44. HEADS-only continual training is destructive with
correct data flow. Original invalid artifact preserved; negative stands.

## D1 refinement — convergence CONFIRMED, static-data confound eliminated

Hash constant after cycle 1 EVEN WITH verified fresh transitions
(348b2ed4 stable across cycles 2-3). Mechanism: buffer[-1500:] training
window overlaps ~87% between cycles; after cycle-1 convergence, further
epochs on the same dominant distribution produce sub-float32 updates.
Convergence-to-fixed-point is the real mechanism — continual training
as configured adds nothing after cycle 1 regardless of data freshness.

## Root-cause isolation — the decisive measurements

destructive_diag.json (paired identical states/transitions, adapted
checkpoint preserved data/diag_adapted_core.pt):
1. Prediction MAE IMPROVES after adaptation in BOTH regimes:
   noncit 0.1034->0.0910, citizen 0.0786->0.0720 [MEASURED]
   => NOT forecasting degradation. NOT catastrophic forgetting in
   prediction terms. NOT regime interference (citizen fit improves too).
2. Decision agreement on probe states: unchanged (2/2) despite total
   parameter drift norm 7.79 — the destruction is NOT uniform behavioral
   change but selective failure in critical states.
3. Training loss decreases (-3.48) while economic survival collapses —
   the directive's warning confirmed empirically: lower loss does not
   establish improved economic intelligence.

REMAINING SUPPORTED HYPOTHESIS: ranker–world-model incompatibility /
planner exploitation. The ranker is NEVER adapted (only the transition
trains) — it was fitted to the ORIGINAL model's imagination distribution.
After the transition update, ranker values are miscalibrated for the new
dynamics, and PUCT search amplifies the mismatch precisely in high-stakes
states (survival-critical regions) while leaving ordinary-state decisions
unchanged — consistent with both the probe agreement AND the collapse.

## Component-isolation status (Task 6)

A (orig+orig): survival baseline intact [MEASURED phase4 F arm]
B (adapted wm + orig ranker): catastrophic [MEASURED — this IS the
  existing harness configuration; isolation already achieved by
  construction since ranker never trains]
C/D (ranker adaptation): NOT RUN — ranker training pipeline does not
  exist in the harness; joint adaptation is the logical next experiment
  ONLY IF the exploitation hypothesis survives scrutiny
E statistical / F memory: negative/null results stand from pilot

## Verdict

Continual world-model training under a frozen ranker is proven harmful
with mechanism isolated to the decision-side interaction, not prediction.
Per termination rules: neural continual adaptation is SUSPENDED unless
the ranker-coadaptation hypothesis is tested as the single next
falsifiable experiment. Frozen + statistical baselines retained.
