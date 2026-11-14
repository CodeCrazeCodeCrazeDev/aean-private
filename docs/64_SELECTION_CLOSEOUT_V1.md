# Selection closeout v1

Date: 2026-11-14. Contract: `selection-closeout-v1`.
Module: `ops/selection_closeout.py`.
Executable checks: `tests/test_selection_closeout.py`.

## Outcome

`selection-closeout-v1` is the Directive-14 tail of the software-selection
pilot: it records the customer-facing outcome of a reviewed
recommendation and emits the continue/redesign/terminate evaluation —
the steps that previously had no code path.

## What it does

- `record_outcome` appends one hash-chained kernel event
  (`selection_pilot_outcome`) for a selection case whose result was
  operator-reviewed **and approved**. Rejected recommendations cannot
  take customer outcomes — they were never delivered.
- `closeout_report` is read-only: it joins the case, latest result,
  human review and outcome events into the pilot measurements (review
  decision, customer response, delivery effort minutes, delivery cash by
  currency) plus a conservative recommendation:
  `withdrew_consent → terminate`; `accepted + approved → continue`;
  `rejected/purchased_independently → redesign`; otherwise
  `collect_more_evidence`.

## Safety boundary

Writes are kernel events only — no customer contact, no purchase, no
provisioning, no payment. `payment_executed`/`purchase_authorized`/
`commercial_viability_established` are structural `False`: one pilot
cannot establish commercial viability. Customer responses are
operator-recorded attestations (`reported_by_source`-class evidence),
not verified purchases.

## Commands

```python
from ops.kernel import Operator
from ops.selection_closeout import record_outcome, closeout_report

op = Operator("data/kernel-beta.sqlite")
record_outcome(op, venture_id, case_id, result_id=result_id,
               customer_response="accepted_recommendation",
               delivery_effort_minutes=45, actor="operator")
closeout_report(op, venture_id, case_id)
```

## Next gate

Unchanged: the records only become real evidence when a consenting
customer exists (`docs/27_SOFTWARE_SELECTION_PILOT.md`).
