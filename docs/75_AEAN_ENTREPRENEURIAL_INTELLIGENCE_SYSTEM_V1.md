# AEAN Entrepreneurial Intelligence System v1

Date: 2026-11-17. Contract: `entrepreneurial-intelligence-system-v1`.
Machine record: `audit/entrepreneurial_intelligence_system_v1.json`.
Verifier: `scripts/entrepreneurial_intelligence_system.py`.
Executable checks: `tests/test_entrepreneurial_intelligence_system.py`.

## Outcome

This document is the target design for AEAN as a **general-purpose
entrepreneurial intelligence system**: a measurable economic
decision-making system that discovers, creates, validates, operates and
manages economic ventures, and that acquires real-world competence only
through controlled experience.

It consolidates the target identity named in `docs/61` with the venture
lifecycle, the economic decision core, the experience ladder and the
competence ledger into one specification. It binds to existing contracts
rather than replacing them, and it claims nothing the repository has not
measured.

## 1. Identity and claim boundary

AEAN's unit of work is the **economic venture**; its unit of progress is
the **measured decision outcome** — a useful, verifiable founder decision
or completed authorized workflow with a measured real result, never
parameter count, agent count, plausible prose or simulated revenue.

"General-purpose" describes the machinery: venture-type-agnostic
lifecycle stages, typed venture templates, per-domain competence
records. It is **not** a claim that AEAN is a general entrepreneur.
Current honest position `[MEASURED]`:

- 0 of 20 entrepreneurial domains qualified for real ability
  (`entrepreneurial-qualification-v1`);
- arm A (deterministic rules + statistical beliefs) remains the operating
  policy; no learned arm is promotable (`aean-eb-v1`);
- customer-facing autonomy ceiling is Level 1 (decision advisor);
- authorized new spending is USD 0; no external action is authorized;
- the first business has zero real customers, transactions and outcomes.

## 2. Design principles

1. Sell a specified outcome, not unbounded autonomous agency.
2. A model proposes; evidence verifies; the Executive decides; the
   kernel disposes.
3. Every consequential decision is preregistered and paired with a
   matured observed outcome.
4. Simulated experience teaches mechanics; only controlled real
   experience builds competence.
5. Competence is measured per domain and context, never asserted
   globally.
6. Unknown, zero, disagreement and deletion are distinct states.
7. Provenance is separate from verification; repetition and simulation
   never establish truth.
8. Autonomy is earned per action class and revoked on measured
   regression.

## 3. Venture model

### 3.1 Lifecycle

The venture lifecycle is bound, not redefined, from
`autonomous-economic-intelligence-v1` (`docs/61`):

| Stage | Responsibility | Exit gate (summary) |
|---|---|---|
| discover | evidence-backed opportunities: dated sources, problem/pain records, competitor and market maps, counterevidence | opportunity brief whose load-bearing claims carry dated identifiable sources, human-checked |
| create | convert validated opportunity into venture, offer or Outcome Package | versioned artifact with preregistered metric, budget cap, stop rule, operator sign-off |
| validate | preregistered bounded experiments paired with matured outcomes | genuine responses/conversion against a precommitted baseline |
| operate | deliver and serve customers within authority and budget | verified funnel/unit economics with receipts and stop rules |
| manage | cash, runway, strategy adaptation, pivot/kill/wind-down | reconciled economics and operator-visible decision record |

A venture is a typed record: `venture_id`, `venture_type`, current
stage, owner, budget envelope and a per-action-class autonomy envelope.
Stage position is projected read-only from real ledgers
(`venture-lifecycle-v1`); a projection never verifies an exit gate.

### 3.2 Venture types

| Type | Role | Status |
|---|---|---|
| `software_selection_service` | first wedge, pilot candidate | stage-2 manual pilot pending consent |
| `universal_software_marketplace` | first real business | target, not operating |
| `generic_venture_template` | type-agnostic machinery for any economic venture | unexercised by real ventures |

New venture types enter through the generic template: the lifecycle
machinery (evidence, experiments, budgets, outcomes, competence records)
is type-agnostic; domain specifics enter as typed evidence schemas and
gates, never as new authority.

## 4. Economic decision core

### 4.1 Decision unit

Every consequential decision is a typed unit carrying exactly:

`decision_id, venture_id, stage, alternatives, prediction, budget_cap,
stop_rule, authority_class, reversibility, evidence_dependencies`

with a preregistered prediction of exactly: `metric, horizon, baseline,
falsifier, preregistered_before_action`.

### 4.2 Required pairing

1. Every prediction is recorded before the action it predicts.
2. Every proposed or executed action is paired with its matured observed
   outcome at the preregistered horizon.
3. Prediction error is attributed per decision, not per batch.
4. Corrections and deletions reopen dependent decisions.
5. Simulated, counterfactual or proxy results are never recorded as
   observed outcomes.

### 4.3 Measurement

The core metric set: Brier/proper scores; decision regret against the
best available alternative; paired economic significance against the
operating policy; forecast calibration by domain and context; runway and
cash effect of each decision; human review minutes and total delivery
cost; delayed harm (refund, cancellation, complaint, churn);
unsupported-claim and abstention rates.

### 4.4 Operating policy and promotion bar

Deterministic rules plus statistical beliefs remain the operating
policy. A learned component earns a role only by beating arm A on frozen
held-out suites **and** prospective pilot evidence. The promotion bar is
the `aean-eb-v1` threshold: paired survival delta ≥ +0.15 vs arm A with
Holm-adjusted p < 0.05 and no significant loss in any table; real-world
capability claims additionally require tier-3 prospective evidence. All
statuses use the fail-closed `decision-envelope-v1` vocabulary
(`ops/decision_envelope.py`); unknowns abstain and nothing self-authorizes.

## 5. Controlled experience and competence acquisition

Competence is earned, not asserted. AEAN acquires it through a strictly
ordered experience ladder; no tier may be skipped, and every claim is
capped by its tier's evidence ceiling.

| Level | Kind | Evidence cap | Counts toward real competence | Purpose |
|---|---|---:|---|---|
| E0 `simulated_synthetic` | simulation | tier 1 | no | mechanics, policy screening, plumbing |
| E1 `shadow_real_evidence` | shadow | tier 2 | yes (descriptive only) | accuracy on real evidence vs human/expert baselines |
| E2 `bounded_pilot` | pilot | tier 3 | yes (task/context-specific) | one consenting customer, matched human comparison, matured outcomes |
| E3 `transfer_replication` | replication | tier 4 | yes (bounded transfer) | preregistered unfamiliar contexts, independent replication |

Ladder rules:

- Experience is controlled: preregistered, budgeted, reversible where
  possible, receipted and paired with outcomes.
- Simulated experience teaches mechanics and screens policies; it never
  establishes real-world competence. A sandbox certificate is not
  permission to act.
- Competence claims are per domain and context, never global.
- Every promotion, demotion and rollback is append-only and
  operator-visible.

### 5.1 Competence ledger

The ledger is the system's self-model, bound to
`entrepreneurial-qualification-v1` (20 domains,
`docs/CAPABILITY_REGISTER.md`, benchmark `aean-eb-v1`). Promotion is per
**action class** on the autonomy ladder — never a global switch:

`L0 research/analysis → L1 drafts/recommendations → L2 sandboxed
execution → L3 approved bounded operations → L4 measured broader
autonomy`

Demotion triggers: authority or privacy failure, material
miscalibration, stale/corrected/deleted evidence, delayed-outcome
reversal, transfer regression, failed reproduction. The current ledger
state is pinned by the contract: 20 domains defined, 0 qualified for
real ability, 0 real outcomes, 0 completed human baselines; general
intelligence, human equivalence and autonomy increase all unsupported.

## 6. First real business: universal software marketplace

The first business is a marketplace where customers purchase specified,
evidence-qualified outcomes assembled from software, AI, expert
procedures and human delivery (`docs/21`, `docs/42`). The
software-selection and guided-onboarding service is the stage-1 wedge
(`docs/26`, `docs/54`); the full marketplace is the target, not the
current operation.

Lifecycle mapping:

| Stage | Marketplace expression | Existing machinery |
|---|---|---|
| discover | market-opportunity evidence, segment research | `ops/discovery.py`, `ops/web_research.py`, `scripts/market_opportunity.py` |
| create | Outcome Packages, offers, quotes, work orders | `ops/outcome_package.py`, `ops/package_registry.py`, `ops/quotes.py`, `ops/work_orders.py` |
| validate | Gate-A pilot, software-selection eval, matched human review | `ops/software_selection.py`, `evaluation/software_selection_v1/`, `docs/27` |
| operate | catalog, search, comparison, orders, support, settlement candidates | `ops/package_search.py`, `ops/marketplace_bridge.py`, `ops/settlement.py`, `ops/financial_journal.py` |
| manage | unit economics, runway, continuous improvement, demotion | `ops/economic_model.py`, `scripts/sleep_cycle.py`, `scripts/outcome_loop.py` |

Current stage: `stage_2_manual_pilot_pending_consent`; the stage-1
synthetic exit is the only passed gate. Blocking inputs (operator-gated):
Gate-A intake facts and independent reviews, one consenting customer,
dedicated mailbox and Netlify token, warm contact list, and operator
approvals for positioning, landing copy and the four draft experiments.

## 7. As-built versus target

As built `[REPO]`: the independent kernel (hash-chained events, tasks,
permissions, receipts); venture JSONL ledgers with preregistered
predictions and outcome pairing; the sandbox/world-model/planner stack
with paired-seed evaluation; the benchmark, eval track, forgetting suite
and sleep-cycle consolidation; the marketplace catalog/order/settlement
state machines; tenant access and data-surface guards; the decision
envelope. All are bounded, synthetic or single-operator prototypes.

Target gaps (pinned in the contract): fragmented venture state across
three stores; no real venture through the full lifecycle; unexercised
venture types; learned planning below the rules baseline; unqualified
production identity, tenant isolation, disaster recovery and
double-entry reconciliation; unmeasured real ability in all 20 domains;
unmarked dynamics drift bounded only by outcome-side control.

## 8. Honest status

- Measurable economic decision-making: specified and instrumented for
  synthetic scopes; no measured real-world economic advantage.
- Competence acquisition: the ladder, ledger and promotion machinery
  exist; zero competence has been acquired from real experience.
- First business: stage-1 synthetic exit passed; stage-2 manual pilot
  awaits consent; commerce authority, payment execution and revenue are
  all false.
- Ceilings: Level-1 customer-facing autonomy, USD 0 new spending,
  research-pilot commercial ceiling, scale not authorized.

## 9. Next gates and open design decisions

Next evidence gate (unchanged, operator-gated): Gate-A operator intake
facts plus independent reviews, then one consenting customer for the
software-selection pilot (`docs/27`). Until then the system's honest
ceiling is a Level-1 decision adviser in a research pilot.

Open design decisions for the operator:

1. Venture template registry scope: which venture types beyond the
   marketplace wedge get typed schemas first.
2. Store unification: whether to build the atomic cross-store venture
   object now or keep read-only projections.
3. Autonomy promotion criteria per action class: thresholds for L2→L3
   and L3→L4 beyond the benchmark bar.
4. Marketplace sequencing: whether the pilot closes before any
   marketplace module work resumes.

## 10. Verification

From the repository root:

```powershell
$env:PYTHONPATH='.'
python scripts/entrepreneurial_intelligence_system.py verify
python scripts/entrepreneurial_intelligence_system.py show
python -m pytest tests/test_entrepreneurial_intelligence_system.py -q
```

`verify` exits nonzero if the design drifts from the repository or tries
to claim competence, commerce or authority it does not have. A valid
contract means the target design is internally consistent and honestly
bounded — not that AEAN is an entrepreneurial intelligence.
