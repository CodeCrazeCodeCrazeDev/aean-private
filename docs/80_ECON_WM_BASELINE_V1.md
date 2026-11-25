# Economic world model baseline v1 — econ-wm-baseline-v1

Date: 2026-11-17. Contract: `econ-wm-baseline-v1`.
Machine record: `audit/econ_wm_baseline_v1.json`.
Verifier: `scripts/econ_wm_baseline.py`.
Executable checks: `tests/test_econ_wm_baseline.py` (6 tests).

## Outcome

The goal's AEAN-ECON-WM layer is **already covered by measured
repository machinery**. This contract binds each named forecast target
to its implementation and marks which evaluation metrics are measured
versus not. It is a coverage binding, not a new capability claim.

## Binding

| Goal forecast target | Covering machinery | Status |
|---|---|---|
| service demand | `env/economy.py` segments + `belief/summary.py` persist/EWMA/ridge beliefs | covered_sim |
| customer conversions | `env/population.py` citizens + `ops/metrics.py` funnel counters (Wilson) | covered_sim_and_recorded |
| implementation costs | `ops/economic_model.py` effort/cost inputs | covered_contract |
| delivery times | `ops/economic_model.py` capacity gate | covered_contract |
| cash flow | `_cash_projection` (lags, settlement, opening cash) + `ops/financial_journal.py` | covered_contract |
| customer retention | citizen churn draws + EWMA on observed churn | covered_sim |
| operational failures | kernel denials/receipts + review queue | covered_recorded |
| financial downside | adverse scenario + refund/chargeback/reserve rates | covered_contract |

Baselines required by the goal (historical averages, persistence,
linear regression, deterministic simulation) are all implemented and
**measured**: forecast-isolation puts persistence at 0.08–0.14 and
ridge at 0.10–0.20 1-step mean bin miss, against the neural world
model's 0.30–0.49. The neural WM wins exactly one of 19 fields
(emergent churn under citizens) — not enough to justify replacement.
Verdict pinned by the verifier: `structured_state_selected: true`,
`neural_wm_justified: false`.

## Honest gaps (listed, not claimed)

`bias`, `prediction_interval_coverage`, `proper_scores`, and
`economic_usefulness_of_forecasts` are in `not_measured`. The repo's
decision rule stands: a better forecast must also improve economic
outcomes before promotion.

## Commands

```powershell
$env:PYTHONPATH='.'
python scripts/econ_wm_baseline.py verify
python scripts/econ_wm_baseline.py show
python -m pytest tests/test_econ_wm_baseline.py -q
```

## Safety boundary

`external_actions_authorized`, `new_spending_authorized`,
`neural_wm_promoted`, `simulation_counts_as_real_outcome` are all
structurally false.
