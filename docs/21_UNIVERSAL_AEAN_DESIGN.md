# AEAN Universal Platform Design

Status: proposed target architecture with an evidence-backed implementation
path. Existing behavior and proposed behavior are explicitly separated.

## 1. Product definition

AEAN is a trusted operating system and marketplace where expert knowledge
becomes measurable, executable and purchasable outcomes.

It presents four connected products over one governed platform:

1. **Universal software marketplace** — customers purchase outcomes assembled
   from software, AI, expert procedures and human delivery.
2. **Entrepreneurial intelligence** — AEAN discovers pain, tests demand,
   evaluates economics and creates or retires Outcome Packages.
3. **Enterprise operating system** — organizations coordinate goals, evidence,
   work, permissions, people, agents, tools, acceptance and settlement.
4. **Research intelligence** — AEAN acquires outside evidence, maintains
   competing explanations and learns only from measured outcomes.

“Human-like entrepreneur” is a bounded capability objective: complete the
entrepreneurial cycle with appropriate judgment, clarification, abstention and
human collaboration. It is not a claim of consciousness, personhood or general
intelligence.

## 2. Non-negotiable principles

- Sell a specified outcome, not unbounded autonomous agency.
- Keep provenance separate from verification.
- Keep simulated results separate from observed outcomes.
- Unknown, zero, disagreement and deletion are distinct states.
- A model proposes; evidence verifies; the Executive decides; the Kernel
  authorizes.
- Consent, ownership, budgets and cancellation are checked immediately before
  execution.
- An expert procedure is not proven until it produces measured outcomes.
- Every mutable commercial object is versioned and replayable.
- No component may grant itself authority or settle its own work.
- Marketplace reputation is contextual outcome history, not a generic score.

## 3. System map

```text
 Buyers / Enterprises                         Experts / Developers
          |                                             |
          +----------- AEAN Marketplace ----------------+
                         | search / quote / purchase
                         v
                  Versioned Outcome Package
                         |
                    Work Order Contract
                         |
  +---------------- Enterprise Control Plane ----------------+
  | tenant | identity | policy | data | workflow | review     |
  | connectors | acceptance | dispute | refund | settlement   |
  +-------------------------+---------------------------------+
                            |
                 Executive / Entrepreneur Core
        investigate | clarify | simulate | test | act | stop
                            |
  +---------------- Evidence and Research Plane --------------+
  | Perception -> Claim Ledger -> Competing Hypotheses         |
  | Research -> Counterevidence -> Experiment -> Outcome       |
  +-------------------------+---------------------------------+
                            |
                      Execution Kernel
       ownership | consent | permission | budget | idempotency
       cancellation | isolation | receipts | human approval
                            |
      local models | authorized models | APIs | humans | tools
                            |
                     Verified Outcome Record
                            |
              acceptance -> dispute or settlement
```

## 4. Canonical commercial objects

### 4.1 Outcome Package

The marketplace SKU. It MUST contain:

- package ID, version, creator and owning organization;
- intended customer and unsuitable contexts;
- promised outcome, baseline, metric, target and deadline;
- required inputs and evidence subjects;
- expert procedure and bounded execution plan template;
- software, model, tool and human dependencies;
- permissions, consent and data-use requirements;
- price, currency, authorized delivery budget and capacity;
- success, stop, escalation, refund and abandonment rules;
- privacy, retention and deletion rules;
- qualification results, known limitations and rollback version.

Package states:

```text
draft -> structurally_valid -> evidence_qualified -> operator_review
      -> listed -> paused -> retired
                         \-> suspended
```

Only a new version can change a listed contract. Historical work orders remain
pinned to the purchased version.

### 4.2 Work Order

The customer-specific purchase and authority boundary:

- customer, tenant and venture ownership;
- pinned Outcome Package version;
- customer goal and acceptance criteria;
- supplied evidence snapshot;
- declared permissions and approved budget;
- deadline, capacity and operator assignments;
- execution plan and idempotency key;
- cancellation, deletion and dispute status.

```text
quoted -> awaiting_consent -> authorized -> executing -> review
       -> accepted -> settlement_candidate -> settled
       -> rejected/disputed/refunded/cancelled/expired
```

No transition into `executing` is valid without a Kernel authorization receipt.

### 4.3 Evidence Claim

Shared evidence contract:

```text
claim_id, subject, value, units, currency, period,
source_id, source_owner, event_time, retrieval_time,
venture_id, provenance, verification_status, uncertainty,
valid_until, supersedes, depends_on, access_policy, status
```

Claim states:

```text
reported -> verified / contradicted / unresolved
verified -> expired / superseded / retracted / deleted
```

Corrections are new claims. They never rewrite history. A correction must name
or unambiguously match its antecedent. Conclusions depending on a superseded,
retracted or deleted claim become stale and cannot authorize work.

### 4.4 Execution and outcome records

- **Plan:** bounded steps, dependencies, resource limits and stop rules.
- **Task:** one owned unit of work assigned to a human, model or tool.
- **Reservation:** atomic budget/capacity reservation before action.
- **Receipt:** immutable attempted-action result, including failure.
- **Outcome:** observed metric compared with baseline and acceptance criteria.
- **Review:** customer/operator acceptance, rejection or correction.
- **Settlement:** proposed revenue distribution; execution remains a Kernel
  action and requires applicable authority.

## 5. Platform planes

### 5.1 Marketplace plane

Responsibilities:

- creator onboarding and identity verification;
- package registry, versioning and qualification status;
- outcome-, context-, price- and capacity-aware search;
- quotes, purchases and work-order creation;
- contextual reputation and fraud resistance;
- customer acceptance, disputes, refunds and appeals;
- settlement calculation and creator revenue allocation.

Search ranking MUST NOT use payment or popularity as a proxy for truth. It
combines eligibility, context match, verified outcome history, uncertainty,
capacity, total expected cost and customer constraints.

### 5.2 Enterprise plane

Responsibilities:

- tenant and venture isolation;
- users, service identities, roles and policy;
- enterprise data catalogue and access restrictions;
- goals, workflows, approvals and human queues;
- connectors to approved business systems;
- retention, deletion, export and legal holds;
- observability, audit, cost and outcome reporting.

An enterprise can run a private package registry before exposing packages to
the public marketplace.

### 5.3 Intelligence plane

The Executive coordinates specialist components:

| Component | Responsibility | Required output |
|---|---|---|
| Perception Fabric | Normalize supplied and outside information | structured observations with source, time and units |
| Memory System | Preserve claims, decisions, procedures and outcomes separately | versioned dependency graph |
| Research Engine | Investigate consequential unknowns and counterevidence | evidence bundle plus failed-search record |
| Hypothesis Engine | Maintain mechanisms, predictions, alternatives and falsifiers | competing hypothesis set, including “none adequate” |
| Goal Engine | Lock outcome, metrics, guardrails, budget and abandonment | goal contract |
| Entrepreneur Engine | Evaluate pain, demand, economics, experiments and allocation | gated commercial case |
| Simulation Engine | Compare actions under matched and adverse conditions | assumption-labelled scenario report |
| Self Model | Record measured capability by task and context | calibrated capability record or unknown |
| Adversarial Fabric | Challenge evidence, causality, plans and actions | reproducible objections and held-out tests |
| Executive Core | Choose investigate, clarify, test, act, wait, pivot or stop | decision with evidence dependencies |
| Self Improve Loop | Compare changes against frozen baselines and regressions | promotion or rollback recommendation |
| Hive | Coordinate bounded workers and dependencies | structured task/result messages |

### 5.4 Execution plane

The Kernel independently enforces:

- exact tenant, venture, customer and resource ownership;
- current consent and purpose limitation;
- role and action permissions with expiry;
- atomic spending and capacity reservations;
- idempotency and retry safety;
- cancellation and terminated-worker blocking;
- external messaging, deployment, training and code-execution restrictions;
- immutable receipts and model/package version identity;
- rollback, emergency stop and human escalation.

## 6. Entrepreneurial cycle

```text
observe pain
 -> identify affected customer and frequency
 -> collect behaviour and willingness-to-pay evidence
 -> form competing explanations
 -> research alternatives and delivery constraints
 -> evaluate base and adverse economics
 -> preregister a minimal experiment
 -> execute with Kernel authority
 -> measure immediate and delayed outcomes
 -> continue, package, modify, pivot, kill or wait
```

Mandatory gates:

1. **Pain:** named customer, frequency and dated evidence.
2. **Demand:** behaviour, payment or costly commitment—not compliments.
3. **Economics:** currency and period preserved; capacity and opportunity cost
   included.
4. **Experiment:** baseline, measurable outcome, budget and stop rule.
5. **Authority:** current ownership, consent and permission.
6. **Delivery:** provider capacity and escalation path.
7. **Outcome:** observed customer benefit and delayed consequences.
8. **Scale:** repeatable quality with sustainable review and coordination cost.

## 7. Model and tool architecture

AEAN is model-independent. A Model Gateway provides:

- local language and ranking models for private or inexpensive tasks;
- authorized external models for justified difficult tasks;
- retrieval, forecasting, anomaly and domain simulation models;
- model/version pinning, data-use restrictions and cost limits;
- structured output validation and evidence grounding;
- fallback, abstention and human escalation.

Models cannot directly update evidence truth, grant permissions, execute
external actions, publish packages or release settlement.

## 8. Reputation and economics

Package reputation is a multidimensional record:

```text
task/context, sample size, customer type, baseline,
completion rate, accepted-outcome rate, refund/dispute rate,
latency, total cost, operator minutes, safety failures,
calibration, last verified date
```

AEAN may earn through a disclosed marketplace take rate, enterprise platform
fee and metered governed execution. Creator payout can combine package royalty,
human delivery and verified performance terms. Revenue never substitutes for
qualification.

## 9. Public interfaces

Initial API resources:

```text
POST /packages/drafts
POST /packages/{id}/versions/{v}/qualify
POST /packages/{id}/versions/{v}/submit-review
GET  /marketplace/packages?outcome=&context=&budget=
POST /quotes
POST /work-orders
POST /work-orders/{id}/consent
POST /work-orders/{id}/authorize
POST /work-orders/{id}/cancel
GET  /work-orders/{id}/receipts
POST /work-orders/{id}/outcomes
POST /work-orders/{id}/acceptance
POST /work-orders/{id}/disputes
POST /settlements/{id}/authorize
```

All mutating requests require tenant identity, idempotency key, expected object
version and applicable authorization.

## 10. Current implementation versus target

### Existing and measured

- evidence-first venture workflows, ownership checks and execution gates;
- Memory System correction records and dependency utilities;
- Entrepreneur Engine pain/economics/experiment controls;
- research, hypothesis, simulation, goal, adversarial and Hive components;
- local K3-style experimental models and frozen evaluation machinery;
- conflict/correction-aware request-level claim resolution;
- Outcome Package structural/evidence eligibility contract;
- fresh synthetic claim-ledger result: 100/100, zero unsupported claims,
  exact replay;
- Kernel-like consent, permission, budget and receipt mechanisms in several
  existing workflows.

These are components and synthetic qualifications, not a working universal
marketplace or proof of customer benefit.

### Incomplete or absent

- one canonical persistent evidence graph across all components;
- automatic invalidation of every dependent package, quote and work order;
- canonical Package Registry and immutable public version lifecycle;
- quote, purchase, acceptance, dispute, refund and settlement services;
- enterprise identity federation, policy administration and connector SDK;
- contextual marketplace search and verified reputation service;
- creator accounting and authorized payout rails;
- independently confirmed customer outcomes;
- portability standard for third-party Outcome Packages;
- production security, availability, recovery and regulatory qualification.

## 11. Implementation sequence

### Stage 1 — Trusted private registry

- persist the shared claim/dependency graph;
- make Outcome Package versions immutable;
- block eligibility on stale/conflicting/deleted dependencies;
- add Work Order and acceptance state machines;
- unify Kernel authorization and receipt interfaces.

Exit: one package completes an entirely replayable synthetic workflow.

### Stage 2 — One manually operated outcome

- select one low-risk package;
- obtain explicit customer consent;
- use zero-spending/manual external execution;
- compare baseline, result, owner time, complaints and delayed outcomes;
- support rejection, correction, deletion and reopening.

Exit: at least one accepted observed outcome. This proves only that package in
that context.

### Stage 3 — Private enterprise marketplace

- organization identity, roles and policy;
- package search, quotes and internal chargeback;
- human review queues and approved connectors;
- outcome reputation and operational dashboards.

Exit: multiple packages, customers and creators without ownership leakage or
increased review burden.

### Stage 4 — External marketplace

- creator onboarding and qualification;
- customer purchase, disputes, refunds and settlement authorization;
- fraud, abuse, tax and jurisdiction controls;
- public portability and package SDK.

Exit: repeatable accepted outcomes and sustainable unit economics across more
than one customer context.

### Stage 5 — Entrepreneurial discovery

- allow AEAN to propose new packages from observed unmet demand;
- require human approval for external goals and experiments;
- allocate only authorized portfolio capital;
- promote packages solely after held-out and observed-outcome gates.

## 12. Platform success metrics

- accepted verified outcomes / purchased work orders;
- unsupported-claim and unauthorized-action counts;
- dispute, refund, complaint and deletion-compliance rates;
- customer time saved and total delivery cost;
- creator earnings and time per accepted outcome;
- operator review minutes and escalation frequency;
- outcome calibration by package and context;
- package survival, pivot and retirement rates;
- tenant isolation and replay success;
- delayed churn, reversal and harm indicators.

## 13. Explicit unknowns

- whether customers prefer outcome purchasing to existing service contracts;
- which first vertical has sufficient pain, evidence access and low execution
  risk;
- acceptable liability and refund terms;
- how much human review customers and creators will tolerate;
- whether creator procedures transfer across customer contexts;
- fraud and gaming behavior once reputation affects income;
- regulatory treatment of particular services and automated delivery;
- sustainable take rate and settlement economics.

These remain research questions. Architecture, synthetic tests and model
quality cannot answer them without consenting customers and measured outcomes.

## 14. First demonstration

The smallest credible demonstration is one private, manually operated Outcome
Package:

> Given a consenting business owner's owned missed-call records, produce a
> reviewed, capacity-limited callback plan without contacting anyone
> automatically.

The demonstration must cover package creation, evidence qualification, quote,
consent, Work Order authorization, manual delivery, outcome review, acceptance
or rejection, correction, deletion, reopening and a settlement candidate with
no payment execution. It becomes a marketplace seed only after an observed
customer outcome is accepted.
