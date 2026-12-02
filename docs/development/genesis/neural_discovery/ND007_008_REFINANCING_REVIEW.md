# Refinancing factorial and learned continuation

## ND007 frozen 2×2 comparison

There were 31 first disagreements per regime on 64 fresh simulator worlds. Baseline selections exactly matched the unmodified checkpoint planner at every sampled state. The oracle replaced the value after two imagined edges with realized rewards from steps 3–6 on a matched simulator branch. The same eight-simulation budget, action grid, raw immediate reward predictions and terminal checks were used throughout.

| Condition | Citizens mean regret | Combined mean regret | Harmful RAISE count |
| --- | ---: | ---: | ---: |
| Penalty on, frozen leaf | 0.15534 | 0.19943 | 0 |
| Penalty off, frozen leaf | 0.15534 | 0.19943 | 0 |
| Penalty on, exact continuation | 0.12711 | 0.19992 | 0 |
| Penalty off, exact continuation | 0.09918 | 0.11847 | 0 |

Only the penalty-off exact continuation comparison cleared the continuation gate. Removing the penalty alone yielded identical regret. No condition chose RAISE in these sampled disagreements, so the measured gains came from other actions. The oracle does not establish that a longer leaf enables useful refinancing or that removing the penalty is safe in full episodes.

Run on pinned source with `PYTHONPATH=. OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python /path/to/neural_discovery/probe_refinancing_horizon.py /tmp/nd007-refinancing.json`. Wall time 19.9 seconds, peak Linux RSS 238,484 KiB. [Contract](EXPERIMENT_CONTRACTS/ND007_PENALTY_HORIZON.md) · [Results](BENCHMARK_RESULTS/ND007.json)

## ND008 learned head against ridge

Train on 1,033 eligible branch endpoints and evaluate 32 fresh disagreement worlds per regime. The replacement consumes the same 19 imagined observable endpoint features for both models. Each branch uses WAIT as its second action to make the fixed-sequence comparison reproducible.

| Method | Citizens regret | Combined regret | Citizens continuation RMSE | Combined continuation RMSE |
| --- | ---: | ---: | ---: | ---: |
| Frozen leaf | 0.21263 | 0.13139 | 0.74798 | 0.72069 |
| Ridge | 0.20249 | 0.12622 | 0.29136 | 0.24170 |
| Neural head, three seeds | 0.20213–0.20249 | 0.12094–0.12739 | 0.29025–0.29700 | 0.24255–0.25511 |

The neural head has 337 parameters. All arms recorded zero harmful raises under the protocol. All neural seeds failed the frozen minimum regret-improvement criterion. Continuation RMSE improved substantially versus the old leaf for both regressors, while decision regret changed only modestly. The learned head is not eligible for planner or policy testing under this contract.

Retain the deployed comparison penalty and frozen checkpoint. The factorial's oracle result leaves evidence for more accurate continuation under restricted conditions. This small learned replacement did not capture enough decision value to advance. Full-episode effects remain unmeasured.

Run with the same environment and `python /path/to/neural_discovery/probe_learned_continuation.py /tmp/nd008-leaf.json`. Wall time 34.6 seconds, peak Linux RSS 317,168 KiB. [Contract](EXPERIMENT_CONTRACTS/ND008_LEARNED_CONTINUATION.md) · [Results](BENCHMARK_RESULTS/ND008.json)
