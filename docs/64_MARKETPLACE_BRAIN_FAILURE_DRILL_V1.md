# Marketplace Brain-failure drill v1

Date: 2026-11-14. Protocol: `marketplace-brain-failure-drill-v1`.

The master mandate requires the commercial platform to remain independently
governable and available when the experimental AEAN Brain fails. Architecture
prose is not evidence of that property, so this contract injects a hard
`BrainClient` failure and compares the same synthetic marketplace state before
and during the outage.

## Measured bounded result

The drill covers five implemented local read surfaces:

1. organization directory;
2. listed product catalog;
3. quote history;
4. work-order history; and
5. settlement-instruction history.

All five remained available and identical while the Brain constructor raised
the injected outage. Loading the reads changed none of the marketplace data
files. The single synthetic settlement instruction had amount `KES 0` and
`payment_executed: false`. No external action or real customer record was used.

## Explicitly unqualified

This drill does **not** qualify:

- customer authentication availability;
- existing subscription availability;
- payment-record availability;
- product-entitlement availability;
- customer-data access availability; or
- production core-marketplace availability.

Those surfaces are absent, specification-only, or outside this bounded local
fixture. A real transaction and an independent production failure exercise
remain required. The result therefore does not establish a commercially
independent marketplace.

## Reproduce

```powershell
$env:PYTHONPATH='.'
python -m scripts.marketplace_brain_failure_drill verify
python -m scripts.marketplace_brain_failure_drill replay
```

The frozen receipt is `audit/marketplace_brain_failure_drill_v1.json`; the
implementation is `scripts/marketplace_brain_failure_drill.py`; executable
checks are in `tests/test_marketplace_brain_failure_drill.py`. Replay builds a
fresh temporary synthetic marketplace and compares its normalized result with
the frozen receipt. New spending remains zero.
