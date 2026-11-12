# D06 — AEAN Enterprise Operating System v1

**Status:** specified from the current repository; integration and production
qualification remain incomplete.  
**Machine contract:** `audit/enterprise_os_v1.json`  
**Verifier:** `scripts/enterprise_os.py`  
**Authority:** zero new spending; no external execution is authorized; customer-
facing autonomy remains Level 1.

## 1. Decision

AEAN's Enterprise OS should be a **small typed coordination layer over the
existing modular monolith**, not a new collection of independent agents. The
existing workflows remain responsible for their domain records. The independent
kernel remains the only gateway for protected execution.

This choice preserves useful implemented behavior:

- the kernel's ownership, task, budget, permission, cancellation, idempotency
  and receipt controls;
- the approval and scoped authorization ledgers;
- evidence-first research and software-selection workflows;
- package, quote, work-order, settlement and commercial outcome state machines;
- local economic models, metrics, outcome review and offline consolidation;
- provider guards that separate a prepared action from an executed action.

It does **not** claim a production Enterprise OS. AEAN lacks production identity
and tenant isolation, a qualified financial journal and reconciliation loop,
disaster recovery, qualified legal approval, measured support capacity, and a
real consenting-customer outcome.

## 2. System boundary

```text
                          Human authority
                                |
                                v
  +---------------------------------------------------------------+
  | Independent governance: ownership | consent | permission      |
  | approval | budget reservation | cancellation | audit receipt  |
  |                         ops/kernel.py                          |
  +-------------------------------+-------------------------------+
                                  ^ deny / bounded authorization
                                  |
  +-------------------------------+-------------------------------+
  | Enterprise OS coordination                                    |
  |                                                               |
  | Strategy -> Research -> Finance -> bounded work proposal       |
  |    |          |           |                                   |
  |    +-> Marketing / Sales / Procurement / Vendor / Support     |
  |               |                                               |
  | Engineering <-+-> Project management -> Monitoring/Incident   |
  |                                                               |
  | Legal/compliance supplies gates, not invented legal approval  |
  +-------------------------------+-------------------------------+
                                  |
                                  v
  +---------------------------------------------------------------+
  | External providers and real outcomes                          |
  | untrusted response -> receipt -> reconciliation -> evidence   |
  +---------------------------------------------------------------+
```

The AEAN Brain may research, forecast and propose. It cannot approve its own
work. The Marketplace may retain catalog and order records even if the Brain is
unavailable. The Learning System may propose changes but cannot change authority
or financial controls. Provider responses are observations, not proof that the
intended business outcome occurred.

## 3. Business functions

| Function | Existing behavior preserved | Contracted output | Current boundary |
|---|---|---|---|
| Strategy | goals, business gates, executive proposals | strategy or investigate/test/wait/stop/pivot proposal | advisory; no calibrated real outcome |
| Research | source registry, observation and research workflow | provenance-preserving finding with counterevidence and unknowns | public/sensitive acquisition requires authority |
| Finance | unit economics, commercial events, settlement candidates, controls | currency-precise model, budget or reconciliation decision | no double-entry/provider reconciliation qualification |
| Engineering operations | local changes, tests, approval execution, guarded deploy adapter | artifact, test receipt, approval request, deploy receipt/denial | no qualified CI/CD, rollback or DR |
| Marketing | contact/consent records and guarded email provider | local draft, approved send receipt, measured observation | no autonomous publication or validated CAC |
| Sales | quotes, work orders and commercial-cycle evidence | offer/order state and acceptance/payment evidence | legacy commercial path is single-venture |
| Customer support | support events, review/dispute/refund states | support state, escalation, refund candidate, reopened outcome | no measured SLA or live refund integration |
| Procurement | requirements, product/offer evidence and deterministic comparison | reviewed recommendation or abstention | purchase and provisioning remain disabled |
| Vendor management | organization, package and reputation registries | vendor/package eligibility and suspension proposal | listing never implies resale or payment rights |
| Legal/compliance | authorization and commercial-readiness gates | allow/deny/escalate plus missing dependency | not legal advice or qualified approval |
| Project management | kernel/hive tasks, dependencies, goals and worker lifecycle | bounded assignment and completion/failure evidence | two task representations require adapters |
| Monitoring/incident response | metrics, controls, outcomes and offline sleep reports | alert, containment request, reconciliation or reopen recommendation | not continuous production monitoring |
| Governance/human approvals | kernel, approval queue and authorization ledger | denial or time-bounded authorization with receipt | single-operator prototype; no production IAM |

Each function is a workflow, not necessarily an agent. A specialized worker or
model should be added only when it beats the shared approach on a frozen test
and its coordination cost is justified.

## 4. Tool contracts

Every tool request carries at least:

```text
request_id / idempotency_key
venture_id and organization_id (when available)
task_id and dependency versions
requester identity and role
tool class and provider
typed arguments plus request hash
required permission and consent reference
estimated cost, currency and budget reservation
approval reference and expiry
cancellation token / deadline
result status, provider reference and actual cost
started_at / completed_at
receipt and audit-chain reference
```

The current machine contract defines eight classes:

| Tool class | Default | Approval | Required behavior |
|---|---|---|---|
| local read/compute | allow only inside owned scope | no | receipt; no external effect |
| public web read | deny | yes under current zero-authority posture | named permission, receipt, untrusted response |
| local draft | allow only inside owned scope | no | artifact and receipt; never publish implicitly |
| outbound communication | deny | yes | consent recheck, idempotency, cancellation, receipt |
| production deployment | deny | yes | version pin, tests, idempotency, rollback/cancel, receipt |
| spending/payment/refund | deny | yes | atomic reservation, currency precision, idempotency, reconciliation |
| sensitive-data access | deny | yes | ownership, purpose, minimum scope, access receipt, deletion policy |
| third-party code execution | deny | yes | isolation required; currently unauthorized |

An `unknown_effect` result is a terminal stop for automation. It must be
reconciled against the provider before an operator issues a new command. It is
never an invitation for automatic retry.

## 5. Workflow orchestration

The common projection is:

```text
proposed
   -> evidence_ready
   -> review_required
   -> authorized
   -> executing
   -> succeeded

At any applicable point:
   -> failed | cancelled | unknown_effect

Late evidence, correction, deletion or delayed harm:
   succeeded -> reopened -> evidence_ready or review_required
```

This projection does not replace each domain's valid state machine. It provides
one read model across package, quote, work-order, commercial, approval, research
and kernel records. Initially it should be **read-only**; one global write
coordinator would create new coupling and migration risk.

The command sequence is:

1. Bind the goal, non-goals, owner, deadline and budget.
2. Recheck organization/venture ownership and consent.
3. Acquire versioned evidence; preserve unknowns and disagreements.
4. Form and challenge alternatives.
5. Model base and adverse economics and operational capacity.
6. Prepare a bounded, reversible action with a stop rule.
7. Obtain the applicable human review.
8. Ask the kernel for current authorization; prior approval is not enough when
   permission, consent, dependency or budget state has changed.
9. Execute through one named provider using an idempotency key.
10. Record the provider receipt separately from the business outcome.
11. Reconcile cost and effect; stop on uncertainty.
12. Observe delayed outcomes, propagate corrections and reopen dependents.
13. Update measured capability only from eligible, deduplicated evaluation.

### Failure semantics

- **Invalid request:** no state change; return typed field errors.
- **Missing/expired evidence:** block and return `evidence_ready` requirements.
- **Permission/consent denial:** no provider call; record the denial.
- **Dependency failure or cancellation:** cancel only descendants.
- **Provider rejection:** record `failed`; release or reconcile reservations.
- **Timeout/connection loss after submission:** record `unknown_effect`; do not
  retry until provider reconciliation proves the effect.
- **Completed after cancellation:** retain the receipt and flag it for incident
  review; cancellation does not erase reality.
- **Late correction/deletion:** invalidate dependent conclusions, restrict
  derived summaries and reopen affected decisions.
- **Budget breach:** contain further actions, reconcile actual cost and escalate.

## 6. Governance model

The governance design is intentionally asymmetric:

- cognitive and business workflows can **propose**;
- workers can act only inside a shrinking authority envelope;
- human roles provide applicable authority;
- the kernel independently **denies or authorizes**;
- providers execute and return receipts;
- outcome review decides what actually happened;
- learning proposes changes but cannot edit these rules.

Required invariants:

1. Check ownership at read and write; cross-venture access defaults to deny.
2. Preserve consent scope, expiry, revocation and deletion.
3. Recheck permission, consent, dependency and budget immediately before action.
4. Reserve estimated cost atomically and reconcile actual cost.
5. Bind approval to the exact payload hash; material changes require new review.
6. Use idempotency for every side effect and reject key reuse with a different
   request.
7. Store financial journals outside cognitive memory; models cannot rewrite
   financial facts.
8. Keep provenance separate from verification. Citations, repetition, worker
   agreement and simulation do not establish truth.
9. Keep provider receipt separate from accepted customer outcome.
10. Preserve immutable audit evidence and tested rollback paths.

Human roles in v1 are requester, operator reviewer, financial approver and
security/compliance reviewer. The prototype may have one human filling several
roles, but a production design must define separation thresholds for high-risk
actions. AEAN cannot fill any approving role.

## 7. Integration gaps

The machine contract records eight open gaps. Four are critical:

1. Split SQLite/JSON/JSONL state lacks one atomic organization boundary.
2. Production identity, tenant isolation, backups and disaster recovery are not
   qualified.
3. Payment/refund/settlement records lack a qualified double-entry journal and
   live provider-statement reconciliation.
4. No consenting customer outcome demonstrates economic value or reduced human
   review effort.

High gaps are lifecycle projection, qualified legal/provider decisions, support
and incident capacity, and the vendor/contract/subscription/entitlement path.

## 8. Minimum implementation sequence

1. Keep all external actions and new spending disabled.
2. Add a read-only lifecycle projection that maps existing workflow identifiers,
   owners, dependencies and states without changing source records.
3. Add contract tests around payload hashes, current consent, permission expiry,
   cancellation, retries, `unknown_effect`, corrections and cross-venture access.
4. Define the financial-journal and provider-reconciliation interface; do not
   connect live money movement yet.
5. Freeze new end-to-end cases spanning package -> requirement -> comparison ->
   quote -> work order -> delivery review -> dispute/refund/settlement, including
   failures and late corrections.
6. Run the already planned zero-spend software-selection pilot only after one
   owner consents. Compare AEAN-assisted and human review using identical
   evidence and measure correctness, unsupported claims, abstention, elapsed
   time, human minutes and actual delayed outcomes.

Production identity, billing, entitlements, deployment and multi-vendor commerce
remain later work. They should not be implemented merely to make the diagram
look complete.

## 9. Verification and honest verdict

Run:

```powershell
$env:PYTHONPATH='.'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
python scripts/enterprise_os.py verify
python -m pytest tests/test_enterprise_os.py -q -p no:cacheprovider
```

The verifier establishes that D06 names all required business functions, maps
them to real repository paths, defines fail-closed tool and lifecycle contracts,
and preserves the independent kernel boundary. It does not establish that those
functions operate a real business, comply with all applicable law, survive
production faults or benefit customers.

**Decision:** retain the modular-monolith workflows, add a thin typed
coordination view, and keep protected execution under the kernel. Do not scale
or raise autonomy until the critical gaps are closed with observed evidence.
