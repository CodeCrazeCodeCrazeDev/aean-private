# W2-01 entrepreneurial capability audit [2026-12-05]

Status: first-pass module inventory + workflow operability evidence.
`[MEASURED]` = executed in this workspace; `[REPO]` = verified by reading
code; `[NOT RUN]` = not yet exercised end-to-end.

## Operating evidence anchor

`tests/test_entrepreneurial_workflow_e2e.py` (2/2 passing [MEASURED])
drives `scripts/venture_cycle.py` through the complete decision loop:
init -> evidence -> propose -> brief -> review -> artifact -> result ->
report. Epistemic discipline is enforced in operation — falsifiability
contracts, approval-before-result, outcome-date discipline all reject
violations (observed naturally during testing).

## Capability-to-module map

| mission capability | existing implementation | state |
|---|---|---|
| problem discovery | `ops/customer.py` discovery interview sessions (consent-aware intake, coded pains) | [REPO] exists; wired into venture loop? partial |
| opportunity discovery | `docs/28_MARKET_OPPORTUNITY_EVIDENCE_V1.md` validated contract; `scripts/market_opportunity.py` validator | [MEASURED] validator passes |
| market intelligence | `ops/marketplace_bridge.py`, public research engine (`docs/PUBLIC_RESEARCH.md`) | [REPO] read-only research surfaces exist |
| customer research | `ops/customer.py` + `ops/validation_sprint.py` (contacted-alias counting, uncoded-reply detection) | [MEASURED] sprint flows through decision-spine tests |
| competitor analysis | competitor fields in evidence docs; `env/` synthetic competitors for simulation | [REPO] document-level, not a workflow stage |
| business-model evaluation | `data/economics/software_selection_economic_model_v1.json` + `ops/economic_model.py` | [MEASURED] validator passes; replayable assumption-only |
| customer validation planning | `scripts/venture_cycle.py` propose/brief + falsifiability enforcement | [MEASURED] e2e |
| pricing analysis | `scripts/raise_pricing_probe.py` | [REPO] probe exists; not workflow-integrated |
| unit economics | economic model v1 (contribution margin fields) | [MEASURED] validated as assumption-document |
| cash-flow forecasting | `belief/` persistence/EWMA/ridge statistical beliefs; decision-spine `runway_months` in briefs | [MEASURED] brief computes runway from cash/burn |
| risk assessment | proposal `failure_modes` mandatory; stop rules enforced | [MEASURED] enforced in e2e |
| experiment design | `venture_cycle.propose` with cost caps/stop rules/alternatives | [MEASURED] e2e |
| venture evaluation | `ops/venture_viability.py` — 7-stage receipt-based ladder, read-only | [REPO] exists; needs e2e wiring evidence |
| decision recommendations | `ops/decision_spine.py` arms/cards + `scripts/venture_decision_report.py` | [MEASURED] spine tests pass |
| outcome tracking | results/outcomes events + temporal-validity classes + reopen-on-outcome | [MEASURED] strict ledger verified |
| continuation/termination | `venture_viability` ladder + `ops/venture_lifecycle.py` | [REPO] lifecycle exists; termination path needs e2e evidence |

## Honest gaps for V1 release framing

1. The end-to-end loop proven today is the **decision cycle** (evidence ->
   experiment -> outcome). The wider founder workflow (discovery ->
   validation -> scaling/termination) exists as modules but lacks a single
   composed walkthrough test — W2-02 remaining work.
2. Pricing/unit-economics are validated as *assumption documents*, not
   measured real economics — correct per epistemic discipline; release
   documentation must not overstate them.
3. Competitor analysis is document-level research, not a structured
   recurring capability. Acceptable for V1 scope if documented as a
   limitation.
4. No fabricated participants/customers/revenue anywhere — verified by the
   ledger's basis discipline (observed/inferred/simulated/proxy separation
   enforced semantically).
