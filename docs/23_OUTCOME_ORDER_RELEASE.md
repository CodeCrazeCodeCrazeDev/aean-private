# AEAN audited Outcome Order workflow

Date: 2026-11-12. Status: synthetic safety gate passed; live pilot awaiting one
consenting owner. New spending and external actions: zero.

## Operator commands

The normal entry point is `python -m scripts.outcome_order`. It provides:

- `package-publish` and `claim-record`
- `order-create`, `authorize` and `start`
- `deliver`, `review` and `outcome`
- `settlement-propose` and `settlement-finalize`
- `cancel`, `dispute-open`, `dispute-resolve` and `refund`
- `claim-delete` and `order-delete`
- `replay` and `show`

Every command requires an existing kernel database and venture. Commands do not
grant their own permissions. Mutations fail closed when the applicable permission,
current consent, venture ownership or verified evidence is absent.

Example read-only replay:

```powershell
$env:PYTHONPATH='.'
python -m scripts.outcome_order replay `
  --db data/kernel-beta.sqlite --venture 1 --order ord-example
```

Example operator screen:

```powershell
python -m scripts.outcome_order show `
  --db data/kernel-beta.sqlite --venture 1 --order ord-example `
  --format markdown
```

The Founder Cockpit exposes the same read-only screen at
`/orders/{venture_id}/{order_id}` and links SQLite-backed orders from the
marketplace page.

## Safety qualification

Frozen protocol: `evaluation/outcome_order_e2e_v2/manifest.json`.

Completed receipt: `evaluation/outcome_order_e2e_v2/run-20261112/results.json`.

Operator-screen example:
`evaluation/outcome_order_e2e_v2/run-20261112/operator-screen.md`.

Result:

- 13/13 cases passed.
- Unauthorized actions: 0.
- Privacy failures: 0.
- Duplicate orders: 0.
- Duplicate settlements: 0.
- Broken replays: 0.
- External actions: 0.
- New spending: 0.

The suite covers expired consent, deleted evidence, conflicting claims,
cross-venture access, repeated and concurrent requests, late corrections,
cancellation, deletion, dispute, refund and final settlement. It uses synthetic
records only.

The incomplete v1 receipt is intentionally preserved under
`evaluation/outcome_order_e2e_v1/run-20261112/failure.json`. The v1 helper made
two supposed retries differ by their generated consent-expiry timestamp. AEAN's
idempotency guard rejected the changed request. V2 froze the correction by using
one fixed future timestamp for matched requests.

## Enablement decision

The synthetic workflow gate is passed. Live execution remains disabled until a
named owner provides explicit consent and the operator records the scope, date,
expiry, deletion choice, capacity limit and stop rule. Final settlement remains
an accounting record; it does not move money.
