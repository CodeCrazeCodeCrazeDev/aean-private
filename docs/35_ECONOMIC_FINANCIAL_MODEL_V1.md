# D08 — preliminary economic and financial model v1

Date: 2026-11-12. Contract: `economic-model-v1`. Status: **planning
sensitivity only; no offer is commercially verified**.

This model covers the mandate's three test offers for the initial software-
selection service. It does not replace the financial journal, prove demand,
determine tax, authorize payments or authorize spending. Every current material
input is an assumption. The frozen receipt reports zero evidentiary coverage
across 32 material inputs and grants no authority.

## Scope and boundary

The deterministic calculator in `ops/economic_model.py` keeps one currency per
case and uses exact decimal arithmetic. It explicitly models:

- booked and recognized revenue;
- refund and chargeback exposure;
- payment fees;
- delivery, review, support, rework and acquisition labor;
- tool, vendor, regulatory-reserve and fixed costs;
- fully loaded customer-acquisition cost and pre-CAC LTV;
- gross and contribution margins;
- collection and provider-settlement delay;
- opening cash and a monthly cash-survival trace;
- operator capacity;
- cold-start volume loss, competition, customer bypass and vendor
  disintermediation;
- unresolved vendor obligations, regulatory status and real-outcome evidence.

Unknown is distinct from zero. A missing material input produces
`deferred_missing_inputs`; it is not silently converted to zero. No currency
conversion is performed.

The existing `EntrepreneurEngine.unit_economics` and `cashflow_survival` checks
remain useful as compact venture gates. This contract adds a service-level
breakdown and an evidence-coverage boundary; it does not alter those existing
records.

## Calculation

For a scenario:

1. Effective orders apply cold-start, competition-volume, bypass and
   disintermediation losses to forecast orders.
2. Effective price applies competition price pressure.
3. Recognized revenue subtracts assumed refunds and chargebacks from booked
   revenue.
4. Gross profit subtracts service labor, variable non-labor cost and payment
   fees.
5. Contribution subtracts cash acquisition, acquisition labor, tax reserve and
   fixed cost.
6. A monthly cash trace delays collections while costs are incurred. A positive
   contribution margin does not pass if cash goes negative or operator capacity
   is exceeded.

Commercial verification additionally requires all material inputs to be
observed, measured or contractual; real outcome evidence; authorized regulatory
status; resolved vendor obligations; positive base and adverse cases; and cash
and capacity survival. Even then, the result is only eligible for a separate
commercial-authorization review.

## Frozen assumption-only results

All money below is USD. These are outputs from the frozen assumptions, not
forecasts.

| Offer | Scenario | Recognized revenue | Contribution after fixed cost | Contribution margin | Operator minutes | Cash survives? | Preliminary result |
|---|---:|---:|---:|---:|---:|---|---|
| Free basic comparison | base | 0.00 | -50.32 | undefined | 507.800000 | yes | fails |
| Free basic comparison | adverse | 0.00 | -52.38 | undefined | 591.250000 | yes | fails |
| Free basic comparison | 50 orders | 0.00 | -351.60 | undefined | 2539.000000 | no; month 3 | fails |
| $29 personalized research | base | 158.89 | 37.49 | 0.235959 | 938.720000 | yes | assumption-positive |
| $29 personalized research | adverse | 45.38 | -41.82 | -0.921548 | 878.125000 | yes | fails |
| $29 personalized research | 50 orders | 794.43 | 87.45 | 0.110083 | 4693.600000 | yes | assumption-positive |
| $79 guided onboarding | base | 432.83 | 163.44 | 0.377608 | 1800.560000 | yes | assumption-positive |
| $79 guided onboarding | adverse | 123.61 | -57.63 | -0.466238 | 1475.781250 | yes | fails |
| $79 guided onboarding | 50 orders | 2164.14 | 717.20 | 0.331400 | 9002.800000 | no; month 1 | fails |

Result: **0 of 3 offers is commercially verified**. Both paid offers fail their
adverse case. The guided-onboarding scale case also demonstrates why monthly
profit is not cash survival: assumed collections arrive after immediate
outflows, producing negative cash in month 1.

## Assumptions that must be replaced

The input file labels all of the following as assumed: prices, volume, customer
acquisition, acquisition time, service and review time, operator cost, tool and
vendor cost, fees, refunds, chargebacks, tax reserve, regulatory reserve,
bypass, disintermediation, cold-start loss, competitive pressure, repeat orders,
capacity, cash, sales and collection timing, and the evaluation horizon.

The 15% tax value is merely a conservative reserve assumption. It is not a tax
rate determination. The payment fee and settlement delay are not provider
quotes. USD test prices do not establish that USD charging is available to
AEAN. Zero cash acquisition spend does not mean free acquisition because the
model separately charges operator acquisition time.

## Evidence replacement order

1. Use the consented zero-spending research pilot to measure acquisition,
   research, review, rework and support minutes; no paid service is implied.
2. Record the customer's accepted outcome and delayed corrections, complaints
   and rework.
3. Before any paid test, complete the `paid_advisory` readiness controls,
   obtain provider facts, independently review customer terms and tax handling,
   and receive separate spending and external-action authority.
4. For an authorized paid cohort, replace price, fees, refunds, delivery effort,
   cash timing and repeat behavior with dated records. Retain base and adverse
   cases.
5. Stop or redesign if fully loaded contribution is non-positive, cash fails,
   capacity is exceeded, or adverse-case economics fail the frozen threshold.

## Reproduction

```powershell
$env:PYTHONPATH='.'
python -m scripts.economic_model verify `
  --input data/economics/software_selection_economic_model_v1.json `
  --receipt evaluation/economic_model_v1/receipt.json
```

The input SHA-256 in the frozen receipt is
`a6905fa776a2bbc74ea61eda0327249a639a2b0b43e73920b06ce4aa725ac0e8`.
Changing any assumption invalidates replay equality and requires a new protocol
or receipt rather than overwriting this result.
