# ND014 cleared overdue value

The synthetic signal uses invoice values overdue and outstanding at the end of day −3 and payments recorded through day zero. The fixtures verify dollar weighting, both dates, empty-cohort handling and unchanged simulator outcomes when the monitoring export is enabled. The repository has payment and settlement logic, but production readiness for this feature remains unverified. It requires invoice-level balances at the start of the window and receipts linked back to those invoices at their recorded timestamps. The synthetic cohort settles in full and does not validate partial receipts, reversals, or missing records.

| Model | Threshold | Persistent catches / 419 | Recovering false alarms | Ordinary false alarms |
| --- | ---: | ---: | ---: | ---: |
| No-warning tracker | 0.500 | 34 | 4 | 4 |
| Persistence tracker | 0.770 | 231 | 28 | 13 |
| Clearance tracker | 0.777 | 223 | 27 | 10 |
| Persistence ridge | 0.787 | 227 | 29 | 11 |
| Clearance ridge | 0.795 | 207 | 28 | 8 |

Both new arms passed the frozen synthetic screen. The clearance tracker preserved 189 of 197 additional persistent catches versus no warning (95.9%). The ridge preserved 173 of 193 (89.6%). Their added recovering false alarms were 23 and 24 and their added ordinary alarms were six and four, all within +25. However, each improved recovering false alarms by **only one** versus its incumbent and caught fewer persistent shortfalls. Both incumbents also stayed within budget on this particular holdout. The test distinguishes the package of a new signal and separately chosen thresholds from fixed incumbent behavior. It does not isolate the marginal value of the signal from the threshold difference. A further signal-specific test would give the incumbent the same calibration allowance on fresh data and retain the fixed arms.

No neural models were trained, no live records were accessed, and operating defaults remain rules and persistence. Eight targeted tests passed. Reproduce with `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python /path/to/neural_discovery/probe_cleared_overdue_value.py /tmp/nd014-clearance.json`. [Contract](EXPERIMENT_CONTRACTS/ND014_CLEARED_VALUE.md) · [Complete counts and checks](BENCHMARK_RESULTS/ND014.json)
