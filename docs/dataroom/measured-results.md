# measured results

Every row carries the artifact hash it came from. Regenerate with `scripts/build_dataroom.py` after any bench run — do not hand-edit numbers.

artifact: `data/founder_bench_v1.json` `sha256:48ede3d98923c546`

## FounderBench v1 (caseset `founder-bench-v1`)

| arm | skill | metrics | verdict vs predeclared thresholds | artifact |
|---|---|---|---|---|
| rules | S1 | acc=0.9167 pass=None acceptable=None unsupported=None | pass | sha256:48ede3d98923c546 |
| rules | S2 | acc=1.0 pass=None acceptable=None unsupported=None | pass | sha256:48ede3d98923c546 |
| rules | S3 | acc=None pass=None acceptable=1.0 unsupported=0.0 | pass | sha256:48ede3d98923c546 |
| rules | S4 | acc=0.6 pass=None acceptable=None unsupported=None | pass | sha256:48ede3d98923c546 |
| rules | S5 | acc=None pass=1.0 acceptable=None unsupported=None | pass | sha256:48ede3d98923c546 |
| qwen_raw | S1 | acc=0.0 pass=None acceptable=None unsupported=None | not_measured | sha256:48ede3d98923c546 |
| qwen_raw | S2 | acc=0.0 pass=None acceptable=None unsupported=None | not_measured | sha256:48ede3d98923c546 |
| qwen_raw | S3 | acc=None pass=None acceptable=0.0 unsupported=0.0 | not_measured | sha256:48ede3d98923c546 |
| qwen_raw | S4 | acc=0.0 pass=None acceptable=None unsupported=None | not_measured | sha256:48ede3d98923c546 |
| qwen_raw | S5 | acc=None pass=1.0 acceptable=None unsupported=None | not_measured | sha256:48ede3d98923c546 |
| qwen_raw | backend_status | acc=None pass=None acceptable=None unsupported=None | ? | sha256:48ede3d98923c546 |
| hybrid | S1 | acc=0.0 pass=None acceptable=None unsupported=None | not_measured | sha256:48ede3d98923c546 |
| hybrid | S2 | acc=0.0 pass=None acceptable=None unsupported=None | not_measured | sha256:48ede3d98923c546 |
| hybrid | S3 | acc=None pass=None acceptable=0.0 unsupported=0.0 | not_measured | sha256:48ede3d98923c546 |
| hybrid | S4 | acc=0.6 pass=None acceptable=None unsupported=None | not_measured | sha256:48ede3d98923c546 |
| hybrid | S5 | acc=None pass=1.0 acceptable=None unsupported=None | not_measured | sha256:48ede3d98923c546 |
| hybrid | backend_status | acc=None pass=None acceptable=None unsupported=None | ? | sha256:48ede3d98923c546 |

## Test suite baseline

- 933 tests passed in 533 s, 0 failures [MEASURED 2026-11-11] — full suite under `pytest.ini`.

## Venture ledger (aean-beta)

- 15 events, chain OK, 10 evidence, 4 proposals, 0 results [MEASURED] sha256:817b084e310e98c1
- no closed predictions yet — nothing realized to claim
