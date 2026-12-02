# ND013 threshold replication

Both comparisons used identical fresh held-out worlds, 1,024 per pattern. The thresholds from ND012 were carried forward exactly. The conservative thresholds were selected on separate worlds subject to the +20 calibration allowance and reached the same tracker threshold plus a slightly lower ridge threshold. A smaller allowance on a different sample need not increase the selected threshold.

| Comparison | Model | Threshold | Persistent catches / 398 | Recovering extra false alarms | Ordinary extra false alarms |
| --- | --- | ---: | ---: | ---: | ---: |
| Frozen replication | Persistence tracker | 0.770 | 236 | 31 | 12 |
| Frozen replication | Persistence ridge | 0.787 | 239 | 33 | 12 |
| Conservative calibration | Persistence tracker | 0.770 | 236 | 31 | 12 |
| Conservative calibration | Persistence ridge | 0.785 | 242 | 33 | 12 |

The no-warning tracker caught 45 persistent shortfalls and recorded one recovering false alarm and three ordinary false alarms. Every warning arm exceeded the +25 recovery limit. Ridge's three and six extra persistent catches are descriptive and cannot select a budget-matched challenger. The ND012 tracker budget result did not replicate. No neural model was trained and neither operating default changed.

Reproduce with `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python /path/to/neural_discovery/replicate_arrears_threshold.py /tmp/nd013-replication.json`. [Frozen contract](EXPERIMENT_CONTRACTS/ND013_THRESHOLD_REPLICATION.md) · [Full counts](BENCHMARK_RESULTS/ND013.json)
