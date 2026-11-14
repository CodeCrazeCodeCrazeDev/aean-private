# Gate-A independent technical review handoff v1

Date: 2026-11-14. Protocol: `gate-a-technical-review-v1`.

This handoff closes an interface gap, not an evidence gap. It gives an
independent human reviewer a hash-bound request and a structured response for
the two synthetic engineering controls currently awaiting review:

1. `deletion_and_correction_procedure`; and
2. `no_commerce_execution_boundary`.

The request binds the frozen `gate-a-technical-evidence-v1` receipt by SHA-256
and requires the reviewer to check source hashes, run the receipt verifier and
focused replay, inspect deletion residuals and the no-commerce boundary, seek
counterexamples, and record residual risks.

## Files

- request: `audit/gate_a_technical_review_request_v1.json`
- blank response: `templates/gate_a_technical_review_response_v1.json`
- validator and renderer: `scripts/gate_a_technical_review.py`
- executable checks: `tests/test_gate_a_technical_review.py`

The blank response is intentionally incomplete. Copy it outside the repository
before a reviewer fills it. A qualifying response must name a reviewer alias,
describe competence and conflicts, attest an independent-external relationship,
complete every requested check, and record a verdict, findings and residual
limits for both controls. AEAN records that independence as
`self_attested_unverified`; it does not certify identity, qualifications or
organizational independence.

## Review sequence

```powershell
$env:PYTHONPATH='.'
python -m scripts.gate_a_technical_review verify
python -m scripts.gate_a_technical_review render
python -m scripts.gate_a_technical_review pack --out-dir <new-review-packet-directory>
python -m scripts.gate_a_technical_review verify-packet --packet-dir <review-packet-directory>
python -m scripts.gate_a_technical_evidence verify
python -m scripts.gate_a_technical_evidence replay
Copy-Item templates/gate_a_technical_review_response_v1.json <private-response-path>
python -m scripts.gate_a_technical_review check-response --response <private-response-path>
```

`pack` copies only the explicit repository evidence allowlist into a new
directory and writes `packet_manifest.json`. It refuses to overwrite a path and
does not scan or include operator intake files, customer records, venture data
or `data/private`. `verify-packet` rejects missing, modified or unexpected
files and checks the request → receipt → pinned-source hash chain. The reviewer
should run it before reviewing.

Do not commit a completed response if it contains reviewer personal data. A
complete accepted response is only eligible for the existing kernel evidence-
binding workflow. It does not itself create a commercial-readiness record.

## Preserved boundary

The request, template and validator all retain these facts:

- commercial-readiness records created: **false**;
- Gate A passed: **false**;
- recruitment authorized: **false**;
- pilot execution authorized: **false**;
- external actions authorized: **false**;
- payment authorized: **false**;
- legal clearance: **false**; and
- new spending: **0**.

Technical review cannot substitute for the separate data-role/ODPC and
recruitment-method professional reviews. Synthetic tests also do not prove
customer benefit, production security or entrepreneurial competence.
