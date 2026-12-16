# Static audit findings 0001

Date: 2026-12-16
Base inspected: `847562c927f82dcc7d6105e3490226602a2a6bdb`
Status: REPOSITORY STATIC REVIEW ONLY; no tests executed.

## Finding F-001 — vacuous epoch-curve assertion

File: `tests/test_nad_micro_competition.py`, line 98 at the inspected base.
Observed assertion:

```python
assert len(row["train_nll_curve"]) == expected_epochs or True
```

Because the right-hand operand is always true, the assertion can never fail. It does not verify that the reported training curve length matches the rung actually completed. This weakens a test that is intended to validate successive-halving checkpoint/rung integrity.

Recommended repair in a separate reviewed change:
- Replace the expression with a direct equality assertion after confirming the correct expected epoch count for each rung.
- Add explicit tests for eliminated arms (rung 1) and survivors (rung 2).
- Verify checkpoint metadata and curve length agree.
- Run the focused test and record the exact environment and output.
- Do not rewrite the already committed historical screen result or its artifact hash.

Disposition: OPEN; not patched in this checkpoint because no local checkout/test run was available.

## Scope boundary

This finding concerns test quality only. It does not invalidate the measured screen by itself, but it means the test suite does not fully assert the claimed epoch-curve invariant. No claim is made that the source is malicious or that the recorded 60 checkpoint hashes are wrong.

Other important limitations remain: no clean environment install, no local tests, no checkpoint loads, no independent reproduction and no secrets scan have been performed by the replacement workflow.
