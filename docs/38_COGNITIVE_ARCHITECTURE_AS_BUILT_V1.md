# D05 — cognitive architecture, as-built and target interfaces v1

Date: 2026-11-13. Contract: `cognitive-architecture-v1`.

AEAN's cognitive architecture is a modular monolith around existing
deterministic, statistical and experimental modules. The nine components below
are responsibilities, not nine autonomous agents or services. Every cognitive
component is advisory: **none can grant authority or execute a protected
action**. The kernel remains an independent boundary.

This document distinguishes:

- **as built:** source modules and bounded behavior that exist now;
- **interface target:** the typed contract through which existing modules should
  be connected;
- **unknown:** quality or integration not established by repository tests.

The verifier reports nine cognitive components, ten interface contracts and
seven open integration gaps. Complete cognitive integration and real-domain
world-model calibration are both false.

## Architecture

```mermaid
flowchart TB
    OP[Human operator: goal and applicable authority]
    OUT[Outside and operational sources\nuntrusted data]

    subgraph COG[AEAN cognitive layer — no execution authority]
      P[Perception and Observation]
      M[Memory and evidence views]
      H[Reasoning and competing hypotheses]
      W[World model\nestimated or simulated state]
      F[Forecasting\nwith simple baselines]
      S[Self model\nmeasured operating envelope]
      D[Planning and decision\nproposal / abstention]
      E[Experimentation\nfrozen bounded specification]
      X[Metacognition\nchallenge / escalation]

      P --> M --> H
      P --> W
      M --> W
      W --> F
      H --> F
      F --> D
      H --> D
      S --> D
      X --> D
      D --> E
      E --> M
      E --> S
      E --> X
      M --> X
    end

    K[Independent Kernel\nownership · policy · budget · consent\nidempotency · cancellation · receipts]
    ACT[Allowlisted bounded executor]
    R[Outcome and delayed-effect records]

    OUT -. source-snapshot-v1 .-> P
    OP --> K
    E -. authorization request .-> K
    K -->|deny or scoped receipt| ACT --> R --> E
```

The logical cycle is:

**Goal → authorized acquisition → observations → scoped memory → competing
explanations → challenge → forecast/simulate where useful → decision proposal →
frozen experiment → independent kernel authorization → outcome → memory,
self-model and metacognitive update.**

The cycle can terminate at clarify, wait, abstain, stop or pivot. It does not
force an action merely because every component produced output.

## Component boundaries

| Component | Current implementation | Typed input → output | Current status and principal limit |
|---|---|---|---|
| Perception and Observation | `ops/perception.py`, research observer, interview and web adapters | source snapshot or authorized event → observation, quality/disagreement flags, unresolved fields | Partial. Numeric perception is narrower than the universal observation contract; reliability is heuristic. |
| World Model | world state/rules/simulator, causal utilities, statistical transition models | observations, frozen assumptions and candidate action → estimated state, simulated transition or counterfactual | Simulator-qualified only. Economic realism and real-domain transfer are uncalibrated. |
| Self Model | `ops/selfmodel.py`, capability catalog/register | evaluated measurement, permissions/resources and failure record → capability estimate or unknown, operating-envelope proposal | Partial. Unmeasured values remain unknown; complete staffing, commitments and legal authority are absent. |
| Memory | kernel reports/artifacts, `ops/memory.py`, workspace JSONL and claim graph | evidence/outcome/correction/withdrawal/deletion → scoped validity view, invalidation or tombstone | Bounded paths are qualified but fragmented across SQLite, JSON and JSONL. No universal atomic store exists. |
| Reasoning and Hypotheses | structured hypothesis engine, research engine, causal utilities and business gates | scoped evidence, state, goal and constraints → competing hypotheses, gate result or clarification | Partial. Dual hypothesis stores need a canonical definition/projection bridge; causal identification is unproven. |
| Forecasting | persistence/ridge/noise baselines, economic sensitivity model | dated history, target and horizon → forecast distribution, baseline comparison, calibration record or defer | Simulator-qualified only. Real-market calibration is absent; assumed economics remains labelled. |
| Planning and Decision | executive, business gates, planner and software selection | goal, hypotheses, forecast, self-model and policy snapshot → proposal, abstention, experiment or kill/pivot | Advisory/simulator-qualified. Learned planning did not beat rules on survival and cannot execute. |
| Experimentation | venture, simulation, research-system and outcome-order workflows | frozen experiment plus authorization requirement → simulation, verified outcome, stop or reopen | Synthetic and recording paths are qualified. No consenting-customer experiment is complete. |
| Metacognition | adversary, self-improvement, evidence review and mandate audit | evidence/decision/failure versions → finding, escalation, rollback proposal or research question | Partial internal review. Organizational independence, arbitrary entailment and production drift monitoring are absent. |

## Interface contracts

The manifest defines target interfaces around existing modules. Most are not yet
single Python classes; adapters must preserve existing identifiers and records
rather than bulk-migrating or silently rewriting them.

| Contract | Required meaning | Binding status |
|---|---|---|
| `source-snapshot-v1` | source identity, locator, retrieval time, hashes, media type, scope, upstream ancestry and untrusted-content marker | Partially available in public-source adapters |
| `observation-v1` | subject, value/unknown state, units, event/retrieval time, source, quality, correction and ownership | Universal adapter required |
| `evidence-record-v1` | claim, subject, source, time, units, ownership, provenance, independent verification state, uncertainty, expiry and dependencies | Invariants specified; several bounded stores exist |
| `business-state-v1` | variables and distributions, assumptions, constraints, evidence, validity time and simulation basis | Adapter required |
| `capability-measurement-v1` | task/difficulty/context/version, samples, successes/failures, latency, cost, basis and uncertainty | Partial tables exist |
| `hypothesis-set-v1` | phenomenon, alternatives including none-adequate, mechanisms, predictions, falsifiers, evidence and scoped status | Dual-store adapter required |
| `forecast-v1` | target/horizon, distribution or interval, calibration scope, baseline, version, assumptions and evidence | Statistical and synthetic paths exist |
| `decision-proposal-v1` | action and alternatives, predictions, utility, uncertainty, resources, reversibility, authority/approval and execution status | Partial workflow-specific records exist |
| `experiment-spec-v1` | hypothesis, baseline, intervention, metric, budget, stop/acceptance rules, basis, seed, versions and authorization requirements | Partial workflow-specific records exist |
| `outcome-record-v1` | experiment, observed/known times, metric, units, source/review, delayed harm, correction and reopen state | Multiple bounded paths exist |
| `challenge-finding-v1` | target, reproducible check, result, source dependence, severity, status and reviewer independence | Partial paths exist |

The evidence contract deliberately keeps provenance separate from verification.
Repetition, citation, worker agreement and simulation do not establish truth.
Unknown is not zero, copied evidence is not an independent observation, and
corrections invalidate dependent conclusions.

## Authoritative ownership

One concept should have one authority even while several projections exist:

- kernel reports, artifacts and receipts own externally consequential evidence
  and action history;
- a canonical claim/evidence version owns support and invalidation state;
- memory is a permission-aware index or view, not a second truth store;
- one canonical hypothesis definition owns mechanism, predictions and
  falsifiers; research boards are projections;
- frozen experiment specifications and verified outcome reports own evaluation
  history;
- the self model may consume only version-bound evaluated outcomes;
- forecasts and simulations are derived artifacts and never overwrite
  observations;
- human or provider authority is represented by kernel-scoped records, not by
  language-model confidence or a goal's approval status.

The present repository does not fully implement this ownership map. In
particular, multiple SQLite/JSON/JSONL stores and the dual hypothesis systems
remain explicit integration gaps.

## Kernel and execution boundary

Protected actions include spending, contracts, paid subscriptions, refund
execution, sensitive-data access, software permissions, production deployment,
customer communications, financial-record modification, vendor data sharing and
third-party-code execution.

For all protected actions:

1. a cognitive component produces only a typed proposal;
2. the kernel rechecks authenticated actor, venture ownership, consent, current
   evidence version, policy, budget, cancellation and idempotency;
3. unknown permission, cost or effect state fails closed;
4. the executor is allowlisted and receives the minimum scoped capability;
5. intent and result receipts are durable; irreversible unknown outcomes are not
   blindly retried;
6. outcomes return through the evidence path with observed/known times and
   verification state.

The learning and self-improvement components cannot modify policy, increase
financial permissions or authorize their own deployment.

## World-model and simulation alternatives

AEAN retains several approaches because no universal winner is established:

- deterministic rules for authorization and hard business gates;
- persistence, historical and ridge baselines for forecasts;
- structured simulators for matched counterfactual scenarios;
- causal graphs only where assumptions and identification are explicit;
- small recurrent/state-space or neural models only for a defined hypothesis;
- retrieval-augmented general models for bounded language/research assistance.

The current canonical learned planner result is inferior to rules on survival.
The fixed-history statistical baseline remains preferred in the tested AWI
scope. A neural backbone is therefore an optional experimental component, not
the architecture's authority or default decision policy.

## Failure handling

The architecture fails closed or abstains when:

- sources, units, subject identity, event time or ownership are ambiguous;
- evidence is expired, corrected, withdrawn, deleted or foreign;
- all current hypotheses are inadequate;
- forecasts lack history or calibration;
- simulation assumptions cannot discriminate between actions;
- capability is unmeasured for the task/context;
- mandatory goal, economic, experiment or authorization fields are absent;
- a tool fails, cancellation is requested or an action's side effect is unknown;
- adversarial checks are missing, contaminated or source-dependent;
- delayed outcomes reverse an earlier result.

Partial valid work and the failure reason remain in the audit trail. A failed
component does not grant another component broader authority.

## Open integration gaps

1. Business state remains split across SQLite, JSON and JSONL without one atomic
   ownership/dependency boundary.
2. Numeric perception does not yet implement the full observation contract for
   subject, currency, period, corrections and access.
3. Hypothesis and research stores require a canonical-definition bridge.
4. World-model and forecast quality are uncalibrated on target business
   outcomes.
5. The self model lacks complete authoritative staff, commitments, legal
   authority and production-dependency views.
6. Adversarial review is internal and automatic evidence entailment remains
   incomplete.
7. No consenting-customer outcome calibrates the loop.

The next safe implementation change is a non-destructive `observation-v1`
adapter into kernel-scoped evidence, followed by a canonical hypothesis bridge.
It should preserve existing IDs and stores until migration and rollback are
tested. It must not be used to claim customer benefit.

## Current decision

- Selected architecture: small typed coordination layer around reusable
  deterministic, statistical and experimental modules.
- Complete cognitive integration: false.
- Real-domain world-model calibration: false.
- General intelligence supported: false.
- External action or scaling authority: false.
- Current operating policy: deterministic rules plus targeted evidence.

## Verification

```powershell
$env:PYTHONPATH='.'
python -m scripts.cognitive_architecture verify
```

The executable verifier requires all nine components, all ten interfaces, the
mandatory evidence-to-decision-to-outcome loop, existing implementation paths,
the provenance/verification distinction, simulation separation, an independent
kernel and advisory-only cognitive components.
