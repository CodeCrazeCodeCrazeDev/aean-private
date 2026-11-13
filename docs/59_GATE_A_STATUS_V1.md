# Gate-A status v1

## Outcome

`gate-a-status-v1` is a read-only, machine-checked view of all seven research-
pilot controls. It validates the three upstream Gate-A source contracts and
derives one control matrix without copying participant values into its output.

The current result is:

| Measure | Current value |
| --- | ---: |
| Controls | 7 |
| Satisfied through kernel readiness records | 0 |
| Blocked on operator or external-review facts | 5 |
| Awaiting independent human review | 2 |
| Owner consent records | 0 |
| New spending | 0 |

The five blocked controls are consent/withdrawal, data-role and ODPC
assessment, privacy notice, direct-marketing assessment, and the incident and
complaint route. The deletion/correction and no-commerce technical receipts
are replayable candidates, but neither has independent human review or a
kernel readiness record.

## Commands

From the repository root:

```powershell
$env:PYTHONPATH='.'
python -m scripts.gate_a_status status
python -m scripts.gate_a_status render
```

`status` deliberately exits nonzero while Gate A is blocked. A valid status
contract means only that the mapping and upstream sources are internally
consistent. It does not mean that any control passed.

## Safety boundary

The command does not mutate a database, create evidence, record owner consent,
contact anyone, perform legal interpretation, authorize recruitment, run a
pilot, make a payment, or grant execution authority. Blocker output contains
field names only. Actual values remain in their source templates and inherit
their access restrictions.

The source contract is `audit/gate_a_status_v1.json`; the implementation is
`scripts/gate_a_status.py`; and executable checks are in
`tests/test_gate_a_status.py`.

Use `gate-a-operator-intake-v1` for the next step. It accepts the 46 actual
operator-entered facts without allowing consent, review, readiness or authority
fields to be set. See `docs/60_GATE_A_OPERATOR_INTAKE_V1.md`.
