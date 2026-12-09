# UCR qualification certificate — scoped control plane

Date: 2026-12-01. Branch: `devin/megaplan-v2`. Measurement base: `e7adc8a58744bdc4466b915a0a1b332cae83e94a`; measured remediation ending commit: `5adcc1bd01b0842d68ed468d52d0d6daa9828f00`. This sentence is a docs-only annotation after that commit; no code or measurement artifact changed.

## Verdict

**PARTIALLY_QUALIFIED / QUALIFIED-SCOPED — synthetic-local lifecycle control plane only.**

This covers deterministic lifecycle control, durable receipts, failure termination and replay, evidence provenance separation, and decision-time use of operator-confirmed attributed outcomes. It does not qualify entrepreneurial competence, real-world value creation, causal proof, neural usefulness, complete canonical ownership, cross-store atomicity, or operational autonomy.

## Frozen evidence artifacts

| Artifact | sha256 | Result |
|---|---|---|
| `audit/ucr_lifecycle_scenarios_v1.json` | `d13bc23c54c5a30d6967365a9473f62a4c1ee7844d858a634227c9cc09875ca1` | frozen manifest, 20 scenarios |
| `audit/ucr_lifecycle_qualification_results_v1.json` | `46e2ce1a0c7fb7969114fbc08af27205a20ad75e6a4bbc116dc83e8d3492c8d8` | 20/20 passed, qualified true |
| `audit/ucr_evidence_adjustment_scenarios_v1.json` | `161353ef2cde3addb8faf41baa12d37647f15cf5d7d8ddee71886a3f62068644` | frozen manifest, 13 scenarios |
| `audit/ucr_evidence_adjustment_results_v1.json` | `71228b2cf2d10d3702286e35c19417f1a2e0ca131ecdc39a2e8187354a121f27` | 13/13 passed, qualified true |
| `audit/ucr_outcome_decision_scenarios_v1.json` | `3b03970f5e113b4e30a679f3b68e3162fdd1b38effb2225b97093d067a48d9f3` | frozen manifest, 4 scenarios |
| `audit/ucr_outcome_decision_results_v1.json` | `abff15f44f3ac3f5ce5af433a6a7929ef3d031017fa133c4d1bcbf959b82160b` | 4/4 passed, qualified true |
| `audit/ucr_learning_transfer_scenarios_v1.json` | `5338f286cf2fcbb3c2dd923392b79505b3755eca67a47b985946f3f5c326f86f` | non-frozen manifest, 4 scenarios |
| `audit/ucr_learning_transfer_results_v1.json` | `6e8b58ca262a3c127222c4898828472d2f5e2176c1c845df6a0833164111dca9` | 4/4 passed, qualified true within transfer-channel scope |

`[MEASURED]` All four result artifacts report deterministic replay true, trace completeness true, unauthorized effects zero, and all scenarios passed within their declared synthetic-local scope.

## Measured resource bounds

| Suite | Median runtime | P95 runtime | Peak working set | CPU total | Human interventions |
|---|---:|---:|---:|---:|---:|
| Lifecycle, 20 scenarios | 1.629s | 2.422s | 214,933,504 B | 8.578s | 4 |
| Evidence adjustment, 13 scenarios | 2.548s | 3.283s | 214,331,392 B | 9.859s | 0 |
| Outcome-to-decision, 4 scenarios | 10.241s | 10.453s | 208,707,584 B | 12.719s | 0 |
| Learning-transfer channel, 4 scenarios | 6.997s | 7.074s | 209,641,472 B | 10.766s | 0 |

These are local Windows process measurements, not portable performance guarantees.

## Outcome-to-decision result

`[MEASURED synthetic-local]` In `OD01-confirmed-decline-flips-decision`, three operator-confirmed contradictory outcomes produced adjustment `-1.0` for the overclaiming candidate and the next decision selected the honest alternative. The unconfirmed control arm selected the overclaimer with zero adjustment. OD02 shows simulated/unconfirmed results never adjust. OD03 shows supporting history causes no fabricated adjustment. OD04 shows two confirmations remain below the three-observation threshold.

This is an L3 synthetic decision-change measurement only. It does not demonstrate L5 learning-process improvement or real economic value.

`[MEASURED synthetic-local]` The separate `ucr-learning-transfer-v1` manifest passed 4/4. In pooled mode, confirmed decline on the learning metric family propagated conservatively across an unseen metric family: benefit-claiming candidates were demoted (`overclaimer=-1.0`, `honest=-0.5`) and the zero-benefit `waiter` probe won. Per-metric mode refused that cross-family leak. Supporting history did not fabricate demotion and two confirmations remained insufficient. This qualifies only the transfer-channel boundary and conservative failure propagation. It does not demonstrate positive transferable skill acquisition, useful adaptation on unfamiliar real problems, or broad L4 transfer.

## Focused regression evidence

`[MEASURED]` 9 passed in `tests/test_outcome_to_decision.py`; 31 passed with `tests/test_evidence_adjustment.py`; 62 passed across canonical ownership/bridge/staleness; 341 passed across cognitive runtime, UCR audit findings, operator, executive decision envelope, store consistency and recovery. `py_compile` passed for changed Python files.

The fresh mandatory full offline regression baseline for the scoped UCR remediation endpoint is **2826 passed, 1 skipped, 0 failed in 1079.03s** `[MEASURED]`; classification is recorded in `REGRESSION_CLASSIFICATION.md`.

The later bounded business-state implementation checkpoint reran the whole repository suite at **2847 passed, 1 skipped, 0 failed in 1313.93s** `[MEASURED]`. That is regression evidence for the bounded owner package, not a new UCR qualification measurement.

The business-state source-reader integration checkpoint then added explicit real source resolution and failure/recovery tests. Contract + integration selection: **37 passed in 7.88s** `[MEASURED]`; ownership/program focused selection: **70 passed in 17.23s** `[MEASURED]`; whole-repository regression: **2863 passed, 1 skipped, 0 failed in 1145.76s** `[MEASURED]` with pytest exit 0 despite the documented Windows `pyarrow` access-violation trace. The frozen UCR manifests were replayed against this package with **20/20 lifecycle, 13/13 evidence-adjustment, 4/4 outcome-to-decision and 4/4 learning-transfer scenarios passed** `[MEASURED]`. These replays preserve the scoped control-plane verdict; they are not a broader UCR or production qualification measurement.

The later economic-normalization checkpoint added the draft-only contract and strict-xfail red tests, then implemented the accepted bounded reducer after operator acceptance. The current gate is **20 passed in 2.15s**, with the focused contract/business-state/ownership/program selection at **90 passed in 32.65s** `[MEASURED]`. This is still synthetic-rehearsal draft evidence only: `real_venture_records` requests are blocked, missing typed registries remain unknown/blocked, provider reconciled cash requires an operator-approved statement artifact, and no ownership gap closed.

## Reproduction commands

Run from repository root with `PYTHONPATH=.` and `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1`. Use scratch output paths so committed receipts are not overwritten.

```powershell
python scripts/ucr_lifecycle_qualification.py --manifest audit/ucr_lifecycle_scenarios_v1.json --output $env:TEMP/ucr_lifecycle_results.json
python scripts/ucr_lifecycle_qualification.py --manifest audit/ucr_evidence_adjustment_scenarios_v1.json --output $env:TEMP/ucr_eac_results.json
python scripts/ucr_lifecycle_qualification.py --manifest audit/ucr_outcome_decision_scenarios_v1.json --output $env:TEMP/ucr_od_results.json
python scripts/ucr_lifecycle_qualification.py --manifest audit/ucr_learning_transfer_scenarios_v1.json --output $env:TEMP/ucr_l4t_results.json
python -m pytest -p pytest_timeout tests/test_outcome_to_decision.py tests/test_evidence_adjustment.py -q --timeout 900
```

## Residual blockers

- `canonical_ownership_complete:false` remains open. A bounded operator-written kernel-SQLite business-state owner now exists for normalized v1 assertions and explicit read-only source resolution is test-integrated, but it is not production-qualified, migration/backfill is absent, automatic economic normalization is only a bounded synthetic-rehearsal draft builder over declared venture/journal scopes, complete logical source coverage is absent, cross-store recovery is unqualified, and standalone forecast/observation/capability ownership gaps remain (inventory O-7; see `docs/development/ARCHITECTURAL_DECISION_RECORDS/ADR-2026-12-01-business-state-ownership.md`).
- SQLite and JSONL remain separate authoritative stores. Artifact/report pairs are atomic within SQLite only; cross-store consistency uses reconciliation, not atomicity.
- Snapshot stale-write guards are detection, not cross-process locks or atomic compare-and-swap; a post-check/pre-replace race remains outside the qualified boundary.
- The master-side constitution/governance file series is absent pending bounded branch reconciliation.
- No real external action, customer outcome, real-world evidence, or operator signoff is claimed.
