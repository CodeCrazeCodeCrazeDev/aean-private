# ND011 arrears persistence result

The persistence feature is the fraction of invoices overdue at day −7 that remain unpaid on day zero. Empty old cohorts carry a separate indicator. Tracker and ridge variants consumed corresponding copies of the same dated inputs. Joint and unpaid-share-only trackers used matched Monte Carlo randomness. No neural model was trained.

| Fresh synthetic holdout | No warning tracker | Unpaid share tracker | Persistence tracker | Unpaid share ridge | Persistence ridge |
| --- | ---: | ---: | ---: | ---: | ---: |
| Persistent, 434 shortfalls | 398 / 1 | 382 / 3 | 37 / 42 | 364 / 16 | 46 / 39 |
| Recovering, 140 shortfalls | 125 / 3 | 117 / 13 | 45 / 67 | 113 / 50 | 48 / 62 |
| Ordinary, 54 shortfalls | 21 / 2 | 12 / 12 | 13 / 37 | 8 / 16 | 17 / 34 |

Values are missed shortfalls / false alarms at the frozen 0.5 threshold. The persistence tracker prevented 361 misses relative to the no-warning tracker and 345 versus unpaid share on the persistent holdout. It exceeded the 25-extra-alarm protection relative to no warning by adding 64 alarms in recovery and 35 in ordinary payments. Compared with unpaid share alone it added 54 and 25 alarms, respectively.

Brier improved versus unpaid tracker from 0.19646 to 0.07718 in persistent delays and from 0.12016 to 0.08241 in recovery. Better probabilistic scores did not establish acceptable alert behavior. The experiment modeled different relationships between the observed warning and future cash receipts across synthetic patterns. Those relationships remain unmeasured on real ledgers.

The protected gate failed and the signal did not earn a neural follow-up. Operating defaults stay at rules and persistence. Two new date-cut tests and two prior monitoring integrity tests passed. Reproduce with `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python /path/to/neural_discovery/probe_arrears_persistence.py /tmp/nd011-persistence.json`. Wall time 3.0 seconds and peak Linux RSS 599,128 KiB. [Frozen contract](EXPERIMENT_CONTRACTS/ND011_ARREARS_PERSISTENCE.md) · [Result receipt](BENCHMARK_RESULTS/ND011.json)
