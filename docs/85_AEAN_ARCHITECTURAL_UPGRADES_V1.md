# AEAN Architectural Upgrades v1 — seven executable slices

Date: 2026-11-17. Contract: `architectural-upgrades-v1` (child of
`entrepreneurial-intelligence-system-v1`).
Machine record: `audit/architectural_upgrades_v1.json`.
Verifier: `scripts/architectural_upgrades.py` (`verify`, `show`).
Executable checks: `tests/test_architectural_upgrades.py` plus one test
file per upgrade.

## Outcome

Seven operator-requested upgrades, each built as **one small stdlib slice
over the existing authoritative modules**, not as a parallel subsystem.
Every slice is unit-tested on synthetic in-memory fixtures
`[MEASURED]`; none has processed a real customer, transaction or
outcome. External actions stay operator-only, new spending stays USD 0
and the customer-facing autonomy ceiling stays L1.

| # | Upgrade | Module | Binds to | What the slice enforces |
| --- | --- | --- | --- | --- |
| 01 | Economic World Model | `ops/economic_world_model.py` | `kernel`, `world_representation`, `venture_lifecycle` | typed entities (business, customer, software, capital, supplier, contract, constraint) + dependency edges; every value cites a same-venture artifact; `missing` ≠ 0; simulated/inferred never become state; no look-ahead; append-only; conflicts surfaced; transitive exposure |
| 02 | Entrepreneurial Decision Intelligence | `ops/decision_intelligence.py` | `decision_envelope`, `simulate`, `economic_model` | expected utility, worst case, EVPI/EVSI under budget and resource limits; infeasible never selected; uncalibrated → `defer`; net-positive EVSI → `investigate`; ties → `abstain`; all authority fields false |
| 03 | Autonomous Scientific Discovery | `ops/scientific_discovery.py` | `hypotheses`, `research`, `self_improve` | strategy always competes with null, measurement and selection explanations; power-sized, hash-locked design; invalid on non-observed, pre-lock, SRM, metric switch, impossible counts; only `supported` admits a strategy |
| 04 | Enterprise Execution Fabric | `ops/execution_fabric.py` | `kernel`, `authorization`, `agentos` | operator-defined acyclic workflows across financial/engineering/commercial/operational steps as kernel tasks; every step through `execute_tool`; financial/commercial steps need a scoped receipt; resume after restart; replay without re-execution; failure cancels only dependents |
| 05 | Economic Safety Kernel | `ops/safety_kernel.py` | `kernel`, `controls`, `authorization`, `financial_journal` | imports no cognition module; no policy → deny; operator-only policy and cash; per-action/period caps in integer minor units; contract signatory limit + receipt scope; data clearances; balanced entries, currency, replay and over-settlement integrity; cash floor and counterparty concentration. `Operator.execute_tool` re-checks the reservation and policy version for any task carrying `economic_request_id` |
| 06 | Outcome-Based Software Commerce | `ops/software_commerce.py` | `package_registry`, `quotes`, `work_orders`, `outcome_orders`, `entitlements`, `settlement` | listed → approved → provisioned → integrated → managed → outcome_measured in order; engagement-scoped operator receipt re-checked at every stage (revocation halts); metric/baseline fixed at listing; outcome needs a verified observed report; alias-only customers; hash-chained append-only events; settlement never executed |
| 07 | Evidence-Gated Learning | `ops/evidence_gated_learning.py` | `self_improve` | promotion additionally needs a reproduction (same code/data/seeds within tolerance) and an independent confirmation (different registered agent, disjoint seeds, meets locked contract); post-promotion guard breach rolls back automatically |

**Tenant isolation.** Slices 01, 04, 05 and 06 take an optional
`principal_id` and call `Operator.require_tenant_read` /
`require_tenant_access` on every public read and write; they are
registered in `ops/tenant_surface.py`. Without an initialized tenant
layer the legacy single-operator behaviour is unchanged `[REPO]`.
Slices 02 and 03 hold no venture state; slice 07 is venture-agnostic
and stays operator-only.

## Deferred: A2A and AP2

Agent interoperability ([A2A](https://a2a-protocol.org/)) and agent payment
authorization ([AP2](https://ap2-protocol.org/)) are recorded as deferred,
`implemented: false`. Precondition for either: validated paying customers;
AP2 additionally needs an independently reviewed economic safety kernel.
The verifier fails if either is marked implemented.

## What remains unproven

- No slice has run on a real venture; every exit gate in the audit record
  is open `[NOT RUN]`.
- Safety-kernel policy values are placeholders until the operator sets
  them and an independent reviewer checks them.
- Decision-intelligence probabilities are operator inputs; calibration is
  not measured, so live use should `defer`.
- 0 of 20 entrepreneurial domains qualified (unchanged from docs/75).

## Next gate

Gate 1 of the owner brief: run slices 01, 02, 03 and 05 against one
operator-approved venture with real sourced evidence, and record one
preregistered experiment through to a real observed result.
