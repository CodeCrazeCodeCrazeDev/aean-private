# ND004 refinancing diagnosis

Loaded the digest-pinned ND001 continuous K3Loop checkpoint without retraining. The diagnostic followed the original policy on 64 fresh simulated worlds and captured at most one disagreement per world. Rules proposed financing and K3Loop chose another action in 59 worlds.

| Measure | Citizens, 31 disagreements | Combined shift, 28 disagreements |
| --- | ---: | ---: |
| Rules' exact RAISE terms present in the action grid | 0 | 0 |
| Grid RAISE got no root visits at eight simulations | 23 | 21 |
| Unmodified 32-simulation search selected RAISE | 0 | 0 |
| Investor approved the grid RAISE | 6 | 2 |
| Investor approved the rules RAISE | 6 | 2 |
| Grid RAISE beat selected action on exact six-step return | 20 | 13 |
| Rules RAISE beat selected action on exact six-step return | 22 | 13 |
| Two-step ranking flipped toward grid RAISE with realized edges | 12 | 11 |

**Coverage.** RAISE exists in the menu with a 0.3 first parameter. The rules payload uses 0.4. The approval counts matched at the regime level, and the grid action still beat the actual choice in 33 of 59 states on paired six-step return. Missing exact terms alone therefore cannot explain missed opportunities.

**Search allocation.** The eight-simulation search never visited the grid RAISE in 44 of 59 disagreements. More simulations did not lead to selection on this exposed comparison. That does not test an explicit root-coverage intervention.

**Imagined edges.** Mean absolute first-reward error for grid RAISE was about 0.084 in both regimes, against 0.029 and 0.035 for the chosen action. Mean absolute normalized cash feature errors were 0.036 and 0.022 for grid RAISE, against 0.020 and 0.021 for selected actions. Realized edges flipped the two-step ranking toward RAISE in 23 states and away from it in 8. This substitution changes rewards, uncertainty penalties, and endpoint/terminal handling together. It does not identify an individual cause or establish rollout superiority. The sampled states are conditioned on disagreement.

**Next test.** Use new seeds to compare an explicit single root visit for each financing arm against the unchanged 32-simulation search. Cross that with separate observed reward and observed endpoint substitutions to identify which component changes the ranking. Keep frozen weights and no-training review boundary.

Run from the pinned detached checkout with `PYTHONPATH=. OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python /path/to/neural_discovery/probe_refinancing_trajectory.py /tmp/nd004-refinancing.json`. The run took 17.1 seconds and peaked at 238,540 KiB Linux process RSS. These are synthetic comparisons only. [Frozen contract](EXPERIMENT_CONTRACTS/ND004_REFINANCING.md) · [Per-world results](BENCHMARK_RESULTS/ND004.json)
