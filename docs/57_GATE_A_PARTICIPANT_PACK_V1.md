# Gate-A participant pack v1

Date: 2026-11-13. Protocol: `gate-a-participant-pack-v1`.

This package defines the participant-facing consent procedure, privacy notice
and incident/complaint procedure for the bounded software-selection research
pilot. It is a **draft that is not ready for participant use**.

The machine-readable template is
`templates/gate_a_participant_pack_v1.json`. It includes the pilot purpose,
minimum business-data categories, prohibited sensitive data, access roles,
residual deletion limits, required consent fields, incident states and the
no-commerce boundary. It deliberately leaves actual operator facts blank.

## Current result

The template is structurally valid but has 20 blockers. They cover:

- named operator and confirmed participant contact route;
- acknowledgment time and escalation route;
- incident-record location and retention period;
- confirmed actual processing environment;
- retention period after final follow-up;
- correction, deletion and complaint routes;
- maximum consent duration, withdrawal route and confirmation method; and
- matching participant/operator/escalation incident routes.

Until these are supplied and confirmed, `check` exits nonzero and `render`
refuses to produce a participant notice. Placeholder text such as `TODO`,
`example` or `replace` is treated as missing.

## Boundaries

Even a completely filled pack is only a candidate for independent review of
three `internal_procedure` controls:

1. `consent_and_withdrawal`;
2. `privacy_notice`; and
3. `incident_and_complaint_route`.

This package cannot record owner consent, professional review, a commercial-
readiness record, Gate-A passage, legal clearance or pilot authority. Those
states remain separate and kernel-bound. Data-role/ODPC and recruitment-method
assessments, review of the technical receipt, and later owner-specific consent
remain external blockers.

## Operator use

Copy the template to a venture-controlled working location, replace only the
null operator facts with reviewed real information, and set
`details_confirmed_by_operator` and
`actual_processing_environment_confirmed` only after checking them.

```powershell
$env:PYTHONPATH='.'
python -m scripts.gate_a_participant_pack check --input <completed-pack.json>
python -m scripts.gate_a_participant_pack render --input <completed-pack.json>
```

Send the rendered notice for independent review before using it with a
participant. Do not paste participant data into the template or repository.
Owner-specific consent belongs in the separately authorized venture record only
after the documentation gate is reviewed.
