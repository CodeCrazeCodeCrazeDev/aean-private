# ND006 root coverage and edge isolation

The replay loaded the ND001 checkpoint by digest with no training. It found 60 first refinancing disagreements on 64 fresh K3Loop-guided simulator worlds.

| Measure | Citizens, 30 disagreements | Combined shift, 30 disagreements |
| --- | ---: | ---: |
| Original search gave RAISE zero visits | 22 | 21 |
| Forced-first-visit variant actually visited RAISE | 30 | 30 |
| Forced-first-visit variant selected RAISE | 0 | 0 |
| Nominal two-step score favored RAISE | 5 | 7 |
| Realized rewards only favored RAISE | 7 | 5 |
| Realized endpoints only favored RAISE | 2 | 3 |
| Both substitutions favored RAISE | 5 | 3 |
| Realized six-step return favored RAISE | 19 | 13 |

Both search configurations use eight simulations. The forced variant is a local copy of the pinned planner with only its first root selection changed. Every disagreement received a financing visit under the variant, but no final decision changed to RAISE. Coverage is real, and a single guaranteed visit is insufficient on this sample.

The reward-only substitution flipped four rankings toward RAISE and four away. Endpoint-only flipped none toward and seven away. Applying both flipped five toward and nine away. These scores retain the nominal uncertainty penalties, frozen leaf, and two-step comparison. ND004's realized-edge score also removed uncertainty penalties, so its direction is not directly comparable. The controlled experiment does not isolate a unique cause for the gap with exact six-step continuation.

Test any follow-up on fresh worlds. A narrowly specified uncertainty-penalty versus horizon ablation is more informative than testing larger unmodified search budgets. This experiment does not measure full-episode performance of the variant, and no checkpoint, qualification or authority state changed.

Run from the pinned detached checkout with `PYTHONPATH=. OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python /path/to/neural_discovery/probe_refinancing_isolation.py /tmp/nd006-refinancing.json`. The run took 13.8 seconds and peaked at 238,892 KiB Linux process RSS.

[Contract](EXPERIMENT_CONTRACTS/ND006_REFINANCING_ISOLATION.md) · [Per-world evidence](BENCHMARK_RESULTS/ND006.json)
