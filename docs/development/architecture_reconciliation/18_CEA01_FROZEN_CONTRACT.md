# CEA-01 FROZEN experimental contract (2026-12-03, pre-outcome)

## Hypotheses (competing, all live)
H1 ranker–WM incompatibility: destruction arises because the static ranker
   is miscalibrated for the adapted model's dynamics (planner amplifies).
H2 critical-state prediction damage: aggregate MAE improvement conceals
   deterioration in survival-critical (low-cash/crisis) states or
   action-conditioned error relevant to survival decisions.
H3 search-interaction exploitation: either model is fine in isolation;
   destructive behavior emerges only inside multi-step PUCT rollouts.
H4 value-target corruption: imagined reward/value propagation errors.
Null hypotheses: each measured effect absent within noise.

## Preregistered stratified probe set (frozen now)
30 states: 10 ordinary (mid-game healthy, seeds 600-604 in_dist),
10 distribution-shifted (citizen_population=64, seeds 610-614),
10 crisis (cash forced low via spending walk, seeds 620-624 in_dist).
State construction scripted once in the diagnostic; hashes logged.

## Measurements (paired, identical states/actions/envs, orig vs adapted)
per-field MAE; action-conditioned MAE grouped by action; crisis-band MAE
(obs cash/5 < 0.2); 1/2/4-step rollout error compounding; predictive
variance vs realized error correlation per stratum; ranker value
correlation on identical states; top-1 action agreement under direct
ranker vs depth-1 vs depth-2 PUCT; decision-divergence rate per stratum.

## Component isolation arms
A orig+orig (= ens_core_6003) · B adapted-WM+orig-ranker
(= diag_adapted_core — construction verified: ranker never trained) ·
C/D require ranker adaptation — implemented ONLY if diagnostics justify ·
E ridge-MPC reference.
Evaluation: 9 fresh paired episodes/regime, in_dist+citizens, seeds
500-508 seed_base 9000-series (unused anywhere before), n_sims=8 depth=2.

## Thresholds (frozen)
- critical-state damage claim: crisis MAE ratio adapted/orig > 1.15
- decision-divergence materiality: >20% top-1 disagreement in any stratum
- superiority/support claims need paired survival delta >=0.11 at n=9x3
  in the confirmation phase; diagnostics are mechanism evidence only
- termination: if B's damage is reproduced but neither H1/H2/H3 mechanism
  separates, suspend neural adaptation per parent directive

## Multiplicity: mechanism diagnostics are descriptive; only the
pre-declared survival comparison in the confirmation phase is confirmatory.
