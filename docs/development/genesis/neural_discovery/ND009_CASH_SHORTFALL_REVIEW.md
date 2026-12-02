# ND009 cash-shortfall forecast comparison

The refinancing mechanism line is closed. ND008's replacement leaf did not clear the decision threshold. ND009 tests a separate capability on 2,304 fresh synthetic business snapshots, 768 per payment pattern.

| Pattern | Cash-flow tracker Brier | Interaction ridge Brier | Neural Brier, three seeds | Tracker misses / false alarms | Neural misses / false alarms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ordinary | 0.0135 | 0.0131 | 0.0194–0.0212 | 4 / 10 | 13–18 / 7–8 |
| Correlated payment shock | 0.2250 | 0.2270 | 0.2231–0.2267 | 177 / 8 | 187–190 / 4–7 |
| Persistent payer distress | 0.1519 | 0.1626 | 0.1649–0.1696 | 140 / 4 | 155–158 / 2–4 |

Every neural seed had higher pooled Brier error than either control and failed the protected screen. All adjusted lower bounds were below the frozen 0.005 improvement margin. Under correlated shock, ECE remained roughly 0.21–0.22 for all arms and missed shortfalls were common. The stochastic cash-flow tracker assumes independent invoice draws within its fitted buckets. The exposed shock stress test includes shared delays and provides neither model with a direct observable signal of the future shock. The learned models did not resolve calibration under that shift. This synthetic task lacks a real ledger or prospective outcomes and fixes scheduled expenses and new billing during the horizon.

The forecast gate failed, so full episodes were not run. Rules and persistence remain operating defaults. The simplest next falsifiable question is whether a **dated observable leading indicator** improves shock warnings on fresh worlds for both structural and learned models. Do not retune on these holdouts.

Two smoke checks passed for as-of feature isolation and target construction. Reproduce with `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python /path/to/neural_discovery/probe_cash_shortfall.py /tmp/nd009-cash.json`. [Contract](EXPERIMENT_CONTRACTS/ND009_CASH_SHORTFALL.md) · [Full calibration, error, and resource results](BENCHMARK_RESULTS/ND009.json)
