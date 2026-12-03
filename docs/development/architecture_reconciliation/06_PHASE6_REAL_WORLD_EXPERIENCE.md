# Phase 6 — Real-world entrepreneurial experience (AEAN-ARQ-001)

Status date: 2026-12-03. STATUS: **BLOCKED_EXTERNAL** — measured via the
repository's own authoritative instrument, not asserted.

## Authoritative measurement [MEASURED]

`python -m scripts.gate_a_status status` (exit nonzero — Gate A NOT passed):
- 7 controls total: **5 fact-blocked, 2 awaiting independent review**
- 0 consenting owners, 0 real pilot outcomes, no legal clearance,
  no external-action authority (docs/53 runbook current facts)
- 20 unresolved operator facts in the participant pack template
  (operator identity, consent windows, withdrawal/incident/complaint
  routes, retention periods, processing environment)
- 14 unresolved facts in the reviewer-inputs brief (data role, ODPC
  assessment, recruitment channel)

## Operator action checklist (the Phase-6 deliverable)

Ordered; items 1-4 are pure operator decisions, no agent action possible:

1. **Operator identity facts** — fill `templates/gate_a_participant_pack_v1.json`:
   operator alias, contact routes, acknowledgement hours, escalation route,
   incident record location and retention. (20 blocker fields, listed by
   `gate_a_status status`.)
2. **Recruitment channel decision** — select and document the exact owner
   recruitment channel in `templates/gate_a_review_inputs_v1.json` (needed
   for the direct-marketing assessment).
3. **Qualified professional review** — engage an applicable qualified
   reviewer for: data-role/ODPC assessment (professional_review ONLY —
   internal procedure insufficient by design), privacy notice review,
   direct-marketing basis. The verifier must be registered and distinct
   from the repository role (self-attribution blocked by design).
4. **Independent review of technical evidence** — reviewer inspects
   `audit/gate_a_technical_evidence_v1.json` coverage and residual-data
   limits, then commits a separate report bound to that receipt version.
   (`verify`/`replay` pass is necessary but NOT sufficient.)
5. **Render + check participant pack** — zero blockers required before
   any contact: `gate_a_participant_pack check/render`.
6. **Recruit one consenting owner** — operator action only; the agent
   never contacts participants. Consent precedes any data collection.
7. **Preregistered prospective experiment** — freeze prediction protocol,
   stop rules, budget cap (zero-spending pilot), usefulness measure and
   outcome verification procedure BEFORE the pilot starts.
8. **Execute pilot within no-commerce boundary** — manually delivered
   software-selection advice only; no purchase, vendor contact,
   provisioning, install or payment (boundary enforced by technical
   control).
9. **Outcome verification** — recorded realized outcome paired to the
   preregistered prediction; customer usefulness recorded by the
   participant, not the system.
10. **Learning-data eligibility decision** — explicit consent-scoped
    determination before any outcome enters training data.

Items 1-4 can be prepared in parallel; 6-10 are strictly sequential.
The agent can assist with 5 (rendering/checking) once facts exist.

## What is NOT blocking

The technical boundary evidence exists as a replayable candidate receipt;
the consent/enforcement machinery is implemented and tested. The deficit
is entirely human: facts, reviewers, consent.

## Exit gate status

- preregistered authorized prospective experiment: NO (blocked at 1-4)
- consenting participant: NO · verified observed outcome: NO
- prediction-to-outcome trace: NO · customer usefulness: NO
- learning-data eligibility: NO
STATUS: **BLOCKED_EXTERNAL** — offline research (Phases 4/5/7) continues
as independently eligible.
