# Tenant data surface v1

**Status:** bounded sensitive-surface migrations are implemented and
synthetically tested; complete application coverage and production isolation
are false.

**Protocol:** `tenant-data-surface-v1`

## Hypothesis and acceptance rule

Hypothesis: binding a venture to an organization is insufficient unless every
tenant-bearing data entry point also checks the acting principal immediately
before reading or writing. The first bounded migration targets the records with
the clearest customer, commercial or financial impact:

- subscriptions, licenses and entitlements;
- financial accounts, entries, balances and reconciliation queues;
- Outcome Package order replay and the operator order screen; and
- software-selection customer cases, evidence and recommendations.

Acceptance requires the same-organization reader to see only its venture,
foreign/missing/revoked principals to receive no record, successful sensitive
reads to produce a metadata-only Kernel event, the Kernel event chain to remain
valid, and the static inventory to keep production qualification false while
unmigrated surfaces remain.

## Canonical read gate

`Operator.require_tenant_read(venture_id, principal_id, data_class)` maps the
request to one exact action policy:

```text
data:entitlement:read
data:financial:read
data:order:read
data:selection:read
data:approval:read
data:authorization:read
data:marketplace_aggregate:read
data:contact:read
data:economic:read
data:model_job:read
data:organization:read
data:task:read
data:autonomy:read
data:process:read
data:goal:read
data:signal:read
```

The gate reuses `tenant-access-v1`: active ownership, organization,
membership, expiry, exact policy and role are checked. An authorized read
attempt on an owned venture appends `tenant_read_authorized` with only action class,
organization and role. Query results, customer identifiers and financial
values are not copied into that audit event. Denials retain the existing
`tenant_access_denied` event.

The operator CLIs now pass their explicit `--actor`. The authenticated local
cockpit passes the signed session's `operator` principal to the software-
selection and outcome-order screens. This remains a single-operator local
session, not production authentication.

## Runtime result

Fresh in-memory organization A and B fixtures contain distinct entitlement,
financial-account, order and software-selection records. Tests establish:

- Alice reads only A and Bob reads only B;
- a missing principal, unknown principal and Bob-as-foreign-reader are denied
  on all four service families before a record is returned;
- membership revocation blocks all four families immediately;
- allowed-read audit records contain no customer or result payload; and
- the Kernel event chain remains valid.

These are synthetic application tests. They are not an independent
penetration test, managed-IAM test or database-RLS test.

The second migration adds approval-queue and authorization-receipt reads,
approval request/decision/execution mutations, authorization issue/revoke
mutations, and the cockpit marketplace aggregate. Aggregate reads derive an
explicit list of ventures visible to the principal; after the tenant layer is
initialized, a missing or unknown principal receives an empty aggregate rather
than a global view. Direct foreign reads fail before returning a record.
Customer-specific JSON catalog rows without a canonical numeric venture owner
are hidden in tenant mode rather than guessed into an organization.

Fresh two-organization tests establish that approval and authorization lists
contain only same-organization records, foreign direct receipt verification is
denied, revoked membership takes effect immediately, a local operator cannot
decide or revoke another organization's records, and outcome-order/software-
selection cockpit aggregates expose only visible ventures. Public package and
connector metadata remains separate from those customer-specific rows.

The selection-closeout migration adds the two customer-facing read surfaces in
`ops/selection_closeout.py`: `followups_due` and `closeout_report` now require
`data:selection:read`. `founder_tick`, `weekly_report` and the decision-spine
context pass the local `operator` principal explicitly. The outcome writer was
already guarded through `Operator.require()`; the new checks close only the
previously unguarded read paths.

The customer-session migration closes the interview read/deletion boundary:
`session_summary` now requires `data:contact:read`; `delete_session` resolves
the session owner and requires `customer:session:delete` at admin level before
its logical deletion transaction. The interview CLI and demo callers pass an
explicit actor/principal. Deletion keeps its existing boundary: managed answer
and registered derived records are removed, an ID/status tombstone remains,
and terminal history, exports, backups and external copies stay out of scope.
A successful deletion emits only venture/organization/store metadata keyed by
a SHA-256 session alias.

The outcome-lifecycle migration closes two remaining control gaps:
`record_claim` now requires `research:write` before it can record a verified
claim or pause dependent orders; non-customer `withdraw_consent` calls now
require the dedicated `order:consent:withdraw` action. A customer identified by
the stored order alias still uses the matching consent reference, while legacy
unowned databases retain the former operator-only fallback. Foreign, missing,
unknown, viewer and revoked principals are denied before any claim, order or
task row changes.

The autonomy-control migration closes the highest-privilege self-authority
boundary in the live inventory: `AutonomyPolicy.grant` requires the dedicated
`autonomy:grant` action at owner level before creating an envelope, while
`AutonomyPolicy.revoke` resolves the stored grant owner and requires
`autonomy:revoke` at owner level. Unowned legacy databases retain the former
literal-`operator` fallback; foreign, missing, unknown, non-owner and revoked
principals fail before grant rows are written or revocation state changes.

The kernel-permission migration applies the same ownership boundary to the
lower-level authority store: `Operator.grant` requires `permission:grant` at
owner level before writing a permission row, and `Operator.revoke` requires
`permission:revoke` at owner level before deleting one. Revocation still does
not require the venture to be active, so cleanup remains possible after a
venture pauses. Unowned legacy databases retain the former literal-`operator`
fallback.

The operator-time migration closes the economic-minute feed boundary:
`operator_time.record` requires `operator_time:record` at member level on a
bound venture and denies unattributed rows once tenant tables exist, while
`operator_time.totals` requires `data:economic:read` for a specific venture.
An aggregate totals call uses `tenant_readable_ventures` and therefore reports
only owned ventures readable by the principal; unowned and unattributed legacy
rows are not guessed into a tenant aggregate. Unowned ventures retain their
optional-mode legacy path, and strict mode still denies them.

The brain-job migration closes the queued-model boundary:
`brain_jobs.enqueue` requires `brain:enqueue` at member level on a bound
venture, `brain_jobs.run_pending` requires `brain:execute` at admin level for
one explicit venture, and `brain_jobs.get` requires `data:model_job:read`.
The worker now takes `--venture` and `--actor`, so a tenant-managed kernel
cannot drain another organization's queued prompts or results by running a
global worker. Unattributed legacy job rows remain hidden once tenant tables
exist; unowned ventures retain their optional-mode local path.

The tenant-ownership migration closes the control-plane boundary that binds
the whole layer: `TenantAccess.bind_venture` requires `tenant:venture:bind`
at owner level in the *target* organization, `release_venture` requires
`tenant:venture:release` at owner level, and `organization_view` requires
`data:organization:read` (member roster stays admin-gated as before).
Authorization is org-scoped, checked before idempotency replay is honored —
a revoked owner cannot replay a stored bind. The CLI's `venture-bind` and
`venture-release` take `--by`. Organization creation remains the bootstrap
literal-`operator` path; every other TenantAccess mutation is unchanged for
this tranche.

The kernel task plane now guards its primitive write and status read:
`Operator.spawn_task` requires `task:spawn` at member level on tenant-owned
ventures, attributed to the caller's `actor`, and `Operator.task_table`
requires `data:task:read` for a specific venture while the aggregate view
returns only the caller's readable owned ventures (unowned rows never enter
a tenant aggregate). Internal orchestrator callers that already run inside
an authorized path thread their real principal: `ResearchEngine` passes
`principal_id`, `web_research` passes `engine.principal_id`,
`Approvals.execute` passes the executor, `cognitive_runtime` passes the
recorded operator reviewer, and `FounderLoop.step` accepts an optional
`principal`. Legacy callers without a tenant layer keep local behavior;
callers still on the literal-`operator` path (field trial, commercial,
`Venture`) fail closed on owned ventures pending their own tranche.

The autonomy telemetry reads now carry tenant gates:
`AutonomyPolicy.promotion_review` requires `data:autonomy:read` and
`self_funding_status` requires `data:economic:read` before returning grant
levels, receipt counts, revenue or net position for a tenant-owned
venture. `self_funding_snapshot(db, vid)` remains the raw reporting
primitive — it is a pure function over a caller-provided connection used
by local status tooling (`self_development`, `program_status` mode=ro)
that has no principal in scope; like `ContactBook`, the guarded
Operator-facing entry point is the migration boundary, and the raw
primitive stays counted in the unmigrated inventory below.

The kernel process/receipt boundary now carries gates:
`Operator.score_episode` requires `data:process:read` on tenant-owned
ventures and counts event kinds through the venture-scoped projection
rather than the global audit log, so foreign organizations' tool and
denial events no longer enter a caller's per-venture metrics.
`Operator.reconcile_tool_receipt` requires `receipt:reconcile` at admin
level attributed to `by` on tenant-owned ventures; unowned ventures keep
the legacy literal-operator requirement.

The agent-loop prediction/memory plane now carries gates on its public
surfaces: `AgentLoop.predict` requires `loop:predict` at member level and
`observe_result` requires `loop:observe` at member level, both attributed
to the loop's `principal_id`; `self_model` requires `data:process:read`
and `memory` requires `data:research:read`. Constructors that do not pass
a principal fail closed on tenant-owned ventures — including the
cognitive-runtime, executive and proving-ground call sites, which remain
usable on unowned ventures pending their own principal threading.

The goal-contract plane now carries gates: `GoalEngine.lock_contract`
requires `goal:contract` at member level on the bound venture,
`review_contract` requires `goal:review` at admin level attributed to the
reviewing principal (unowned ventures keep the literal-operator
requirement), and `require_execution` requires `data:goal:read` — the
kernel's `execute_tool` path passes the executing `agent_id`. Goals
themselves remain global records; the tenant boundary is the contract's
venture binding.

The release-control plane now carries gates: `SelfImproveLoop.freeze_release`
requires `release:freeze` at admin level, `review_release` requires
`release:review` at admin level attributed to the reviewing principal,
and `rehearse_rollback` requires `release:rehearse` at member level, all
attributed to the loop's `principal_id`. The intake writes carry the same
gate: `record_capability` requires `improve:sense` at member level and
`propose` requires `improve:propose` at member level. `venture_id=None`
remains the operator-local legacy scope; unowned ventures keep the local
path in optional mode and are denied in strict mode.

The filesystem sensing plane now carries gates: `Sensor._signal` (reached
through `poll`) requires `sense:emit` at member level, `resolve_signal`
requires `sense:resolve` at member level, and `pending` requires
`data:signal:read`, all attributed to the sensor's `principal_id`.

The research observation plane now carries gates: `ResearchObserver.create`,
`record_claim` and `invert_weakness` require `research:write` at member
level, and `dossier` requires `data:research:read` — all delegated to the
engine's principal-aware authorization helpers.
`ResearchEngine.confidence_profile` now requires `data:research:read`.
The module-level web-research functions carry the same delegation:
`web_brief` requires `data:research:read` and `record_source_origin`
requires `research:write` at member level, attributed to the engine's
`principal_id`.

The AgentOS monitor plane now carries gates on venture-bound
supervisors: `monitor_tick` and `_snapshot` require `data:process:read`
attributed to `principal_id`. `venture_id=None` remains the documented
operator-global supervisor path; unowned ventures keep the local path in
optional mode and are denied in strict mode.

Direct LLM calls now carry a gate: `BrainClient.complete` requires
venture attribution plus `brain:call` at member level on tenant-aware
databases — checked before the model call runs, so a denied call accrues
no spend. The queued-worker path threads the `brain:execute` actor into
`complete`; the `llm_calls` telemetry write is the audited surface.

The label-keyed Controls plane now carries gates when a label resolves
to exactly one Kernel venture name: `monitor` requires `controls:monitor`
at member level, `customer_event` requires `controls:event` at member
level, and `is_paused` requires `data:control:read`. Labels resolving to
no venture (free-form monitor targets) keep legacy local behavior and
never auto-create ventures.

The cognitive-runtime entry point now carries a gate:
`UnifiedCognitiveRuntime.run` requires `cognitive:run` at member level
attributed to `principal_id` before writing `ucr_runs`, replaying stored
receipts or executing any stage. Internal stage helpers thread the same
executing principal into `AgentLoop`, `ResearchEngine`, `SelfImproveLoop`,
`store_artifact`/`submit_report`/`verify_report`/`commit_report` and
`spawn_task` so downstream guarded APIs see the caller's identity.
Principal-less runtimes fail closed on owned ventures; unowned ventures
keep the local path in optional mode and are denied in strict mode.

The Venture founder-workspace plane now carries gates on every public
surface: writes require member-level `venture:contact`, `venture:offer`,
`venture:experiment`, `venture:opportunity`, `venture:pattern`,
`venture:escalate`, `venture:outcome`, `venture:cash` or
`experiment:lock`, attributed to the method's actor parameter where one
exists (`cash(by)`, `record_outcome(by)`, `lock_experiment(by)`,
`escalate(raised_by)`) and to `principal_id` otherwise. Reads
(`balance`, `board`, `escalation_queue`) require `data:venture:read`.
`open_experiment` threads the principal into `spawn_task`;
`drain_escalations` inserts through a private path so a denied foreign
agent's escalation still queues under the draining principal's
authorization, and `tenant_access_denied` events now drain at
`immediate_stop` severity. Principal-less Venture handles fail closed
on owned ventures; unowned ventures keep the local path in optional
mode and are denied in strict mode.

The commercial-evidence plane now carries gates on every public
surface: `create_case` requires `commercial:case`, `draft_offer` and
`approve_offer` require `commercial:offer`, `record` requires
`commercial:record` attributed to the free-text `author`, `review`
requires `commercial:review` attributed to `reviewer`, `close`
requires `commercial:close`, and `report`/`capability_report` require
`data:commercial:read`. The per-offer `manual_offer:{id}` approval
preflight now attributes to the executing principal instead of the
literal `operator`, through `approve_offer`,
`authorize_commercial_offer` and `assert_commercial_offer_ready`; the
constructor threads `principal_id` into its `Venture` handle.
`_isolate` still enforces the dedicated single-venture database, so
cross-venture access is structurally unreachable. Principal-less
cycles fail closed on owned ventures.

The executive cognition plane now carries gates:
`ExecutiveCore.compile_goal` requires `exec:goal`, `record_belief`
requires `exec:belief`, `tick` requires `exec:tick` (member level, and
skipped entirely on `venture_id=None`, which keeps the documented
operator-global cognition path), `goal` requires `data:goal:read` and
`stale_beliefs` requires `data:exec:read`. `tick` threads the executing
principal into its `AgentLoop` and `CommercialCycle` calls; the
cognitive-runtime challenge stage and the research system now pass
`principal_id` into `ExecutiveCore`. Principal-less cores fail closed
on owned ventures; unowned ventures keep the local path in optional
mode and are denied in strict mode.

The label-keyed EntrepreneurEngine plane now carries gates when a
venture label resolves to exactly one existing venture: `record_pain`
requires `entrepreneur:pain`, `score_opportunity` requires
`entrepreneur:score`, `unit_economics` requires
`entrepreneur:economics`, `cashflow_survival` requires
`entrepreneur:cashflow`, and `pain_gate`/`burn_check`/
`assess_business`/`tick`/`commercial_cycle` require
`data:venture:read` — all attributed to `principal_id`. Labels
resolving to no venture or to several keep legacy local behavior and
never auto-create ventures. `commercial_cycle` threads the principal
into `CommercialCycle`; `run_interview`, `ResearchSystem` and
`CommercialCycle.create_case` now pass `principal_id` into
`EntrepreneurEngine` (and `run_interview` into the Controls pause and
customer-event calls). `EntrepreneurEngine.kill` remains
graph-row-scoped — `venture_graph` rows carry no venture attribution,
so the surface is not tenant-bearing and stays documented-not-fixed.
Principal-less engines fail closed on owned ventures.

The sleep-cycle stage functions (`scripts/sleep_cycle.py`) now carry
gates when running against a bound venture: `stage_attribute` and
`stage_rebuild` require `data:research:read`, and `stage_consolidate`
requires `research:write`, all attributed to an explicit
`principal_id` (the `--principal` CLI flag threads it through
`run()`; `stage_prune`'s `MemorySystem` is constructed with the same
principal). `vid=None` keeps the documented operator-global read path;
consolidation at `vid=None` remains denied by MemorySystem's own
scoping rule. Principal-less stages fail closed on owned ventures;
unowned ventures keep the local path in optional mode and are denied
in strict mode.

The `FieldTrial` manual-trial plane now carries per-action gates on
its dedicated single-venture database: `create` requires
`field_trial:create`, `consent` requires `field_trial:consent`,
`constraints`/`sampling` require `field_trial:configure`,
`record`/`followup` require `field_trial:record`,
`freeze`/`recommend`/`start`/`stop`/`close` require
`field_trial:decide`, `review` requires `field_trial:review`
attributed to the declared `reviewer` field, and `evidence`/`report`
require `data:field_trial:read`. The per-trial `manual_trial:{id}`
kernel grant now re-checks under the executing principal instead of
the literal `'operator'` (which is never a tenant member), and
`start` threads the principal into `spawn_task` and
`authorize_manual_trial`; the task executor passes `agent_id`
through `authorize_manual_trial` the same way it already does for
commercial offers. `EntrepreneurEngine` inside the constructor and
`_event` audit attribution carry the principal too. Principal-less
trials fail closed on owned ventures; unowned keep the optional-mode
local path; strict mode denies. The `_isolate` single-venture
invariant remains an additional documented integrity control, not a
substitute for the tenant gate.

The `Hive` coordination plane now carries per-action gates on its
venture-ambiguous shared tables when constructed with a
`venture_id`: `spawn`/`terminate`/`transition`/`evaluate_agent`
require `hive:agent`, `post` requires `hive:message`, `write`
requires `hive:write`, `add_task`/`assign`/`complete_task`/
`reclaim_stale`/`submit`/`referee` require `hive:task`, and
`token_allows`/`inbox`/`read`/`history`/`ready_tasks`/
`blocked_tasks`/`contest`/`verify_independence`/`calibration`/
`meta_coordinate` require `data:hive:read` — all attributed to
`principal_id`. `venture_id=None` keeps the documented
supervisor-global path with the gates skipped, matching the
AgentOS/ExecutiveCore posture; `AgentOS` and `ResearchSystem` now
pass `principal_id` into `Hive`. Principal-less hives fail closed on
owned ventures; unowned keep the optional-mode local path; strict
mode denies. The `_isolate` dedicated-database invariant and the
`_perm_gate` kernel-grant revocation check remain additional
documented controls.

The founder-loop read boundary is closed: `FounderLoop.step` now
requires `data:task:read` attributed to the caller's `principal`
before draining the venture's queued task list, and
`VerifierAgent.sweep` requires `data:research:read` attributed to
the verifier's own agent id before re-reading report rows. The
sub-agents (`retriever-1`/`verifier-1`/`analyst-1`) act as tenant
principals in their own right — they must be registered members on
an owned venture, and an unregistered agent id fails closed.
Principal-less loops fail closed on owned ventures; unowned keep
the optional-mode local path; strict mode denies.

`RevenueGraph.emit` now resolves its free-text `venture` label
through the same exact-unique `ventures.name` resolver (never
auto-creates) and requires member-level `revenue:emit` attributed
to `principal_id` when the label binds. Empty, unknown and
ambiguous labels keep the legacy local path. `CommercialCycle`
passes its `principal_id` into the `RevenueGraph` it constructs.
The remaining RevenueGraph tables (`deals`, `cost_ledger`,
`winning_patterns`, `flow_objects` reads) carry no venture column
— they stay documented venture-ambiguous legacy substrate rather
than silently mapped to an owner.

## Executable surface inventory

`ops/tenant_surface.py` parses Python under `ops/`, `scripts/` and `cockpit/`.
It inventories functions with venture-like database access, records locally
visible guard calls, and pins the declared direct reads, guarded delegations
and protected actions. `scripts/tenant_surface.py verify` fails if one of those
required guards, delegation calls or paths disappears.

As measured on 2026-11-16 after the research/evidence migration and scanner
expansion (the count change is wider inventory coverage, not a regression):

- 308 candidate venture-related database surfaces were found;
- 157 contained some visible Kernel/tenant guard call;
- 151 had no directly visible guard call;
- all 37 required direct sensitive reads, four guarded delegations and 33
  protected control-plane mutations/actions were present;
- `complete_query_coverage` was false; and
- `production_isolation_qualified` was false.

As measured on 2026-12-07 after the tenant-ownership migration:

- 380 candidate venture-related database surfaces were found;
- 194 contained some visible Kernel/tenant guard call;
- 186 had no directly visible guard call;
- all 50 required direct sensitive reads, four guarded delegations and 51
  protected control-plane mutations/actions were present;
- `complete_query_coverage` was false; and
- `production_isolation_qualified` was false.

The three kernel-resident read/intake adapters are now gated too:
`file_intake` requires member-level `improve:intake` on a bound venture
before reading gap rows or filing draft candidates (composing with
SelfImproveLoop's own `improve:sense`/`improve:propose` gates);
`sync_send_evidence` requires `data:process:read` attributed to the
executing principal once its workspace label resolves to a venture —
unbound labels return without touching the kernel; and
`make_analytics_snapshot` requires `data:venture:read`, taking the
executing principal from tool args when present (`args.principal_id`
overrides the factory default). The operator CLIs
(`scripts/capability_map.py`, `scripts/approval_exec.py`,
`scripts/demo_rehearse.py`) gained `--principal`.

Three residual publics on already-migrated planes are closed:
`Controls.require` requires member-level `controls:intervene` attributed
to `principal_id` when `venture_id` binds (`venture_id=None` stays the
documented operator-global audit path); `TrustedToolRegistry.execute`
denies foreign principals before consulting the trusted binding table —
registration state is no longer probe-able — then delegates to the
already-gated `Operator.execute_tool`; and `TenantContactBridge.verify`
scopes its integrity audit to the caller's `data:contact:read` ventures
once the tenant layer exists, reporting globally-unbound contact labels
count-only because they cannot be attributed to a readable venture.
`scripts/tenant_contacts.py verify` gained `--principal`.

The decision-context assembly reads are gated too: `build_context`
requires `data:venture:read` attributed to the executing principal once
its ledger name resolves to a kernel venture (a denial is fail-visible —
a warning, kernel fields withheld — matching the report-builder
contract), and its `pending`/`scoped_or_legacy`/`followups_due` calls
thread the real principal instead of the literal `'operator'` dead path.
`business_gates.assess_business` requires the same read gate before its
venture/interview/pain queries. `scripts/decision_spine.py` gained
`--principal`. Ledger JSONL reads remain filesystem-scoped — the kernel
layer is the documented tenant boundary.

`weekly_report.build` carries the same posture: `data:venture:read` once
the ledger name resolves and `data:process:read` before the raw
`tool_receipts` spend sum, with the executing principal threaded into
`pending`, `history`, `scoped_or_legacy`, `followups_due` and
`operator_time.totals` — the literal `'operator'` path failed closed on
every owned venture. The CLI gained `--principal`; Namespace callers
without the attribute keep the legacy `None` path via `getattr`.

`venture_decision_report._pending_marketplace` resolves a ledger venture
name to a kernel venture and requires `data:process:read` before reading
its `pending_items` queue; `marketplace_lines` threads the CLI's
`--principal` and renders a denial as a fail-visible error line rather
than silently showing no pending approvals. `program_status._kernel` and
`_contacts` stay unmigrated by design — they deliberately open
`mode=ro` readonly-URI connections for status tooling, and `Operator`
construction itself writes schema, so they cannot carry the check without
breaking the read-only invariant. Like `self_funding_snapshot` and
`order_projection`, they are documented raw primitives outside the
guarded Operator-facing boundary.

`commercial_readiness.run`'s `list`/`--history` path now requires
`data:commercial:read` attributed to `--actor` before its raw
`commercial_readiness_records` SELECT — the four service commands
(`check`/`record`/`assess`/`review`) were already gated at
`compliance:*`, but the listing path enumerated a bound venture's
records with no check. The CLI entry points `approval_exec.main`,
`research_web.main` and `customer_interview.main` carry no queries of
their own; they are pinned as delegated reads to the guarded
`sync_send_evidence`, `web_brief` and `session_summary` targets so the
inventory alarms if the entry point ever stops delegating to a gate.

`founder_tick.main` threads `--principal` into `pending`,
`scoped_or_legacy` and `followups_due` — the literal `'operator'` failed
closed on every owned venture — and is pinned as a delegated read to
`followups_due`. `long_horizon_agent.main` threads `--principal` into
its `AgentLoop`; `LongHorizonAgentRunner._prediction_health` now
requires `data:process:read` (attributed to the loop's principal) before
its raw `predictions` count — a denied caller degrades to a fail-visible
"unavailable" health check, never a leaked count. `marketplace_tick`
needed no change: `--requested-by` already carries the
`approval:request` principal and its catalog scan reads the shared
marketplace substrate, not venture-keyed rows.

The cockpit's session `u` claim now comes from
`CockpitSettings.principal_id` (`serve_cockpit --principal`), still
defaulting to `"operator"` — the designed decide identity
(`decided_by != "operator"` is rejected below the tenant layer: a model
can never approve). On owned ventures the operator registers
`"operator"` as a member at the role their actions need — `approval:
decide` wants admin. Denials render a clean 403 rather than a bare 500;
aggregate `pending`/`history` filter to zero rows for foreign
principals rather than erroring.

The scanner intentionally over-approximates. It includes private helpers,
schema setup, synthetic experiment scripts and functions guarded by their
caller. A visible call also cannot prove control-flow dominance or correct
runtime identity. The inventory is therefore a migration ledger and drift
alarm, not a security proof.

## Unmigrated-surface disposition (tranche 91 sweep)

After tranche 90 every remaining flagged surface was reviewed by call
path. Each falls into one of five non-gatable classes — none is a
reachable unguarded tenant read or write:

1. **Schema constructors** (`__init__` on `AgentLoop`, `AgentOS`,
   `UnifiedCognitiveRuntime`, `Hive`, `MemorySystem`, `GoalEngine`,
   `Sensor`, `ResearchEngine`, `ResearchObserver`, `SelfImproveLoop`,
   `Venture`, `Operator._init`, `BrainClient` schema, `ResearchSystem`):
   DDL and invariant setup with no principal in scope.
2. **Guard machinery** (`Operator.check`, `tenant_access_decision`,
   `require_active_venture`, `_event_venture_id`, `_insert_report`):
   the authorization primitives themselves; gating them would be
   circular.
3. **Transitively-guarded helpers** (`jsonl_bridge._artifact_rows`/
   `_report_rows` inside the gated `import_ledger`; `customer.py`'s
   `delete_session_commercial`/`delete_session_trials` purge helpers
   called only inside `customer:session:delete`'s authorized
   transaction; `selection_closeout`/`outcome_orders`/
   `software_selection`/`financial_journal` lookup helpers behind
   `data:selection:read`, `data:order:read`, `data:financial:read`;
   `agent_loop`, `autonomy`, `hive`, `cognitive_runtime` stage
   internals behind their gated entry methods; `Venture._escalate_insert`
   "behind an already-authorized caller"; `web_research._source_row`
   inside `research:write`; `BrainClient._log` inside the gated call
   path; name→id resolvers `_venture_exists`/`_venture_id` that return
   no tenant rows).
4. **Documented read-only primitives** (`autonomy.self_funding_snapshot`,
   `order_projection.project_outcome_orders`, `store_adapters.adapt_kernel`,
   `store_consistency.reconcile_venture_kernel`,
   `venture_lifecycle.kernel_operate_counts`,
   `venture_viability._kernel_finance`,
   `canonical_ownership._inspect_kernel`,
   `self_development.scan`/`_milestone_facts`,
   `program_status._kernel`/`_contacts`): `mode=ro` or JSONL/filesystem
   projections with no principal in scope — `Operator` construction
   itself writes schema, so they cannot carry the check without breaking
   their read-only invariant. The guarded Operator-facing entry is the
   migration boundary.
5. **Synthetic/demo scripts** (`outcome_order_e2e`, `stage1_workflow_demo`,
   `software_selection_eval`, `ucr_lifecycle_qualification`,
   `sleep_cycle` helpers): exercise fixtures, not live tenant planes.
   `ops/business_state*.py` internals belong to the in-flight
   ownership/normalization contract layer and keep their own gate
   trajectory.

`ops/recovery.py` (encrypted backup/restore drill) is filesystem-scoped:
it snapshots whole stores — the kernel database is multi-tenant by
design, so a backup is inherently cross-tenant and must never become a
per-tenant export. Any future per-tenant export feature needs its own
gate and is out of scope for the current plane.

## Remaining gate

The first prior item—research/evidence, reports, exports and derived
summaries—is now a bounded guarded surface; see
`docs/75_TENANT_RESEARCH_EVIDENCE_V1.md`. Migrate and test the remaining
externally reachable surfaces in risk order:

1. backup/restore, cached export and physical deletion paths;
2. analytics and lifecycle projections;
3. remaining correction/deletion surfaces outside research memory; and
4. all tenant-bearing writes that do not already enter through
   `Operator.require(...)`.

The separate contact store now has an explicit Kernel ownership adapter and
wired command paths; see `docs/74_TENANT_CONTACTS_V1.md`. Raw legacy primitives
and production IAM/RLS remain unqualified.

Before external accounts, replace local aliases with managed authentication,
bind sessions to verified principals, enable strict mode, add production
row/object controls, test cache/export/backup isolation, and obtain an
independent security assessment. Until then MKT-01, SGC-01 and AR-006 remain
open and commerce/scale flags remain false.
