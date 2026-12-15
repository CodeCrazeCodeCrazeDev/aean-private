# AEAN Architectural Decisions

Contract: `aean-constitution-v1`. Each ADR is mirrored in
`audit/aean_constitution_v1.json` `decisions`; the verifier requires every
field. The older chronological log `docs/DECISIONS.md` stays in force; this file
holds decisions taken under the constitution. Changing a protected path or
promoting a capability requires a new or amended ADR here
(`scripts/aean_constitution.py check-diff`).

## ADR-001 — Adopt the Economic Ecosystem Architect constitution as a layer over the existing owner brief

- **Problem:** The 2026-11-25 master directive redefines AEAN's identity; the repo already has an owner brief, megaplan guardrails and ~25 mandate/coverage contracts.
- **Alternatives:** Replace the owner brief and megaplan; Rewrite the architecture to match the twelve domains; Prose-only constitution with no checks; Constitution layered on existing rules, stricter rule wins, mechanized checks
- **Selected:** Layered constitution (docs/AEAN_CONSTITUTION.md) with the stricter rule applying on conflict; existing gates, frozen protocols and labels unchanged.
- **Evidence:** [REPO] .devin/rules/*.md, docs/33, docs/38, docs/61 already encode the same governance; directive forbids destructive conformance.
- **Rejected:** Replacement loses the measured Phase-2 thesis and gate order; rewrite violates 'preserve working functionality'; prose-only cannot be enforced.
- **Known risks:** Document sprawl: a fourth mission/coverage document. Mitigated by making this the entry point and indexing the older ones.
- **Reversal criteria:** Operator revokes the directive, or a later ADR consolidates mission documents.

## ADR-002 — New capability registry with directive vocabulary, mapped onto the existing register

- **Problem:** docs/CAPABILITY_REGISTER.md uses a different status vocabulary (QUALIFIED-FOR-SCOPE, SIMULATOR-QUALIFIED, IMPLEMENTED-UNTESTED) over 20 entrepreneur catalog domains.
- **Alternatives:** Rename statuses in the existing register; Replace the existing register; New domain-level registry citing the old one, with a vocabulary map
- **Selected:** New docs/AEAN_CAPABILITY_REGISTRY.md generated from audit/aean_constitution_v1.json; old register kept unchanged and mapped.
- **Evidence:** [REPO] existing register is cited by older contracts' verifiers; changing it would break them.
- **Rejected:** Renaming breaks dependent verifiers; replacing requires deletion (operator disposition).
- **Known risks:** Two registers can drift.
- **Reversal criteria:** Operator approves consolidating into one register.

## ADR-003 — Structured state + statistical baselines are the world model; neural forecaster rejected

- **Problem:** Domain II requires world models chosen by empirical comparison.
- **Alternatives:** Neural world model; Persistence/EWMA/ridge structured state; Ensemble
- **Selected:** Structured state + statistical baselines (econ-wm-baseline-v1).
- **Evidence:** [REPO] docs/80: persistence 0.08-0.14 and ridge 0.10-0.20 vs neural 0.30-0.49 1-step bin miss; neural wins 1/19 fields; audit/econ_wm_baseline_v1.json neural_wm_justified:false.
- **Rejected:** Neural forecaster loses on 18/19 fields; ensemble shares the backbone and is not independent evidence.
- **Known risks:** The measured artifacts are in untracked data/ (G01).
- **Reversal criteria:** A neural model beats persistence and ridge on held-out, decision-relevant metrics with interval coverage under a frozen protocol.

## ADR-004 — Review gates as a stdlib verifier inside pytest, plus an opt-in diff gate

- **Problem:** The directive requires automated gates for tests, promotion evidence, ADRs, and protection of security/financial controls.
- **Alternatives:** GitHub Actions CI; pre-commit framework; pytest-run verifier + git-diff gate script
- **Selected:** scripts/aean_constitution.py verify (run by tests/test_aean_constitution.py) and check-diff --base <ref>; sha256 pins on control files.
- **Evidence:** [MEASURED] no .github/, .githooks/ or .pre-commit-config.yaml in the repo; no new dependencies allowed (requirements.lock.txt).
- **Rejected:** CI needs repo settings the agent does not control; pre-commit adds a dependency.
- **Known risks:** Pins create re-pin churn on legitimate security edits; check-diff only runs when someone runs it.
- **Reversal criteria:** CI is added (then run check-diff there), or pin churn exceeds its detection value.

## ADR-005 — Do not expand multi-agent orchestration

- **Problem:** Domain XI warns that more agents is not more intelligence.
- **Alternatives:** Multi-agent topologies; Single deterministic workflow
- **Selected:** Single deterministic workflow; multi-agent topologies REJECTED for now.
- **Evidence:** [REPO] evaluation/mass001 results and docs/81: multi-agent topologies cost more calls with no accuracy gain.
- **Rejected:** Multi-agent: higher cost, correlated self-checks.
- **Known risks:** Some future task may benefit from decomposition.
- **Reversal criteria:** A preregistered experiment shows a measured accuracy gain at bounded cost.

## ADR-006 — First ecosystem experiment is a new stdlib supply-network simulator, preregistered before it is built

- **Problem:** Domain V has no implementation; the directive asks for the smallest end-to-end ecosystem design experiment.
- **Alternatives:** Extend env/economy.py to many firms; LLM-agent population; New small deterministic stdlib network simulator (env/supply_network.py) with three arms
- **Selected:** Preregister eco-supply-v1 now (audit/aean_constitution_v1.json reference_experiment); build and run it as the next work package.
- **Evidence:** [REPO] env/economy.py has one controllable firm and a 19-field obs layout pinned by sealed checkpoints (AGENTS.md); no multi-participant code found.
- **Rejected:** Extending env/economy.py risks frozen-protocol dynamics; LLM agents are costly and unvalidated.
- **Known risks:** A toy network can be designed so AI wins; mitigated by predeclared thresholds, held-out families and an optimization arm.
- **Reversal criteria:** Experiment shows no arm beats the deterministic baseline: record the negative result and stop Domain V work.

## ADR-007 — Trading system stays decoupled

- **Problem:** Domain VII allows interfaces to a separate trading system but forbids coupling and assuming trading profits fund operations.
- **Alternatives:** Import trading_bot; Defined read-only interface later; No interface
- **Selected:** No coupling now; any future interface read-only and behind kernel authorization.
- **Evidence:** [MEASURED] no AEAN module imports trading_bot; it appears only as an editable install in requirements.lock.txt.
- **Rejected:** Direct import couples deployment and risk domains.
- **Known risks:** None now.
- **Reversal criteria:** A justified Domain VII experiment needs market data, approved by the operator.


## ADR-008 — eco-supply-v1 selects conventional optimization; AI surrogate trailed by 4.0 pp

- **Problem:** Preregistered experiment eco-supply-v1 (ADR-006) tests whether a bounded intervention on a 5-firm, 3-segment, 26-week simulated supply network reduces unmet demand without insolvencies or unacceptable participant loss, and whether AI-assisted design beats a deterministic rule and a conventional optimizer under identical conditions.
- **Alternatives:** Keep deterministic_baseline; Keep conventional_optimization; Promote ai_assisted_design; Stop Domain V on negative result.
- **Selected:** Keep conventional_optimization (simplest sufficient accepted arm); record eco-supply-v1 as simulated-only evidence; promote C08 to IMPLEMENTED, C14 to EXPERIMENTAL, and C22 to VALIDATED (synthetic scope only, real_world_evidence: none).
- **Evidence:** [MEASURED] evaluation/eco_supply_v1/results.json (5 preregistered levers, 6 dev seeds, 6 held-out seeds across demand_shock/supplier_outage/credit_tightening, 2000-call budget): all three arms accepted on held-out — conventional_optimization achieved +21.8% relative unmet-demand reduction (95% CI [+12.7%, +30.9%], Holm p=8.64e-06, 0 new insolvencies, -1.8% median participant profit delta, 0 violations, 1560 calls); ai_assisted_design achieved +17.8% (95% CI [+9.8%, +25.9%], Holm p=3.01e-05, 0 new insolvencies, +1.9% median profit delta, 300 calls); deterministic_baseline achieved +13.0% (95% CI [+2.5%, +23.5%], Holm p=0.0155, 0 new insolvencies, -3.0% median profit delta, 0 calls).
- **Rejected:** Promoting ai_assisted_design (trailed conventional_optimization by -4.0 pp, missing both the +5.0 pp margin and the equal-at-half-compute rule) or post-hoc tuning after seeing held-out results.
- **Known risks:** Results are purely simulated (provenance: simulated, simulation_counts_as_real_outcome: false) and do not establish real-world supply-chain validity or economic profitability.
- **Reversal criteria:** A future preregistered experiment with an improved AI designer beats conventional_optimization by >=0.05 abs on held-out or matches it at <=50% compute/calls, or real-world supply-chain pilot data invalidates the simulator dynamics.

## ADR-009 — Economic safety reservation recheck inside Operator.execute_tool

- **Problem:** architectural-upgrades-v1 adds an Economic Safety Kernel whose spending, contract, cash-floor and counterparty limits must bind tool execution independently of the AI; checking only at reservation time lets an executor spend without, beyond, or twice on a reservation.
- **Alternatives:** No execution-time hook (reservation-only check); wrap `execute_tool` in a separate gateway; opt-in hook in `execute_tool` keyed on task payload `economic_request_id`.
- **Selected:** Opt-in hook: when a task payload names economic_request_id, execute_tool calls safety_kernel.require_reserved inside its transaction, which requires an open reservation for that venture, an estimate within the reserved amount, and consumes the reservation for exactly one (task, idempotency_key) execution. `ops/kernel.py` re-pinned for this change.
- **Evidence:** [MEASURED] tests/test_safety_kernel.py (reservation recheck, single consumption, idempotent replay, cash refresh, legacy schema) and tests/test_architectural_upgrades.py (verifier fails if the hook is removed); tasks without economic_request_id are unchanged (full suite failure set identical to master).
- **Rejected:** A parallel gateway (second execution path, violates the single tool-execution path) and reservation-only checking (bypassable at execution).
- **Known risks:** Only tasks that carry economic_request_id are gated; synthetic tests only, no real spend or payment exists; tenant checks on the new slices are deferred.
- **Reversal criteria:** Remove or redesign if the hook blocks a legitimate execution path, if a gateway-level economic control supersedes it, or if a reservation can be consumed twice in any test or real receipt.


## ADR-010 — Post-merge constitution reconciliation on devin/megaplan-v2: re-pin eight protected paths; C18 registration reference accepted

- **Problem:** The 2026-12-09 master merge (`f699503`) introduced the constitution layer onto this branch with `protected_paths` pins generated against master's ops lineage. This branch carries its own post-ADR-009 ops evolution, so `validate_contract` reported `protected_path_drift` on 7 ops files plus `.devin/rules/megaplan-guardrails.md`, and `C18: unknown adr ADR-010` — the registry cites ADR-010 (a number already used on `devin/pinned-candidate-v1` for a kernel-ownership review) while the document held only ADR-001..009.
- **Alternatives:** Revert the ops deltas to pinned content (loses real hardening); re-pin silently (defeats the review mechanism); review each drifted file and re-pin only what preserves or strengthens invariants.
- **Selected:** Review and re-pin. All eight deltas are hardening or documentation, none weakens a control.
- **Evidence:** diffs `d13c1b5..HEAD` inspected per file —
  - `ops/kernel.py`: (i) venture-scoped event projections — `620205b` is in this history; the operator's ADR-010 review on `devin/pinned-candidate-v1` is ported verbatim: "`_event_venture_id`/`events_for_venture` are read projections that close an ownership gap — cognitive memory reads can no longer conflate cross-venture events; the authoritative audit chain itself is unfiltered." (ii) `economic_request_id` -> `safety_kernel.require_reserved` inside `execute_tool` — the ADR-009 hook, correctly present. (iii) Conditional writes on `tasks`/`tool_receipts` terminal statuses, `_canonical_json`, `MAX_TOOL_RESULT_BYTES`, `require_active_venture` in `grant`, tenant-access scoping on `grant`/`revoke`/`reconcile_tool_receipt`/`authorize_*`, `actor` threading. NOTE: `batch_tx`/`_tx_depth` (the second change the other branch's ADR-010 reviewed, `2895c6a`) is NOT in this lineage — that part of the ported review does not apply here.
  - `ops/approvals.py`: conditional status transitions (`WHERE status='pending'/'approved'`) on decide/expire/effect; `_ConcurrentTransition` converts a lost race into the idempotent early-return instead of a false audit event; orphan-receipt query treats `failed` as approved-path (expected provider failures no longer cry wolf); `actor=agent_id` threaded into `spawn_task`.
  - `ops/authorization.py`: conditional revoke (`AND status='active'`) with stale-state error instead of a silent no-op revoke.
  - `ops/controls.py`: finite-number guards on caps/spend/refund (a NaN cap previously compared False against every spend and silently uncapped the scope); unreadable-ledger rows now deny rather than sum-as-zero; `_venture_label` scopes monitor/customer-event labels to tenant ventures without auto-creating.
  - `ops/role_policy.py`, `ops/settlement.py`: identical persistence hardening — `file_lock` + `_check_fresh` staleness guard + `fsync` on write and dir; snapshot-based load (TOCTOU-safe cross-process mutation detection).
  - `ops/tenant_access.py`: `_org_access_decision` structured allow/deny with reason codes; read-vs-write authorization split with `tenant_read_authorized` audit events; TOCTOU fixes — memberships re-read inside the transaction and UPDATEs conditioned on `status='active' AND version=?`; last-active-owner guards moved inside the atomic section for both demote and revoke.
  - `.devin/rules/megaplan-guardrails.md`: header now references `MEGAPLAN_V2.md` sequencing and the S3-S8 entry gate — documentation, no control change.
  - `C18`: EXPERIMENTAL liquidity-forecasting capability with code (`eval/eco_liquidity.py`), tests (`tests/test_eco_liquidity.py`) and a measured artifact (`evaluation/eco_liquidity_v1/results.json`); `real_world_evidence: none` is honest. This record accepts the registration — the dangling `adr` field resolves here.
- **Rejected:** reverting the deltas (reopens NaN-cap uncapping, TOCTOU membership writes, partial-status overwrites, cross-venture memory conflation); silently re-pinning (normalizes unreviewed control-plane drift — the exact failure mode the pin mechanism exists to catch).
- **Known risks:** (i) merge-resolution anomaly found and RESTORED same-day: this branch had threaded `actor=agent_id` into `authorize_commercial_offer` while master never did; the merge resolved to master's older call. Restored at `ops/kernel.py:1024` (the signature and downstream `assert_commercial_offer_ready` accept `actor`, falling back to `'operator'` — restores agent attribution to match `authorize_manual_trial`; verified by test_commercial + test_safety_kernel, 92/92). (ii) Hash pinning is not semantic proof; this review covered the listed diffs, not a re-audit of the full files. (iii) The other branch's ADR-010 (`batch_tx` atomicity) does not apply here — if `batch_tx` later merges in, it needs its own re-pin review.
- **Reversal criteria:** any demonstrated weakening of a control-plane invariant in the re-pinned content, or operator direction to adopt a different ops lineage.

## ADR-011 — Failed-task dependent cascade factored without weakening terminal transitions

- **Problem:** `ExecutionFabric.run_step` crashed with `ValueError: task ... is already terminal` after a tool failure because `Operator.execute_tool` had already marked the task failed inside its failure transaction; the fabric then called the strict `fail_task` transition again. The exception masked the original tool error and prevented the dependent-cancellation cascade from running.
- **Alternatives:** Make `fail_task` silently idempotent for every caller; let the fabric duplicate dependency-cancellation SQL; factor the descendant-cancellation loop into an internal operator helper while preserving `fail_task`'s strict nonterminal transition contract.
- **Selected:** Factor the descendant-cancellation loop into `Operator._cancel_dependents` and have the fabric invoke only that cascade after the kernel has already failed the task. `fail_task` still raises on terminal tasks, preserving protection against hidden lifecycle regressions. `ops/kernel.py` is re-pinned for this reviewed hardening change.
- **Evidence:** [MEASURED] `tests/test_execution_fabric.py` covers original-exception propagation, dependent cancellation, independent-branch preservation and hash-chain integrity; `tests/test_architectural_upgrades.py` and the focused regression selection pass. [REPO] the helper cancels only nonterminal descendant tasks and does not authorize, reopen, retry or mutate already-terminal tasks.
- **Rejected:** Silent idempotence in `fail_task` (could conceal invalid double transitions); duplicating cascade logic in the fabric (divergent lifecycle semantics); suppressing the original tool exception (loses the actual failure evidence).
- **Known risks:** `_cancel_dependents` is internal rather than a public lifecycle API; cancellation remains dependent-only and does not prove compensation or external rollback. The pin is hash evidence for the reviewed diff, not a full-file semantic proof.
- **Reversal criteria:** Any demonstrated invalid cancellation of an independent branch, hidden terminal-state transition, or a redesigned task lifecycle that centralizes failure handling differently.

## ADR-012 — Conditional metric denominator dependency is disclosed as present-tense context, never a lifecycle state

- **Problem:** Gate-1 conditional metrics `problem_confirm_rate` and `pilot_optin_rate` use `reply_class=human` as their denominator, while the closed upstream metric `reply_rate` uses the same evidence class as its numerator. Rendering downstream metrics as simply "maturing" can misleadingly imply that passive waiting is evidence collection even when the current shared evidence count is zero.
- **Alternatives:** Do nothing; infer a `denominator_starved` or otherwise blocked lifecycle state; forecast maximum attainable denominator before stop; disclose exact selector equality and current feeding evidence read-only.
- **Selected:** `metric-denominator-dependency-v1` — disclose exact selector equality, shared metric identity/lifecycle state and directly recomputed downstream feeding count as descriptive current-state context. Lifecycle states are unchanged. No closure, suppression, registry rewrite, outreach authorization or attainability prediction is inferred.
- **Evidence:** [MEASURED] live scan on 2026-12-14 shows both conditional metrics at n=0 with denominator feed 0 sharing a selector with closed `reply_rate`; `tests/test_learning_readiness.py` covers closed/open upstream states, selector mismatch, late evidence and superseded correction handling. [REPO] downstream n is computed from its own denominator selector rather than copied from upstream k, so joins, ids, source filters and corrections can diverge.
- **Rejected:** `denominator_starved`/blocking states and maximum-attainability forecasts (evidence can arrive after upstream closure; neither is licensed by selector equality alone); reusing upstream numerator k as downstream n (joins and corrections can diverge); recommending sends (external action is separately approval-gated).
- **Known risks:** Exact selector equality is a structural evidence-supply observation, not causal dependency proof; a registry can use semantically equivalent but non-identical selectors and be missed. Rendering still depends on operator interpretation and does not remove the need to disposition stale conditional metrics.
- **Reversal criteria:** Demonstrated misuse of the disclosure as a blocking or closure signal, a superior join-aware evidence-flow model with predeclared semantics, or registry redesign that makes the dependency explicit in the preregistration schema.

## ADR-013 — Delivered-send denominator is a hard-bounce-excluded proxy; closed metrics freeze close-time evidence

- **Problem:** Gate-1 proposal `7fa02021953d7d40` preregistered "stop after 20 delivered sends or 14 days after last send, whichever first", while the registry operationalized `reply_rate` as `send_completed=sent`, `min_n=10` and absolute `stop_after=2026-12-15`. The immutable close `132fa327828553a3` reports 0/25, but 5 of those 25 accepted sends had hard-bounce evidence, the six second-wave sends were recorded minutes before closure, and the ledger schema has no typed event for operator-delegated semantic adjudication of a result.
- **Alternatives:** accept the close as fully faithful; reopen or invalidate it; supersede the bounced send evidence; append an ad-hoc evidence/correction row; record a repository-backed interpretation plus a close-time reporting disclosure.
- **Selected:** For this proposal, "delivered" means SMTP/kernel-accepted **and not known hard-bounced at the measurement cutoff**. This is a presumed-reachable proxy, not provider-confirmed delivery. The immutable operational result remains 0/25, Wilson [0.000,0.133]; the preregistered delivered-send interpretation is 0/20, Wilson [0.000,0.161]. The close is decision-valid but denominator-proxied, low-resolution and immature as a long-window reply measurement; it is not statistically powered and does not prove the true reply rate is below 5%. `min_n=10`/`stop_after=2026-12-15` are not a faithful encoding of the relative stop rule. Do not rewrite or append to the JSONL under the current schema. Learning-readiness closed rows freeze evidence as of result `known_at` and disclose unreachable/reachable denominator context without changing the registered denominator.
- **Evidence:** [MEASURED] the ledger has 25 non-superseded customer send receipts (19 on 2026-11-28 and 6 on 2026-12-09), 5 hard-bounce rows known on 2026-11-28, and zero human replies; result `132fa327828553a3` is 0.0 observed/known 2026-12-09. [MEASURED] Wilson(0,20)=[0.000,0.161] and Wilson(0,25)=[0.000,0.133]. [REPO] `validation_sprint` already treats hard-bounced sends as not contacted while warning that absence of bounce is not delivery proof.
- **Rejected:** rewriting the result or denominator after seeing evidence; counting hard bounces as customer nonresponses in a delivered-send estimand; treating SMTP acceptance as confirmed delivery; superseding true send receipts; using `correction`, `outcomes` or generic `evidence` events for a result-semantic adjudication they cannot type; automatic reopening when the point prediction error is unchanged.
- **Known risks:** Non-hard-bounced mail may still be spam, unread or undelivered; absence of post-close inbox proof means the result must not be read as a mature 14-day ascertainment; a later permanent bounce can lower the proxy denominator and require reassessment; the reporting disclosure does not itself enforce future metrics-v2 semantics.
- **Reversal criteria:** provider-independent delivery evidence or a typed `result_annotation`/`result_disposition` schema supersedes this repository-level interpretation; new hard-bounce evidence changes the delivered-proxy count materially; or a future metrics-v2 registry explicitly separates attempt, delivery state, exposure stop, ascertainment window and analysis close.
