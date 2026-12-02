# ND015 matched cleared-value result

Each pair used the same model-fitting and probability-calibration data, identical threshold-selection rules, and the +20 false-alarm calibration allowance. Thresholds were serialized before held-out scoring. The final sample contained 1,024 fresh worlds per pattern.

| Model | Threshold | Persistent catches | Recovering false alarms | Ordinary false alarms |
| --- | ---: | ---: | ---: | ---: |
| No-warning tracker | 0.500 | 23 | 3 | 4 |
| Incumbent tracker | 0.787 | 192 | 24 | 15 |
| Cleared-value tracker | 0.794 | 165 | 24 | 13 |
| Incumbent ridge | 0.815 | 179 | 22 | 15 |
| Cleared-value ridge | 0.799 | 196 | 28 | 17 |

Both cleared-value models met the +25 protected budgets, with the ridge exactly on the recovering limit. Neither reduced recovering false alarms by the frozen 10-case minimum. The tracker tied its incumbent on recovering alarms and lost 27 persistent catches, exceeding the maximum permitted loss of 10. Ridge gained 17 persistent catches but added six recovering false alarms.

Drop cleared overdue value from the tested warning design. The historical implementation and receipts remain available for verification. The conditional real-ledger feasibility work did not start. No neural model was trained and rules and persistence remain the operating defaults.

Eight tests passed and the original ND014 thresholds, counts, and verdict reproduced exactly. Reproduce with `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python /path/to/neural_discovery/probe_cleared_overdue_value.py /tmp/nd015-clearance.json --matched-calibration`. [Contract](EXPERIMENT_CONTRACTS/ND015_MATCHED_CLEARANCE.md) · [Frozen thresholds](BENCHMARK_RESULTS/ND015_THRESHOLDS.json) · [Held-out results](BENCHMARK_RESULTS/ND015.json)
