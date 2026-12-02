# ND010 dated warning result

The signal is the unpaid fraction from a separate monitoring cohort due over days −7 to −1. It is available at day zero. Future receipts and hidden shock state are absent from both feature tables at inference. The benchmark assumes the monitoring cohort does not enter the forecast cash balances. The simulator deliberately links pre-existing arrears to later persistent disruptions on the primary holdout.

| Holdout | Existing tracker misses / false alarms | Shared-delay warning tracker misses / false alarms | Ridge misses / false alarms | Warning ridge misses / false alarms |
| --- | ---: | ---: | ---: | ---: |
| Correlated, 390 shortfalls | 307 / 60 | 3 / 8 | 307 / 57 | 3 / 7 |
| Partial persistence, 335 shortfalls | 260 / 65 | 97 / 115 | 264 / 77 | 98 / 115 |
| Ordinary, 42 shortfalls | 0 / 106 | 4 / 344 | 7 / 98 | 4 / 341 |

The signal-conditioned tracker cleared the primary requirement by preventing 304 misses while reducing false alarms. It failed the protected requirements. Partial persistence added 50 false alarms and ordinary added 238. Giving ridge the same warning exhibited a similar trade-off. Primary Brier improved from 0.22924 to 0.00871. Ordinary Brier worsened from 0.14652 to 0.32586. The partial-persistence paired Brier interval crossed zero.

The warning helps when arrears persist as designed. Calibration from that regime transfers poorly when current arrears clear or are followed by ordinary payments. No neural training is justified on this gate. A distinct follow-up could test a dated measure of *persistence* or resolution on fresh worlds, rather than retuning the alert threshold on this exposed test.

Two synthetic integrity checks passed. Rules and persistence remain the operating defaults. Reproduce with `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python /path/to/neural_discovery/probe_dated_payment_warning.py /tmp/nd010-warning.json`. [Contract](EXPERIMENT_CONTRACTS/ND010_DATED_PAYMENT_WARNING.md) · [Calibration and paired results](BENCHMARK_RESULTS/ND010.json)
