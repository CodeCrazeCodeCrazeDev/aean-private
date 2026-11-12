# Onboarding records v1

Contract: `onboarding-records-v1`. Status: implemented as the
operator-maintained intake record for the pre-package vendor funnel.

## Why

`onboarding-status-v1` derives where each expert stands in the
*package* lifecycle — but an expert only appears there once they
register a package. Recruiting (the pilot's binding constraint)
happens upstream: applications arrive, get screened, get accepted or
rejected, often without ever reaching a package. This store records
that funnel.

## Records

```text
receive(application_id, applicant_alias, channel, note)
   applied ──► screening ──► accepted | rejected | paused | withdrawn
              paused ──► screening | withdrawn
```

- `application_id` slug, `applicant_alias` (aliases only — never
  names/emails/phones), `channel`, append-only `events`.
- `receive` is idempotent on `application_id` (same alias+channel
  returns the record; different fields = error).
- Terminal states never reopen: `accepted`, `rejected`, `withdrawn`
  are ends — a reopened prospect is a new application.

## Surface

`get`, `list(state=None)`, `summary()` (per-state counts). Every
mutation emits a hash-chained kernel event when an Operator is bound.
Persistence: JSON, fail-closed load into `load_report`.

## Honesty rules

1. Records are operator-made claims about intake state — this module
   stores them faithfully and validates the lifecycle; it does not
   verify identity or consent.
2. `summary()` is advisory-only; `mutates:false`, `authorizes:false`.
3. PII is structurally out of scope: `applicant_alias` must be an
   alias; the spec and validator both say so.
