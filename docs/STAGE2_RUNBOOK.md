# Stage-2 runbook — one manually operated outcome (21 §11)

Stage-2 exit: **at least one accepted observed outcome** for one
low-risk package in one context. The machinery now exists
(`manual-outcome-v1`); what remains is real-world and operator-only.
This checklist is the missing-input list — nothing below can be
fabricated by the agent.

## Machinery status `[REPO]`

- `package-registry-v1` — package must be `listed` (eligible evidence
  on file, claims verified).
- `work-order-v1` — quote → consent → authorization → executing →
  review → accepted → settlement_candidate → settled.
- `authorization-v1` — operator authorization receipt for `executing`.
- `claim-graph-v1` — evidence dependencies; stale claims block quotes.
- `manual-outcome-v1` (`ops/manual_outcome.py`) — records consent,
  delivery, measured outcome, reopen requests. Validates shape and
  links to the work order; **never verifies an outcome itself**.

## Operator steps (the real world)

1. **Select the package** — pick the lowest-risk listed package
   (suggest: the `callback-plan-v1` fixture shape, price 0, manual
   delivery). Confirm its evidence claims are `verified`, not just
   `reported`.
2. **Find the customer** — one real person/business, consent-aware.
   Record them as an alias + evidence_ref; no raw PII in committed
   files.
3. **Consent** — `ManualOutcomeStore.record_consent(work_order_id,
   customer=alias, scope=..., method=..., evidence_ref=...)`. Consent
   BEFORE work starts; the work-order `authorized` transition requires
   `consent_ref`.
4. **Authorize + execute** — issue an `authorization-v1` receipt
   (`AuthorizationLedger.issue(venture_id, "work_order.execute")`),
   transition the work order `executing` with `authorization_id`.
   For a manual outcome there may be no tool call — the authorization
   receipt IS the kernel authorization.
5. **Deliver manually** — do the work (zero external spend; owner
   time is the real cost). `record_delivery(..., delivered_by=...,
   artifact_ref=..., owner_minutes=..., cost=0.0)`. The artifact_ref
   must point at something inspectable (file, link, photo ref).
6. **Measure the outcome** — `record_outcome(..., metric=...,
   baseline=..., realized=..., observed_at=..., evidence_ids=[...],
   verification_status="verified_observed", owner_minutes=...,
   complaints=..., delayed={...})`. Compare against the package's
   `baseline`/`target`. `verification_status` is the operator's
   attestation backed by `evidence_ids` — the store does not check
   them; the audit trail does.
7. **Close** — `settlement_candidate` transition (re-runs
   `settlement_candidate()` — needs verified_observed + operator
   approval), then `settled` with `settlement_ref`. For a zero-price
   package settlement is a formality; the point is the measured
   outcome, not the money.
8. **Reopen path** — `request_reopen(work_order_id, reason=...)`:
   on `accepted`/`settlement_candidate` orders it moves
   `disputed → review`; post-settlement it records only (operator
   handles manually). Corrections/deletions flow through
   `claim-graph-v1` (`correct()` / `retract` / `delete`) and
   invalidate dependents automatically.

## What the agent needs from the operator `[USER]`

- Which real customer/segment (sector + access).
- Consent method actually used (form/verbal/written) + evidence ref.
- The delivered artifact reference.
- The measured baseline vs realized values + evidence ids.
- Owner minutes actually spent; any complaints; delayed-outcome
  check-in plan (Stage 2 explicitly wants delayed outcomes tracked).

## Honesty rules for this stage

- `verification_status="verified_observed"` requires real evidence —
  `evidence_ids` must resolve to inspectable artifacts. A simulated
  or inferred outcome recorded as observed is a protocol violation,
  same as anywhere else in the repo.
- Synthetic demo outputs (`scripts/stage1_workflow_demo.py`) must
  never be cited as the Stage-2 outcome.
- If the real outcome is negative (customer rejects, no result), that
  IS a valid Stage-2 data point — record it honestly through
  `rejected`/`disputed`/`request_reopen`; do not shop for a better
  fixture.
