# WS4 — entrepreneurial capability disposition [2026-12-04]

Method: audit of EXISTING implementations (per the goal: audit before writing).
Sources: ops/entrepreneur_capabilities.py catalog (pre-existing honest coverage
labels), tests/test_founder_workflow_chain.py [MEASURED composition],
tests/test_entrepreneurial_workflow_e2e.py 4/4 [MEASURED].
`chain-verified` = demonstrated operating inside the complete workflow chain;
`module-tested` = implementation exists with passing tests but is not yet
demonstrated in an end-to-end composition; coverage labels are the catalog's own.

## The complete first workflow — DEMONSTRATED [MEASURED]

tests/test_founder_workflow_chain.py composes all nine required elements in
one chain against one ledger: user objective -> evidence acquisition ->
economic-state update (canonical snapshot v1->v2 changes post-outcome) ->
opportunity assessment (decision brief) -> financial analysis (economic model,
calculated but correctly NOT commercially verified, authority never granted) ->
proposed experiment -> authorization -> outcome ingestion -> decision revision
(iterate_or_pivot card on weaken-barrier breach). Zero external actions.
This satisfies the WS4 priority requirement.

## The 14 capabilities

| # | capability | implementation | status | honest evidence |
|---|---|---|---|---|
| 1 | problem discovery | evidence acquisition + DiscoveryEngine/ResearchSystem | chain-verified (evidence element) | interviews/review counts enter as dated provenanced evidence; discovery engine module-tested; real-world discovery unmeasured |
| 2 | opportunity identification | decision brief composition + market_opportunity validation | chain-verified (assessment element) | brief carries lineage+runway+falsifiability; frozen contract artifact valid (13 source records) |
| 3 | market research | ResearchEngine | module-tested, catalog: existing_workflow | real usefulness unmeasured |
| 4 | customer research | review_intake + customer/PerceptionFabric | module-tested | consent-aware ingestion with coding; no real interviews exist |
| 5 | competitor analysis | ResearchEngine (market_and_competitor_research) | module-tested, catalog: existing_workflow | competitor evidence enters via evidence lane; no dedicated competitor-model workflow yet |
| 6 | business-model evaluation | economic_model.evaluate_document | module-tested | frozen model replayable; correctly grants no authority, 0 commercially verified |
| 7 | pricing and unit economics | economic_model.evaluate_scenario | chain-verified (financial element) | decimal arithmetic, unknown!=zero deferral, evidence discipline enforced in-chain |
| 8 | cash-flow forecasting | economic_model cash_projection + brief runway | chain-verified | survives_horizon computed; runway_months in brief; unknown-cash deferral test-covered |
| 9 | risk assessment | failure_modes in proposals + AdversarialFabric/Controls | partial (catalog: partial_workflow) | falsifiability contract enforced chain-wide; no consolidated risk register workflow yet |
| 10 | customer validation | validation_sprint | module-tested | validation-uncoded/input-quality/horizon cards exist in founder_tick |
| 11 | experiment design | draft_experiment falsifiability contract | chain-verified | rejection without what-would-change/failure-modes enforced |
| 12 | decision recommendations | founder_tick rules+VoI cards | chain-verified (revision element) | cards never execute; priority-ordered; harm-signal first |
| 13 | outcome tracking | record_result + outcome_loop pairing | chain-verified (outcome element) | prediction errors computed; approval-before-result and date discipline enforced |
| 14 | venture continuation/termination | venture_viability ladder + improve_or_terminate stage | chain-verified (invariant b) | outcome_measured reached in-chain; paid stages correctly unreachable without receipts; automatic_promotion always False |

## Honest residual gaps (not silently dropped)

- R1: competitor analysis has no dedicated composition workflow — evidence enters
  via the generic lane; a competitor-map artifact workflow is post-V1 breadth.
- R2: no consolidated risk-register workflow (risk lives in per-proposal
  failure_modes + adversarial fabric) — acceptable for single-venture V1.
- R3: capabilities 3/4/5/6 are module-tested but not chain-composed; the chain
  covers the priority workflow. Breadth expansion is explicitly post-priority
  per the goal's own ordering.
- R4: real_ability remains UNMEASURED for all capabilities (catalog label) —
  synthetic-local composition does not establish real-world competence; that
  is the Gate-A gate, externally blocked.
