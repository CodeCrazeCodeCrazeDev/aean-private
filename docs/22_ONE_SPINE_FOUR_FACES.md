# One spine, four faces — AEAN as-built architecture map

Status: as-built companion to `docs/21_UNIVERSAL_AEAN_DESIGN.md` (the
target object model) and `docs/MEGAPLAN.md` (the current execution
program). This document maps the four product framings — universal
software marketplace, AI entrepreneur, enterprise operating system,
research-driven intelligence — onto the code that exists today. It
proposes no new components; it records where each face lives and what
remains unproven.

Evidence labels: `[MEASURED]` run in this workspace · `[REPO]` verified
by reading code · `[USER]` operator-reported · `[EST]` unmeasured
estimate · `[NOT RUN]` proposed.

## 1. The spine

One invariant holds across all four faces:

> The append-only, hash-chained evidence ledger is the only source of
> truth. Every other layer is a view or a request. Cognition proposes;
> governance disposes.

| Spine component | Module | Status |
|---|---|---|
| Operator kernel (ventures, tasks, agents, artifacts, reports, verifications, permissions L0–L3, tool_receipts, hash-chained events, `_tx` atomicity) | `ops/kernel.py` | `[REPO]` built; single-operator scope |
| Venture ledger (proposals → reviews → results → outcomes, hash-chained JSONL) | `aean/memory.py` `VentureWorkspace` | `[REPO]` built; `reply-time`/`review-gap`/`no-show-followup`/`aean-beta` ledgers exist |
| JSONL ↔ kernel reconciliation | `ops/jsonl_bridge.py` | `[REPO]` built, idempotent |
| Approval queue (pending → operator decide → execute → receipt, payload-hash bound) | `ops/approvals.py` | `[REPO]` built |
| Field-level provenance (`observed`/`reported_by_source`/`inferred`/`simulated`/`counterfactual`/`proxy`/`missing`) + `known_at` | `ops/kernel.py` `PROVENANCE`, venture events | `[REPO]` enforced at write time |

## 2. The four faces → where they live

### Face 1 — Enterprise operating system

The kernel *is* the OS: ventures are processes, adapters/providers are
drivers, `execute_tool` is the syscall gate (permission check → budget
reservation → callable → receipt, in that order, non-optional),
`founder_tick`/`sleep_cycle`/`brain_jobs` are the schedulers, the
ledger is the filesystem, the operator is root.

| Piece | Module | Status |
|---|---|---|
| Authority, audit, budgets, idempotency | `ops/kernel.py` | `[REPO]` |
| Operator console (GET-only, PBKDF2 auth, approval UI) | `cockpit/app.py` | `[REPO]` built |
| Live providers (dry-run default, caps, ambiguity→`unknown`) | `ops/providers/email_smtp.py`, `mailbox_imap.py`, `netlify_api.py`, `send_guard.py` | `[REPO]` built; only reachable via approvals |
| Scheduler equivalents | `ops/founder_tick.py`, `scripts/sleep_cycle.py`, `ops/brain_jobs.py` | `[REPO]` per-venture loops, not a general job scheduler |
| Process isolation for model calls | `ops/brain.py` (remote refuses without opt-in + price + budget) | `[REPO]` pattern exists; not yet extended to every adapter call |
| Multi-tenancy (per-venture permission scopes, budget partitions) | — | `[NOT RUN]` absent; kernel permissions are already per-venture but there is no tenant boundary above venture |

### Face 2 — Human-like AI entrepreneur

"Human-like" is defined as workflow fidelity, not anthropomorphism:
observe → verify → synthesize → propose → approve → execute → receipt →
compare → revise, with calibrated abstention. The measured position
(`[MEASURED]`, `data/canonical_verdict.json`): no learned component
beats rules+VoI as the operating policy; local 0.5B models score
0.20–0.25 on grounded QA. The entrepreneur face is therefore the
deterministic loop plus draft-only model assist.

| Piece | Module | Status |
|---|---|---|
| Six-loop cognition (perception→cognition→search→execution→learning→meta-control; abstention first-class) | `ops/agent_loop.py` | `[REPO]` |
| Venture cycle (observe→verify→synthesize→propose, ends in proposals not actions) | `ops/founder.py`, `ops/founder_tick.py` | `[REPO]` |
| Goal/constraint machinery (goal compiler, hard constraints, constitution) | `ops/executive.py`, `ops/goals.py` | `[REPO]` |
| Calibrated memory (per-field persist/EWMA/ridge-delta + residual-CUSUM) | `belief/summary.py`, `belief/forecaster.py`, `belief/shift.py` | `[REPO]` QUALIFIED-FOR-SCOPE |
| Operator-facing decision report (alternatives, falsifiers, stop rules, sign-off) | `scripts/venture_decision_report.py` | `[REPO]` |
| Draft-only model assist (scripted/local/remote backends, PII-redacted, cost-counted, llm_calls chained) | `ops/brain.py` | `[REPO]` built; LLM arms not_measured at required RAM `[MEASURED]` |
| Deterministic grounding (verify-or-abstain between text and tool calls) | `aean/grounding.py` | `[REPO]` |
| Real-world ability | — | `[NOT RUN]` `real_ability` = `unmeasured` for all 20 register areas |

### Face 3 — Research-driven intelligence

The strongest face `[MEASURED]` — it is what keeps the other three
honest rather than merely functional.

| Piece | Module | Status |
|---|---|---|
| Preregistered prediction ↔ realized outcome pairing, miss banding, `reopen_on_outcome` | `scripts/outcome_loop.py`, `aean/memory.py` | `[REPO]` built; exercised on `reply-time` (0.55 = 0.55, n=20, weak tier) |
| Consolidation cycle (reconcile→attribute→outcome→beliefs→consolidate→rebuild→candidate→prune) | `scripts/sleep_cycle.py` | `[REPO]` built; verified on `reply-time` 2026-11-07 |
| Frozen promotion protocols (canonical-verdict-v1, eval tracks, forgetting suite) | `scripts/canonical_verdict.py`, `scripts/eval_track.py`, `scripts/forgetting_regression.py` | `[REPO]` built; `trt_w06_defer` is the only promoted learned arm (ToM only) |
| Belief state + shift detection | `belief/` | `[REPO]` marked-shift gate works; unmarked-drift detection measured as an information limit (`data/shift_stat_battery*.json`) |
| Mechanism discovery from data (hidden dynamics before trusting a model) | `awi/` | `[REPO]` settle-delay detection 15/15 + 3/3 reject `[MEASURED]` |
| Evidence-grounded QA / verification | `ops/workspace_review.py`, `ops/evidence_review.py`, `ops/agents.py` Verifier | `[REPO]` PARTIAL — conflict surfacing 0.0 `[MEASURED]` |
| Real dated decision rows for training/eval | — | `[NOT RUN]` scarce: one weak-tier real loop to date; entry gate needs ≥500 decisions / ≥20 ventures |

### Face 4 — Universal software marketplace

The least-built face. `docs/21_UNIVERSAL_AEAN_DESIGN.md` defines the
target (Outcome Packages, Work Orders, quotes, disputes, settlement);
`ops/outcome_package.py` implements the Stage-1 contract layer
(validation, evidence-gated eligibility, settlement *candidate* —
never a payment). The connector/execution side is specified in
`docs/CONNECTOR_CONTRACT_V1.md` and implemented in `ops/connectors.py`.

| Piece | Module | Status |
|---|---|---|
| Package contract (required fields, consent, budget, stop/refund rules) | `ops/outcome_package.py` | `[REPO]` contract + eligibility + settlement candidate; untracked WIP at time of writing |
| Bounded tool adapters (draft/read-only, consent-gated) | `ops/adapters.py`, `aean/toolcall.py` `gate2_registry` | `[REPO]` built |
| Live execution providers | `ops/providers/` | `[REPO]` built, approval-gated |
| Connector contract + registry (declaration, lifecycle, reputation-from-receipts) | `ops/connectors.py`, `docs/CONNECTOR_CONTRACT_V1.md` | `[REPO]` contract-v1 registry; internal catalog only |
| Package registry / version lifecycle / listing states | `ops/package_registry.py`, `docs/PACKAGE_WORK_ORDER_V1.md` | `[REPO]` contract-v1; claim-gated eligibility |
| Work Orders, quotes, acceptance, dispute, settlement records | `ops/work_orders.py`, `ops/quotes.py`, `ops/disputes.py`, `ops/settlement.py`, `ops/manual_outcome.py`, `ops/authorization.py` | `[REPO]` contracts v1; recommendation-only, `payment_executed: False` structural |
| Claim/dependency invalidation graph | `ops/claim_graph.py`, `docs/CLAIM_GRAPH_V1.md` | `[REPO]` contract-v1; stale deps block purchasability |
| Marketplace↔entrepreneur wiring | `ops/marketplace_bridge.py`, `scripts/marketplace_tick.py`, `scripts/founder_tick.py` marketplace cards | `[REPO]` propose→approve→execute via approval queue; agent_loop candidates |
| Marketplace search, contextual reputation service, creator payouts | `ops/connectors.py` reputation (receipt-derived) | `[NOT RUN]` search/payouts per 21 §10; reputation needs real receipt volume |
| Third-party onboarding / portability SDK | — | `[NOT RUN]` Stage 4 of 21 §11 |

## 3. The loop that closes

One venture decision exercises all four faces:

1. **Entrepreneur** (`founder_tick` → `FounderLoop.step`) proposes a
   customer-discovery experiment with a preregistered prediction and a
   stop rule — a proposal, never an action. When the proposal claims
   randomized or causal evidence, `experimental_design` additionally
   records the assignment type, estimand, analysis population/plan and
   (for randomized assignment) assignment rule/log reference, delivery
   and attrition policy, and negative-control declaration; this remains
   a preregistration record, not proof that assignment or delivery
   occurred.
2. **Enterprise OS** (`approvals.request` → operator decide →
   `execute_tool`) gates execution: payload-hash binding, permission
   level, budget reservation, idempotency key, receipt — in that
   order, non-optional.
3. **Marketplace** connector/provider executes the approved scoped
   action (e.g. `email_smtp` send) and returns a receipt; a
   `OutcomePackage` may wrap the same procedure as a purchasable unit.
4. **Research** (`outcome_loop` + `belief/` + `sleep_cycle`) pairs the
   preregistered prediction with the realized outcome, bands the miss,
   reopens on harm, updates beliefs — and the connector's reputation is
   *recomputed from its receipts*, not asserted.

## 4. What each face still cannot claim

- **OS**: not multi-tenant; scheduler is per-venture loops, not a
  general job system; process isolation exists only for model calls.
- **Entrepreneur**: workflow machinery is qualified for bounded
  software paths; `real_ability` is `unmeasured` across the register;
  no learned policy is the operating policy (rules+VoI is).
- **Research**: detection of unmarked dynamics drift is a measured
  information limit, not a solved problem; real dated outcomes are
  scarce (n=20, one venture, weak tier).
- **Marketplace**: contract validation exists; registry persistence,
  work orders, settlement execution, search, and third-party
  onboarding do not. Nothing here processes money or contacts anyone
  without per-action operator approval.

## 5. Relationship to the program docs

- `docs/21_UNIVERSAL_AEAN_DESIGN.md` — target object model and staged
  path (Stage 1 trusted private registry → Stage 4 external
  marketplace). This doc is the as-built map; 21 is the destination.
- `docs/MEGAPLAN.md` — the binding execution program through `beta-a`.
  The marketplace kernel work in this doc set runs *ahead* of the
  beta-a real-world gate by operator decision; it adds catalog
  machinery only and takes no external action.
- `docs/CAPABILITY_REGISTER.md` — per-capability status; summarized by
  face in `docs/23_CAPABILITY_GAP.md`.
- `docs/CONNECTOR_CONTRACT_V1.md` — the connector spec implemented by
  `ops/connectors.py`.
