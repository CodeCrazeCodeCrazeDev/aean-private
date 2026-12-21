# Operator schema approval packet V1

**Status: PROPOSAL FOR OPERATOR DECISION — NOT APPROVED, NOT IMPLEMENTED, NOT TESTED.**  
**Date:** 2026-12-21  
**Purpose:** Resolve the missing operator-owned economic observable schema without inventing domain fields or treating an adjacent business-state contract as a research tensor schema.

## 1. Evidence recovered

The repository contains three related but non-equivalent artifacts:

1. `research/runs/aean-observable-contract-prereg-20261219/OBSERVABLE_STATE_CONTRACT_V1.md` (blob `ccc60c0fbb27ca7cbd28a7c8b02800477a9ba8fd`) is explicitly **PROPOSED TEMPLATE ONLY**. It defines required metadata, time/vintage rules, status semantics and adapter tests, but deliberately does not define domain field IDs or values.
2. `audit/business_state_ownership_contract_v1.json` (blob `5961d28e6ce9be5ca867377e2867cf7dfff50853`) has scoped, operator-accepted ownership decisions. Its scope is one operator-selected narrow B2B software/service venture at a time. It defines 17 canonical business-state keys. It is **not** the research observable tensor schema and is marked `implemented_scoped_unqualified`.
3. `audit/economic_normalization_contract_v1.json` (blob `62ed6166b9e2b31aa29e3384db84be4f9d967b5f`) is an accepted bounded draft-only normalization contract. It does not authorize appending canonical state, and its real-record drafts remain subject to explicit scope declarations and evidence.

These artifacts cannot be silently promoted or combined into an approved forecasting schema.

## 2. Proposed initial field inventory for operator confirmation

The following 17 keys are copied from the bounded business-state ownership contract, not invented by this proposal. This list is a candidate field inventory only; it is not yet approved as the research model input:

| Field ID candidate | Declared type | Canonical unit | Important semantic boundary |
| --- | --- | --- | --- |
| `venture_status` | category | none | lifecycle-independent operating status |
| `cash_recorded_minor` | integer | currency minor units | internal journal-derived; not reconciled bank cash |
| `cash_reconciled_minor` | integer | currency minor units | unknown absent approved statement/provider reconciliation |
| `monthly_revenue_recorded_minor` | integer | currency minor units/month | recorded period revenue, never projected |
| `monthly_cost_recorded_minor` | integer | currency minor units/month | recorded period cost, never projected |
| `cash_reserve_required_minor` | integer | currency minor units | declared/contractual reserve, not measured cash |
| `operator_capacity_minutes_per_month` | integer | minutes/month | declared or validated operator capacity |
| `committed_operator_minutes_per_month` | integer | minutes/month | committed workload |
| `active_customers` | integer | count | supported active relationships |
| `paying_customers` | integer | count | verified payment relationships |
| `qualified_leads` | integer | count | consented, criteria-qualified leads |
| `open_customer_commitments` | integer | count | unresolved customer commitments |
| `delivery_capacity_units_per_month` | integer | units/month | measured/declared deliverable volume |
| `inventory_units` | integer | count | saleable units or explicit not-applicable |
| `unresolved_obligations_count` | integer | count | open legal, financial, customer, product or operational obligations |
| `contact_allowed` | boolean | none | aggregate authority envelope only; not individual consent |
| `regulatory_status` | category | none | review state; never compliant-by-default |

The source contract requires unknown values to remain explicit; zero is valid only with complete authoritative source-scope evidence. Monetary values are integer minor units and one currency per variable/version; mixed currency fails closed.

## 3. Required metadata for every field

Before this list can become a tensor schema, the operator must confirm for every field:
- immutable stable `field_id`, semantic definition and schema version;
- source system, source record identity, source licence/admissibility and checksum policy;
- observed_at, known_at, timezone and timestamp precision;
- revision/vintage and supersession semantics;
- allowed status vocabulary and missingness/freshness policy;
- valid range, unit conversion/transform policy and normalization reference;
- whether it is a predictor, target, derived value or constraint; no role may be inferred by the model.

Schema-level requirements: schema ID/version, ordered field-ID set, effective interval, approval record held in private governance evidence, canonical digest, and a separate versioned action catalogue only if a decision/action task is in scope.

## 4. Critical scope mismatch requiring operator decision

The business-state contract covers **one selected narrow B2B software/service venture at a time**. The frozen neural experiment contract describes evaluation across **held-out ventures**. Neither artifact establishes whether the intended first forecasting target is:
- one venture's operational/financial trajectory;
- cross-venture economic forecasting across multiple ventures; or
- a broader macro/market/economic system.

These are different statistical populations and schemas. Do not pool them. The operator must select the intended initial scope before field IDs and endpoint are frozen.

## 5. Mandatory endpoint decisions still absent

No research endpoint can be inferred from the 17 state keys. The operator must specify:
- target variable(s) and whether each is observed, derived, or forecast;
- forecast origin and horizon(s);
- outcome event/period definition, censoring and treatment of venture closure;
- evaluation population and entity-level unit;
- primary proper score (CRPS or NLL where distribution family supports it) and calibration criteria already frozen in the experiment contract;
- whether any action catalogue is needed. If this remains observational forecasting, do not invent an action space or claim causal action effects.

## 6. Approval record to be completed by operator

No approval is implied by committing this packet. The operator must explicitly confirm or replace:

1. **Initial population:** one selected B2B software/service venture / cross-venture cohort / other (specify).
2. **Field inventory:** accept the 17 candidate keys as the starting inventory, reject selected keys, or supply replacements.
3. **Forecast target and horizon:** specify exact target(s), units, origin and horizon(s).
4. **Source admissibility:** identify permitted source systems and exact intended-use rights; public availability alone is not permission.
5. **Time/vintage policy:** confirm timezone, availability timestamps, revision handling and stale-data limits.
6. **Approval identity/evidence:** record approval in the private governance record and provide the resulting schema digest for this research record. Do not put private identity or correspondence in this repository.

Until these decisions are supplied and validated, status remains `SCHEMA_NOT_OPERATOR_APPROVED`.

## 7. Execution environment blocker — current evidence and safe resolution path

A fresh container `git ls-remote` attempt failed with DNS resolution error: `Could not resolve host: github.com`. GitHub connector access retrieves individual files but cannot create a full executable checkout. This is a runtime/network limitation, not evidence of a code defect.

AEAN PR #13 (`agfii/secure-runner-bootstrap`) contains a bounded, read-only GitHub-hosted runner. It is open, draft and unmerged. GitHub only exposes `workflow_dispatch` once the workflow file is on the default branch, so the runner cannot dispatch while it remains solely on the PR branch. No connected GitHub action is available here to dispatch workflows or inspect administrator Actions settings. The existing governance workflow still shows pre-job `startup_failure`, with no jobs/steps/logs and no accessible startup annotation.

Safe resolution options:
- **Option A — controlled hosted runner:** independent review, then explicit operator authorization to merge PR #13; dispatch the fixed allowlisted validation task against a pinned SHA; inspect artifact and job logs. This does not authorize model training.
- **Option B — external controlled runner:** operator supplies a network-enabled, isolated, ephemeral CPU runner with read-only repository access, no secrets/broker access, pinned checkout and captured logs/artifacts. Run only committed tests and bounded diagnostics.
- In either case, obtain administrator-side startup annotation/request ID and Actions policy/runner eligibility evidence before claiming the existing startup failure is diagnosed. Do not change billing, repository policy, credentials or security boundaries speculatively.

No merge, dispatch, workflow rerun, settings change, checkout, test execution, data acquisition, training or spend occurred while preparing this packet.

## 8. Current gate

- Operator-approved research observable schema: **not obtained**.
- Candidate 17-field inventory: **proposal only**.
- Forecast target/horizon: **not frozen**.
- Execution environment: **blocked; DNS failure reproduced**.
- Hosted runner: **draft/unmerged/unqualified**.
- Training: **prohibited until all existing gates pass**.
