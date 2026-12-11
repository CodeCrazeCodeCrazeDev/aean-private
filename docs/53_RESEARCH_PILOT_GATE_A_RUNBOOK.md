# Research-pilot Gate A runbook

**Status:** review mechanism implemented; actual Gate A not passed.

**Scope:** one zero-spending, manually delivered software-selection pilot.

**Current facts:** zero consenting owners, zero real pilot outcomes, no legal
clearance and no external-action authority.

This runbook turns the seven research-pilot controls in
`commercial-readiness-v1` into an operator procedure. It does not supply the
missing evidence. A template, repository document or passing test must never be
recorded as proof of a real professional determination, participant consent or
external event.

Get the unified read-only matrix at any time with:

```powershell
$env:PYTHONPATH='.'
python -m scripts.gate_a_status status
python -m scripts.gate_a_status render
```

The `status` command exits nonzero until Gate A actually passes. Its current
five fact-blocked controls and two review candidates are a checklist, not an
authorization or a substitute for kernel readiness records.

## 1. The seven controls

| Control | Accepted `evidence_kind` | Minimum acceptable evidence | Current repository state |
|---|---|---|---|
| Consent and withdrawal | `internal_procedure` or `professional_review` | reviewed procedure plus a separate active owner-specific consent before data collection | `gate-a-participant-pack-v1` draft exists with unresolved operator facts; no owner consent |
| Data role and ODPC assessment | `professional_review` only | assessment for the actual pilot facts by an applicable qualified reviewer | `gate-a-review-inputs-v1` brief exists with 14 unresolved facts; no professional review |
| Privacy notice | `internal_procedure` or `professional_review` | participant-facing purpose, data, access, retention, correction, deletion, transfer and complaint terms | `gate-a-participant-pack-v1` draft exists with unresolved operator facts and no independent review |
| Deletion and correction procedure | `test_receipt` or `professional_review` | tested deletion/correction behavior and honest residual-data limits | `gate-a-technical-evidence-v1` is a replayable candidate receipt; independent human review not completed |
| Direct-marketing assessment | `authoritative_source` or `professional_review` | reviewed basis for the exact recruitment channel, or justified not-applicable finding | `gate-a-review-inputs-v1` brief exists with 14 unresolved facts; channel not selected/approved |
| Incident and complaint route | `internal_procedure` or `professional_review` | named operator, reachable route, triage/stop/escalation procedure and retention rules | `gate-a-participant-pack-v1` enforces the procedure; named routes and retention remain absent |
| No-commerce execution boundary | `test_receipt` only | evidence that the pilot cannot purchase, contact vendors, provision, install or pay | `gate-a-technical-evidence-v1` is a replayable candidate receipt; independent human review not completed |

`not_applicable` is allowed only for the controls encoded that way in
`ops/commercial_readiness.py`, and it requires evidence and review. It is not a
shortcut for a missing determination.

The service now rejects an evidence kind that is too weak for its control and
rechecks older database rows during every assessment. A previously recorded
internal procedure therefore cannot be silently reused as an ODPC assessment,
deletion test receipt, direct-marketing basis or no-commerce test receipt.
Every readiness report must also be independently reviewed by a registered
`verifier`; a `professional_review` record must name that same bound verifier.
The repository role and identity binding prevent self-attribution, but do not
prove the person's professional qualification. The source artifact must carry
the applicable credentials and scope for human inspection.

The candidate technical receipt is in
`audit/gate_a_technical_evidence_v1.json`. Verify and replay it before review:

```powershell
python -m scripts.gate_a_technical_evidence verify
python -m scripts.gate_a_technical_evidence replay
```

Do not record either control in `commercial-readiness-v1` merely because this
receipt verifies. The independent verifier must review what the tests cover,
what they do not cover, and the residual-data limitations, then create and
commit a separate report bound to this exact receipt version.

The participant-facing procedure draft is
`templates/gate_a_participant_pack_v1.json`. Its check must report zero blockers
before rendering, and the rendered result must then receive independent review:

```powershell
python -m scripts.gate_a_participant_pack check --input <completed-pack.json>
python -m scripts.gate_a_participant_pack render --input <completed-pack.json>
```

The current repository template has 20 blockers and is not participant-ready.

Data-role and recruitment facts belong in
`templates/gate_a_review_inputs_v1.json`. The check remains nonzero until both
briefs are ready to send to an applicable qualified reviewer:

```powershell
python -m scripts.gate_a_review_inputs check --input <completed-brief.json>
```

The current template has 14 data-role blockers and 14 recruitment blockers.
Zero blockers does not determine controller/processor role, ODPC registration,
DPIA or direct-marketing applicability and does not authorize an invitation.

Rather than editing the protected source contracts directly, copy and complete
`templates/gate_a_operator_intake_v1.json`. It allows exactly 46 operator facts
and derives the shared participant-readiness fact after validating the pack:

```powershell
python -m scripts.gate_a_operator_intake questionnaire --input <private-intake.json>
python -m scripts.gate_a_operator_intake check --input <private-intake.json>
python -m scripts.gate_a_operator_intake assemble --input <private-intake.json> --out-dir <private-review-folder>
```

After `assemble` succeeds, create the two reviewer packets with:

```powershell
python -m scripts.gate_a_review_packets assemble --input <private-review-folder> --out-dir data/private/gate-a-review-packets/<date>
python -m scripts.gate_a_review_packets verify --out-dir data/private/gate-a-review-packets/<date>
```

The packets are private review candidates. The operator sends them; the agent
does not contact reviewers, record consent, create readiness records or grant
any authority.

Keep the completed intake and assembled packet in an access-controlled private
location because they contain real operator routes and processing facts.

## 2. Prepare real evidence

For each control, the operator must:

1. identify the actual pilot facts, jurisdiction and recruitment method;
2. obtain the applicable source, procedure, qualified review or test receipt;
3. store the source artifact inside the correct venture;
4. have a separate registered verifier review the report;
5. commit the reviewed report;
6. record the control with a review/expiry time and source/report binding.

The control record is JSON with this shape:

```json
{
  "control_name": "consent_and_withdrawal",
  "determination": "present",
  "jurisdiction": "KE",
  "evidence_kind": "internal_procedure",
  "source_id": "replace-with-real-reviewed-source-id",
  "report_id": 0,
  "reviewed_by": "replace-with-reviewer-identity",
  "reviewed_at": 0,
  "expires_at": 0,
  "notes": "State exactly what was reviewed, its limits and the actual pilot facts."
}
```

Zeros and placeholders above are schema illustrations, not valid evidence.
Never copy them into a readiness record.

Record one independently supported control at a time:

```powershell
$env:PYTHONPATH='.'
python -m scripts.commercial_readiness record `
  --db <kernel-db> --venture <venture-id> `
  --record <reviewed-control.json> `
  --idempotency-key <stable-control-key>
```

Validate a drafted control without writing it first. `check` runs the same
schema, evidence-kind, report/source/verifier binding, idempotency and
active-control checks as `record`, and returns `ready_to_record` or
`would_replay` without creating a record or event:

```powershell
$env:PYTHONPATH='.'
python -m scripts.commercial_readiness check `
  --db <kernel-db> --venture <venture-id> `
  --record <reviewed-control.json> `
  --idempotency-key <stable-control-key>
```

Corrections must explicitly supersede the current control record. Missing,
unresolved, rejected, expired, unavailable or changed evidence blocks the gate.

## 3. Assess the exact snapshot

```powershell
python -m scripts.commercial_readiness assess `
  --db <kernel-db> --venture <venture-id> --stage research_pilot
```

The result must have:

```json
{
  "status": "ready_for_human_review",
  "blocker_count": 0,
  "human_review": {"status": "not_reviewed"},
  "readiness_only": true,
  "authority_granted": false,
  "payment_authorized": false,
  "legal_clearance": false,
  "pilot_execution_authorized": false
}
```

Copy the returned `control_snapshot_hash` into the review command. Do not review
an assessment from memory, a screenshot or an earlier run.

## 4. Bind the operator review

The operator may approve or reject the current documentation snapshot:

```powershell
python -m scripts.commercial_readiness review `
  --db <kernel-db> --venture <venture-id> --stage research_pilot `
  --decision approved `
  --expected-snapshot-hash <hash-from-current-assessment> `
  --reviewed-by <operator-identity> `
  --notes "Approved for consent discussion and bounded pilot planning only." `
  --idempotency-key <stable-review-key>
```

The service refuses a blocked assessment or a changed hash. A repeated key with
the same payload replays; a different payload is rejected. The event chain
records the review. A later correction, expiry or evidence change makes the
review `stale` automatically.

An `approved` review still means only that the required documents were current
enough for the operator's next decision. It does not grant legal clearance,
contact permission, owner consent, payment authority or pilot-execution
authority.

## 5. Owner-specific consent remains separate

Only after the documentation snapshot is approved may the operator invite a
participant through the reviewed recruitment method. A willingness to discuss
the pilot is not consent. Before any non-public business data enters AEAN,
record the owner's identity/authority, scope, excluded data, viewers, purpose,
expiry, retention/deletion choice, withdrawal route and operator confirmation.

Immediately before each applicable action, recheck:

- the Gate-A review is current rather than stale;
- owner consent is active and covers the data/action;
- the venture owns every record;
- the zero-spending and no-commerce boundary still holds;
- required evidence has not been corrected, deleted or expired.

Stop on withdrawal, expiry, deletion request, complaint, ownership/privacy
failure, changed readiness evidence or any attempted purchase, payment, vendor
contact, installation or provisioning.

## 6. Incident and complaint route

Before recruitment, replace these blanks in the participant-facing notice:

- named operator: __________
- participant contact route: __________
- expected acknowledgment time: __________
- escalation/qualified-review route: __________
- incident record location and retention period: __________

On a complaint or suspected incident: stop new processing, preserve the minimum
necessary audit evidence, restrict access, acknowledge through the agreed route,
assess deletion/correction obligations, reopen affected conclusions and record
the disposition. Do not promise deletion from backups, exports or systems AEAN
does not control.

## 7. Current decision

The engineering mechanism is ready for real evidence records and an operator
decision. Gate A itself remains blocked because the actual-pilot data-role/ODPC,
privacy, recruitment and incident-route evidence has not been committed and no
owner has consented. The next valid action is preparation/review of those
records—not customer-data collection or pilot execution.
