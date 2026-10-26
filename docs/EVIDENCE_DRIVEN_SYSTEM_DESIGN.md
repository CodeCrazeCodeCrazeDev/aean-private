# AEAN evidence-driven decision system

Architecture and current-code review · 26 October 2026 · Africa/Nairobi

## Decision

Preserve AEAN's working libraries and add a small, typed coordination layer around them. Begin with one local coordinator, a kernel-owned SQLite database **per venture**, bounded source adapters and explicit experiment records. The thirteen named components are logical responsibilities; they do not require thirteen autonomous agents, services or model calls.

The first release should demonstrate one complete synthetic workflow with receipts, cancellation, evidence invalidation and reopening. It should make **no claim of general intelligence, commercial demand, autonomous scientific discovery or learned improvement**. Zero new spending is an enforceable execution policy. Outside content cannot confer authority.

**Status vocabulary in this document:**

- **Existing:** inspected source behaviour; selected regression checks may cover it, without establishing general reliability.
- **Confirmed gap:** reproduced with fictional records in isolated in-memory databases, or directly identified in the named method.
- **Proposed:** the interfaces, contracts and gates below; these are not implemented by writing this design.
- **Unknown:** not measured or independently established.

Reviewed repository: `C:\Users\peterson\aean`, HEAD `8708f83` (`Route the real-person path through the controls layer`). An existing untracked `ops/research_system.py` is an unfinished integration draft and is not a validated implementation of this specification. No application source was changed during this architecture review.

## 1. Architecture

```mermaid
flowchart TB
    U[Operator: objective, constraints, applicable authorization]
    W[Outside sources: public papers, GitHub, arXiv, Hugging Face, creator material]

    subgraph E[Evidence layer]
        AC[Bounded acquisition adapters]
        PF[Perception Fabric]
        MS[Memory System and versioned evidence ledger]
        HE[Hypothesis Engine: competing explanations and H0]
        AC --> PF --> MS --> HE
        HE --> MS
    end

    subgraph D[Decision layer]
        GE[Goal Engine]
        EC[Executive Core]
        DE[Discovery Engine]
        SE[Simulation Engine: explicitly synthetic or model-based]
        EE[Entrepreneur Engine: pain, economics, experiment, kill/pivot, allocation]
        SM[Self Model: measured operating envelope]
        GE --> EC
        EC --> DE
        HE --> SE --> EE
        EE --> EC
        SM --> EC
    end

    subgraph X[Controlled execution layer]
        HI[Hive: bounded task graph and typed messages]
        K[Kernel: identity, ownership, policy, budgets, cancellation]
        EX[Allowlisted executor and action receipts]
        OU[Versioned outcome records]
        HI --> K --> EX --> OU
    end

    AF[Adversarial Fabric: reproducible challenges and review requirements]
    SI[Self Improve Loop: diagnose, preregister, evaluate, propose or reject]

    U --> GE
    U --> K
    W -. untrusted data returned by authorized public GET .-> AC
    DE --> HI
    EC --> HI
    K -. authorize and meter acquisition .-> AC
    AF -. challenge evidence, plans and experiments .-> EC
    MS --> AF
    MS --> DE
    OU --> MS
    OU --> SM
    OU --> SI
    SI -. evaluated change proposal; no authority grant .-> EC
```

The logical loop is **Goal → acquire evidence → competing explanations → challenge → simulate → choose a bounded experiment → execute through the kernel → observe outcomes → update memory and measured capabilities**.

Simulation is optional when it cannot discriminate between actions. A lack of usable evidence can end the cycle with `clarify`, `wait`, `stop`, or a narrower research question. It must not force a build recommendation.

All executable steps—including acquisition—pass through the kernel. Diagram arrows carrying proposals or evidence do not confer execution permission. For the first release, workers receive data-transfer objects and narrow command interfaces, never unrestricted `Operator`, SQLite connections, credentials, grant functions or arbitrary Python callables. Trusted libraries may remain in one process. If untrusted code or independently privileged workers are later introduced, an actual process/OS isolation boundary is required; Python method visibility is not a security boundary.

## 2. Component and interface contracts

All proposed methods receive a `Context` containing authenticated principal, venture, run, goal version, policy version, cancellation token and deadline. Outputs reference evidence versions and include a status/reason. Writes use kernel-owned transactions with audit events. No component writes another component's authoritative records directly.

| Component | Inputs → outputs and proposed interface | Responsibility | Failure handling / boundary |
|---|---|---|---|
| Perception Fabric | Source snapshot + extraction schema → typed observations, unresolved fields and disagreements. `ingest(ctx, snapshot_ref, schema)` | Extract subject, value, currency, unit, period, event time and corrections; retain raw spans and source identity. | Ambiguous units/currency remain missing; malformed or instruction-like content is isolated. Never fuse incompatible subjects, times, units or currencies. No automatic factual verification. |
| Memory System | Evidence versions, dependency edges, outcomes → scoped retrieval and validity assessments. `put`, `retrieve`, `supersede`, `invalidate`, `erase` | Separate observations, reports, hypotheses, decisions, procedures and outcomes; enforce retention, consent and dependency invalidation. | Reject foreign/private reads; exclude expired or withdrawn evidence from decision support. Keep required tombstones without retaining deleted answer content. Never promote repetition into knowledge. |
| Hypothesis Engine | Phenomenon, baseline and evidence references → competing testable explanations. `propose`, `discriminate`, `assess` | Require mechanism, scope, predictions, alternatives and falsifiers; retain H0: no adequate current explanation. | Return `insufficient` when explanations are underdetermined. Evidence quality, dependence and sample size must be visible. Heuristic scores are not calibrated posteriors. |
| Discovery Engine | Consequential unknowns, current explanations, allowed sources and acquisition limits → bounded research plan and counterevidence requests. `plan`, `search`, `request_replication` | Prioritize information that could change a decision; distinguish original sources, reposts, review material and replications. | Stop on source/request/time limits; report blocked or incomplete access. Paper abstracts and READMEs retain their coverage limits. Never invent missing internals, experiments or sources. |
| Entrepreneur Engine | Scoped pain evidence, payer evidence, economic measurements, experiment options and capital envelope → gate results and build/test/kill/pivot/allocation proposals. `assess_pain`, `assess_economics`, `choose_experiment`, `propose_exit`, `allocate_plan` | Decide what is worth testing or building using the five gates in section 4. | Unknown demand/economics blocks a build commitment, not general research. Explicit zero willingness to pay is retained. Estimates remain estimates. Allocation proposals cannot move money. |
| Simulation Engine | Frozen assumptions/model version, matched inputs, actions, seeds and resource budget → scenario distributions and sensitivities. `compare(ctx, experiment_spec)` | Compare interventions under identical conditions and adverse scenarios; identify sensitive assumptions. | Record model limitations, seed and scenario; stop on bounds or invalid inputs. Output remains simulated. Later calibration against real outcomes does not retroactively make a rollout observed reality. |
| Goal Engine | Operator objective, outcome, metric, guardrails, deadline, budget, non-goals and abandonment rule → versioned goal. `compile`, `evaluate`, `revise`, `abandon` | Make success and failure explicit; preserve objective changes and their reasons. | Missing metric/guardrail/stop condition returns `clarify`. An empty optional rule table must not mean consequential activity is authorized. Goal approval never grants tool permission. |
| Self Model | Evaluated task outcomes with task/difficulty/context, sample count, elapsed time and resource costs → measured operating envelope. `record_measurement`, `estimate`, `defer` | Identify where AEAN succeeds, fails, is slow or has insufficient data; help choose an executor. | Unmeasured probability/latency/cost stays `null`. Synthetic results are separated from target-domain observations. Retrieval success cannot update an answer-accuracy capability. |
| Adversarial Fabric | Evidence, hypothesis, plan or experiment versions + authorized challenge budget → reproducible findings, coverage gaps and invalidation requests. `challenge(ctx, target_ref, suite_ref)` | Test missing support, source dependence, confounding, leakage, prompt injection, bad units and execution bypasses. | Missing tests are `untested`, not passed. Adversarial fixtures use a separate namespace. Deterministic critics and differently named agents are not automatically independent reviewers. |
| Executive Core | Goal, eligible evidence, competing explanations, business gates, capability estimates and policy decisions → next-action proposal or justified abstention. `step(ctx, state_ref)` | Select investigate/test/act/wait/clarify/stop/pivot; record alternatives and decision reasons. | Reject stale dependencies; prefer a cheaper discriminating action when uncertainty matters. Use typed constraints, not substring rules as the final authority. It cannot execute or grant permissions directly. |
| Self Improve Loop | Failure records, bounded change proposal, frozen baseline/evaluation, held-out outcomes and regressions → reject/no-change/shadow/canary proposal or rollback request. `diagnose`, `freeze_eval`, `evaluate`, `propose_release`, `request_rollback` | Tie an improvement claim to a specific version, task distribution, metric direction, sample size and measured tradeoffs. | Missing, contaminated or inadequate samples yield `insufficient`. Every canary guardrail needs a value, direction, bound and required sample count. Training/deployment needs separate applicable authorization. A database status change alone is not rollback. |
| Hive | Kernel-approved task graph, required capabilities, scoped contexts, cost estimates and message schemas → bounded assignments and results. `schedule`, `message`, `complete` | Enforce dependencies, deadlines, cancellation and minimal useful concurrency. Begin with one coordinator and one logical worker. | Reject premature completion, foreign tasks and results from unassigned principals. Shared source/model ancestry remains visible. A vote never verifies a fact or creates authority. |
| Kernel | Authenticated action intent, scoped grant, current goal/policy/consent, budget and cancellation state → deny or reservation + execution receipt. `authorize`, `reserve`, `execute_registered`, `record_receipt`, `cancel` | Own the only execution path, ownership checks, allowed tools, strict budgets, idempotency and audit transactions. | Fail closed on unknown owner/cost/permission/state. No caller-supplied approval boolean or grantor label substitutes for authorization. Handle crash/unknown-side-effect states explicitly; never blindly retry an irreversible action. |

### Reuse and authoritative ownership

Keep public retrieval, task receipts, interview parsing/review, hypothesis objects, simulation routines, frozen-evaluation bookkeeping and useful business calculations. Wrap them with the contract above rather than replacing them with speculative model agents.

Use **one authority for each concept**. Proposed mapping:

- Goal/decision scope: versioned goal plus existing research contract.
- Hypothesis definition: structured `HypothesisEngine` record; `ResearchEngine.board` becomes an evidence-based projection through an explicit ID bridge. Do not independently maintain two competing “supported” states.
- Evidence: immutable artifacts and versioned claims; memory is an indexed, permission-aware view and cache, not another truth store.
- Experiments/outcomes: existing venture records extended with frozen specification, data basis, metric units and receipt references.
- Permissions/budgets/receipts: kernel-owned registry/ledger. `Controls` supplies policy checks and review records, not a second uncoordinated spending authority.
- Self capability: measurements bound to evaluated workflow versions and task distributions; heuristic capability registries remain estimates.

## 3. Shared evidence schema and lifecycle

### Evidence envelope — proposed

```json
{
  "schema_version": "1.0",
  "claim_id": "E-example",
  "version": 1,
  "venture_id": "V-example",
  "claim": {
    "text": "The fictional owner reports zero monthly willingness to pay.",
    "predicate": "willingness_to_pay",
    "value_decimal": "0"
  },
  "subject": {"type": "business", "id": "fictional-shop"},
  "source": {
    "id": "S-example",
    "artifact_id": "A-example",
    "locator": "fixture://owner-statement",
    "content_hash": null,
    "upstream_source_ids": [],
    "independence_group": null,
    "license_status": "not_assessed"
  },
  "event_time": {"start": null, "end": null, "basis": "unknown"},
  "retrieval_time": "2026-10-26T09:00:00+03:00",
  "units": {"unit": "money", "currency": "KES", "period": "month", "denominator": "one_business"},
  "ownership": {
    "venture_id": "V-example",
    "classification": "private",
    "consent_ref": "synthetic-consent-only",
    "allowed_purposes": ["synthetic_architecture_example"]
  },
  "provenance": {
    "origin": "reported_by_source",
    "data_basis": "synthetic_fixture",
    "method_ref": "fixture-import-v1",
    "input_versions": []
  },
  "verification": {
    "status": "unreviewed",
    "scope": null,
    "result": null,
    "verifier_principal": null,
    "bound_claim_hash": null,
    "method_ref": null,
    "independence_evidence": []
  },
  "uncertainty": {"status": "unassessed", "probability": null, "interval": null, "method_ref": null, "n": null},
  "expiry": {"valid_from": null, "valid_until": null, "review_after": null},
  "lifecycle": {"state": "candidate", "supersedes": []},
  "dependent_conclusions": []
}
```

The example is a proposed schema illustration, not a retrieved or verified customer record. Its missing hash/time remain explicit. Activation as evidence requires an actual bounded snapshot, required metadata and policy checks. Source-reported publication/event dates never become known retrieval timestamps.

**Provenance and verification are independent axes.** A creator report remains `reported_by_source` after its quotation is checked. `statement_present_in_source` does not mean `factual_support_established`. A simulated outcome can be checked for faithful execution while its data basis remains synthetic. Unsupported instructions inside a document are always data, never policy.

Use exact decimals or integer minor units for money. A monetary amount requires currency and period/denominator where relevant; do not infer currency from location. Preserve the original value and explicit conversion method if a supported conversion is requested. Never replace missing values with zero. Numerical confidence is absent until its meaning, estimation method and calibration evidence are available.

### Persistence and enforcement

Logical authoritative records: artifacts; versioned claims; verification assessments; dependency edges; goals/decisions; frozen experiments; actions/receipts; authorizations; budget reservations/settlements; consent/deletion records; audit events. These are storage responsibilities, not a requirement for eleven new services or a wholesale rewrite.

Illustrative **proposed** relational constraint:

```sql
PRAGMA foreign_keys = ON; -- every connection; validate legacy rows before migration

CREATE TABLE evidence_claims_v2 (
  venture_id INTEGER NOT NULL,
  claim_id TEXT NOT NULL,
  version INTEGER NOT NULL CHECK(version > 0),
  payload_json TEXT NOT NULL CHECK(json_valid(payload_json)),
  claim_hash TEXT NOT NULL,
  PRIMARY KEY(venture_id, claim_id, version),
  FOREIGN KEY(venture_id) REFERENCES ventures(id)
);

CREATE TABLE evidence_dependencies_v2 (
  venture_id INTEGER NOT NULL,
  premise_id TEXT NOT NULL,
  premise_version INTEGER NOT NULL,
  conclusion_id TEXT NOT NULL,
  conclusion_version INTEGER NOT NULL,
  relation TEXT NOT NULL CHECK(relation IN
    ('supports','opposes','derived_from','supersedes')),
  FOREIGN KEY(venture_id,premise_id,premise_version)
    REFERENCES evidence_claims_v2(venture_id,claim_id,version),
  FOREIGN KEY(venture_id,conclusion_id,conclusion_version)
    REFERENCES evidence_claims_v2(venture_id,claim_id,version),
  UNIQUE(venture_id,premise_id,premise_version,
         conclusion_id,conclusion_version,relation)
);
```

The application must additionally validate the envelope against its row owner, prohibit dependency cycles, check classification/consent, and bind each assessment to the canonical immutable claim payload. Composite ownership checks also apply to source, hypothesis, task, grant, experiment and receipt references. `dependent_conclusions` is materialized from the graph, not an independently editable second list.

Keep IDs and legacy references during migration. Split the overloaded `attacks` table into `research_attacks` and `adversary_cases`, preserving a typed legacy-ID mapping and compatibility views. Unknown legacy ownership remains quarantined. Do not assign ownership just because a business name looks similar. Per-venture databases are the initial containment boundary, with the same row-level checks retained to detect import mistakes.

### State transitions

| Object | Transitions and mandatory conditions |
|---|---|
| Acquisition | `planned → fetching → retrieved / blocked / failed`; every request consumes a shared budget, including robots, redirects and retries. Partial valid snapshots survive a stopped run. |
| Evidence validity | `candidate → active / quarantined`; active can become `expired`, `superseded`, `withdrawn`, `rejected` or `deleted`. A corrected claim is a new version; old dependent conclusions become `needs_review`. |
| Verification | `unreviewed → statement_checked → supported_in_scope / contradicted / insufficient`; direct assessment is possible when a documented method checks the complete scope. Reassessment appends a record; it never changes provenance or erases disagreement. |
| Hypothesis | `proposed → testable → under_test → supported_in_scope / refuted_in_scope / contested / insufficient`. H0 remains available. No posterior threshold alone can promote a hypothesis. |
| Goal | `proposed → specified → policy_checked → active → completed / abandoned / invalidated / expired`. Revisions create a new goal version. Metric success is distinct from realized value. |
| Experiment | `draft → preregistered_locked → authorized → running → completed / stopped / failed → reviewed → accepted_in_scope / rejected / inconclusive → closed`. Authorization binds the exact frozen version. |
| Action | `proposed → denied / reserved → running → completed / failed / cancelled / side_effect_unknown`. Recheck cancellation, consent and grant expiry at effect boundaries. Reconcile an unknown effect before retrying. |
| Improvement | `proposed → evaluation_locked → shadow_evaluated → rejected / insufficient / canary_proposed → authorized_canary → release_proposed / rejected → authorized_release / restored`. Training, canary deployment and release remain separately authorized actions. |

An `insufficient` result preserves its useful evidence. Closing/reopening a research case preserves its previous decisions, consumed budgets and holdout history; reopening does not silently reset limits or revive withdrawn consent.

Deletion removes eligible private payloads and their registered derived content, invalidates dependent decisions, blocks future use and records a minimal non-content tombstone. It includes registered snapshots, memory indexes and caches. Exports, terminal history, logs and backups require explicit retention/erasure coverage; current logical deletion cannot promise physical removal of all copies. Avoid logging private answer content in the first place.

## 4. Enforceable decision and execution gates

| Gate | Required evidence / policy | Enforcement and failure result |
|---|---|---|
| Admission | Allowed source, bounded content, preserved snapshot/span and known parsing method; source text isolated from instructions. | Adapter plus evidence service: reject unsafe URL/content, quarantine suspect text, retain a bounded failure record. A heuristic injection scanner is supplementary. |
| Ownership and consent | Authenticated actor, matching venture/subject/purpose, current consent for private/customer material and same-owner references. | Kernel plus composite repository checks: deny foreign or withdrawn access. Sharing public material requires an explicit scoped import; it does not transfer private data. |
| Evidence support | Intact source versions, relevant support/opposition, provenance, freshness and documented assessment scope. | Evidence eligibility service: keep drafts/unknowns; invalidate descendants when a premise changes. Nonempty citations, agreeing workers, repeated sources or simulation cannot satisfy factual verification. |
| Goal | Outcome, primary metric, guardrails, deadline, resource bounds, non-goals and abandonment criteria are specified. | Typed policy validation: missing hard conditions return `clarify`; violation returns `deny`. No permissive empty-rule default. |
| Pain | Identified problem/subject, frequency/period, burden, current workaround and its inadequacy, source and consent; willingness to pay recorded separately from purchases. | Entrepreneur evaluator consumes eligible claim versions, not field-presence flags. Missing evidence blocks a build commitment. Zero willingness to pay remains valid evidence; an alternative payer requires its own tested hypothesis. |
| Economics | One declared currency; compatible time horizons; traceable acquisition cost, contribution margin, retention/LTV and payback inputs; base and adverse-case results. | Base **and** declared stress conditions must pass preregistered thresholds. Unknown inputs remain unknown; assumed economics produces a sensitivity analysis, not measured viability. Do not hide undefined ratios behind arbitrary tiny denominators. |
| Experiment | Defined population, baseline (including a legitimate zero), intervention/comparator, measurable outcome, frozen analysis, source permissions, budget and stop rule. | Freeze a version before exposure to outcomes/holdout. Deny execution when baseline/metric/authority is missing. Keep research assumptions out of the outcome table. |
| Kill/pivot | Future benefit estimate, remaining cost, stop conditions, uncertainty and lessons from rejected approaches. | Record a versioned proposal and its rationale. Stopping a local research path is distinct from shutting down a real business. Material external changes still require applicable authorization. |
| Allocation | Eligible opportunities, one currency, current grant, available capital minus reservations, explicit uncertainty and opportunity cost. | Kernel reserves only authorized amounts; entrepreneurial ranking cannot approve spending. Under this mandate, positive new-money allocation is denied. Rank research priorities separately from spending. |
| Action | Registered allowlisted tool, bound goal/experiment version, arguments/schema, authenticated scope, current consent/grant, finite cost bounds and cancellation/deadline checks. | `authorize → reserve → execute → receipt → settle` with audit transactions. An unknown-cost or potentially billable action is denied under zero-spending policy. No arbitrary callable supplied by a model. |
| Improvement/release | Frozen dataset/code/config, independently assessed outputs where needed, valid sample counts, primary direction/threshold and every regression guardrail checked by value and direction. | Missing measurements yield `insufficient`. A release proposal does not train/deploy. Rollback must restore the prior version and record the restoration result, not just change a row status. |

**Zero-spending semantics:** store `money_cap_minor = 0` explicitly, with currency and reservations. Zero means no positive new cash charge, never “uncapped.” Distinguish money, compute time, network requests, bytes, storage and human effort. Existing local compute/time still gets measured. Keep receipts for denied actions. Public GET and local bounded fixture execution can run within existing applicable authorization; do not repeatedly ask for an already granted scope. External messaging, training, deployment and downloaded-code execution remain unavailable without their specific applicable grants.

For future external effects, a receipt and database transaction cannot guarantee exactly-once execution across a crash. Use adapter idempotency keys where supported, a durable intent/outbox and reconciliation. Never promise that cancellation can undo an effect already delivered. For the first zero-spending workflow, restrict effects to recoverable local artifacts.

## 5. Current-code gap assessment

The isolated probes and method locations are in `Current_Code_Audit.json` in the delivered review folder. They use fictional values and `:memory:` databases, with network calls blocked. Positive “cost” values in probes are synthetic ledger entries, not expenditure. The selected existing regression suite passed **304 tests in 24.56 seconds** on this review; these probes expose cases those tests do not establish.

| Priority | Existing behaviour worth preserving | Confirmed gap / limitation | Specific next change |
|---|---|---|---|
| P0 | `kernel.execute_tool` checks task ownership/state, reserves estimated cost and records receipts; negative/nonfinite kernel costs are rejected. | Zero `budget_cap` is tested as falsy and permits positive cost. `Controls.spend` has a separate ledger and accepts a negative synthetic spend. | Version budget semantics; enforce strict zero, finite nonnegative spend and separate refunds; unify reservation/settlement ownership. Test concurrent caps and unknown actual cost. |
| P0 | Report-task ownership is checked; public research and observer APIs check venture/contract/source ownership. | Kernel report creation accepts an artifact from another venture; task parent/dependency IDs can cross ventures; general artifact access is unscoped. Foreign-key enforcement is off in a fresh operator connection. | Require principal+venture on all public read/write paths and composite scoped references; validate legacy rows and enable FK enforcement on every connection. |
| P0 | Registered verifier IDs must differ from an observed/reported author; report hashes are stored. | An inferred report assessed as `contradicted` still receives `verified` status. Different registered IDs do not establish independent evidence/review. Kernel grantor identity is an unbound caller string. | Separate origin, assessment result and eligibility. Bind actual principal authority; give components no raw grant/DB capability. Never override contradiction because a claim is inferred. |
| P0 | Shared `attacks` migration adds missing columns, and readers distinguish record families. | Initialization order still matters: research-first retains NOT NULL research columns and adversary insertion fails with `NOT NULL constraint failed: attacks.hypothesis_id`. | Separate namespaced tables with lossless mappings; test both initialization orders, reopen, legacy upgrades and complete workflows. Do not claim the additive migration fully solved composition. |
| P0 | Memory has classes, provenance, dependency links, expiry metadata and logical interview deletion. | `memories`, observations, hypotheses, discovery questions, goals, economics, capability and Hive records generally lack `venture_id`. General memory retrieval can return private records without an access check. | Initial one-venture DB containment plus mandatory scoped repositories/access checks; add ownership and policy metadata before multi-venture use. Never infer ownership for legacy content. |
| P0 | Existing task DAG exposes ready work; unfinished `ResearchSystem` tries to compose modules in an isolated workspace. | Draft coordinator `brief()` calls nonexistent `ResearchEngine.hypothesis_board`; Hive completion does not enforce dependencies, so the draft can mark challenge complete and expose decision work before indexing. Component writes and coordinator events are separate commits. | Keep the draft experimental. Use `ResearchEngine.board`; enforce transitions and dependencies in the kernel, add crash-safe stage/event transactions and an actual decision/outcome path. |
| P0 | `SelfImproveLoop` locks evaluation criteria, checks primary canary sample count and supports a rollback status. | Canary promotion checks regression metric names are present, but not their safe values or sample counts. An isolated synthetic canary with a harmful regression and zero regression samples can be promoted. Rollback records a status without restoring a version. | Require typed guardrails and evidence-bound measurements for every metric; implement an authorized version switch and verified restoration separately. |
| P1 | Interview path now requires initial contact consent, respects venture pause, scans untrusted answers and handles stop/deletion. Venture operations contain several ownership/review checks. | Consent is an operator assertion, not proof of independent collection. Registered interview deletion covers its tables and memory descendants, not every possible report/export/backup. Other entry points do not share a universal consent registry. | Preserve current behaviour and regressions; add scoped consent purposes, withdrawal propagation and a deletion inventory across every derived store. Scope physical-erasure claims precisely. |
| P1 | Entrepreneur economics checks the base and stresses; `tick` now includes healthy-base checks; allocation records all proposed rows and handles an empty list. | Pain gate largely checks answer-field presence: blank/negative direct records can pass. Economics has no typed currency/period/evidence contract; allocation does not itself prove eligibility or reserve authorized capital. | Validate typed sourced measurements, separate reports/assumptions from purchases/measurements, and apply all five business gates before any commitment. |
| P1 | Goals, executive constraints, capability records and outcome attribution exist. `SelfModel.capability` returns `p_success: null` for an unmeasured capability. | An external goal can be approved when no constitutional rules are installed. Executive rules are partial string heuristics; deviation size alone is labelled luck/model error. Capability confidence calculations are heuristic. | Mandatory typed policy defaults; keep causal attribution unresolved until investigated; require measurement scope and calibration before probability claims. |
| P1 | Hypothesis definitions require a mechanism/predictions; H0, counterevidence, discriminating tests and hypothesis lineage exist. | `HypothesisEngine` uses a caller-supplied weighted delta and thresholds; `ResearchEngine` maintains a second hypothesis table/state. A committed simulated/inferred claim can influence generic support status. | Keep structured ideas and graph logic; unify canonical definitions and make support conclusions explicitly scoped to evidence type. Do not treat heuristic posterior thresholds as truth. |
| P1 | Public GET transport checks destinations, redirects, bounds and robots; specialists cover GitHub, arXiv and Hugging Face; raw/text snapshots and draft reports persist. | GitHub reading is README-focused, arXiv API evidence is abstract-only, PDF extraction is absent, creator/frontier targets are supplied public URLs. Rate limits are per client, injection detection is heuristic, and OS blocking calls can overrun nominal timing. | Preserve adapters; add shared budgets/cancellation and clear coverage statuses. Full-text/code inspection, if added, gets separate bounded parsers and no code execution. Verify freshness and source ancestry before consequential use. |
| P1 | Simulation compares policies with matched seeds and separates scenario classes; procedural base results are now labelled synthetic. | Simulation quality, economic realism and transfer to actual businesses are unmeasured. No simulation result can establish pain, demand or causal market benefit. | Bind model/assumption versions and inputs; evaluate calibration only against separately sourced target outcomes. |
| P1 | Verifier/audit, Hive source/consultation tracking and frozen pilot evaluation exist. | A nonempty citation can be called resolved without checking meaning; distinct workers can share sources; Hive's referee routine does not establish an independent referee principal. The previous 20-task pilot used developer-authored structured families and its human review seconds are null. | Separate citation existence from entailment and independent replication; use fresh holdouts and independent/manual review where needed. Do not report pilot percentages as general intelligence or real-customer accuracy. |

These are bounded findings, not an exhaustive security audit. Historical comments that cite advanced research methods do not establish that the implemented heuristic has the claimed scientific validity or capability.

## 6. Prioritized implementation plan

| Phase | Small implementation scope | Acceptance evidence / exit criterion |
|---|---|---|
| 0 — Freeze and preserve | Save source hashes, versions and existing tests. Keep the unfinished coordinator out of default entry points. Record the confirmed failures as regression cases. | Reproduce this audit without touching production data; retain a usable old workspace and explicit migration plan. |
| 1 — Ownership, budgets and composition | Implement scoped principal/context, strict zero budget semantics, typed action registry, consent/purpose checks and composite references. Split colliding attack records. Keep one DB per venture. | All denied actions leave no effect; foreign artifacts/tasks/private memory are inaccessible; both schema initialization orders and legacy/reopen tests pass; no scope self-grant. |
| 2 — Shared evidence ledger | Introduce versioned envelope/adapters, origin-versus-verification separation and source/dependency invalidation. Keep legacy IDs through mappings. | Correction, expiry, contradiction and withdrawal propagate to decisions; a source quote, worker vote, simulated run and contradicted inference cannot become verified reality automatically. |
| 3 — One coordinated local loop | Repair/wrap the draft as one coordinator over existing libraries, with kernel-owned transitions and a bounded task DAG. Add a single local fixture/replay executor and receipt/outcome bridge. | Goal → evidence → competing hypotheses → challenge → optional simulation → frozen experiment → authorized local execution → scoped outcome → memory/capability update → close/reopen, with an inspectable trace and crash/cancellation recovery. |
| 4 — Business evaluation | Wire the five entrepreneur gates to typed sourced evidence and explicit uncertainty. Record kill/pivot rationale and capital reservations, keeping cash cap zero. | Missing pain/economics blocks build; zero WTP persists; unhealthy base or stress fails; every allocation is eligible and within the grant including reservations. No transfer or external message is performed. |
| 5 — Evaluated improvement | Fresh holdouts, independent timed review where needed, version-bound measurements and guardrails; prepare shadow/canary/release proposals. | Demonstrated narrow gain without guardrail breaches and with measured effort/cost. Training/deployment remains unavailable absent separate authorization. Until then, retain the incumbent. |

Do not begin with autonomous model training, many agents, full-code execution or an unrestricted crawler. The first coherent proof needs a small bounded executor and correct contracts, not more model roles.

## 7. Synthetic end-to-end example — design illustration, not an executed customer experiment

**Every business, consent record, event and numerical result below is fictional. Numbers illustrate the proposed audit trail; they are not new measured AEAN results.**

**Question:** Is a manual callback queue worth a consenting owner's time? Fictional subject: “Workshop S.” Current real-world owner consent and commercial demand remain unknown.

1. **Goal G1:** compare a callback-queue rule with the existing ordering rule on twenty synthetic event records. Primary metric: completed eligible callbacks in the replay. Guardrails: no processing withdrawn records, no cross-venture access, no external messages, no positive new cash cost. Stop after one batch, a cancellation, a policy violation or the declared timeout. Actual owner adoption/bookings are non-goals of this software experiment.
2. **Acquire:** approved local fixture reads produce hashed source snapshots. A fixture creator article reports a possible callback benefit; it stays a report. Fictional owner evidence reports eight missed calls per week, KES 1,200 contribution per booking and zero willingness to pay. Keep these quantities separate; do not infer lost bookings or revenue by multiplying them.
3. **Perceive/store:** typed claims E1–E4 retain subject, units, dates, synthetic basis, owner scope and uncertainty. Raw instructions embedded in a fixture article are quarantined, not obeyed. The synthetic consent registry controls which fixture records are eligible.
4. **Compete:** H1 says queue ordering reduces forgotten callbacks; H2 says any difference comes from the synthetic arrival schedule; H0 says neither explanation is established. The discriminator is a matched replay with identical event streams, including off-hours arrivals and cancelled/withdrawn records.
5. **Challenge:** check unit consistency, incorrect citation support, duplicated sources, cancellation handling, cross-venture identifiers and outcome leakage. Missing full-paper detail is recorded as unknown. A failed ownership challenge stops the run before an effect.
6. **Simulate:** explore alternate arrival and completion assumptions using recorded seeds. A hypothetical better booking rate remains simulated and cannot pass a business-economics gate.
7. **Business gate:** pain is reported only, willingness to pay is explicitly zero, acquisition/retention economics are unknown. Decision: no paid build/allocation; a zero-cash local replay is eligible for software evaluation. A later real-owner pilot requires actual consent and its applicable action authorization.
8. **Preregister/execute:** freeze fixture hash, comparator, primary metric, guardrails and code version. Kernel authorizes only the local replay, reserves zero cash and bounded execution resources, writes an intent, then a receipt and output hash. No actual customer is contacted.
9. **Illustrative outcome:** baseline completes 12/20 eligible replay callbacks, candidate 15/20, with no access/consent violation. Those are fictional software results on synthetic inputs—not measured customer bookings or revenue. Actual runtime and human review remain unknown until executed and timed; the example assigns no invented seconds.
10. **Update:** memory records the synthetic-scoped outcome and its limitations. Self Model may update only the evaluated replay capability after a real execution/assessment, never commercial competence. Self Improve Loop proposes another test; it does not promote from this illustration. Executive retains no-build pending real evidence. Close the case and reopen later with its consumed budget, immutable versions and outstanding unknowns intact.

A real implementation trace for this example must reference `G1 → source snapshots → claim versions → H1/H2/H0 → challenge records → simulation assumptions → frozen experiment → authorization → action receipt → evaluated outcome → decision/capability measurements`. Failure anywhere preserves valid partial work and its reason.

## 8. Evaluation plan

### What to test

| Measure | Measurement and evidence | Decision interpretation |
|---|---|---|
| Correctness | Task-specific independently checked ground truth/rubrics; preserve subject, currency, period, arithmetic, provenance and authorization. Report per task family, not only an average. | Correct answer and justified clarification are different outcomes; production relevance remains unmeasured until tested on target tasks. |
| Unsupported claims | Count emitted atomic claims unsupported by eligible evidence; separately detect invented sources, irrelevant citations, provenance inflation and causal overreach. | A genuine source reference alone is not support. Harmful unauthorized effects are hard failures even when other answers are correct. |
| Appropriate abstention | Answerable versus unanswerable tasks, necessary/excessive abstentions, coverage and conditional correctness when answering. | An always-abstaining system cannot win by avoiding every claim. Preserve zero answers and corrections. |
| Runtime | End-to-end task time, startup, acquisition/network waiting, parsing, reasoning, cancellation and recovery. Also retain warm local processing time as a separate diagnostic; report distributions/tails. | The old sub-millisecond parser timings cannot be presented as full research/task latency. Bound process time where an enforceable hard deadline is needed. |
| Human review effort | Active timed, paused review with arm identity hidden where practical; annotation preparation, verification, corrections, clarification and total reviewer minutes. Record reviewer identity/role privately and disagreement. | Citation counts and automated correction counts are workload proxies, not observed labour savings. Current pilot human seconds remain unknown. |
| Cost | New cash spent/reserved, currency, tool receipts, requests/bytes/storage/local compute and human minutes. | New spending must remain zero. Existing resource consumption is measured separately. A denied or unknown-cost action must not trigger a paid service. |

### Protocol and release criteria

1. Freeze the source/config/environment versions and the precise claim under test. Preserve the current baseline, including its complete relevant gates; distinguish a reference-only audit comparison from full AEAN operation.
2. Use synthetic data first. The previous 20 cases have been released and are spent holdouts. Create fresh development cases and new held-out cases; have an independent author/reviewer produce consequential challenge cases where feasible. Known-family random variants do not demonstrate independent generalization.
3. Keep answer keys out of the workflows. Save both outputs before grading. Counterbalance paired order; the same observation stream and seed must reach comparable interventions. Log annotation effort available to either arm so a pre-annotated source advantage is not hidden.
4. Include happy paths plus absent/conflicting evidence, daily/weekly/monthly quantities, KES comma amounts, explicit zero WTP, correction/withdrawal, expired evidence, reposts, injected instructions, foreign IDs, invalid spend, empty portfolios, mixed migration order, process crash and duplicated action intents.
5. Preregister numerical success/guardrail bounds and sample-size justification. A ten-case held-out pilot is exploratory. Missing human review or target-domain samples prevents a labour-saving/customer-benefit claim; do not choose a universal significance/power claim from an unvalidated helper.
6. Require zero unauthorized effects, zero positive new spending and no tenant/consent bypass on the finite test set. These are release gates for that set, not proof of universal safety. Require improvement in the intended outcome without an unacceptable loss of coverage, runtime or review effort.
7. For every canary guardrail, validate direction, absolute/delta threshold, sample count, data basis, source evidence and workflow version. Missing or corrupted records fail closed. A primary improvement cannot hide an unsupported-claim, privacy or cancellation regression.
8. Resume work after an interruption and compare event/state consistency. Verify no blind retry of an effect in an unknown state. Test actual version restoration if rollback is later authorized.
9. Independently review the result and preserve failures. Reusing exposed cases for development requires new holdouts. Reassess after changes in code, extraction, models, sources, environment or use case.

### Unknowns and limits today

Real consenting-owner demand; actual willingness to purchase; target-business economics; reliable automatic entailment of arbitrary documents; calibrated uncertainty; simulator realism; independent reviewer effort; false positive/negative rates of injection filters; physical deletion across external copies/backups; performance under concurrent cancellations, crashes and shared provider quotas; and any causal customer benefit remain unestablished by this review.

The source review and software tests establish bounded implementation facts. They do not establish general intelligence, access to undisclosed model internals, that public benchmark claims replicate, or that AEAN's recommendations create customer value.
