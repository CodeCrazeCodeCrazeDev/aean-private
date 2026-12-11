# Outcome order ord-69671d18d14640ba

- Status: **settled**
- Venture: `1`
- Contract hash: `987f9d2fbabb087cb718a07a031ddb6c7a3a46fecff96bd1eda3dd735692d362`
- Consent: `active` (expires: 1893456000.0)
- Event chain: valid

## Contract

```json
{
  "customer_id": "synthetic-customer",
  "package_hash": "de3a905256f749aa82c50b56d7a0470d7b2a8d68a2216897d2341adde6b18e99",
  "package_id": "synthetic-manual-callback-plan",
  "package_version": 1,
  "terms": {
    "acceptance_criteria": "operator verifies each row",
    "authorized_budget": 0,
    "consent_expires_at": 1893456000,
    "consent_ref": "synthetic-consent",
    "consent_status": "active",
    "currency": "KES",
    "deadline": "2026-11-20",
    "goal": "produce a reviewed callback plan"
  }
}
```

## Evidence and corrections

| Decision | Claim | Subject | Value | State | Verification | Source |
|---|---|---|---|---|---|---|
| acceptance | capacity | delivery capacity | 2 units | active | verified | source-capacity |
| authorization | budget | authorized budget | 0 units | active | verified | source-budget |
| authorization | capacity | delivery capacity | 2 units | active | verified | source-capacity |
| outcome | outcome-retry-settle | delivery result | 1 units | active | verified | source-outcome-retry-settle |
| quote | budget | authorized budget | 0 units | active | verified | source-budget |
| quote | capacity | delivery capacity | 2 units | active | verified | source-capacity |

Corrections:
- None recorded.

## Approval, budget and task

- Budget cap: 0.0 KES
- Task status: done
- Cost incurred: 0.0
- Budget reserved: 0.0
- Reauthorization reviews: 0

## Delivery and acceptance

- Delivery receipts: 1
- Acceptance decision: accept
- Outcome records: 1
- Open disputes: 0
- Refund records: 0
- Settlement candidates/finals: 1/1
- Deletion records: 0
