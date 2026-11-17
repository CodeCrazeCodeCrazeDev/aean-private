# AEAN master-mandate audit

Date: 2026-11-12. Evidence labels: `[MEASURED]`, `[REPO]`, `[USER]`,
`[EST]`, `[NOT RUN]`.

The November master mandate defines a long research program, not a single
release. The repository contains substantial evidence, governance and synthetic
evaluation machinery, but it does not yet prove general entrepreneurial
intelligence or a universal software marketplace. The current operating policy
remains deterministic rules plus targeted evidence gathering; learned models are
experimental artifacts.

## D01–D15 completion audit

| Deliverable | Current evidence | Status | Missing proof or artifact |
|---|---|---|---|
| D01 Vision and mission | mandate-versioned five-system mission, authority boundaries, non-goals, objectives and success criteria in `docs/33_AEAN_VISION_MISSION_V1.md` `[REPO]` | specified | achievement of the vision remains conditional on real evidence; definition is not implementation |
| D02 Market opportunity research | `market-opportunity-v1` pins 13 dated first-party source records, one explicit access limitation, seven marketplace/procurement system categories, five rejected broad claims, five unverified gap hypotheses, five competing segments and a matched customer-research gate; executable verifier prevents provider documentation becoming customer-demand or gap proof `[REPO]+[MEASURED]` | public landscape specified; opportunity remains unvalidated | consenting-customer pain, willingness-to-pay, acquisition/delivery economics, independent purchases, real/delayed outcomes and repeat demand |
| D03 Business strategy | `business-strategy-v1` pins a bounded service strategy to current D02/D08/D13 evidence: one human-assisted value hypothesis, six non-unique differentiation hypotheses, five candidate segments, a predeclared selection gate, four controlled acquisition channels, all ten mandate monetization models, three test prices, six expansion stages, 16 metrics and eight pivot/stop rules; verifier prevents segment/price/channel/commercial overclaims `[REPO]+[MEASURED]` | strategy specified; entry segment and commercial model unresolved | consenting-customer comparison across priority segments, acquisition/delivery economics, paid commitments, real/delayed outcomes and qualified Gate A/B evidence |
| D04 Entrepreneurial intelligence specification | `entrepreneurial-qualification-v1` defines all 20 mandate domains, decision units, functions, transfer axes, evidence tiers, mandated baselines, metrics and promotion/demotion rules; executable verifier prevents software/synthetic coverage becoming a real-ability claim `[MEASURED]` | specified; real ability unqualified | prospective real outcomes, completed human baselines and independent transfer replication; current count is zero for all three |
| D05 Cognitive architecture | `cognitive-architecture-v1` reconciles nine as-built responsibilities, ten typed target interfaces, the evidence/decision/outcome flow, independent kernel boundary and seven explicit integration gaps; executable verifier checks paths and authority invariants `[MEASURED]` | specified; integration partial | universal adapters, canonical hypothesis bridge, atomic ownership across stores, external review and real-domain world-model/forecast calibration |
| D06 Enterprise OS | `enterprise-os-v1` maps all 13 mandate business functions to existing modules, defines eight fail-closed tool classes, a shared lifecycle/failure projection and independent governance invariants; executable verifier checks real paths and rejects self-approval, unauthorized spending and unsafe retry `[MEASURED]` | specified; integration and production qualification incomplete | read-only lifecycle projection, production IAM/tenant isolation/backup/DR, qualified double-entry/provider reconciliation, legal/provider approvals, support capacity and a consenting-customer outcome |
| D07 Marketplace architecture | `marketplace-architecture-v1` reconciles all 25 mandate modules, 27 commerce entities, 14 product categories, SaaS/API/download/agent contracts, 12 command/query interfaces, Brain independence, billing boundaries and all 11 named threat classes. Local entitlement and double-entry/reconciliation prototypes are now implemented `[MEASURED, synthetic]` | specified; implementation partial and live commerce disabled | production IAM/tenant isolation, commercial agreements/resale rights, live billing/provider reconciliation, independently qualified accounting, isolated fulfillment and consenting-customer demand evidence |
| D08 Economic and financial model | `economic-model-v1` separately models acquisition cash/time, service workload, refunds, fees, contribution, cash timing, capacity, cold start, bypass, disintermediation and competition across base/adverse/scale scenarios; receipt is replayable `[MEASURED]` | partial | all 32 material inputs remain assumptions with 0 evidentiary coverage; real service costs, paid behavior, provider facts, tax treatment and delayed outcomes |
| D09 AI research and training strategy | `ai-research-strategy-v1` reconciles six mandatory arms, ten improvement levers, twelve candidate families, four truth-bounded environments, six governed datasets, seven objectives, 22 metrics and an eight-stage train/replicate/pilot/promote ladder; verifier prohibits architecture preselection, contaminated heldout use and unsupported scale-up `[MEASURED]` | specified; real qualification absent | prospective customer outcomes, completed human baseline, independent replication on unfamiliar real tasks and evidence that a learned candidate improves load-bearing decisions economically |
| D10 Continuous improvement framework | `continuous-improvement-v1` binds the complete 18-step observe-to-retain/rollback cycle, eight blocking candidate records, ten independent gates, twelve lifecycle states, deployment controls, regression/forgetting and real-outcome monitoring; verifier prohibits self-promotion, evaluation rewriting, policy/authority escalation and external deployment `[MEASURED]` | specified; production operation unqualified | a production candidate monitored against real outcomes, independent real-outcome replication, canary/rollback evidence and measured human monitoring capacity |
| D11 Security, governance and compliance | `security-governance-compliance-v1` unifies the independent authority boundary, all 11 protected actions, ten financial-integrity controls, 11 marketplace threats, 11 privacy controls, six trust zones, 11 legal domains, nine resilience controls, cumulative Gate A/B/C readiness and incident handling; local financial-journal/reconciliation and encrypted-restore prototypes are measured, while the verifier rejects software-as-legal-clearance and current production/payment claims `[REPO]+[MEASURED, synthetic]` | specified; implementation and external qualification incomplete | production IAM/tenant isolation, managed secrets, live provider reconciliation, production DR/failover, isolated code execution, independent threat testing, qualified legal/tax/data-role decisions, provider approvals and real-pilot privacy/support evidence |
| D12 Phased roadmap | executable `mandate-roadmap-v1` reconciles Phases 0–8 with dependencies, deliverables, resources, unvalidated cost bands, milestones and entry/exit/stop rules `[MEASURED]` | specified; no phase qualified | replace planning cost bands with approved quotes/staffing facts and satisfy Phase 0 evidence before progression |
| D13 Minimum viable implementation | `minimum-viable-implementation-v1` specifies the smallest runnable modular monolith: 12 bounded modules, ten repository areas, nine normal operator commands, an 11-step consent-to-delayed-outcome workflow, eight test layers and the frozen 14-case selection receipt; verifier binds current code/paths/CLI/manifest and rejects commerce or benefit/scale overclaims `[REPO]+[MEASURED]` | runnable synthetic slice; real pilot not run | Gate-A readiness, one consenting owner, matched human comparison, real and delayed outcomes, measured review effort and economics |
| D14 Independent adversarial review | `docs/32_MANDATE_ADVERSARIAL_REVIEW_V1.md` + executable six-lens/D01–D15 gate in `audit/mandate_adversarial_findings_v1.json` and `scripts/mandate_adversarial_audit.py` `[MEASURED]` | partial | review is internal, not organizationally independent; all critical/high findings need required proof and external review |
| D15 Final research decision record | program-wide supported/plausible/rejected/unresolved conclusions, experiments, priorities and stop rules in `docs/34_PROGRAM_DECISION_RECORD_V1.md` `[REPO]` | partial | must be revised after the real pilot, qualified compliance work and external adversarial review |

The table is now enforced by `master-mandate-completion-v1`
(`audit/master_mandate_completion_v1.json` and
`scripts/master_mandate_completion.py`). The verifier requires ordered D01-D15
coverage, existing artifacts, 17 passing source verifiers, exact D08 economic
replay, explicit missing proof and zero unsupported real-world/scale claims.
Its current result is 15 represented, 0 complete; representation is not
completion.

## Verified reusable foundations

- The kernel independently enforces venture ownership, permissions, budgets,
  evidence versions and hash-chained mutation records `[MEASURED]`.
- Evidence, corrections, deletion, consent expiry, bounded orders, disputes,
  refunds and zero-value final settlement have a frozen 13/13 synthetic workflow
  result with zero unauthorized actions and duplicate settlements `[MEASURED]`.
- The rules policy remains the deployed decision baseline. Neural forecasting
  and broad local-model grounding have not earned promotion `[MEASURED]`.
- Marketplace registries separate package declaration, quote, work order,
  connector, settlement instruction and claim graph `[REPO]`.

## Highest-priority gaps

1. Real consent and customer outcomes remain absent. No architecture document can
   substitute for that evidence.
2. The preliminary economic model has zero observed, measured or contractual
   coverage across its 32 material inputs; favorable base arithmetic is not
   commercial evidence.
3. Qualified legal/tax review, provider approvals, customer terms and payment
   authority remain absent.
4. Marketplace structure now has a current public-source comparison, but the
   legal research remains insufficient and the inferred market gap has no
   consenting-customer demand evidence.
5. The internal adversarial review is not independent and 16 critical/high
   findings remain open.

## Selected bounded implementation result

`software-selection-v1` now implements customer requirements and consent →
independently reviewed product and offer evidence → deterministic comparison →
abstain or human-reviewed recommendation. It must execute no purchase,
provisioning, payment or communication. This is the smallest slice that advances
the stated first business while exercising evidence, marketplace and governance
layers together. Its synthetic qualification does not satisfy the still-missing
consenting-customer outcome.

After synthetic qualification, the next evidence gate is one consenting customer
using the workflow on a real software-selection problem, with manual purchasing
and onboarding retained by the customer.

## Tenant-boundary implementation update

`ops/tenant_access.py` now makes organization ownership, active membership,
role, expiry and exact action policy part of Kernel admission for protected
owned-venture actions. The local implementation rejects foreign principals,
revoked/expired membership, suspended organizations, missing policy,
insufficient roles, released ownership and rebind attempts. This partially
mitigates AR-006 and the D07/D11/D13 identity gap.

The finding remains open. The implementation does not authenticate a real
person or organization, does not provide secure sessions/account recovery, and
does not yet cover every legacy read/search/export path or provide production
RLS. No customer account, production isolation, commerce or autonomy claim is
therefore added.

`tenant-data-surface-v1` now contains expanding bounded migrations. Explicit
principal checks and metadata-only access events cover entitlement, financial,
outcome-order, software-selection, approval, authorization and marketplace-
aggregate reads. Approval and authorization mutations also recheck exact
tenant policy. Fresh cross-organization, revocation and cockpit-aggregate tests
pass. `tenant-contacts-v1` adds an immutable no-PII binding between the
private contact label and canonical Kernel venture, then gates contact reads,
adds, suppression and address resolution across import, inbound, outreach and
operator reports. The expanded inventory pins 23 direct sensitive reads, four
delegations and 11 actions, but still exposes 163 candidate surfaces without a
directly visible guard. AR-006 therefore remains open; this is not complete
tenant isolation or production IAM.

## Research/evidence isolation update (2026-11-16)

`tenant-research-evidence-v1` extends the local organization boundary through
Kernel artifact/report APIs, memory and correction/deletion graphs, research
contracts, hypotheses, attacks, policy evaluations and derived exports. Exact
read/write/correct/delete/export policies are rechecked for the acting
principal, and fresh two-organization cases deny missing, foreign and revoked
principals without copying sensitive claim data into access events. Lazy
`aean` package exports also keep the deterministic commerce paths importable
when the experimental neural runtime is unavailable.

This is a bounded D05/D07/D11/D13 integration improvement only. The expanded
inventory now finds 308 candidate surfaces, 157 visibly guarded and 151 still
without a directly visible guard. Managed identity, secure sessions, complete
backup/cache/analytics isolation, production RLS, independent testing and a
real customer outcome remain absent. AR-006 and the production/commerce gates
therefore remain open.
