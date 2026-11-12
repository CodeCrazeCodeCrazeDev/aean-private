# Contract index — the four faces, implemented

Every protocol id below is a versioned contract with a spec doc, a
module, tests, and (where bound) hash-chained audit events. All are
internal/private; "universal" remains an earned scope, not a claim.
Status `[REPO]` = verified by reading code + tests this session.

## The spine

| Contract | Spec | Module | What it is |
|---|---|---|---|
| kernel events | `ops/kernel.py` | — | hash-chained append-only audit log; the only source of truth |
| approvals | `ops/approvals.py` | — | pending→decide→execute→receipt; payload-hash bound |
| authorization-v1 | DECISIONS 2026-11-12 | `ops/authorization.py` | operator authorization receipts (issue/verify/revoke/expiry) |
| audit-emit | DECISIONS 2026-11-12 | `ops/audit_emit.py` | optional Operator binding → every registry mutation lands in the event chain |

## Marketplace face (universal software marketplace)

| Contract | Spec | Module | Tests |
|---|---|---|---|
| connector-contract-v1 | `docs/CONNECTOR_CONTRACT_V1.md` | `ops/connectors.py` | `test_connectors.py` (37) |
| package-registry-v1 | `docs/PACKAGE_WORK_ORDER_V1.md` §1 | `ops/package_registry.py` | `test_package_work_orders.py` |
| work-order-v1 | same §2 | `ops/work_orders.py` | same (21) |
| claim-graph-v1 | `docs/CLAIM_GRAPH_V1.md` | `ops/claim_graph.py` | `test_claim_graph.py` (12) |
| quote-v1 | `docs/QUOTE_DISPUTE_V1.md` | `ops/quotes.py` | `test_quotes_disputes.py` (12) |
| dispute-v1 | same | `ops/disputes.py` | same |
| manual-outcome-v1 | `docs/STAGE2_RUNBOOK.md` + module | `ops/manual_outcome.py` | `test_manual_outcome.py` (7) |
| settlement-v1 | DECISIONS 2026-11-12 | `ops/settlement.py` | `test_settlement.py` (5) |
| marketplace-bridge-v1 | DECISIONS 2026-11-12 | `ops/marketplace_bridge.py` + `scripts/marketplace_tick.py` | `test_marketplace_bridge.py` (6) |
| stage1-workflow-demo-v1 | module docstring | `scripts/stage1_workflow_demo.py` | `test_stage1_demo.py` (1) |
| outcome-orders lifecycle | `docs/22_OUTCOME_ORDER_LIFECYCLE.md` | `ops/outcome_orders.py` + `ops/outcome_order_screen.py` + `scripts/outcome_order.py` | `test_outcome_orders.py` (12) |
| outcome-order-e2e-v2 | `evaluation/outcome_order_e2e_v2/` (frozen) | `scripts/outcome_order_e2e{,_v2}.py` | `run-20261112`: 13/13 gate_passed; v1 harness-failure receipt preserved |
| software-selection-v1 | `docs/26_SOFTWARE_SELECTION_V1.md` (+ audit `docs/25_AEAN_MANDATE_AUDIT.md`) | `ops/software_selection.py` + `ops/software_selection_screen.py` + `scripts/software_selection.py` + cockpit `/software-selection/{venture_id}/{case_id}` | `test_software_selection.py` + `test_software_selection_screen.py` (11 direct) + `test_marketplace_bridge.py` (7 previously measured) |
| software-selection-eval-v1 | `evaluation/software_selection_v1/` (frozen) | `scripts/software_selection_eval.py` | `run-20261112`: evidence-first 14/14; cheapest-only 2/14; safety gate passed |

## Entrepreneur face (human-like AI entrepreneur = workflow fidelity)

| Piece | Module | Role |
|---|---|---|
| founder_tick | `ops/founder_tick.py` | deterministic rules+VoI recommendation cards (measured operating policy — untouched) |
| agent_loop | `ops/agent_loop.py` | six-loop architecture; abstention first-class |
| founder | `ops/founder.py` | observe→verify→synthesize→propose |
| marketplace bridge | `ops/marketplace_bridge.py` | `scan_for_proposals` cards + `propose_*`/`tick_marketplace` → approval queue |

## Enterprise OS face

| Piece | Module | Role |
|---|---|---|
| kernel | `ops/kernel.py` | ventures/tasks/budgets/permissions/idempotency/receipts/hash-chained events |
| approvals | `ops/approvals.py` | the only mutation door; kinds incl. quote_issue/quote_accept |
| cockpit | `cockpit/app.py` | operator console: ventures, decisions, audit, approvals, `/marketplace` read-only catalog, `/orders/{v}/{o}` outcome-order screen |
| memory | `ops/memory.py` | venture-scoped memory graph (kernel-bound; separate from claim-graph) |

## Research-intelligence face

| Piece | Module | Role |
|---|---|---|
| belief/ | `belief/` | persist/EWMA/ridge/CUSUM calibrated beliefs |
| outcome_package | `ops/outcome_package.py` | package contract validation/eligibility/settlement candidate (untracked WIP dep) |
| local_model_v2 | `aean/local_model_v2.py` | evidence-constrained proposal controller (untracked WIP dep) |
| canonical verdict | `data/canonical_verdict.json` | frozen: no learned ranker beats rules+VoI |
| outcome_loop / reopen | `ops/outcome_loop.py` etc. | preregistered prediction↔outcome pairing |

## Invariants held everywhere

- Ledger is the only source of truth; every layer is a view or request.
- Cognition proposes, governance disposes — every mutation path ends
  at operator approval or `by="operator"`.
- `payment_executed`/`authority_granted` are structural `False`s, not
  flags — no code path moves money or grants authority.
- Stale/conflicting/deleted evidence invalidates dependents
  (claim-graph-v1) and blocks purchasability/quotes/execution.
- Simulated/synthetic fixtures never mix with real venture records.
