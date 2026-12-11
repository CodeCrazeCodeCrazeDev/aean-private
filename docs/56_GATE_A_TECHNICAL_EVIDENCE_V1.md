# Gate-A technical evidence v1

Date: 2026-11-13. Protocol: `gate-a-technical-evidence-v1`.

This is a replayable **synthetic engineering test receipt** for two of the
seven research-pilot documentation controls:

1. deletion and correction behavior; and
2. the no-commerce execution boundary.

It is a candidate source for independent human review. It is not a completed
commercial-readiness record, professional opinion, participant consent, legal
clearance or authorization to recruit or execute a pilot.

## Evidence bound by the receipt

The receipt pins the current outcome-order, software-selection and commercial-
readiness implementations; their focused tests; the D13 boundary contract; and
two previously frozen synthetic result suites. Hash or manifest drift fails
verification.

The 12 focused tests cover:

- corrections pausing dependent work and requiring reauthorization;
- consent withdrawal and deletion stopping active work;
- redaction with a minimal non-content tombstone;
- stale/deleted evidence blocking reuse;
- expired consent and cross-venture access denial;
- advisory comparison without purchase or provisioning;
- readiness documentation granting no authority; and
- rejection of invented pilot or commerce claims.

The measured run passed 12/12 in 5.114 seconds wall-clock (pytest summary: `12 passed in 2.66s`). The receipt stores the
SHA-256 of test output rather than raw terminal output. No reserved evaluation
cases were opened, no external action was performed and new spending was zero.

## Current boundary

`review_status` remains `awaiting_independent_human_review`, and
`eligible_for_commercial_readiness_record` is false. A separate registered
verifier must inspect the scope, source hashes, test meaning and residual-data
limits. The data-role/ODPC assessment still requires an applicable qualified
reviewer. These technical tests cannot satisfy that professional control.

## Verify and replay

```powershell
$env:PYTHONPATH='.'
python -m scripts.gate_a_technical_evidence verify
python -m scripts.gate_a_technical_evidence replay
```

Replay executes only the 12 named synthetic pytest nodes. It does not retrain a
model, open held-out customer cases, contact anyone, or change the frozen
receipts.
