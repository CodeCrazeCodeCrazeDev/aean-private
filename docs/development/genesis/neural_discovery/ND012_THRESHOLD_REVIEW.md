# ND012 threshold result

The threshold search used seed base 20500, with one global threshold per model and the same protected false-alarm limits. The fitted models and probability calibration retained ND011's training data. Final scoring used fresh worlds from seed base 20510, 1,024 per pattern.

| Arm | Frozen threshold | Persistent catches / misses | Recovering extra false alarms | Ordinary extra false alarms |
| --- | ---: | ---: | ---: | ---: |
| No warning tracker | 0.500 | 34 / 397 | 0 | 0 |
| Unpaid tracker | 0.468 | 63 / 368 | 34 | 5 |
| Persistence tracker | 0.770 | 215 / 216 | 22 | 12 |
| Unpaid ridge | 0.519 | 74 / 357 | 43 | 11 |
| Persistence ridge | 0.787 | 234 / 197 | 26 | 15 |

The persistence tracker passed both protected budgets and caught 181 additional persistent shortfalls versus no warning. That preserves 51.0% of the 355-case gain of the same score at 0.50, which exceeded the budgets. The other warning models all exceeded the recovering budget. The closest, persistence ridge, missed the budget by one alarm. No challenger qualified for the frozen relative comparison. The feasibility result is positive and comparative superiority is unverified. No neural training or operational change followed.

Six tests passed. The extracted training/calibration helper reproduced the exact earlier ND011 metrics and verdict. Reproduce with `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python /path/to/neural_discovery/probe_arrears_threshold.py /tmp/nd012-threshold.json`. [Contract](EXPERIMENT_CONTRACTS/ND012_THRESHOLD_SELECTION.md) · [Held-out decisions and calibration](BENCHMARK_RESULTS/ND012.json)
