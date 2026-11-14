# Goal directive coverage v1

Date: 2026-11-14. Contract: `goal-directives-v1`.
Machine record: `audit/goal_directives_v1.json`.
Verifier: `scripts/goal_directives.py`.
Executable checks: `tests/test_goal_directives.py`.

## Outcome

`goal-directives-v1` maps the owner's 15 directives plus the final
execution order onto repository artifacts — 90 path-checked references —
with an honest per-directive verdict: what exists, what is measured,
what is unresolved, and what validation is still required.

It is a coverage audit, not a capability claim. The global verdict pins
the truth: `real_world_entrepreneurial_competence_demonstrated: false`,
`real_customers: 0`, `real_transactions: 0`, `0/20` qualified domains,
arm A (deterministic rules + statistical beliefs) remains operating
policy, and the critical path is operator-gated.

## Headline findings

- **Fully instrumented, blocked on customer**: D14 — the entire
  first-experiment pipeline exists (consent → verified evidence →
  comparison → review → report → outcome → reconciliation →
  recommendation); zero real customers.
- **Implemented + tested**: D3 decision science (including the fail-closed
  four-source decision envelope), D6 safety kernel, D7's bounded local Outcome
  Package workflow, and D9 controlled learning (gated, never promoted). D7 has
  zero real orders or payments.
- **Spec-covered only**: D1 competence definition, D10 transfer
  (0/20 domains).
- **Measured synthetic negative**: D2 world representation — four executable
  candidates were compared with fixed policies and paired seeds; richer state
  detected shifts, but detection did not improve utility, so the simplest
  relational snapshot remains selected. This is not real-world validation.
- **Partial**: D8 enterprise OS (three fragmented storage families; a read-only
  structural audit exists, but no cross-store atomic transaction, semantic
  reconciliation, crash recovery or migration qualification), D12 expansion
  model (stage 0 unmet), D15 artifacts (spec-bound).
- **Partial measured**: D11 marketplace independence — five local read
  surfaces survived an injected Brain outage; six production surfaces and all
  real transactions remain unqualified.
- **Adhered**: D13 resource constraints.

## Execution-order assessment

Eleven of twelve steps are done or done-synthetic; the twelfth —
first controlled commercial experiment — is blocked on one consenting
customer; the thirteenth — next-investment decision — follows it.

## Commands

```powershell
$env:PYTHONPATH='.'
python scripts/goal_directives.py verify
python scripts/goal_directives.py show
python -m pytest tests/test_goal_directives.py -q
```

## Safety boundary

The audit grants nothing: all authority flags false, simulated results
never counted as real, and `verify` fails closed on directive reorder,
status drift, missing artifact paths, inflated verdicts, or weakened
honesty fields.
