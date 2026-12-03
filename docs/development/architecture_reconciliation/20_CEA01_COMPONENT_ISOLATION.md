# CEA-01 component-isolation and critical-state results [MEASURED 2026-12-04]

Contract: 18_CEA01_FROZEN_CONTRACT.md (frozen pre-outcome). Artifacts:
data/cea01_critical_diag.json, data/cea01_trajectory_diag.json.

## Provenance verification (Task 1/3) — PASS

ranker state-dict hash IDENTICAL across arms (257630e5339e both);
transition differs. Arm B construction is exactly as hypothesized:
adapted world model + untouched ranker. Original checkpoint, invalid
HEADS, corrected HEADS_v2, negative REPLAY, battery and rollback
artifacts all preserved in data/ with hashes logged in the manifest.

## H2 critical-state prediction damage — CONFIRMED (corrects CSI-1)

Counterfactual real-env transitions (snapshot/restore ground truth,
paired identical states+actions), adapted/original MAE ratio:
ordinary 1.155 · shifted 1.205 · crisis 1.470 — damage clears the
pre-registered 1.15 threshold in EVERY stratum and is worst precisely
in the crisis band. Per-action ratios 1.14-1.33 across all 9 grid
actions: damage is uniform, not action-specific. Multi-step compounding
worse for adapted at every horizon in crisis (1-step 0.030 vs 0.022).

CORRECTION to 17_DESTRUCTIVE_LEARNING_ROOT_CAUSE.md: the earlier
"forecasting improves" measurement was taken on the training buffer's
own on-policy distribution. It measured fit to self-generated data,
not generalization. On counterfactual (planner-relevant) transitions
the adapted model is strictly worse — worst where survival is decided.
The citizen-field ratios (up to 456x in crisis) are inflated by
near-zero denominators and reported as directional only; churn (6.5x)
and the aggregate ratios are robust.

## H1 ranker-WM incompatibility — WEAKENED at decision level

Pre-registered decision-divergence measurement on probes (n=5/stratum —
contract text listed 5 seeds against a 10-state label; the seed list
was implemented as written, disclosed here as a protocol deviation):
ZERO divergence between arms at every depth in every stratum
(direct/depth-1/depth-2 all agree 15/15). Sampled imagination makes
even identical models noisy, so perfect agreement indicates decisions
on these states are dominated by robust action-prior structure, not
by the transition details the adaptation damaged.

## Ranker calibration — weak everywhere, pre-existing

reward_pred vs realized reward on counterfactual pairs: corr 0.34
ordinary, 0.11 shifted, 0.09 crisis. The ranker was never a good
reward predictor even before adaptation — search scoring noise is a
pre-existing system property, not an adaptation effect.

## Oracle isolation (Task 4, depth-1 implementable subset)

depth-1 oracle (real-env transitions + orig ranker scoring) disagrees
with BOTH arms' depth-1 choices in 100%/80%/40% of ordinary/shifted/
crisis probes. Even the UN-adapted system does not choose oracle-
consistent actions — imagination error is pre-existing and large.
Depth-2+ oracle is not implementable (imagined states cannot be mapped
back to full simulator state); limitation recorded.

## H5 trajectory-manifold hypothesis — see trajectory artifact

[FILLED AFTER cea01_trajectory_diag.json COMPLETES]

## Verdict impact

The destructive mechanism is now localized to the transition model's
off-policy generalization damage (confirmed) with the decision-level
propagation pathway resolved by the trajectory experiment (pending).
Ranker co-adaptation (Task 5) is NOT yet justified: if decisions do
not diverge on-policy either, co-adaptation cannot repair anything and
the correct conclusion per the termination rules is suspension of
neural continual adaptation.
