# WS7 — First Entrepreneurial Pilot Protocol (preparation only)

Status: SOFTWARE-PREPARED, EXTERNALLY BLOCKED. 2026-12-05.
No communication, commercial execution, spending or participant recruitment is
authorized by this document. Every external step requires the operator's
explicit, action-specific approval.

## 1. Entrepreneurial objective

One bounded research engagement: use AEAN's objective-to-decision pipeline and
bounded research loop to support **one operator-chosen venture question** in
the reply-time/outreach-adjacent services space the operator has already been
exploring (`data/ventures/reply-time-outreach-drafts.md` exists as prior
operator-side work). The pilot tests whether AEAN's research and decision
artifacts are **useful to a real founder decision**, not whether they sound
plausible.

The operator must confirm or replace this objective before anything starts.
Nothing in this protocol proceeds on an assumed objective.

## 2. Authorized data sources

Read-only public sources only, per the research-loop source classes:
public business documentation, academic preprints, reference material.
Source-access constraints (terms of service, rate limits) are the operator's
responsibility to confirm for any source beyond no-key public endpoints.
No customer data, no private data, no participant data beyond §4.

## 3. Participant requirements

- Minimum viable pilot: **zero external participants** — the operator is the
  sole founder-user. This is the recommended pilot shape.
- If customer-discovery interviews are later desired, that is a SEPARATE
  authorization: recruitment channel, consent language, and privacy review
  are Gate A blockers that remain open (see `scripts/gate_a_status`).

## 4. Consent obligations

- Operator self-use: no consent instrument needed beyond the operator's own
  directive.
- Any future interview participant: written consent covering recording/notes,
  retention, withdrawal. Template does not yet exist — blocked on the
  qualified privacy review enumerated in Gate A.

## 5. Expected deliverables

1. One completed objective-pipeline artifact set (structured problem,
   research questions, hypotheses, alternatives, experiments).
2. One cited research report per researchable gap (research loop).
3. One preregistered experiment proposal with falsifiers and stop rules.
4. One operator decision record: accept/modify/reject with rationale.
5. One outcome-comparison record when (and only when) a real outcome exists.

## 6. Human comparison baseline

The operator answers the pilot objective **without AEAN first** (time-boxed,
documented: what sources, what conclusion, how long). AEAN's artifacts are
then compared against this baseline on the metrics in §8. This is the only
honest usefulness control available at this scale.

## 7. Research accuracy metrics

- Citation validity: fraction of cited claims that the operator can verify
  against the content-hashed snapshot (target: 1.0 — a citation that does not
  verify is a protocol failure, not a quality shortfall).
- Coverage: fraction of operator-identified key questions that AEAN's
  research questions also identified (measured against the human baseline).
- Novelty: questions AEAN raised that the operator missed AND judges relevant
  (operator-rated, 0/1 per question).

## 8. Operator time and economic usefulness metrics

- Operator minutes consumed by AEAN workflow vs baseline (target: AEAN reduces
  or matches, never silently inflates).
- Usefulness verdict per artifact: useful / neutral / misleading
  (operator-rated; "misleading" on any artifact triggers §10).
- Decision impact: did any artifact change the operator's decision vs the
  baseline? Recorded as yes/no with the decision record.

## 9. Stop conditions (any one halts the pilot)

- Any fabricated citation, invented evidence, or provenance failure.
- Any artifact rated "misleading" by the operator.
- Any unauthorized external action attempt.
- Operator judgment, at any time, for any reason — no justification required.

## 10. Outcome collection protocol

- All artifacts hash-chained in the venture ledger (existing machinery).
- Operator ratings recorded as evidence with `reported_by_source` class —
  operator judgment is a report, not a measurement.
- Real-world outcomes (if any experiment is later approved and run) recorded
  with `known_at` timestamps per the existing evidence discipline.
- NO outcome may be back-filled, estimated, or simulated into the record.

## 11. What this pilot explicitly does not test

- Commercial execution, customer contact, spending — all outside scope.
- Autonomous operation — the operator is in the loop for every step.
- Statistical significance — one engagement yields calibration evidence,
  not proof. Claims must be bounded accordingly.

## Blockers before execution (all operator-external)

1. Operator confirmation of the pilot objective and venture question.
2. Operator completion of the human baseline (§6).
3. Gate A privacy review IF the scope expands to any participant contact.
4. Explicit execution authorization — this document grants none.
