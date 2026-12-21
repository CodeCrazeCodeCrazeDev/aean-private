# Current identifiability preflight disposition — 2026-12-21

## Verdict

**Primary status: `NOT_ASSESSABLE_ENDPOINT_INVALID`.**

**Disposition type:** evidence-based desk triage of the current repository state, not an empirical preflight execution.

No current real-data preflight was executed. The endpoint, operator-approved observable feature schema, and action catalogue are not frozen. Therefore the current research question cannot yet be evaluated without inventing economic semantics. This is a blocking result, not a positive license.

## Why the endpoint is not assessable

1. The only observable-state specification recovered is `research/runs/aean-observable-contract-prereg-20261219/OBSERVABLE_STATE_CONTRACT_V1.md`, blob `ccc60c0fbb27ca7cbd28a7c8b02800477a9ba8fd`, on `research/swarm-aean/obs-contract-prereg-20261219`. It explicitly labels itself a proposed template, not operator-approved, implemented, tested, or qualified.
2. The operator-owned field schema is therefore missing. The template requires stable field IDs, semantics, data types/units/ranges, source/licence admissibility, source-record and checksum policy, `observed_at`, `known_at`, revision/vintage rules, missingness/status rules, freshness, and normalization provenance.
3. The versioned action catalogue is also missing. The template requires stable action IDs, semantic definitions, units/constraints, preconditions, authority/stakeholder scope, availability interval, and catalog digest. Generic runtime action kinds (`act`, `investigate`, `ask`, `wait`, `delegate`, `abstain`) are not a domain-specific economic action catalogue.
4. A business-state ownership contract exists and has operator-accepted bounded decisions (blob `5961d28e6ce9be5ca867377e2867cf7dfff50853`), but it is a one-venture business-state ownership contract, not a frozen research endpoint/observable tensor schema.
5. The economic-normalization contract is accepted as a draft-only bounded design (blob `62ed6166b9e2b31aa29e3384db84be4f9d967b5f`); its initial data basis is `synthetic_rehearsal`, real-record drafts are blocked by default, and it does not grant real-data training or action authority.
6. No current endpoint specification pins the target, forecast horizon, outcome unit, decision relevance, censoring/stop semantics, or action support against an approved schema.

## Gate evidence

| Gate | Current disposition | Evidence |
|---|---|---|
| Endpoint semantics and decision target | Fail / not assessable | No operator-frozen endpoint, target, horizon, unit, or estimand |
| Decision relevance | Not assessed | No approved decision surface or measurable downstream consequence |
| Non-saturation / censoring | Not assessed | No current endpoint data or approved censoring semantics |
| Measurement units / quantization | Fail / not assessable | Field units/ranges and measurement-resolution contract absent |
| Temporal provenance | Fail / not assessable | No approved per-field `observed_at`, `known_at`, revision, and vintage policy |
| Action support | Fail / not assessable | No operator-owned action catalogue |
| Environment semantics / sensitivity family | Not assessed | No approved real-world or bounded simulator endpoint |
| Oracle/reference identifiability | Not assessed | No frozen estimand or attainable reference policy |
| Sample size / entity-disjoint partitions | Not assessed | No current approved dataset and split manifest |
| Leakage / revision / missingness checks | Not run | No current approved source records, cutoff, or schema |
| Quantization / censoring sensitivity | Not run | No current endpoint observations |
| Explicit-state and statistical controls | Not run | No current endpoint or authorized evidence partition |
| Interventional assignment | Not established | No independent randomized or credible natural variation documented for an economic action-effect claim |

The first applicable precedence condition in the identifiability methodology is endpoint invalidity. The required output is therefore `NOT_ASSESSABLE_ENDPOINT_INVALID`, not `RECOVERABLE_*`, `NO_IDENTIFIABLE_HEADROOM`, or a training authorization.

## Historical evidence — not a current preflight

The recovered synthetic hidden-lag audit (blob `544c9b670c389d8bae948eee69cc55dcd2d7c482`) reports `PASS_WITH_WARNINGS`. It contains 124 evaluation rows and six controlled episodes, warns on baseline dominance, discretization and sample size, and explicitly preserves the earlier `SEQUENCE_MEMORY_NOT_SUPPORTED_SCREEN`. It is a retrospective, same-simulator methodological artifact. It does not qualify real-world economic sequence memory, replace a prospective preflight, or authorize training.

The CAUSEE public-schema audit (blob `c25d178626a9ef3870ab55003153d80735213dd6`) also records a limitation relevant to causal work: observed startup activities/actions generally do not reveal the distinct time at which the venture operator decided to take the action. Activity dates alone must not be treated as identified decision times or exogenous action assignment.

## Frozen candidate contracts and training prohibition

The frozen candidate registry (blob `a153ba15de6b44f133e929e49dbf2ec0fc369d0e`, source branch `devin/nad-competitive-20261215`, commit `847562c927f82dcc7d6105e3490226602a2a6bdb`) records exactly two candidates:
- `obsforecast-structured-world-model-v1`: structured probabilistic world model;
- `obsforecast-compact-recurrent-latent-v1`: compact recurrent latent-state model.

Both remain `frozen_for_future_review_not_authorized_not_executed`. The registry states `contracts_frozen_for_review_no_training_authorized` and prohibits neural training until every applicable authorization gate passes. This disposition does not modify those contracts.

## Required work before rerunning the preflight

1. Operator supplies and freezes the actual research observable schema, field definitions/units/ranges, source IDs/licence classes, point-in-time timestamps, revision/vintage and missingness semantics, and schema digest.
2. Operator supplies and freezes the separate action catalogue with IDs, meaning, preconditions, constraints, authority scope, availability intervals and digest.
3. The research owner pins the target, horizon, units, attainable reference estimand, decision relevance, censoring/stop semantics and endpoint sensitivity family.
4. Obtain exact intended-use data permissions, privacy review, ethics determination and any applicable data agreements.
5. Produce a current resource snapshot and immutable source/data manifests; define entity-disjoint chronological partitions before inspecting outcomes.
6. Execute the prospective preflight on authorized evidence, testing endpoint validity, leakage, revisions, quantization, censoring, sample adequacy, explicit accounting/state constructors, persistence, EWMA/ridge, linear/state-space and other relevant matched controls.
7. Obtain independent reviewer and adjudicator signoff before any positive license. A positive preflight licenses only the next controlled comparison, never architecture superiority or production use.

## Execution and authority record

- No dataset was downloaded or used in this disposition.
- No current empirical identifiability computation was run.
- No neural training, optimizer step, model-weight change, production change, external contact, deployment, merge, credential operation, or spending occurred.
- Architecture qualification remains **`NO_QUALIFIED_ARCHITECTURE`**.
- Research training remains **not authorized**.
