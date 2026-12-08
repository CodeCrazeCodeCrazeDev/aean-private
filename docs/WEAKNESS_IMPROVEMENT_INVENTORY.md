# Weakness & Improvement Inventory — consolidated (2026-11-29)

Owner ask: a 100-weakness / 200-improvement inventory for the
economic-ecosystem-architect program. This document consolidates the
weakness items found and fixed across the `devin/megaplan-v2` tranche
record (`docs/PLAN_STATUS.md`) into a single numbered ledger, plus the
open items and the improvement registry.

Honesty rules applied: an item counts as a *weakness* only where a
recorded defect or fail-open was identified; each fixed item cites its
tranche (verification ran with that tranche's suite, `[MEASURED]` there
— not re-run for this document). An item counts as an *improvement*
only where a capability or measurement surface was added beyond pure
defect repair. This ledger does not claim the 100/200 targets are met;
Section D states the residual gap.

## Counts

| Class | Count | Basis |
|---|---|---|
| Weaknesses fixed (verified) | 535 | Section A, tranche-sourced |
| Weaknesses open / documented-not-fixed | 15 | Section B |
| Improvements shipped (bounded registry) | 250 | Section C |

## A. Weaknesses — fixed (verified)

### A1. Architecture hardening tranche 1 — evidence, research, draft adapters (25)

Source: PLAN_STATUS "architecture hardening tranche" (2026-11-29), commit `7e73573`. `[MEASURED]` 353 + 2478 tests.

1. W-001 research retrieval queried a nonexistent `research_runs` web schema.
2. W-002 web-source counts were not scoped to the current contract.
3. W-003 missing optional web tables and partially corrupted web schemas were indistinguishable.
4. W-004 broad exception handling could turn schema corruption into a clean empty research stage.
5. W-005 claim-link comparison tallies leaked evidence across contracts.
6. W-006 verification counts did not follow contract claim links.
7. W-007 unverified-draft counts were venture-global rather than contract-scoped.
8. W-008 workflow arithmetic used `eval`, exposing object-graph traversal even with empty builtins.
9. W-009 arithmetic accepted unbounded intermediate/results, nonfinite floats and complex values.
10. W-010 contradiction follow-up contracts duplicated on every scan.
11. W-011 claim-link edges duplicated on repeated writes.
12. W-012 kernel multipart hashes were pipe-delimited, truncated and delimiter-colliding.
13. W-013 kernel write paths accepted unknown ventures.
14. W-014 kernel write paths accepted inactive ventures.
15. W-015 report confidence accepted NaN, booleans and values outside [0,1].
16. W-016 report/artifact times accepted NaN and future timestamps.
17. W-017 evidence-version checks needed canonical/legacy hash compatibility during migration.
18. W-018 adapter path containment followed textual paths rather than symlink/junction-resolved paths.
19. W-019 Windows path case normalization was missing in root containment.
20. W-020 CRM/support artifact names allowed path traversal outside typed directories.
21. W-021 CRM/support drafts could overwrite prior drafts.
22. W-022 draft text accepted non-text/empty/oversized payloads.
23. W-023 contact-bearing drafts were not confined to `data/private`.
24. W-024 CRM drafts accepted raw contact identifiers instead of private aliases.
25. W-025 finance snapshots trusted venture JSONL without checking genesis, event-id binding and the hash chain; latest metrics lacked explicit basis labels.

### A2. Architecture hardening tranche 2 — kernel/adapter boundaries (13)

Source: PLAN_STATUS "architecture hardening tranche 2" (2026-11-29), commit `1837429` (provenance disclosed). `[MEASURED]` 385 + 354 + 70 tests.

26. W-026 kernel venture/task/report/tool boundaries accepted malformed identifiers, booleans, NaN/inf, negative values, invalid probabilities, future timestamps.
27. W-027 task payloads/dependencies/evidence/tool-args/receipts used noncanonical JSON — request hashes were ambiguous via noncanonical numeric forms.
28. W-028 task dependencies/parent references accepted non-positive, duplicate or cross-venture task ids; report references were unscoped.
29. W-029 report authors/claim text/confidence/`known_at`/evidence-list shape unvalidated; one report could support and oppose the same hypothesis.
30. W-030 tool calls accepted empty tool/agent names, non-dict args, non-callable functions, nonfinite/negative est. cost, empty idempotency keys.
31. W-031 late tool completion after operator reconciliation double-settled; completed-after-revocation/cancellation was hidden.
32. W-032 permission action classes and levels unvalidated.
33. W-033 research contract questions/decisions accepted empty text; priority/uncertainty unbounded/unscoped.
34. W-034 Gate-2 adapters did not validate file-read confidence; empty/non-text/oversized Python reached subprocess execution.
35. W-035 analytics snapshots were not venture-bound — an unscoped adapter could read cross-venture.
36. W-036 commercial evidence verification lacked canonical/legacy hash compatibility while requiring ownership/commit/provenance checks.
37. W-037 evidence bindings accepted non-positive/duplicate ids, expired bindings, wrong venture, post-execution binding.
38. W-038 `WorldSystem.step` provenance was not executable documentation — `synthetic_economy`/`ground_truth:false` now pinned; docstring states ledger-update (not neural-weight) semantics.

### A3. Architecture hardening tranche 3 — sandbox inputs (13)

Source: PLAN_STATUS "architecture hardening tranche 3" (2026-11-29), commit `16fe9d1`. `[MEASURED]` 43 + 78 + 1 tests.

39. W-039 `sandbox_decide` accepted non-callable models, malformed/non-finite observations and malformed candidate pairs.
40. W-040 candidate action ids accepted bools and out-of-range indices — aliased into state/param tokens.
41. W-041 candidate params accepted negative/non-numeric/oversized/NaN values — silently clamped into a differently priced action.
42. W-042 `n_futures`/`steps`/`depth`/`seed` unchecked — malformed budgets spent compute before failing.
43. W-043 `temperature`/`auto_budget`/`ood_score`/`ood_weight` unchecked — OOD>1 reduced uncertainty; negative/NaN weight disabled the feature.
44. W-044 gate thresholds (`margin_floor`, `uncertainty_ceiling`, `p_death_ceiling`, `epistemic_ceiling`) accepted NaN/inf — every comparison passed.
45. W-045 malformed simulator results crashed or contaminated ordering instead of deferring unmeasurable.
46. W-046 non-finite/negative ensemble epistemic/aleatoric passed when no epistemic ceiling configured.
47. W-047 channel-consistency output was not validated as a finite cosine-range score.
48. W-048 `stakes_estimate` clamped undecoded/unvalidated cash/burn inputs; certificate recomputed instead of using the checked value.
49. W-049 `adaptive_budget` spent on corrupted stakes without validating base/max ordering.
50. W-050 `imagine_future`/`simulate_futures` skipped validation for direct callers (only via `sandbox_decide`).
51. W-051 `calibrate_thresholds` mutated the supplied env through exploratory resets/steps without validating candidates/controls.

### A4. Nonfinite/corrupted-input class (24)

Source: PLAN_STATUS "Nonfinite/corrupted-input class — closed across the tree" + session commits (`7b67264`, `72b81ac`, `925c382`, `3255c48`, `1c8d6aa`, `079de54`, `05bddc5`, `7d3aeec`, `466dc93`, `c17cc8f`, `cecb2bf`, `468dcfb`).

52. W-052 `ops/calibration` — NaN prediction/result pairs produced `mae=NaN` in the operator summary.
53. W-053 `belief/forecaster.featurize` — NaN params from `collect_pairs` poisoned `XᵀX` → `argmax` ranked NaN max → every field predicted the NaN column.
54. W-054 `awi/decide._predict_cash_path` — corrupted transition bins wrapped into wrong one-hot slots → propagated as fact through the spend-safety veto.
55. W-055 `ops/controls.spend/refund(NaN)` — `NaN <= 0` False → NaN into the money ledger.
56. W-056 `ops/controls.set_cap(NaN)` — `NaN < 0` False → permanently uncapped scope.
57. W-057 `spend_ledger` NULL rows — SQLite stores NaN as NULL; `SUM` skipped → silent under-count = fabricated headroom (now `COUNT(amount) != COUNT(*)` → deny).
58. W-058 `vendor_validate` — verified-evidence NaN price could sort first as `recommended`; NaN budget unflagged.
59. W-059 `founder_tick` — NaN metric suppressed the `iterate_or_pivot` warning; bool/NaN counted as design-partner support.
60. W-060 `package_search` — NaN `max_price` made every package pass the budget filter.
61. W-061 `ledger_read` — NaN pairs → `err=NaN` in the ProposalView.
62. W-062 `autonomy`/`venture_viability` — `int(NaN)` receipt amounts crashed the self-funding snapshot.
63. W-063 `validation_sprint` — NaN commitment amounts poisoned currency totals.
64. W-064 `eval/baselines.puct_guarded` v2/v3 — `unc > ceiling` with NaN → widest search space (inverse of gate intent); NaN doubt now = maximum doubt → rules defer.
65. W-065 `training/pipeline.stage4_refresh` — NaN model loss → `NaN > threshold` False → `shift=False` (reported healthy on a broken model); all-masked pairs → `mean()` of empty.
66. W-066 `env._gated` — NaN params bypassed the survival gate → `cash = NaN` permanent state corruption.
67. W-067 `env._gated` — negative spend params minted money (`cash -= cash*(-0.5)`); HIRE silently shrank team bypassing FIRE's penalty and salary-gate.
68. W-068 `env._gated` — out-of-range action ids fell through every branch → silently advanced the world while recording a fabricated action.
69. W-069 `belief/metric_stream` — NaN/inf/bool values admitted; a NaN residual fired a *fabricated* CUSUM `shifted` flag (`copysign` on NaN).
70. W-070 `belief/summarize` — NaN `Obs` poisoned EWMA estimators permanently.
71. W-071 `VentureWorkspace.add_evidence` — non-finite float fields entered the hash chain at write time.
72. W-072 `draft_experiment` — `cost_cap=NaN` passed (`<0` only checks negativity) → every spend-vs-cap check failed open; `predicted_value=True` passed `0<=v<=1`.
73. W-073 `review_experiment` — `approved_budget=NaN` recorded → budget comparisons failed open.
74. W-074 `record_outcomes`/`record_result` — NaN metric / bool values admitted into the ledger.
75. W-075 `learning_readiness` — NaN `predicted_value` → `provisional_error=NaN` in the operator-facing report.

### A5. Broad-exception audit — silent swallows (7)

Source: PLAN_STATUS "broad-exception audit" (2026-11-29), commits `704849a`, `a1d2fa5`. `[MEASURED]` 385 + 18 tests.

76. W-076 `self_development._milestone_facts` — swallowed query masked `SUM(cost)` over nonexistent columns → `real_spend` silently zero forever.
77. W-077 `self_improve.research_debt.n()` — fabricated 0 hid debt on present-but-malformed tables.
78. W-078 `agentos.monitor_tick` — a deployed-but-broken watcher silently vanished → fabricated clean report.
79. W-079 `goals.generate_candidates` — a broken scanner's signal silently unproposed (broken integrity audit could hide contradictions).
80. W-080 `venture_decision_report` — unreadable pending-approval queue rendered as "no pending approvals"; broken catalog scan rendered absent.
81. W-081 `weekly_report` — failed `learning_readiness`/`economic_evidence` measurements vanished from output.
82. W-082 `entrepreneur.burn_check` — NULL `spend_ledger` rows under-counted burn → `verdict:"ok"` on an unreadable ledger.

### A6. Scripts + operator-surface holes (9)

Source: commits `7d3aeec`, `468dcfb`, PLAN_STATUS single-commit entries (`decision_spine` contacts leak, `autonomy.evaluate`, `puct_plan`, `learning-readiness`, `generate`, `with_action`, `aecs`/`regret_est`, `planner` NaN).

83. W-083 `gate_a_review_inputs`/`gate_a_technical_evidence` — `value < 0` let NaN pass fact/duration validation.
84. W-084 `review_reply_time` — NaN/bool numeric fields entered the operator log.
85. W-085 `sleep_cycle` — skip count under-reported vs the downstream `metric_stream` contract.
86. W-086 `typed_decision_rhi` — `nan in prices` identity-matched a corrupted rank; `min(nan/budget, 2.0)` put NaN into the decision feature vector; `budget=0` crashed.
87. W-087 `import_maps_coding` — `isinstance(True, int)` admitted bool `true` as count 1.
88. W-088 `decision_spine` + Operator/ContactBook handle-leak class — open db handles leaked across close paths in ~20 scripts/ops surfaces (sleep_cycle, marketplace_tick, brain_worker, monitor, entitlement, outcome_order, financial_journal, long_horizon_agent, improvement_experiment, founder_bench, venture_cycle, tenant_access, capability_map, demo_rehearse, ranker_v2/v3, research_demo, proving_ground) + mid-init leaks in `Operator.__init__`/`ContactBook.__init__`.
89. W-089 `autonomy.evaluate` — external-action door failed open on bad amounts.
90. W-090 `puct_plan` — unguarded escalate + NaN-prior fabrication on the search boundary.
91. W-091 `generate`/`with_action` — non-finite logits fabricated token 0; out-of-range `action_idx` aliased at the token boundary; `aecs`/`regret_est` let NaN win argmax / report "zero regret"; `planner` NaN branch.
92. W-092 metric-integrity class — orphan replies in legacy close, registry `join_on` ambiguity, send-evidence scoping, reconcile venture scoping.
93. W-093 idempotency/render-don't-crash — `ingest_replies` outcome dedup; `release_check` per-item gate failures.

### A7. Planner/environment boundary — counterfactual isolation and unmeasurable search (14)

Source: PLAN_STATUS "architecture hardening tranche 4" (2026-11-29), current planner-boundary work package. `[MEASURED]` `tests/test_planner_boundaries.py` + sandbox/world-system/decision-audit sweep.

94. W-094 `plan`/`mcts_plan`/`puct_plan` accepted malformed horizons, discounts, iteration counts, thresholds, observations and candidate shapes before spending rollout/search compute.
95. W-095 an exception inside env-substrate rollouts could leave the mutated candidate branch in place; both `plan` and `mcts_plan` now restore in `finally`.
96. W-096 `EconomyEnv.snapshot()` omitted `env.trace`, so simulated planner branches could contaminate the realized trace after restore.
97. W-097 `act_planned` executed the selected action even when `PlanResult.escalate` marked the plan unmeasurable or too close.
98. W-098 `wm_step` did not validate observation/action/params and checked only `wm_logits`, allowing non-finite value/reward heads to score imagined states.
99. W-099 `wm_rollout` did not validate controls/reward mode or generated actions, and non-finite terminal/bootstrap returns could be reported as scores.
100. W-100 `mcts_plan` did not validate substrate/reward mode, env-substrate methods or finite UCB/search controls.
101. W-101 `persist_step` accepted malformed transition outputs and non-finite value/reward heads as a valid persisted next state.
102. W-102 PUCT accepted malformed controls/candidates/observations and a candidate action outside the policy-logit range could index the prior tensor.
103. W-103 an unmeasurable PUCT child set could still invoke `step_fn` because NaN-edge ranking chose an edge instead of stopping the search.
104. W-104 PUCT edge-step failures propagated instead of marking the selected edge unmeasurable and escalating.
105. W-105 missing or malformed planner model outputs (`belief_*`, `uncertainty`, policy tensors) could crash before an escalation certificate/result existed.
106. W-106 `advisor_report` rendered an escalated selection as `DECISION`, printed raw `nan` scores/margins and assumed at least two scores.
107. W-107 `with_action` silently clamped malformed or out-of-range action params into different quantized actions instead of rejecting them.

### A8. Planner-result provenance — estimates cannot impersonate realized evidence (3)

Source: PLAN_STATUS "architecture hardening tranche 5" (2026-11-30), current planner-provenance work package. `[MEASURED]` `tests/test_planner_boundaries.py` + planner regression selection.

108. W-108 `PlanResult` carried no evidence basis, rollout substrate, ground-truth flag or execution-authority boundary, so downstream consumers had to infer that scores were estimates rather than realized outcomes.
109. W-109 `advisor_report` defaulted to `basis="realized-env"` even though planner scores always came from counterfactual environment or learned world-model rollouts.
110. W-110 `advisor_report` rendered a non-escalated planner result as `DECISION` despite the result carrying no execution authority.

### A9. UCR integration boundary — replay and approval provenance (9)

Source: PLAN_STATUS "architecture hardening tranche 6" (2026-11-30), current UCR-boundary work package. `[MEASURED]` `tests/test_cognitive_runtime.py` + `tests/test_ucr_audit_findings.py`.

111. W-111 `_stage_predict` reused a proposal by only hypothesis/metric/evidence, so a changed prediction, budget, stop rule, falsifier or permission set could inherit the old proposal and its review.
112. W-112 `_stage_ground` reused kernel reports by claim text across UCR runs, letting a prior synthetic fixture's committed status carry into a different cycle.
113. W-113 `_stage_understand` reused `hypotheses2` rows by phenomenon/claim while ignoring `contract_id`, so stale predictions/falsifiers could serve a new contract.
114. W-114 `_stage_observe` ignored evidence `fields` during idempotent lookup, so two payloads with the same claim/source/date/basis could share one premise id.
115. W-115 resume replay trusted each stored receipt output before validating the receipt chain; a corrupted earlier output could steer later stage mutations before `replay_valid:false` was returned.
116. W-116 replay accepted non-prefix/nonsequential stages, unexpected owners/statuses/external-action counts and malformed output JSON rather than failing closed.
117. W-117 `_stage_authorize` treated any existing review on the proposal as approval even when the current challenge stage did not proceed.
118. W-118 `_stage_execute` trusted replayed authorize/predict outputs and `task_id` without re-validating the durable proposal, operator review, venture task and run/proposal payload binding.
119. W-119 caller-supplied `run_id` was unvalidated even though it becomes the durable identity joining kernel and workspace records.

### A10. Tier-3 forward-test boundary — signed decisions and typed evidence (4)

Source: PLAN_STATUS "architecture hardening tranche 7" (2026-11-30), current Tier-3 boundary work package. `[MEASURED]` `tests/test_tier3_boundaries.py` + existing Tier-3/EDGAR regression selection.

120. W-120 Tier-3 decision IDs were truncated to 16 hex characters while the surrounding entry chain used full SHA-256, weakening collision resistance at the signed-decision boundary.
121. W-121 `log_decision` accepted malformed context/decision/belief objects, boolean or out-of-range confidence, non-boolean escalation and malformed baseline valuations before freezing a decision.
122. W-122 `record_outcome` accepted blank sources, non-boolean `confirmed`/`died`, and boolean/non-finite cash, revenue, valuation or valuation-proxy values into the append-only evidence ledger.
123. W-123 `score`/`score_due` treated malformed or non-finite baseline/outcome values as numeric score inputs and silently clamped out-of-range confidence instead of rejecting the score boundary.

### A11. Historical-corpus boundary — typed episodes, records and provenance (13)

Source: PLAN_STATUS "architecture hardening tranche 8" (2026-11-30), current corpus-boundary work package. `[MEASURED]` `tests/test_history_boundaries.py` + existing history/EDGAR/Tier-2 regression selection.

124. W-124 `validate_episode` had only a shallow shape check and could crash on non-dict episodes/steps instead of returning bounded violations.
125. W-125 action ids accepted booleans and floats or crashed on non-numeric values instead of requiring an integer in `[0,10]`.
126. W-126 observations, rewards and action params admitted NaN/inf values into the trajectory corpus.
127. W-127 parameter vectors were not length/range checked and `customers` could be malformed text or other unsupported shapes.
128. W-128 `action_basis` accepted unsupported labels and could contradict the `params[3]` inferred/reported marker.
129. W-129 `known_at` accepted malformed values, and `hide_future` could compare arbitrary text/types as provenance dates.
130. W-130 outcome records did not validate `months`, `final_cash`, `valuation` or `died`, so malformed summaries could look valid.
131. W-131 `record_to_episode` trusted arbitrary external month values; malformed/nonfinite inputs could crash mid-conversion or emit NaN observations/rewards.
132. W-132 unknown event names silently became WAIT labels, fabricating a benign action instead of rejecting unsupported event provenance.
133. W-133 event-inference flags, event amounts, facts/missing lists, dates, horizon inputs and record metadata were not typed or range checked.
134. W-134 `validate_corpus` aborted on the first malformed JSON line instead of isolating and reporting the corrupt record.
135. W-135 `hide_future` accepted malformed `t`/`as_of` inputs and could crash on malformed steps before producing an audit trail.
136. W-136 `load_trajectories` trusted every non-SEC episode and malformed JSON line; only the legacy SEC provenance subset received a boundary check.

### A12. EDGAR ingestion boundary — filing payload and derived-fact provenance (12)

Source: PLAN_STATUS "architecture hardening tranche 9" (2026-11-30), current EDGAR-boundary work package. `[MEASURED]` `tests/test_edgar_boundaries.py` + existing EDGAR/history/Tier-2 regression selection.

137. W-137 `_get` accepted any JSON value as an EDGAR response instead of requiring a top-level object.
138. W-138 `units.USD` and individual fact rows were trusted without type checks, letting malformed API payloads crash or inject data.
139. W-139 `filed`, `start`, `end` and `as_of` were compared or parsed without ISO-date validation.
140. W-140 filing `val` accepted booleans and NaN/inf before conversion into trajectory observations.
141. W-141 ticker, CIK and XBRL concept identifiers were unbounded even though they form request URLs and durable provenance.
142. W-142 equal-date original/amended filings were resolved first-wins by API row order instead of preferring amendments deterministically.
143. W-143 unsupported `_quarterly(kind)` values were only rejected while iterating facts, so empty payloads accepted an invalid selector.
144. W-144 derived Q4 facts retained the annual start and only annual filing metadata, misrepresenting the actual derived period and availability boundary.
145. W-145 derived Q4 arithmetic was not checked for finite output before entering `facts`.
146. W-146 `fetch_trajectory` accepted malformed ticker strings, negative/nonfinite sleep controls and invalid `as_of` values.
147. W-147 `ticker_to_cik` accepted negative or malformed matched CIKs.
148. W-148 `build_corpus` could abort the batch on one malformed record and accepted malformed ticker-list/output/as_of inputs.

### A13. Tier-3 temporal/append-only boundary — exact horizons and reload integrity (11)

Source: PLAN_STATUS "architecture hardening tranche 10" (2026-11-30), current Tier-3 temporal-boundary work package. `[MEASURED]` `tests/test_tier3_boundaries.py` + existing Tier-3/EDGAR regression selection.

149. W-149 `DecisionLedger` loaded arbitrary JSONL rows without validating that each row was a typed decision/outcome/score object.
150. W-150 reload did not enforce the ledger hash chain; a tampered chained row could remain usable unless callers separately ran `verify_chain()`.
151. W-151 decision and outcome payloads were stored as caller-owned dictionaries, so mutating the caller object after append changed the in-memory ledger without touching the file.
152. W-152 the public `records` list exposed mutable internal ledger state rather than a snapshot.
153. W-153 `_append` updated in-memory records before the JSONL write, so a failed append could leave an undurable phantom record anchoring later hashes.
154. W-154 `record_outcome` allowed `known_at` after the scoring horizon, letting evidence unavailable at the exact horizon satisfy the window.
155. W-155 `record_outcome` did not canonicalize metrics before dedupe/storage, allowing noncanonical or caller-mutable values to reach the ledger path.
156. W-156 `score_due` trusted loaded outcome metrics and selected the earliest `known_at` rather than deterministically selecting the latest eligible observation window.
157. W-157 `score()` could emit a nonfinite value after finite inputs overflowed during subtraction/multiplication.
158. W-158 `auto_outcome_from_edgar` accepted negative/nonfinite/boolean valuation multiples.
159. W-159 `auto_outcome_from_edgar` trusted EDGAR month shape, dates, numeric values and post-horizon `known_at` instead of requiring horizon-available proxy evidence.

### A14. Store-consistency boundary — signed ledger identity and bounded reconciliation (15)

Source: PLAN_STATUS "architecture hardening tranche 11" (2026-11-30), current store-consistency work package. `[MEASURED]` `tests/test_store_consistency.py` + adapter/recovery regression selection.

160. W-160 `_jsonl_events()` could abort reconciliation on malformed JSON, non-object rows or non-finite JSON values instead of returning a bounded `unreadable` result.
161. W-161 `reconcile_venture_kernel()` interpreted ledger rows before verifying the venture hash chain, so a tampered chain could still steer semantic errors and references.
162. W-162 the reconciler trusted the JSONL filename stem as venture identity rather than binding the signed genesis `venture_id` to the kernel venture.
163. W-163 missing, malformed or duplicate venture genesis events were not checked before reconciliation.
164. W-164 missing or duplicate event ids could collapse or create ambiguous proposal/evidence/result references.
165. W-165 evidence rows were not checked for claim/source identity, supported basis, observed/known date ordering or nested field provenance.
166. W-166 proposal rows were not checked for finite prediction/cost bounds or typed, nonempty, nonduplicate evidence references.
167. W-167 review rows accepted truthy non-boolean approvals, missing reviewers, malformed budgets, duplicate reviews or events that did not follow the proposal.
168. W-168 result rows were not checked for proposal identity, duplicate outcomes, metric agreement, finite bounded values, realized basis, valid dates or ledger-order placement after proposal and approval.
169. W-169 simulated-only premise detection used substring matching and missed the actual empirical-basis contract; inferred/proxy-only premises could pass or labels containing “simulated” could be misclassified.
170. W-170 a result `source_id` could match any arbitrary event id; reconciliation now treats only evidence sources as matching provenance and reports other unmatched sources as warnings.
171. W-171 kernel report statuses were unchecked, and `verified` reports without verifier rows/metadata escaped the verifier-linkage audit applied to committed reports.
172. W-172 malformed SQLite stores could abort reconciliation after adapter checks had already recorded the store unreadable.
173. W-173 reconciliation exceptions escaped `audit_stores()` instead of becoming per-venture `unreadable` records.
174. W-174 store SHA reads happened outside the fail-closed audit boundary, so unreadable-before/after files could abort the audit rather than mark that store invalid.

### A15. JSONL/kernel bridge boundary — typed ledgers and draft-only links (19)

Source: PLAN_STATUS "architecture hardening tranche 12" (2026-11-30), current bridge-boundary work package. `[MEASURED]` `tests/test_jsonl_bridge.py` + store/adapter/recovery regression selection + committed-ledger replay.

175. W-175 `reconcile()` reparsed JSONL rows directly instead of using the strict typed ledger loader, so malformed source rows could crash or produce a misleading reconciliation result.
176. W-176 the source was read once by `_read_events()` and again by `VentureWorkspace`, opening a race and allowing a missing ledger to be recreated during reconciliation.
177. W-177 caller-provided `venture_name` could alias a signed ledger into a different kernel venture.
178. W-178 duplicate kernel venture names were silently resolved to the first row, making the signed ledger's kernel binding ambiguous.
179. W-179 missing, malformed or duplicate genesis events were not consistently rejected before import/reconciliation.
180. W-180 event `kind`, `id` and `hash` were not required to be typed, nonempty and content-derived before import.
181. W-181 duplicate event ids or hashes could make lifecycle references ambiguous.
182. W-182 kind-specific fields, bases, artifact types, `external_actions` and nested evidence-field provenance were not checked.
183. W-183 created/observed/known timestamps accepted malformed, future or datetime-shaped values where the workspace contract requires bounded ISO dates.
184. W-184 confidence, predictions, budgets, costs and outcome metrics lacked complete finite/range checks; oversized JSON integers could raise `OverflowError` outside the intended failure path.
185. W-185 proposal/review/result/outcome/correction/reopen/artifact lifecycle references, ordering and uniqueness were not enforced before import.
186. W-186 `stale_premise` was not tied to corrections that landed between proposal and review, letting a ledger hide the stale premise acknowledged by the workspace contract.
187. W-187 artifact lookup used SQL `LIKE` prefix semantics and ignored unexpected artifacts under the same source prefix.
188. W-188 duplicate locators and artifacts whose source, excerpt or observation timestamp diverged from the ledger were not detected.
189. W-189 an artifact without its linked draft report was treated as imported, permanently leaving a partial artifact/report pair unreconciled.
190. W-190 malformed, duplicate, mismatched, unlinked or non-draft importer reports could satisfy or evade reconciliation.
191. W-191 artifact and report insertion used separate commits, so a report failure could leave an apparently imported artifact.
192. W-192 kernel query failures, malformed kernel rows, missing ventures and event-chain exceptions could escape reconciliation instead of returning a bounded failure.
193. W-193 venture and importer-agent writes could happen before the complete source and existing kernel state had passed validation.

### A16. Finance-adapter ledger boundary — strict reader unification (6)

Source: PLAN_STATUS "architecture hardening tranche 13" (2026-11-30), current adapter-boundary work package. `[MEASURED]` `tests/test_gate2_adapters.py` + bridge/store/recovery regression selection.

194. W-194 `finance_snapshot` maintained a second, weaker JSONL parser instead of the bridge's single-read contract, so malformed, non-object or non-finite rows reached secondary checks or surfaced as raw parser errors.
195. W-195 recognized event kinds plus duplicate event-id/hash uniqueness were not enforced at the adapter boundary.
196. W-196 lifecycle references, ordering and uniqueness were not checked, so a result or review that could not legally follow the ledger workflow could still affect metrics or budget totals.
197. W-197 review approval booleans, budget caps, stale-premise corrections and proposal/result relationships were not semantically validated before aggregation.
198. W-198 source, basis and observed/known date requirements for source-bearing events were unchecked, letting malformed provenance reach `metric_basis`.
199. W-199 the adapter labeled its output `observed ledger events` after integrity checks alone, even though semantic consistency had not been proven.

### A17. VentureWorkspace canonical ledger contract — writer/reload/import parity (17)

Source: PLAN_STATUS "architecture hardening tranche 14" (2026-11-30), current workspace-boundary work package. `[MEASURED]` canonical-boundary pins + bridge/store/adapter/corpus/lifecycle regression selection + committed-ledger replay.

200. W-200 workspace reload allowed hash-valid but semantically impossible lifecycle histories to become trusted state and anchor later appends.
201. W-201 public `events` exposed mutable internal signed rows instead of an inspectable snapshot.
202. W-202 `_append` retained caller-owned nested payloads and returned in-memory event state, enabling post-hash memory/disk divergence.
203. W-203 `_append` allowed reserved signed fields to be supplied by payloads and used noncanonical JSON settings that could serialize non-finite values.
204. W-204 `_append` did not enforce append-ordered `created_at`, permitting rows that the canonical loader rejects.
205. W-205 `draft_bounded_experiment` appended the proposal before attaching the bounded consent/zero-spend contract, leaving the durable signed row without the contract.
206. W-206 public writers accepted truthy malformed text, lists, numeric values, provenance or bounded payloads that strict reload/import rejected.
207. W-207 workspace reload lacked canonical typed-kind, content-derived-id, unique-id/hash and single-genesis checks.
208. W-208 lifecycle relationships were not centrally enforced: proposal evidence, approved review before result/outcomes, correction/reopen/artifact linkage and duplicate review/result/request ids could be absent from validation.
209. W-209 signed ledgers could carry result/outcome dates before their proposal or non-monotonic `created_at` order.
210. W-210 bounded proposals could omit `manual_operator_execution`, carry extra bounded fields, use a nonzero cost cap, or sign `zero_spend` falsely.
211. W-211 nested evidence-field values and field `known_at` provenance were not fully validated on reload.
212. W-212 signed history could contain duplicate alternatives or duplicate reference lists even though the writer contract forbade them.
213. W-213 timestamp conversion could leak `OverflowError`/`OSError` outside the intended canonical validation failure.
214. W-214 the bridge maintained duplicate strict JSON parsing and lifecycle semantic code, creating writer/importer contract drift.
215. W-215 `_expected_fields` mapped supplied events without independently verifying the chain and semantics.
216. W-216 malformed/non-finite rows, inconsistent ids, unknown kinds and chain failures could be collapsed into less useful error classes.

### A18. Secondary store adapter boundary — trust-status separation (7)

Source: PLAN_STATUS "architecture hardening tranche 15" (2026-11-30), current secondary-adapter work package. `[MEASURED]` store adapter/consistency tests + bridge/store/adapter/recovery/corpus/lifecycle regression selection + committed-ledger replay.

217. W-217 `adapt_jsonl` maintained a second JSONL parser and hash-chain implementation that could drift from the canonical venture-ledger contract.
218. W-218 raw `json.loads` in the union adapter could crash on malformed, non-object or non-finite rows instead of returning a bounded `unreadable` projection.
219. W-219 the union adapter checked chain integrity but not canonical lifecycle semantics, so hash-valid invalid history could still emit basis-derived record statuses.
220. W-220 invalid ledger states were collapsed into `chain_unverified` or left implicit; callers could not distinguish unreadable input, integrity failure and semantic failure.
221. W-221 `audit_stores` required only `chain_verified` for the JSONL `event_chain` check, allowing semantically invalid stores to pass that structural gate.
222. W-222 `store_consistency._jsonl_events` duplicated strict venture-ledger parsing rather than delegating to the canonical reader.
223. W-223 `reconcile_venture_kernel` imported the adapter's duplicate `_verify_chain` helper instead of the canonical workspace integrity verifier.

### A19. Canonical-ownership ledger audit — canonical verifier consolidation (4)

Source: PLAN_STATUS "architecture hardening tranche 16" (2026-11-30), current ownership-boundary work package. `[MEASURED]` canonical-ownership/store-adapter/store-consistency tests + real read-only ownership audit over the committed stores.

224. W-224 `canonical_ownership` still imported the removed secondary-adapter `_verify_chain`, leaving an authoritative-boundary module broken after verifier consolidation.
225. W-225 the ownership audit parsed venture JSONL with permissive raw `json.loads`, accepting a different strictness contract from workspace reload/import.
226. W-226 authoritative ledgers were checked for hash integrity but not canonical lifecycle semantics, allowing signed invalid histories to count as ownership-valid sources.
227. W-227 unreadable ownership-audit rows lost the explicit `chain_verified:false`/`chain invalid` signal required by noncanonical-JSON regression coverage.

### A20. Operator ledger viewer — canonical parsing and semantic trust (6)

Source: PLAN_STATUS "architecture hardening tranche 17" (2026-11-30), current ledger-view work package. `[MEASURED]` ledger-read/store/ownership/bridge/adapter/lifecycle regression selections + committed-ledger viewer replay.

228. W-228 `ledger_read.parse_events` used permissive raw `json.loads`, accepting non-finite JSON constants and non-object rows rejected by the canonical venture ledger.
229. W-229 the salvage loader parsed rows independently of `VentureWorkspace`, so viewer strictness could drift from reload/import semantics.
230. W-230 `verify_chain` promised a bounded verdict but could raise on non-dict events or values that canonical hashing rejected.
231. W-231 the viewer maintained separate hash plumbing instead of the canonical event hash helper, leaving another integrity implementation to drift.
232. W-232 a hash-valid but lifecycle-invalid ledger rendered `ok:true` because the viewer checked chain integrity without canonical semantic validation.
233. W-233 `LedgerView.summary()` hid semantic verification status and the canonical failure reason, making invalid signed history less visible to operators.

### A21. Venture/kernel reconciliation — canonical semantics before interpretation (5)

Source: PLAN_STATUS "architecture hardening tranche 18" (2026-11-30), current reconciliation-boundary work package. `[MEASURED]` store-consistency and broader ledger/store regression selections + real read-only three-store audit.

234. W-234 `reconcile_venture_kernel` interpreted signed lifecycle rows after integrity alone, so hash-valid invalid history could influence reconciliation findings before canonical semantics ran.
235. W-235 reconciliation had no `semantic_verified` signal, conflating chain-valid bytes with trustworthy lifecycle state.
236. W-236 result rows from a semantically invalid ledger could be counted as checked reconciliation inputs instead of remaining untrusted diagnostics.
237. W-237 unreadable and fail-closed reconciliation rows lacked the structured `verification_error` contract used by the adapters.
238. W-238 an existing empty JSONL file could report intact chain mechanics without clearly marking venture semantic trust false when genesis metadata was absent.

### A22. Venture lifecycle projection — diagnostic rows are not trusted progress (5)

Source: PLAN_STATUS "architecture hardening tranche 19" (2026-11-30), current lifecycle-projection work package. `[MEASURED]` lifecycle/report/runtime regression selection + real committed-ledger projection replay.

239. W-239 `venture_lifecycle.project()` labeled `view.ok` as `chain_ok`, conflating hash integrity with canonical lifecycle trust.
240. W-240 lifecycle reports omitted `semantic_ok` and `verification_error`, hiding hash-valid semantic failures from operators.
241. W-241 malformed or lifecycle-invalid ledger rows counted as `records_present` and could advance the projected lifecycle position.
242. W-242 skipped-stage logic did not classify unverified ledger-stage records as a repairable gap before later trusted positions.
243. W-243 lifecycle summaries omitted semantic trust per venture, allowing list views to hide signed invalid history.

### A23. Ledger diagnostic projections — malformed-row robustness (4)

Source: PLAN_STATUS "architecture hardening tranche 20" (2026-11-30), current diagnostic-projection work package. `[MEASURED]` ledger-read plus downstream projection/report regression selections + committed-ledger replay.

244. W-244 `unknown_bases()` assumed evidence `fields` was always an object and could raise on malformed rows after `load()` had already marked the ledger untrusted.
245. W-245 `LedgerView.evidence()` indexed evidence and correction ids directly, so id-less malformed rows could crash correction projection.
246. W-246 `LedgerView.artifacts()` indexed artifact and review ids directly, so malformed artifact rows could crash report generation.
247. W-247 `summary()` inherited those crashes, preventing bounded warnings and semantic-failure diagnostics from reaching the operator.

### A24. Metric selectors — malformed evidence cannot inflate measurements (5)

Source: PLAN_STATUS "architecture hardening tranche 21" (2026-11-30), current metric-boundary work package. `[MEASURED]` metric/report/status regression selection + real `aean-beta` registry replay.

248. W-248 `metrics.match()` assumed every selector was an object and could raise on malformed registry inputs.
249. W-249 field matching assumed `event["fields"]` and each selected field were objects, so scalar/list diagnostics could crash evaluation.
250. W-250 `superseded_ids()` made the same `fields`/`supersedes` object assumptions across shared read paths.
251. W-251 `compute()` accepted id-less evidence rows, letting malformed diagnostics match selectors and crash `matched_evidence` reporting.
252. W-252 `join_on` grouping indexed nested field objects directly, so malformed join fields could crash instead of becoming orphaned diagnostics.

### A25. Founder/status recommendations — untrusted rows cannot satisfy checks (6)

Source: PLAN_STATUS "architecture hardening tranche 22" (2026-11-30), current recommendation-surface work package. `[MEASURED]` program-status/founder-tick plus downstream report regression selection + committed-ledger replay.

253. W-253 `program_status._gate_b()` labeled overall ledger trust as `chain_ok`, hiding hash-valid semantic failures from Gate-B reports.
254. W-254 Gate-B counted proposal reviews, results, reply evidence and waitlist evidence from malformed or lifecycle-invalid ledger rows as satisfying checklist items.
255. W-255 proposal/result joins indexed `p.event["id"]`, allowing id-less malformed proposal rows to crash status or attach unrelated `None`-keyed lifecycle rows.
256. W-256 reply/waitlist evidence inspection called `.get()` on arbitrary `fields` containers, so non-object diagnostics could crash status generation.
257. W-257 `founder_tick` derived proposal, metric, opt-out and outreach cards from untrusted ledger rows instead of treating them as diagnostics requiring repair.
258. W-258 the opt-out scan called `.get()` on non-object `fields` containers, so malformed evidence rows could crash the recommendation surface.

### A26. Validation sprint — trusted evidence before funnel measurement (5)

Source: PLAN_STATUS "architecture hardening tranche 23" (2026-11-30), current validation-measurement work package. `[MEASURED]` validation/status/report regression selection + committed-ledger replay.

259. W-259 validation-sprint field helpers called `.get()` on arbitrary `fields` containers, so non-object diagnostics could crash scoring.
260. W-260 `_coded()` made the same field-container assumption when deciding whether a reply was operator-coded.
261. W-261 `_active_evidence()` accepted id-less evidence rows, allowing malformed diagnostics to enter send/reply/bounce grouping.
262. W-262 `load_report()` scored diagnostic rows after a failed ledger verification, so malformed history could inflate the 20-contact/14-day measurement.
263. W-263 the report labeled overall ledger trust as `chain_ok` and omitted `semantic_ok`/`verification_error`, hiding hash-valid lifecycle failures.

### A27. Learning readiness — trusted ledgers before learning distance (6)

Source: PLAN_STATUS "architecture hardening tranche 24" (2026-11-30), current learning-readiness work package. `[MEASURED]` learning-readiness plus downstream readiness/status regression selection + committed-ledger replay.

264. W-264 `learning_readiness` parsed venture JSONL through permissive raw `json.loads`, accepting malformed and non-finite rows rejected by the canonical ledger.
265. W-265 readiness interpreted proposal, review, result and evidence rows without canonical chain or lifecycle validation.
266. W-266 the registry-missing branch interpreted diagnostic rows as uninstrumented prediction debt before ledger trust was established.
267. W-267 malformed reviews/results could enter lifecycle membership sets through truthy values or unusable ids.
268. W-268 bounce/reachability joins indexed nested `fields` objects directly, so malformed diagnostics could crash the scan.
269. W-269 the readiness report exposed no `chain_ok`, `semantic_ok` or `verification_error`, hiding trust failures from status consumers.

### A28. Economic evidence — trusted ledgers before funnel/payment counts (5)

Source: PLAN_STATUS "architecture hardening tranche 25" (2026-11-30), current economic-evidence work package. `[MEASURED]` economic/status/report regression selection + committed-store replay.

270. W-270 `_ledger_facts()` parsed venture JSONL through permissive raw `json.loads`, accepting malformed and non-finite rows rejected by the canonical ledger.
271. W-271 malformed or lifecycle-invalid ledger rows could inflate send, reply, interview, commitment and payment counts.
272. W-272 non-object `fields` containers could crash the scan or be interpreted inconsistently with canonical evidence semantics.
273. W-273 venture files that failed canonical validation were silently skipped, making damaged authoritative history indistinguishable from an absent ledger.
274. W-274 the report did not distinguish ledgers seen from ledgers trusted, hiding integrity and semantic failures from economic-evidence diagnostics.

### A29. Belief streams — structural failures become bounded diagnostics (7)

Source: PLAN_STATUS "architecture hardening tranche 26" (2026-11-30), current belief-stream work package. `[MEASURED]` belief/stream/status/runtime regression selection + committed-ledger replay.

275. W-275 `metric_stream()` could raise `AttributeError` on non-dict events instead of a bounded validation error.
276. W-276 non-object evidence `fields` containers could raise `AttributeError` before the declared metric/payload policy could run.
277. W-277 malformed non-object field entries could raise `AttributeError` rather than a `ValueError` naming the event and field.
278. W-278 missing `metric` or `observed_at` values on result/outcome rows could raise `KeyError` instead of a bounded validation error.
279. W-279 non-object outcome `metrics` containers could raise `AttributeError` during numeric extraction.
280. W-280 `stage_beliefs()` could crash on non-object `fields` containers before producing the operator-facing sleep-cycle report.
281. W-281 malformed-field rows had no structured sleep-cycle diagnostic, so exclusion from numeric extraction could otherwise hide damaged evidence.
282. W-282 `venture_viability` parsed venture JSONL through a private permissive reader and silently skipped malformed lines.
283. W-283 `evaluate()` could count chain-broken or lifecycle-invalid rows as evidence, proposals, reviews or results.
284. W-284 viability output did not expose canonical chain versus semantic trust, hiding why a stage was or was not meaningful.
285. W-285 `trend()` could emit stage transitions reconstructed from unverified ledger rows.
286. W-286 proposal/review/result membership joins could accept missing or `None` ids on permissively loaded rows.
287. W-287 `self_development` presented an invalid venture history as ordinary business state without a trust signal.
288. W-288 an untrusted venture could receive a normal next-stage agenda item instead of a repair-first recommendation.
289. W-289 `calibration` parsed venture JSONL through a private permissive reader and silently skipped malformed ledgers.
290. W-290 calibration pairs could be extracted from chain-broken or lifecycle-invalid ledger rows.
291. W-291 venture identity came from the ledger filename rather than the signed genesis `venture_id`.
292. W-292 malformed or unreadable venture files were hidden from the calibration report instead of remaining inspectable diagnostics.
293. W-293 proposal/result joins could accept missing or `None` ids on permissively loaded rows.
294. W-294 day-granular canonical `observed_at` values could produce negative separations on same-day closures, distorting order classification.
295. W-295 an unreadable venture file could crash the read-only calibration scan rather than becoming a bounded diagnostic.
296. W-296 `decision_corpus` parsed venture JSONL through a private permissive reader and silently skipped malformed lines.
297. W-297 `collect()` could count chain-broken or lifecycle-invalid rows toward decisions, outcomes and the S6 gate.
298. W-298 corpus venture identity and synthetic/demo exclusions trusted the filename rather than the signed genesis `venture_id`.
299. W-299 malformed, lifecycle-invalid or unreadable venture ledgers were hidden from corpus output instead of remaining inspectable diagnostics.
300. W-300 proposal/result membership joins could accept missing or `None` ids on permissively loaded rows.
301. W-301 `decision_corpus._events()` leaked permissively loaded malformed rows to downstream decision-spine readers.
302. W-302 `decision_spine.decision_rows()` trusted filename identity and exported proposal/result rows without a ledger trust signal.
303. W-303 day-granular canonical `observed_at` values could produce false negative separations when classifying corpus/spine outcome timing.
304. W-304 `decision_trace` parsed venture JSONL through a private permissive reader and silently skipped malformed lines.
305. W-305 chain-broken or lifecycle-invalid proposal rows could become trace roots.
306. W-306 malformed or unreadable ledgers were hidden from the trace projection instead of remaining inspectable diagnostics.
307. W-307 trace venture identity trusted the ledger filename rather than the signed genesis `venture_id`.
308. W-308 an unreadable venture file could crash the read-only trace scan rather than becoming a bounded diagnostic.
309. W-309 `decision_trace._events()` could leak permissively parsed malformed rows to trace reconstruction.
310. W-310 explicit kernel approval links could join to pseudo-proposal roots whose ledger history failed canonical validation.

### A31. Capability map — trusted ledgers before capability measurement (7)

Source: PLAN_STATUS "architecture hardening tranche 31" (2026-11-30), current capability-map work package. `[MEASURED]` capability/status/ownership regression selection + committed-ledger replay.

311. W-311 `capability_map` parsed venture JSONL through a private permissive reader and silently skipped malformed lines.
312. W-312 malformed, chain-broken or lifecycle-invalid rows could become attributable real/draft capability evidence and lift evidence levels.
313. W-313 hash-valid but lifecycle-invalid ledgers could contribute capability evidence because no canonical semantic validation ran.
314. W-314 ledgers without a recognizable venture genesis could still be keyed by filename and interpreted as venture history.
315. W-315 capability-map venture identity and synthetic/demo exclusions trusted the ledger filename rather than the signed genesis `venture_id`.
316. W-316 damaged ledgers had no `ledgers_seen`/`ledgers_scanned`/`untrusted_ledgers` coverage diagnostics, hiding failed inputs.
317. W-317 an unreadable venture file could crash the read-only capability scan instead of becoming a bounded diagnostic.

### A32. Metric close — trusted ledgers before metric computation or append (7)

Source: PLAN_STATUS "architecture hardening tranche 32" (2026-11-30), current metric-close work package. `[MEASURED]` metric/status/rehearsal regression selection + committed-ledger dry-run.

318. W-318 `venture_metric_close` used a private raw JSONL parser instead of the canonical venture-ledger reader.
319. W-319 malformed ledger rows could crash dry-run or close paths before producing a bounded trust diagnostic.
320. W-320 lifecycle-invalid ledgers could crash through unhandled `VentureWorkspace` construction.
321. W-321 the requested venture identity was checked only indirectly by reopening a writer, so signed genesis identity was not a first-class dry-run gate.
322. W-322 dry-run unnecessarily constructed a mutating `VentureWorkspace` handle even though it never writes.
323. W-323 metric computation and close used separately loaded ledger snapshots, allowing divergence between verification and append.
324. W-324 untrusted ledgers produced crashes or generic errors rather than `chain_ok`, `semantic_ok` and `verification_error` diagnostics.

### A33. Queue approval — trace ids require trusted venture ledgers (6)

Source: PLAN_STATUS "architecture hardening tranche 33" (2026-11-30), current queue-approval work package. `[MEASURED]` tenant/approval/trace/status regression selection + committed-ledger replay.

325. W-325 `queue_approval` validated `--trace-id` through a private permissive JSONL scan that silently skipped malformed rows.
326. W-326 a proposal id in the valid prefix of a corrupted ledger could prove a trace link after the chain broke.
327. W-327 a hash-valid but lifecycle-invalid ledger could prove a trace link.
328. W-328 the requested venture was selected by filename rather than matched to the signed genesis `venture_id`.
329. W-329 malformed, unreadable or identity-mismatched ledgers could not be distinguished from a genuinely missing proposal id before queueing.
330. W-330 invalid venture history could create a trace-linked approval item, undermining the explicit link expected by `decision-trace-v1`.

### A34. Maps-coding import — trusted ledger before existing-key deduplication (9)

Source: PLAN_STATUS "architecture hardening tranche 34" (2026-11-30), current import-maps-coding work package. `[MEASURED]` focused importer/metric-close/rehearsal selection + committed-ledger dry-run replay.

331. W-331 `import_maps_coding` collected existing `business_key` values through a private permissive `json.loads(line)` scan that crashed on malformed ledger tails.
332. W-332 untrusted or chain-broken ledgers could supply `business_key` rows that caused false idempotent skips, silently suppressing rows that should have imported.
333. W-333 the existing-key scan trusted filename identity; a `<venture>.jsonl` whose signed genesis named a different venture was read as the requested venture's history.
334. W-334 `VentureWorkspace` was constructed for real imports without prior canonical validation, so an untrusted ledger produced an unhandled exception rather than a bounded diagnostic; dry-run never validated the ledger at all.
335. W-335 a malformed or non-list coding sheet crashed the importer instead of returning a bounded `coding sheet` error.
336. W-336 non-dict sheet rows crashed row handling (`_is_placeholder`/`row.get`).
337. W-337 empty business names were hashed into a `business_key` and imported, and non-string `profile_url` values were accepted into canonical evidence fields.
338. W-338 `imported` was incremented before the evidence append succeeded, so a mid-import failure misreported import counts.
339. W-339 the import writer reopened the ledger after verification without checking the snapshot, allowing a verify-import race to append against changed history.

### A35. Sleep cycle — trusted ledger before workspace stages (7)

Source: PLAN_STATUS "architecture hardening tranche 35" (2026-11-30), current sleep-cycle work package. `[MEASURED]` focused sleep/belief/self-development selection + committed-ledger cycle replay.

340. W-340 `sleep_cycle.run()` read the first ledger line through raw `json.loads` to obtain `venture_id`, crashing on malformed or non-object genesis rows before canonical validation ran.
341. W-341 a missing `--jsonl` file crashed with `FileNotFoundError` instead of producing a bounded untrusted-ledger report.
342. W-342 an empty ledger file crashed with `JSONDecodeError` on the empty first line.
343. W-343 unhandled `VentureWorkspace` validation errors killed the entire read-only cycle, losing every stage's diagnostics on any corrupted ledger.
344. W-344 `import_venture_workspace` raising inside `stage_reconcile` prevented `reconcile()`'s bounded check report from ever running — the post-import check that exists precisely to report invalid chains was unreachable on the failure it detects.
345. W-345 the cycle's ledger trust state was invisible: the report carried no chain/semantic/verification diagnostic, so a corrupted ledger surfaced only as a traceback rather than an operator-review flag.
346. W-346 a `--venture` name that mismatched the signed genesis raised inside the import stage rather than surfacing as a bounded `import` error in the reconcile stage.

### A36. Self-development milestones — trusted ledgers before milestone counts (7)

Source: PLAN_STATUS "architecture hardening tranche 36" (2026-11-30), current self-development work package. `[MEASURED]` focused self-development/status/corpus selection + committed-ledger milestone replay.

347. W-347 `_milestone_facts` parsed venture JSONL through a private permissive `json.loads` reader instead of the canonical ledger boundary.
348. W-348 malformed ledgers were silently dropped (`except (OSError, ValueError): continue`) — indistinguishable from an absent ledger, with no diagnostic.
349. W-349 chain-broken or lifecycle-invalid ledgers could still contribute `customer_conversation`, `payment`, `delivery` and `decision_records` counts.
350. W-350 every `*.jsonl` file was treated as venture evidence by filename without checking the signed genesis `venture_id` — a renamed or foreign ledger counted toward business milestones.
351. W-351 demo/synthetic ventures counted toward business milestones even though `_venture_rows` and the corpus exclude them — inconsistent with the scan's declared "simulated/demo records excluded" basis.
352. W-352 a non-dict `fields` payload made `fields.get` raise `AttributeError`, crashing the entire milestone scan — and the broad `except (OSError, ValueError)` did not cover it.
353. W-353 a non-dict field cell (e.g. a bare `reply_class` string) hit `(cell or {}).get("value")` and crashed the scan the same way.

### A37. Operator workspace scripts — trusted ledgers before drafts, reviews and reopens (9)

Source: PLAN_STATUS "architecture hardening tranche 37" (2026-11-30), current workspace-scripts work package. `[MEASURED]` focused scripts/outcome/sleep selection + committed-ledger CLI replay.

354. W-354 `draft_factory._load()` parsed the venture ledger through raw `json.loads(line)`, crashing on malformed tails before canonical validation ran.
355. W-355 draft evidence rows came from that unvalidated scan, so chain-broken or lifecycle-invalid ledgers could supply the `evidence` claims cited inside generated drafts.
356. W-356 `--venture` identity was checked only implicitly by writer construction — the evidence scan trusted the filename, and a mismatch surfaced as a crash rather than a bounded identity diagnostic.
357. W-357 unhandled `VentureWorkspace` validation errors turned every corrupted ledger into a traceback instead of a bounded nonzero-exit diagnostic.
358. W-358 the artifact writer reopened the ledger without checking the snapshot, allowing a verify-vs-write race before `draft_artifact` appends.
359. W-359 `outcome_loop.load_workspace()` read the first ledger line through raw `json.loads`, crashing on malformed, empty or non-object genesis rows.
360. W-360 an untrusted `--jsonl` killed the whole outcome-loop run — including the `--apply` reopen path — with a traceback instead of a bounded `operator_review` report.
361. W-361 `review_workspace` read the first ledger line through raw `json.loads` for the venture id, crashing on malformed or genesis-less files.
362. W-362 `review_workspace` and `outcome_loop` carried no ledger trust surface — a corrupted ledger was indistinguishable from a missing one except by traceback type.

### A38. Venture id path validation — `--venture` cannot escape the ledger dir (9)

Source: PLAN_STATUS "architecture hardening tranche 38" (2026-11-30), current venture-id validation work package. `[MEASURED]` focused importer/scripts/metric/tenant selection + adjacent ingest/sync/horizon selection + CLI traversal probes.

363. W-363 `--venture` was interpolated into ledger paths without `VID_RE` validation across ten CLI sites, so `--venture ../x` escaped the ventures directory.
364. W-364 `import_maps_coding.import_sheet` accepted arbitrary venture ids — a traversal-capable read/write of `<dir>/../x.jsonl`, reachable by API callers as well as the CLI.
365. W-365 `draft_factory` built the ledger path and the `../x-name-v1.md` draft filenames from unvalidated `--venture` — traversal reads plus draft writes outside the ledger dir.
366. W-366 `venture_metric_close` built the ledger path unvalidated — a signed-genesis id matching `../x` could pass identity and append outcomes outside `data/ventures`.
367. W-367 `queue_approval._trace_id_status` built the trace-link path unvalidated — traversal reads could be used to "prove" proposal roots outside the ventures dir.
368. W-368 `approval_exec` built the send-sync ledger path unvalidated — traversal reads plus `sync_send_evidence` appends outside the ledger dir.
369. W-369 `ingest_replies`, `ingest_validation_replies`, `venture_cycle` and `research_adapter` opened `VentureWorkspace` on unvalidated-venture paths; `ingest_validation_replies` also `shutil.copyfile`d the traversed source into its dry-run preview.
370. W-370 `sync_inbound` built both the ledger path and `imap-state-{venture}.json` from an unvalidated venture id — traversal reads and state writes outside `data/private`.
371. W-371 `long_horizon_agent` built the private journal path from unvalidated `--venture` — journal writes could land outside `data/private/long_horizon`.

### A39. Eval-track run id path validation (1)

Source: PLAN_STATUS "architecture hardening tranche 38a" (2026-11-30). `[MEASURED]` focused `tests/test_eval_track.py` run + live `--run ../escape` probe.

372. W-372 `eval_track.cmd_report` interpolated `--run` into `RUNS_DIR/{run}.json` unvalidated — `--run ../../x` read arbitrary `.json` files outside the runs directory.

### A40. Venture-id validation inside ops constructors (7)

Source: PLAN_STATUS "architecture hardening tranche 39" (2026-12-01). `[MEASURED]` focused six-suite selection + adjacent consumer selection + four CLI probes.

373. W-373 `ops/learning_readiness.scan` built `{venture}-metrics.json` and `{venture}.jsonl` from an unvalidated id — `--venture ../x` read outside `ventures_dir` (CLI, `founder_tick`, `weekly_report`, `program_status` reachable).
374. W-374 `ops/venture_viability.evaluate` interpolated `venture` into the ledger path unvalidated — traversal read reachable via `program_status` and any API caller.
375. W-375 `ops/venture_viability.trend` did the same before stage-history reconstruction.
376. W-376 `ops/waitlist` `_store`/`_seen`/`_note_seen` interpolated `ctx["venture"]` into private-store paths — a write-capable traversal (`{venture}.jsonl`, `{venture}-seen.json`) at the ops boundary.
377. W-377 `founder_tick --venture` invalid id died on an unhandled `ValueError` traceback in `load_venture`; the `-metrics.json` path was gated only transitively.
378. W-378 `weekly_report --venture` same — and the `-weekly-{week}.md` write path was gated only transitively by `build()`'s `load_venture`.
379. W-379 `program_status --venture` invalid id died on the `ValueError` traceback through `_gate_b`; `_canonical_ownership`'s direct `{venture}.jsonl` build, `{venture}-metrics.json`, `_lr_scan` and `_viability` all sat below it.

### A41. Venture-id + ISO-date validation on remaining CLIs (5)

Source: PLAN_STATUS "architecture hardening tranche 41" (2026-12-01). `[MEASURED]` focused three-suite selection + three CLI probes.

380. W-380 `decision_spine --venture` died inside `load_venture` on invalid ids instead of a bounded argparse rejection.
381. W-381 `validation_sprint --venture` same unhandled `ValueError` traceback path.
382. W-382 `decision_spine --today` reached `date.fromisoformat` inside `ops.decision_spine` — malformed dates crashed the CLI.
383. W-383 `validation_sprint --today` same crash through `ops.validation_sprint._today`.
384. W-384 `sleep_cycle --as-of` reached `datetime.fromisoformat`/`date.fromisoformat` inside `run()` — malformed dates crashed before the report.

### A42. Inbound private-store venture validation (4)

Source: PLAN_STATUS "architecture hardening tranche 42" (2026-12-01). `[MEASURED]` focused inbound/sync suites + adjacent ingest/contact selection.

385. W-385 `ops/inbound._store` joined `ctx["venture"]` into `private_dir/sub/venture` with `os.makedirs` before every write — traversal writes of raw inbound bytes outside the private structure.
386. W-386 `inbound.process` stored the raw `.eml` via `_store` before any venture check — traversal write at message ingest.
387. W-387 `poll_dropdir` joined `inbox/{venture}` and created `inbox-processed/{venture}` — traversal read and directory-creation write.
388. W-388 `poll_imap` could reach `_store` in its quarantine path with an unvalidated venture.
389. W-389 `test_perturbed_registry_and_delayed_reopen` hardcoded outcome `observed_at/known_at` (`2024-02-01`/`2024-02-02`) that predated the runtime-dated proposal — a chronology the hardened `record_outcomes` correctly rejects, so the test could only pass under the pre-hardening semantics it was meant to outlive.
390. W-390 `VentureWorkspace._append` wrote hash-chained ledger lines with no `flush`/`fsync` — a crash or power loss could silently drop or truncate the last committed event.
391. W-391 ledger creation appends had no parent-directory fsync — a new ledger's directory entry could be lost on power failure.
392. W-392 `waitlist._store` appended consented-signup records with no fsync; `_note_seen`'s tmp+replace fsynced neither the tmp file nor the replaced dir entry.
393. W-393 `inbound._store` wrote raw inbound bytes — the only copy outside the transport — with no file fsync and no dir-entry sync for the new file.
394. W-394 `ops/recovery` fsynced backup/restore payloads but not their directory entries, and `_copy_exact`-restored store members were never fsynced.


### A43. UCR outcome-learning and store freshness boundary (12)

Source: PLAN_STATUS "architecture hardening tranche 45" (2026-12-01). `[MEASURED]` frozen UCR lifecycle/evidence-adjustment/outcome-to-decision suites plus focused runtime/store regression suites.

395. W-395 UCR stage exceptions could terminate a lifecycle without durable failed-stage receipts and explicit downstream skipped receipts.
396. W-396 replay validation had no explicit terminal-failure semantics, leaving recovered failure chains ambiguous against all-completed replay assumptions.
397. W-397 decision-time candidate selection had no validated outcome-history input even when attributed outcomes existed in the ledger.
398. W-398 simulated or unconfirmed result records were not structurally separated from operator-confirmed validated outcomes before decision adjustment.
399. W-399 attributed result records had no append-only operator-confirmation mechanism that preserved the original evidence basis.
400. W-400 ledger reload admitted no valid `operator_input` outcome-confirmation path, so a correctly appended confirmation could not survive reload.
401. W-401 confirmation linkage lacked semantic validation of the referenced result, proposal/metric/value equality, chronology and duplicate confirmations.
402. W-402 `VentureWorkspace` append did not detect external ledger modification after the workspace was opened.
403. W-403 JSON registry stores could replace newer on-disk state from stale snapshots, silently losing another writer's update.
404. W-404 provider send-guard daily counters could overwrite a newer counter file from a stale snapshot.
405. W-405 inbound IMAP watermark state could overwrite a newer watermark from a stale snapshot.
406. W-406 evidence conflicts were not explicitly validated and surfaced in UCR grounding output for operator resolution.

### A44. Business-state source reconciliation boundary (6)

Source: PLAN_STATUS "Business-state source-reader qualification/integration review" (2026-12-01). `[MEASURED]` business-state contract + integration selection and focused ownership/program regression.

407. W-407 `BusinessStateService` accepted a missing source-state reader as though every cited source were active at its recorded hash, making unverifiable provenance indistinguishable from live source-backed state.
408. W-408 new business-state versions did not reject a source whose tip had advanced after the fingerprint was captured, allowing stale source content to authorize a new assertion.
409. W-409 current-read reconciliation checked only variable and entity provenance, so corrected assumptions, constraints, belief evidence, explicit evidence refs and source-manifest rows could remain silently fresh.
410. W-410 no explicit physical resolver existed for real kernel-SQLite or venture-JSONL source records; integration status could not distinguish active, corrected, superseded, missing, ambiguous or cross-venture records.
411. W-411 corrupted or semantically invalid venture-JSONL could be treated as usable provenance instead of causing an explicit fail-closed read.
412. W-412 malformed source-reader results that omitted `status` or `tip` could be interpreted as active evidence instead of failing closed.

413. W-413 `venture_decision_report` interpolated `--venture` into the ledger read path and the `-decision-report.md` write path with no VID validation — traversal read and write outside `data/ventures`.
414. W-414 `go_live_preflight --venture` died on an unhandled `ValueError` traceback inside `load_venture` on invalid ids.
415. W-415 `build_landing --venture` same bounded-traceback class; the positioning path was constructed before `load_venture` gated.
416. W-416 `env/edgar._get` buffered an unbounded SEC response body into memory — a hostile or pathological endpoint could exhaust local memory.
417. W-417 `aean/escalation.HTTPEndpointAdapter` buffered an unbounded operator-endpoint response — same remote-controlled memory-exhaustion seam.
418. W-418 `aean/weights.ExternalK3Provider` buffered an unbounded K3-endpoint response — same class.
419. W-419 `send_guard.compose` splatted caller `vars` into `str.format` alongside `greeting`/`sender` — colliding or non-identifier keys raised uncaught `TypeError`.
420. W-420 `contacts.add` stored whitespace-only names verbatim; `compose` then crashed with `IndexError` on `name.split()[0]` — uncaught by `queue_approval`.
421. W-421 `contacts.import_csv` let `csv.Error` (field over the 128KB limit) and `UnicodeDecodeError` escape as foreign tracebacks past its per-row handler, killing the import with no line context.
422. W-422 `waitlist.import_csv` same unbounded-parse class — a malformed submission CSV aborted iteration with `csv.Error`/`UnicodeDecodeError` after partial ingest.
423. W-423 `waitlist.ingest` called `.strip()` on `sub['email']` unguarded — Netlify `data` values can be lists/dicts/ints, so a remote-controlled submission crashed the poll with `AttributeError`.
424. W-424 `contacts.add` called `name.strip()` unguarded — a non-string name from remote form data raised `AttributeError` on the ingest path.
425. W-425 `waitlist.ingest` called `fields.get()` on `sub['fields']` unguarded — a non-dict truthy value raised `AttributeError`.
426. W-426 `netlify_api._request` caught only `ValueError` on `r.json()` — a deeply-nested remote body escaped as `RecursionError`.

### A45. Tenant selection-closeout reads (2)

Source: PLAN_STATUS "architecture hardening tranche 53" (2026-12-07). `[MEASURED]` tenant-closeout plus existing closeout/data-access regression selection and live surface inventory.

427. W-427 `selection_closeout.followups_due` returned reviewed customer pilot cases and due follow-up metadata after only a `venture_id` filter, without checking the caller's organization membership or `data:selection:read` policy.
428. W-428 `selection_closeout.closeout_report` returned customer case, review and realized-outcome fields through the same unguarded tenant-bearing read path.

### A46. Tenant customer-session read/deletion (2)

Source: PLAN_STATUS "architecture hardening tranche 54" (2026-12-07). `[MEASURED]` tenant-session plus customer/commercial/field-trial/data-access regression selection and live surface inventory.

429. W-429 `customer.session_summary` returned interview session metadata and stored answer content after resolving `session_id` only; a tenant-owned venture's customer record did not check principal membership or `data:contact:read` before disclosure.
430. W-430 `customer.delete_session` performed logical deletion of interview answers, derived memories, field-trial records and commercial records for any caller who knew `session_id`; it did not verify the session's owning organization or require a higher-privilege `customer:session:delete` action.

### A47. Tenant outcome claim/consent lifecycle (2)

Source: PLAN_STATUS "architecture hardening tranche 55" (2026-12-07). `[MEASURED]` tenant-outcome plus existing outcome/selection/entitlement/research regression selection and live surface inventory.

431. W-431 `OutcomeOrderService.record_claim` wrote an evidence claim and could pause or dispute dependent orders after reading a committed report, but never required a tenant write action for the mutation itself.
432. W-432 `OutcomeOrderService.withdraw_consent` allowed the unauthenticated literal `operator` actor to cancel or dispute an order when a matching consent reference was supplied; tenant-owned ventures had no same-organization action check for non-customer withdrawal.

### A48. Tenant autonomy grant/revocation authority (2)

Source: PLAN_STATUS "architecture hardening tranche 56" (2026-12-07). `[MEASURED]` tenant-autonomy plus autonomy/viability/tenant-control regression selection and live surface inventory.

433. W-433 `AutonomyPolicy.grant` accepted only the literal actor string `operator`; on a tenant-owned venture it did not resolve organization ownership, membership, or a dedicated autonomy action before creating an authority envelope.
434. W-434 `AutonomyPolicy.revoke` trusted the same literal actor string and did not resolve the stored grant's owning venture before revocation, allowing no same-organization owner-level check on tenant-managed records.

### A49. Tenant kernel-permission grant/revocation (2)

Source: PLAN_STATUS "architecture hardening tranche 57" (2026-12-07). `[MEASURED]` tenant-permission plus tenant/approval/operator regression selection and live surface inventory.

435. W-435 `Operator.grant` accepted only the literal `granted_by='operator'`; on a tenant-owned venture it did not check organization membership or a dedicated permission-management action before inserting or replacing an authority row.
436. W-436 `Operator.revoke` accepted only the literal `by='operator'`; it deleted permission rows without resolving the target venture's owning organization or requiring a same-tenant permission-management action.

### A50. Tenant operator-time evidence feed (2)

Source: PLAN_STATUS "architecture hardening tranche 58" (2026-12-07). `[MEASURED]` tenant-operator-time plus existing operator-time/weekly-report/tenant-access regression selection and live surface inventory.

437. W-437 `operator_time.record` accepted any `recorded_by` string for any numeric `venture_id`; on tenant-owned ventures it did not verify membership or an explicit economic-write action before appending self-reported minute evidence, and it allowed unattributed cross-tenant rows.
438. W-438 `operator_time.totals` exposed a specific venture's minute totals, or every venture's minutes when `venture_id` was omitted, without checking the principal's organization membership or `data:economic:read` policy.

### A51. Tenant queued model-job boundary (3)

Source: PLAN_STATUS "architecture hardening tranche 59" (2026-12-07). `[MEASURED]` tenant-brain-job plus release/brain/economic/data-access regression selection and live surface inventory.

439. W-439 `brain_jobs.enqueue` accepted any caller string and any numeric `venture_id`; on tenant-owned ventures it did not verify membership or an explicit queue-write action before storing a prompt for later model execution.
440. W-440 `brain_jobs.run_pending` drained every queued job globally; a worker with kernel access could execute one tenant's prompt while operating under another tenant's context or no tenant scope at all.
441. W-441 `brain_jobs.get` returned stored prompt and result metadata for any caller who knew the job id, without checking the job's owning organization or `data:model_job:read` policy.

### A52. Tenant ownership-control plane (3)

Source: PLAN_STATUS "architecture hardening tranche 60" (2026-12-07). `[MEASURED]` tenant-ownership plus all tenant regression selections and live surface inventory.

442. W-442 `TenantAccess.bind_venture` accepted only the literal `by='operator'` — the unauthenticated local actor string could attach any active venture to any organization, the very row that decides every other tenant guard.
443. W-443 `TenantAccess.release_venture` trusted the same literal actor; any caller releasing ownership dropped every venture-scoped guard to the legacy unowned fallback.
444. W-444 `TenantAccess.organization_view` checked only raw membership — no `data:organization:read` policy, no access audit event — and the membership check bypassed the shared tenant-access decision path (policy-aware reasons, denied-event metadata).

### A53. Kernel task plane (2)

Source: PLAN_STATUS "architecture hardening tranche 61" (2026-12-07). `[MEASURED]` tenant-kernel-task plus all tenant regression selections and live surface inventory.

445. W-445 `Operator.spawn_task` accepted no actor at all — any code path could attribute a task to any tenant-owned venture, while cross-venture `depends_on`/`parent_id` checks only validated task rows, never the writer's organization or `task:spawn` policy.
446. W-446 `Operator.task_table` returned the full cross-tenant task table to any caller (`venture_id=None`) and any single venture's tasks without `data:task:read` — exposing foreign organizations' task kinds, budgets, spend and assignees.

### A54. Autonomy telemetry reads (2)

Source: PLAN_STATUS "architecture hardening tranche 62" (2026-12-07). `[MEASURED]` tenant-autonomy plus all tenant regression selections and live surface inventory.

447. W-447 `AutonomyPolicy.promotion_review` returned a venture's autonomy grant levels, completed-receipt counts and level recommendations to any caller — control-plane telemetry with no `data:autonomy:read` check.
448. W-448 `AutonomyPolicy.self_funding_status` returned a venture's recorded revenue, cost and net position to any caller with no `data:economic:read` check.

### A55. Kernel process telemetry and receipt reconciliation (2)

Source: PLAN_STATUS "architecture hardening tranche 63" (2026-12-07). `[MEASURED]` tenant-kernel-task plus all tenant regression selections and live surface inventory.

449. W-449 `Operator.score_episode` exposed per-venture process metrics to any caller with no `data:process:read` check — and counted `tool_called`/denial event kinds from the global audit log, folding every tenant's events into one venture's metrics.
450. W-450 `Operator.reconcile_tool_receipt` trusted the literal `by='operator'` string — any caller could post actual costs to a tenant-owned venture's failed or interrupted receipts and adjust task budget accounting.

### A56. Agent-loop prediction and memory plane (4)

Source: PLAN_STATUS "architecture hardening tranche 64" (2026-12-07). `[MEASURED]` tenant-agent-loop plus all tenant regression selections and live surface inventory.

451. W-451 `AgentLoop.predict` inserted venture-owned prediction rows for any caller — no principal, no `loop:predict` policy — so a foreign principal could write forecast records into another organization's calibration data.
452. W-452 `AgentLoop.observe_result` resolved predictions and fed errors into self-model calibration without checking the caller's organization or `loop:observe` policy.
453. W-453 `AgentLoop.self_model` returned per-domain calibration telemetry for any venture with no `data:process:read` check.
454. W-454 `AgentLoop.memory` aggregated the venture's episodic events, semantic pool and procedural patterns with no `data:research:read` check — a single call exported the venture's memory surface.

### A57. Goal-contract plane (3)

Source: PLAN_STATUS "architecture hardening tranche 65" (2026-12-07). `[MEASURED]` tenant-goal plus all tenant regression selections and live surface inventory.

455. W-455 `GoalEngine.lock_contract` froze an immutable execution contract against any existing `venture_id` with no actor or `goal:contract` policy — a foreign principal could bind contract rows to another organization's venture.
456. W-456 `GoalEngine.review_contract` trusted the literal `by='operator'` string, so any caller could record a review onto a tenant-owned venture's frozen contract.
457. W-457 `GoalEngine.require_execution` returned the frozen contract payload (guardrails, budget, deadlines) to any caller with no `data:goal:read` check.

### A58. Release-control plane (3)

Source: PLAN_STATUS "architecture hardening tranche 66" (2026-12-07). `[MEASURED]` tenant-self-improve plus all tenant regression selections and live surface inventory.

458. W-458 `SelfImproveLoop.freeze_release` froze an immutable release-evaluation contract under any venture scope with no actor or `release:freeze` policy — a foreign principal could pin baseline/candidate versions and case sets into another organization's release ledger.
459. W-459 `SelfImproveLoop.review_release` trusted the literal `by='operator'` string, so any caller could record a held-out review onto a tenant-owned venture's frozen release.
460. W-460 `SelfImproveLoop.rehearse_rollback` mutated `rollback_tested` on a venture-scoped release row with no principal or `release:rehearse` check.

### A59. Filesystem sensing plane (3)

Source: PLAN_STATUS "architecture hardening tranche 67" (2026-12-07). `[MEASURED]` tenant-sensing plus all tenant regression selections and live surface inventory.

461. W-461 `Sensor._signal` inserted venture-attributed signal rows with no actor or `sense:emit` policy — a foreign principal could write filesystem-diff signals into another organization's signal feed.
462. W-462 `Sensor.pending` returned a venture's pending signal list with no `data:signal:read` check.
463. W-463 `Sensor.resolve_signal` transitioned signal status (triaged/noise/promoted) with no principal or `sense:resolve` check.

### A60. Research observation plane (5)

Source: PLAN_STATUS "architecture hardening tranche 68" (2026-12-07). `[MEASURED]` tenant-observer plus all tenant regression selections and live surface inventory.

464. W-464 `ResearchObserver.create` inserted venture-scoped research targets with no `research:write` check — a foreign principal could bind observation targets to another organization's contract.
465. W-465 `ResearchObserver.record_claim` wrote design-claim rows against a venture's research target with no actor or policy check.
466. W-466 `ResearchObserver.invert_weakness` wrote weakness-inversion proposals against a venture's research target with no actor or policy check.
467. W-467 `ResearchObserver.dossier` returned the full evidence dossier (sources, claims, inversions, design map) with no `data:research:read` check.
468. W-468 `ResearchEngine.confidence_profile` returned hypothesis evidence-tier/attack profiles with no `data:research:read` check.

### A61. Web-research plane (2)

Source: PLAN_STATUS "architecture hardening tranche 69" (2026-12-07). `[MEASURED]` tenant-observer plus all tenant regression selections and live surface inventory.

469. W-469 `web_brief` returned a venture's full web-source cards (URLs, excerpts, provenance, origins) with no `data:research:read` check.
470. W-470 `record_source_origin` wrote reviewed source-attribution rows with no `research:write` check — only a local reviewer-role attestation.

### A62. AgentOS monitor plane (2)

Source: PLAN_STATUS "architecture hardening tranche 70" (2026-12-07). `[MEASURED]` tenant-agentos plus the operator regression selection and live surface inventory.

471. W-471 `AgentOS.monitor_tick` returned a venture's stalled tasks, budget saturation and watcher alerts with no principal or `data:process:read` check.
472. W-472 `AgentOS._snapshot` returned a venture's resumable run state (tasks, open reports, spend) with no `data:process:read` check.

### A63. Self-improvement intake plane (2)

Source: PLAN_STATUS "architecture hardening tranche 71" (2026-12-07). `[MEASURED]` tenant-self-improve plus all tenant regression selections and live surface inventory.

473. W-473 `SelfImproveLoop.record_capability` wrote capability/gap rows on a bound venture with no actor or `improve:sense` policy — reachable through `file_intake` and the research-system path.
474. W-474 `SelfImproveLoop.propose` queued improvement candidates on a bound venture with no actor or `improve:propose` policy.

### A64. Inventory guard recognition (1)

Source: PLAN_STATUS "architecture hardening tranche 72" (2026-12-07). `[MEASURED]` live surface inventory plus tenant regression selection.

475. W-475 The static inventory undercounted guarded surfaces: `Approvals._read_scope`, `TenantAccess._authorize_org` and `BusinessStateService._authorize_operator` are real authorization paths (they call `require_tenant_read`/`tenant_readable_ventures`/`require_tenant_access`/`require`) but were not recognized guard names, so 13 genuinely guarded surfaces were misreported as unmigrated.

### A65. Direct LLM call attribution (1)

Source: PLAN_STATUS "architecture hardening tranche 73" (2026-12-07). `[MEASURED]` tenant-brain-jobs plus the operator regression selection and live surface inventory.

476. W-476 `BrainClient.complete` wrote `llm_calls` telemetry (purpose, cost, token counts) attributed to any `venture_id` — or unattributed — with no actor or `brain:call` policy; a foreign principal could write cost telemetry into another organization's ledger before the model call even ran.

### A66. Controls venture-label plane (3)

Source: PLAN_STATUS "architecture hardening tranche 74" (2026-12-07). `[MEASURED]` tenant-controls plus the caller regression selection and live surface inventory.

477. W-477 `Controls.monitor` wrote failure-monitor rows and could auto-pause a venture identified by name label with no actor or `controls:monitor` policy.
478. W-478 `Controls.is_paused` read a venture's pause state by name label with no `data:control:read` check.
479. W-479 `Controls.customer_event` wrote support/refund/injection-attempt records against a venture name label with no actor or `controls:event` policy.

### A67. Cognitive-runtime cycle plane (1)

Source: PLAN_STATUS "architecture hardening tranche 75" (2026-12-07). `[MEASURED]` tenant-cognitive-runtime plus the caller regression selection and live surface inventory.

480. W-480 `UnifiedCognitiveRuntime.run` wrote `ucr_runs`/`ucr_receipts` rows, replayed stored cycle state and executed every stage (predict, understand, ground, execute, learn, improve) on a bound venture with no actor or `cognitive:run` policy; its internal `AgentLoop`/`ResearchEngine`/`SelfImproveLoop`/`spawn_task`/report calls all ran principal-less.

### A68. Venture founder-workspace plane (4)

Source: PLAN_STATUS "architecture hardening tranche 76" (2026-12-07). `[MEASURED]` tenant-venture plus the caller regression selection and live surface inventory.

481. W-481 `Venture.add_contact`/`add_offer`/`open_experiment`/`add_opportunity`/`corroborate_opportunity`/`record_pattern` wrote contact, offer, experiment, opportunity and pattern rows on a bound venture with no actor or action policy.
482. W-482 `Venture.balance`, `board` and `escalation_queue` returned a bound venture's cash balance, full workspace state and escalation list to any caller with no `data:venture:read` check.
483. W-483 `Venture.cash`, `record_outcome`, `lock_experiment`, `amend_experiment` and `escalate` accepted free-text actor fields (`by`, `raised_by`) that were never verified against the owning organization — a member could attribute writes to a foreign or nonexistent actor.
484. W-484 `Venture.drain_escalations` queued escalations under denied agents' names with no gate of its own, and `tenant_access_denied` events were absent from the drain kinds, so tenant authorization failures never reached the operator escalation queue.

### A69. Commercial-evidence plane (3)

Source: PLAN_STATUS "architecture hardening tranche 77" (2026-12-07). `[MEASURED]` tenant-commercial plus the caller regression selection and live surface inventory.

485. W-485 `CommercialCycle.create_case`/`draft_offer`/`approve_offer`/`record`/`review`/`close` wrote commercial cases, offers, payment/delivery/support events, source reviews and lessons on a bound venture with no actor or action policy — `record` and `review` also accepted free-text `author`/`reviewer` attribution that was never tenant-verified.
486. W-486 `CommercialCycle.report` and `capability_report` returned the full reviewed evidence ledger (offers, payments, deliveries, support, effort) of a bound venture to any caller with no `data:commercial:read` check.
487. W-487 `assert_commercial_offer_ready` re-checked the per-offer `manual_offer:{id}` approval under the literal actor `'operator'`, which is never a tenant member — any bound-venture manual-offer path (including the kernel task executor) failed closed regardless of the executing principal's authorization.

### A70. Executive cognition plane (2)

Source: PLAN_STATUS "architecture hardening tranche 78" (2026-12-07). `[MEASURED]` tenant-executive plus the caller regression selection and live surface inventory.

488. W-488 `ExecutiveCore.compile_goal`, `record_belief` and `tick` wrote objectives/belief-ledger rows and ran the decide/adversarial cognition cycle on a bound venture with no actor or `exec:*` policy; `tick` also built its `AgentLoop` and `CommercialCycle` principal-less.
489. W-489 `ExecutiveCore.goal` and `stale_beliefs` returned a bound venture's objective payloads and open belief ledger to any caller with no `data:goal:read`/`data:exec:read` check.

### A71. Entrepreneur assessment plane (2)

Source: PLAN_STATUS "architecture hardening tranche 79" (2026-12-07). `[MEASURED]` tenant-entrepreneur plus the caller regression selection and live surface inventory.

490. W-490 `EntrepreneurEngine.record_pain`/`score_opportunity`/`unit_economics`/`cashflow_survival` wrote pain records, opportunity scores, unit-economics rows and cashflow simulations against a resolvable venture label with no actor or `entrepreneur:*` policy.
491. W-491 `EntrepreneurEngine.pain_gate`/`burn_check`/`assess_business`/`tick`/`commercial_cycle` returned a bound venture's pain gate, spend-vs-capital burn check, full business assessment and commercial-cycle handle to any caller with no `data:venture:read` check; `commercial_cycle` also built its `CommercialCycle` principal-less and `run_interview` called Controls is_paused/customer_event principal-less.

### A72. Sleep-cycle read/consolidation plane (2)

Source: PLAN_STATUS "architecture hardening tranche 80" (2026-12-07). `[MEASURED]` tenant-sleep-cycle plus the caller regression selection and live surface inventory.

492. W-492 `stage_attribute` and `stage_rebuild` returned a bound venture's report aggregates and time-safe dataset rows to any caller with no `data:research:read` check.
493. W-493 `stage_consolidate` had no principal path — the CLI offered no `--principal` and the stage built its `MemorySystem` unattributed, so consolidation on a tenant-owned venture could only fail closed inside the memory layer rather than run as an authorized operator action; the stage now requires `research:write` and threads the principal into `MemorySystem`.

### A73. FieldTrial manual-trial plane (3)

Source: PLAN_STATUS "architecture hardening tranche 81" (2026-12-07). `[MEASURED]` tenant-field-trial plus the caller regression selection and live surface inventory.

494. W-494 `FieldTrial.create`/`consent`/`constraints`/`record`/`freeze`/`recommend`/`start`/`stop`/`review`/`sampling`/`followup`/`close` ran trial writes on a bound venture with no tenant action policy — the only checks were the `_isolate` single-venture invariant and a `manual_trial:{id}` kernel grant evaluated under the literal `'operator'`, which is never a tenant member; baseline-phase `record` had no authorization check at all.
495. W-495 `FieldTrial.evidence`/`report` returned a bound venture's frozen evidence snapshot and outcome aggregates to any caller with no `data:field_trial:read` check.
496. W-496 `authorize_manual_trial` → `assert_manual_trial_ready` re-checked `manual_trial:{id}` under the literal `'operator'` — a latent fail-closed path on owned ventures (same class as the commercial `manual_offer` defect); both layers now thread the executing agent/principal.

### A74. Hive coordination plane (3)

Source: PLAN_STATUS "architecture hardening tranche 82" (2026-12-07). `[MEASURED]` tenant-hive plus the caller regression selection and live surface inventory.

497. W-497 `Hive.spawn`/`terminate`/`transition`/`evaluate_agent`/`post`/`write`/`add_task`/`assign`/`complete_task`/`reclaim_stale`/`submit`/`referee` wrote agents, messages, blackboard versions, task DAGs, submissions and reputation rows on venture-ambiguous shared tables with no tenant action policy — the only checks were the `_isolate` dedicated-database invariant and a `required_perm` kernel grant.
498. W-498 `Hive.token_allows`/`inbox`/`read`/`history`/`ready_tasks`/`blocked_tasks`/`contest`/`verify_independence`/`calibration`/`meta_coordinate` returned a bound venture's agent tokens, message inbox, blackboard state, task queues and submission/reputation data to any caller with no `data:hive:read` check — including the AgentOS monitor path.
499. W-499 `AgentOS.monitor_tick` and `ResearchSystem` constructed their `Hive` unattributed, so a tenant-owned venture could not run hive reads or writes as an authorized principal — both now pass `principal_id`.

### A75. Founder-loop read plane (2)

Source: PLAN_STATUS "architecture hardening tranche 83" (2026-12-07). `[MEASURED]` tenant-founder-loop plus the caller regression selection and live surface inventory.

500. W-500 `FounderLoop.step` drained a bound venture's queued task list with a raw unfiltered `SELECT` — any caller could enumerate the venture's pending retrieve work with no `data:task:read` check.
501. W-501 `VerifierAgent.sweep` re-read report rows (evidence, provenance, `known_at`, confidence) with a raw `SELECT` after the gated `read_pool` — the verifier agent's own principal was never authorized for the report read itself.

### A76. RevenueGraph emit plane (1)

Source: PLAN_STATUS "architecture hardening tranche 84" (2026-12-07). `[MEASURED]` tenant-revenue plus the caller regression selection and live surface inventory.

502. W-502 `RevenueGraph.emit` wrote attribution-DAG rows (`flow_objects`) attributed to a free-text venture label with no actor or `revenue:emit` policy — any caller could write signal/lead/deal records under a bound venture's name.

### A77. Kernel-resident read/intake adapters (3)

Source: PLAN_STATUS "architecture hardening tranche 85" (2026-12-07). `[MEASURED]` tenant-read-adapters plus the caller regression selection and live surface inventory.

503. W-503 `file_intake` read a bound venture's `capability_gaps`/`improvement_candidates` and filed new gap and draft-candidate rows with no tenant check — entry now requires member-level `improve:intake`, composing with SelfImproveLoop's own `improve:sense`/`improve:propose` gates.
504. W-504 `sync_send_evidence` resolved a workspace label to a venture id and read executed `pending_items`/`tool_receipts` rows with no `data:process:read` check — any caller could enumerate the venture's approval/receipt substrate.
505. W-505 `make_analytics_snapshot` queried a bound venture's reports/tasks/artifacts/cost aggregates with venture-scope checks but no `data:venture:read` authorization — same-venture reads by unauthorized principals were unrestricted.

### A78. Residual publics on guarded planes (3)

Source: PLAN_STATUS "architecture hardening tranche 86" (2026-12-07). `[MEASURED]` tenant-residual-planes plus the caller regression selection and live surface inventory.

506. W-506 `Controls.require` wrote `intervention_log` audit rows and verified authorization receipts scoped to a caller-supplied `venture_id` with no tenant check — any caller could probe receipt validity for a bound venture or attribute interventions to it.
507. W-507 `TrustedToolRegistry.execute` ran trusted-binding, idempotency, evidence-binding, cost-cap and task-existence checks before any tenant authorization — a foreign principal could probe tool registration and task details for a bound venture, denied only deep inside `execute_tool`.
508. W-508 `TenantContactBridge.verify` returned the full cross-venture binding table and every contact label to any caller — an aggregate integrity audit with no principal or read scoping once the tenant layer was initialized.

### A79. Decision-context assembly reads (2)

Source: PLAN_STATUS "architecture hardening tranche 87" (2026-12-07). `[MEASURED]` tenant-decision-context plus the caller regression selection and live surface inventory.

509. W-509 `build_context` resolved a bound venture in the kernel then called `pending`, `scoped_or_legacy` and `followups_due` under the literal `'operator'` — a fail-closed dead path on owned ventures (silently swallowed into warnings) with no principal threading at all.
510. W-510 `business_gates.assess_business` ran raw `SELECT`s over `ventures`, `interview_sessions`, `failure_monitors`, `interview_answers` and `pain_records` for a bound venture before any tenant authorization — the gated `pain_gate` only fired deep inside the consent path.

### A80. Weekly-report kernel reads (1)

Source: PLAN_STATUS "architecture hardening tranche 88" (2026-12-07). `[MEASURED]` tenant-weekly-report plus the caller regression selection and live surface inventory.

511. W-511 `weekly_report.build` resolved a bound venture then ran `pending`, `history`, `scoped_or_legacy`, `followups_due` and `operator_time.totals` under the literal `'operator'` — a fail-closed dead path on owned ventures — and summed `tool_receipts` spend for the venture with no read gate at all.

### A81. Decision-report pending-queue read (1)

Source: PLAN_STATUS "architecture hardening tranche 89" (2026-12-08). `[MEASURED]` tenant-decision-report plus the caller regression selection and live surface inventory.

512. W-512 `venture_decision_report._pending_marketplace` resolved a bound venture through an `Operator` then read its `pending_items` queue with no tenant authorization — any caller could enumerate a foreign venture's pending approvals, the same class as `sync_send_evidence` before tranche 85.

### A82. Commercial-readiness list read (1)

Source: PLAN_STATUS "architecture hardening tranche 90" (2026-12-08). `[MEASURED]` tenant-commercial-readiness plus the caller regression selection and live surface inventory.

513. W-513 `scripts/commercial_readiness.py run`'s `list`/`--history` path ran a raw `SELECT` over `commercial_readiness_records` for a bound venture with no tenant authorization — the `compliance:*` gates covered the four mutating/assessing commands only, leaving record enumeration open to any caller.

### A83. Script entry-point principal threading (2)

Source: PLAN_STATUS "architecture hardening tranche 92" (2026-12-08). `[MEASURED]` tenant-script-entrypoints plus the caller regression selection and live surface inventory.

514. W-514 `LongHorizonAgentRunner._prediction_health` ran a raw `COUNT` over a bound venture's `predictions` rows through whatever `op` the agent loop carried — no principal was ever consulted, and the health check silently degraded on error.
515. W-515 `founder_tick.main` called `pending`, `scoped_or_legacy` and `followups_due` under the literal `'operator'` — a fail-closed dead path on owned ventures with no way to pass a real principal — and `long_horizon_agent.main` constructed a principal-less `AgentLoop` whose `self_model` health check could never authorize on an owned venture.

### A84. Cockpit session principal (1)

Source: PLAN_STATUS "architecture hardening tranche 93" (2026-12-08). `[MEASURED]` tenant-cockpit plus the caller regression selection and live surface inventory.

516. W-516 the cockpit session minted a literal `"operator"` identity with no way to name the operator's tenant member — on owned ventures `pending`/`history` silently returned zero foreign rows and `decide` 500'd on an uncaught `PermissionError`; denials now render a clean 403 and the session principal is configurable while `decide`'s operator-only invariant stays enforced below the tenant layer.

### A85. Atomic check-write windows (1)

Source: PLAN_STATUS "architecture hardening tranche 94" (2026-12-08). `[MEASURED]` file-lock suite plus the touched-store caller regression selection.

517. W-517 (was O-15) every `file_snapshot` guard had a post-check/pre-write race window — a cooperating writer landing in it could corrupt the venture-ledger hash chain or silently replace-state — and `VentureWorkspace.__init__` additionally parsed events from a different read than `self._snap`, so a mid-open append produced a stale `_events`/`_snap` pair that passed its own check and wrote a wrong `previous_hash`. `aean.memory.file_lock` now serializes every check+append/CAS site across threads and cooperating processes, and the constructor parses from the single snapshot (advisory; the snapshot check remains the detection layer for non-cooperating writers).

### A86. Unguarded append and read-modify-write sites (1)

Source: PLAN_STATUS "architecture hardening tranche 95" (2026-12-08). `[MEASURED]` file-lock suite plus the touched-module caller regression selection.

518. W-518 `HashChainJournal.append` had no freshness guard at all — a second writer object appended with a stale `seq`/`previous_hash` and corrupted the journal silently (the chain verify only ran at open, too late); `waitlist._store`/`_note_seen` likewise appended and read-modify-replaced with no guard, so concurrent ingest lost dedup updates and could tear a line on Windows. All three now run inside `file_lock`, the journal checking the on-disk tail under the lock (fail-closed, reopen to continue).

### A87. Cockpit console-state mutation windows (2)

Source: PLAN_STATUS "architecture hardening tranche 96" (2026-12-08). `[MEASURED]` file-lock suite plus the cockpit caller regression.

519. W-519 `console.json` (operator passphrase hash + session secret, `data/private/`) was read-modify-replaced with no lock at three sites — `_serializer`'s lazy secret mint, `login`'s first-run setup, and `rotate_console_passphrase`. Concurrent requests could lose updates; worst case, a rotation's session-revoking `session_secret` change could be overwritten by a stale read, silently un-revoking prior sessions (and a mint's whole-dict save could drop a rotation's new passphrase entirely). All three now go through `_mutate_console_state`, which holds `file_lock` across the read-check-write window; a losing first-run validates against the winner's passphrase instead of overwriting it.
520. W-520 `file_lock` itself crashed with `FileNotFoundError` when the sidecar's parent directory did not yet exist — latent for any caller whose directory is first created by the write it guards (surfaced by `_serializer` on a fresh `private_dir`). The helper now `makedirs` the sidecar's parent before opening it.

### A88. Pending-item conditional transitions (1)

Source: PLAN_STATUS "architecture hardening tranche 97" (2026-12-08). `[MEASURED]` adversarial approvals suite plus caller regression.

521. W-521 `pending_items` status transitions were guarded only by reads outside the mutation transaction — `decide`, `_expire`, and both `execute` UPDATEs carried no status clause, so a concurrent caller could flip a decided item, an expiry could overwrite `approved`→`expired`, or two executors could double-log `approval_effected`. All four UPDATEs are now conditional on the expected prior status with rowcount checks inside `_tx` (a lost race rolls back with no false event); `execute` mirrors its idempotent early-return contract for a racing caller, and `expire_old` tolerates a row decided between its scan and the conditional expire.

### A89. Job-claim and task-assignment races (2)

Source: PLAN_STATUS "architecture hardening tranche 98" (2026-12-08). `[MEASURED]` adversarial transition suite plus caller regression.

522. W-522 `brain_jobs.run_pending` selected `status='queued'` rows, ran `brain.complete` (a remote LLM call — real spend), then wrote an unguarded `UPDATE` — two concurrent workers paid for the same job twice and double-logged `brain_job_done`. Each job is now claimed with a conditional `queued→running` UPDATE committed *before* the call, the done-write is conditional on `status='running'`, and `run_pending` first reclaims `running` rows older than `STALE_RUNNING_SECONDS` (crashed claimants) — venture-scoped when the worker is scoped.
523. W-523 `Hive.assign` and `Hive.complete_task` checked status via reads outside their `commit`, then ran unconditional UPDATEs — a concurrent assign could silently re-seat a task on a different agent, and a racing completion could overwrite a terminal result/cost. Both UPDATEs are now conditional on the accepted prior-status set with rowcount refusal, preserving the original error contract.

### A90. Kernel task completion and entitlement transition guards (2)

Source: PLAN_STATUS "architecture hardening tranche 99" (2026-12-08). `[MEASURED]` adversarial transition suite plus caller regression.

524. W-524 `Operator.complete_task` ran an unconditional `UPDATE tasks SET status=?` — a racing cancel or complete could be overwritten and a second `task_completed` event logged for the same row. The UPDATE is now conditional on the non-terminal set matching `execute_tool`'s executable statuses, with a rowcount refusal inside `_tx`.
525. W-525 `EntitlementService._transition` validated `TRANSITIONS` against a status read outside the mutation, then wrote an unconditional UPDATE — concurrent transitions on one entitlement could compound into a state neither side intended (and cascade inconsistent license/subscription rows). The UPDATE is now conditional on the read status with a rowcount refusal that rolls back the whole `_tx` before any cascade runs.

### A91. Outcome-order lifecycle conditional transitions (1)

Source: PLAN_STATUS "architecture hardening tranche 103" (2026-12-08). `[MEASURED]` adversarial suite plus caller regression.

526. W-526 every `UPDATE outcome_orders SET status` was guarded only by the method's earlier status read — the order row itself carried no conditional clause, so a concurrent transition could land on a moved row (a cancel on a settled order, a delivery review on a cancelled one, a dispute overwriting a settle). All 14 order/settlement/dispute status UPDATEs are now conditional on the read status (`AND status=?`) or the declared prior literal, with rowcount refusals inside `_tx` so a lost race rolls back with no false transition event — including the delete-redaction and consent-withdraw paths.

527. W-527 the tenant authority plane validated membership/org state on reads taken before `BEGIN IMMEDIATE` — `add_member`'s upsert could silently re-activate a concurrently revoked row, `change_role`/`revoke_member` last-owner checks could pass on stale counts (two racing owner revokes leaving an org ownerless), `release_venture`/`set_organization_status` could land on moved rows, `bind_venture` relied on a bare INSERT's IntegrityError, `tenant_contacts.release` and `authorization.revoke` could double-fire audit events. Membership invariants are now rechecked inside `BEGIN IMMEDIATE` (authoritative under write-serialization) and every transition carries a conditional `AND status=?`/`AND version=?`/upsert-`WHERE` clause plus `changes()` refusal inside `_tx`.

528. W-528 kernel lifecycle writes were unconditional — `resolve_task` re-validated nothing inside its tx (a dep or unverified-evidence report could change between check and resolve), `fail_task`/`finalize_partial`/`cancel_task` overwrote terminal rows, the fail-cascade could 'cancel' a **done** dependent (its exclusion list omitted `done`), `tool_failed` overwrote reconciled receipts and terminal tasks, the receipt reaper could interrupt a receipt that completed mid-sweep and flip a `done` task to `failed` (its CASE guarded only `cancelled`), `verify_report` could re-sign committed evidence, and `commit_report` could land on a row moved by a racing verify. All task/report/receipt transitions are now conditional on the shared terminal set or the read status, with rowcount refusals inside `_tx`; resolve re-checks deps and pending evidence under `BEGIN IMMEDIATE`.

529. W-529 the self-improvement candidate lifecycle and software-selection review path wrote status unconditionally — `decide` could demote a `promoted` candidate back to `canary`, `lock_eval_contract` could contract a moved candidate (orphan contract row), `promote`/`rollback`/`report_delta` overwrote moved rows, `record_claim`'s supersede could re-supersede an inactive claim and its stale-marking cascade lacked status predicates, `compare` could mark a moved case `compared`, and `review` could double-review a result. All UPDATEs now carry prior-status predicates with rowcount/rollback refusal; `decide` stays idempotent on `canary`.

530. W-530 the lower-stakes workflow services wrote status unconditionally — `orchestrate` `report`/`execute_wave` could overwrite a done/failed branch or double-log a swarm stop, `field_trial` breach-stop/`stop`/`review` could re-stop a deleted/closed trial and its purge could cancel a terminal task, `commercial` close could land on a moved case and purge-cancel terminal tasks, and `customer` session delete/draft/stop/confirm could resurrect a deleted or confirmed interview (the draft-write now transitions the session before writing answers). All transitions carry prior-status/terminal-set predicates with rowcount refusal inside their transaction; a lost race raises without committing a false event.

531. W-531 the remaining business/workflow services wrote status unconditionally — `research_system` job acquire/close/reopen could land on moved rows (contract rows updated in the same write), `cognitive_runtime` could overwrite a completed UCR run's terminal status, `goals._set_status` checked TRANSITIONS on a stale read then wrote unconditionally, `entrepreneur.kill` overwrote kill reasons, `venture` corroborate double-logged its event, `eos` re-verification overwrote primitive evidence, `discovery` re-marked resolved/insufficient questions, `sensing`/`research.resolve_attack` allowed idempotent and post-`killed` rewrites, and `web_research` terminal writes were unguarded. All carry prior-state predicates: job transitions bind the read status, UCR allows `running`-or-same-terminal (idempotent resume preserved), goals bind the read status with rollback refusal, killed ventures/primitives/attacks refuse, and idempotent no-op rewrites skip without error.

532. W-532 non-status TOCTOU sites could overwrite evidence and authority fields — `agent_loop` prediction resolution could silently rewrite `realized`/`error`/`resolved_at` on an already-resolved prediction (prediction–outcome pairing is a Gate-0 contract), `autonomy.revoke` checked `revoked_at` on a stale read then double-logged `autonomy_revoked`, `goals.abandon`/`complete` wrote `abandon_reason`/`realized_value` before the guarded status transition (a refused transition could still leave the field write committed by a later tx), `discovery.resolve_cluster` re-resolved clusters, and `entrepreneur` session links could resurrect `pain_id`/`opportunity_id` on a consent-deleted session. Resolutions now carry `resolved_at IS NULL`/`resolved=0`/`revoked_at IS NULL` predicates — prediction re-resolve reports `resolved:False`, revoke races get idempotent `already_revoked` via a rollback sentinel (one audit event), goal field writes run after the guarded transition bound to the new status, and session links require `status!='deleted'`.

533. W-533 tranche-103's `software_selection.py` change silently broke the `evaluation/software_selection_v1` frozen pin — the per-tranche pin check grepped a narrower path set than the Gate-A receipt's `frozen_suites` list, so the drift surfaced only as 15 downstream gate_a failures in the first full-suite run. Repaired under the frozen-evidence re-pin playbook: manifest hash updated (one-line diff), fresh 14-case eval installed at the canonical `run-20261112/` (gate_passed, identical metrics — the guards changed no outcomes), Gate-A receipt rebuilt at `source_commit 6bdbed4`, downstream `request`/`response` sha bindings re-spliced surgically. New guard `tests/test_frozen_manifest_integrity.py` asserts every frozen manifest's pinned files hash-match the tree (suite-relative paths resolved; superseded `outcome_order_e2e_v1` exempted with recorded reason) so drift fails in a focused run instead of the full suite.

534. W-534 lifecycle mutations logged their audit events in a second commit — `research_system` job claim/`awaiting_review`/`acquisition_failed`/`closed`/`reopened` and `orchestrate`'s swarm stop each committed the state change, then inserted the event separately: a crash between left state without its audit record, and a refused transition could still pair with an orphaned event. Event inserts now run inside the same `with` block as the guarded UPDATE, so one commit covers both and a rollback drops the event with the state. Audited clean: `field_trial`/`brain`/`kernel` already route mutation+event through `_tx`; `orchestrate` spawn/delegate/execute_wave logs are adjacent in one implicit tx; script-level write sites are single-actor synthetic fixtures.

535. W-535 `test_steps_arithmetic_is_provably_blind_to_execution_reality` was timing-flaky — its 20k-iteration worker ran below Windows `thread_time()` granularity (~15.6ms) so `worker_cpu_sum_seconds` measured 0.0 and the assert failed nondeterministically on a loaded box. Workload raised to 500k iterations (~0.3s thread time measured), keeping the blindness proof identical while the cpu reading is reliably nonzero.

## B. Weaknesses — open / documented-not-fixed

Deliberately unfixed items recorded in PLAN_STATUS with rationale; each needs operator decision or further evidence — not silent debt.

- O-1 carve `rms(z)/rms(y)` write rescale has no eps — near-zero branch output → unbounded write. Part of the measured +0.170 BORROW-SUPPORTED mechanism; flagged in limitations (documented-not-fixed).
- O-2 discrete top-k has no attention gradient — aux distillation is the documented remedy (by design).
- O-3 two-bank overlap reads twice (diagrammed semantics; by design).
- O-4 O(T²) indexer scoring + dense-materialized gather — reference kernels; production kernels out of scope.
- O-5 MTP is training-signal only — no speculative decode.
- O-6 single decode cache per model instance — no concurrent decode sessions (reference).
- O-7 `canonical_ownership_complete:false` — the bounded v1 `business_state` owner is implemented and bounded read-only real source resolution is test-integrated, but production use, migration/backfill, automatic economic normalization, complete logical source coverage and cross-store crash recovery remain unqualified; forecast artifacts have no canonical versioned owner; observation/capability ownership partial. Further evidence and operator decisions remain required.
- O-8 `docs/disk-inventory.md` — untracked scratch files (`probe_batchint.py`, `prof_fb.py`) await operator disposition; no deletion without it.
- O-9 pyarrow import-chain access-violation during full suite — environment/runtime issue (pytest exits 0); not a repo fix.
- O-10 Gate-3 "defer under shift" not met — uncertainty head lags ~5 steps; unmarked-dynamics-shift detectability stays below |d|~1 under rules (outcome-side control is the declared bound).
- O-11 PUCT underperforms rules under citizen demand (0.06 vs 0.38) — measured limitation, not a defect; the policy still deploys rules-first gating.
- O-12 forecast isolation: neural WM loses to persistence/ridge on most fields (mean bin miss 0.30–0.49 vs 0.08–0.20) — scale decision evidence-gated.
- O-13 EDGAR importer infers actions/zero-fills missing fields — labeled proxies, not ground truth; external validation pending.
- O-14 entry evidence gate: 11 real dated decision rows across 4 ventures vs required ≥500/≥20 — operator-side corpus growth, not engineering.
- ~~O-15~~ resolved as W-517: check+append/CAS windows now hold `file_lock` (per-path thread lock + sidecar OS advisory lock). Still unclaimed: atomic cross-store transactions and protection against writers that bypass the advisory lock — the snapshot check remains the detection layer there.

## C. Improvements shipped — bounded registry (251)

Improvements = capability/measurement surfaces added beyond defect repair (PLAN_STATUS-sourced):

- I-1 `canonical-ownership-v1` protocol: read-only ownership registry + drift checks over fragmented stores (`ops/canonical_ownership.py`, 53 tests).
- I-2 `temporal_class` on decision rows: forward-window predictions vs same-day verifications stay out of fit data.
- I-3 `inbox_coverage`: `last_inbound_evidence_day`/`days_since_inbound_evidence` — measured silence vs unmeasured mailbox gaps separated.
- I-4 `acknowledge_stale` review-CLI flag: corrected premises can be consciously re-read without stale-wall (API existed, CLI missing).
- I-5 live-ledger review+close rehearsal: `forward_window` confirmed zero-friction end-to-end.
- I-6 `import-maps-coding-v1` bridge: desktop-coding path friction-bridged.
- I-7 maps-close rehearsal: desktop path pre-verified end-to-end.
- I-8 weekly report: corpus composition surfaced on the decision surface.
- I-9 `program_status`: measured vs unmeasured mailbox silence surfaced.
- I-10 decision-rows temporal validity on the training surface.
- I-11 spine learned arms cannot activate on temporally invalid evidence.
- I-12 `learning_readiness` uninstrumented predictions now visible.
- I-13 `gate2_registry` accepts explicit `venture_id`; analytics snapshots venture-bound.
- I-14 canonical JSON event payloads (`_canonical_json`, `allow_nan=False`, sort_keys) at every kernel event write.
- I-15 `MAX_TOOL_RESULT_BYTES` bound on tool receipts.
- I-16 `_probability`/`_past_time`/`_nonempty_text`/`require_active_venture` kernel validators.
- I-17 `evidence_guard` shared canonical+legacy hash helpers.
- I-18 canonical multi-part hash (JSON, full-length) replacing pipe-delimited truncated hashes, with legacy-hash recognition for migration.
- I-19 `watcher_error` alert kind — a deployed-but-broken monitor watcher is now operator-visible.
- I-20 unreadable-marker convention (`available:false` + `unreadable`) reaching report data.
- I-21 loop_transformer `generate()` temperature sampling with seed determinism (temp-0 bitwise parity pinned).
- I-22 stale-device cache detection — moved-model `step()` fails loudly instead of a cryptic cross-device gather.
- I-23 enum-field validation (`router_mode`/`attnres_mode`) before weight allocation — a typo no longer silently defaults.
- I-24 short-decode crossover caveat documented — `use_cache` is a knob, not a universal win (`[MEASURED]` slower < ~24 tokens on this box).
- I-25 parallel-verification decode path in loop_transformer (measured, documented).
- I-26 `SelfImproveLoop` release-eval/release-version tables (meta-improvement substrate).
- I-27 `ordering hazard` disclosure discipline — duplicate-correction/E-1 stale-wall interaction documented in OPERATOR_INBOX.
- I-28 `run_python` input bounds (non-text/empty/oversized code rejected before subprocess).
- I-29 `require_active_venture` at every kernel write path.
- I-30 venture-scoped `analytics_snapshot` adapter.
- I-31 `gate_a` validation hardening (review facts + technical-evidence duration).
- I-32 hash-chained `DecisionLedger` with `verify_chain()` (pre-chain records reported, not failed).
- I-33 `AuthorizationLedger` receipt_id requirement for lockout tiers — a bare flag can no longer unlock `commit_contract`.
- I-34 `import ops` lazy exports — 19.7s → 0.01s `[MEASURED]`.
- I-35 shared planner boundary validators for observations, candidates, finite tensors and normalized policy actions.
- I-36 `act_planned` execution receipts now distinguish simulated rollout calls from an authorized env step (`executed:false` on escalation).
- I-37 PUCT measurable-edge filtering skips unpriced roots/children before invoking a step function.
- I-38 advisor reports render deferred candidates, unmeasurable scores/margins and a declared evidence basis instead of implying a committed choice.
- I-39 economy snapshots now isolate trace history for counterfactual replay, preserving the realized branch across restore.
- I-40 `PlanResult` provenance envelope: basis, rollout substrate, `ground_truth:false` and `authorizes_execution:false` travel with the selected action.
- I-41 provenance-bound advisor reports derive their basis from the result, reject mismatched/authoritative labels and render recommendations rather than implied decisions.
- I-42 verified UCR receipt prefixes make crash-resume replay fail closed before any later stage can mutate workspace or kernel records.
- I-43 run-scoped UCR decision objects bind proposals, reviews, tasks, grounding reports and hypotheses to the exact cycle spec and durable workspace/kernel records.
- I-44 Tier-3 evidence boundary now distinguishes malformed evidence from valid-but-unconfirmed evidence before append, while full-SHA256 decision IDs strengthen signed forward-test identity.
- I-45 bounded external-record importer validates typed months, finite values, provenance dates, event metadata and record shape before conversion.
- I-46 semantic corpus validation now checks action identity, parameter ranges, inferred/reported consistency and outcome typing rather than shape only.
- I-47 time-hiding audit validates horizons and distinguishes missing from malformed `known_at` provenance in its reported drop counts.
- I-48 trajectory loading now applies the shared episode schema/provenance contract to every corpus source and reports line-scoped JSON/schema failures.
- I-49 EDGAR fact selection is deterministic under filing-date ties, with amendment precedence and bounded CIK/concept/date controls.
- I-50 filing facts now carry explicit `period_kind`, and derived Q4 facts carry derived start, combined availability date and source accession set.
- I-51 EDGAR corpus building isolates malformed-record failures per ticker while preserving validated rows and explicit failure reporting.
- I-52 Tier-3 records are canonical immutable snapshots on write and reload, with typed row validation and mandatory hash-chain verification.
- I-53 forward-test evidence now shares one exact-horizon `as_of`/`known_at` window and selects the latest eligible observation deterministically.
- I-54 EDGAR proxy outcomes now require bounded valuation multiples and horizon-available filing evidence instead of merely being recorded before scoring time.
- I-55 venture/kernel reconciliation now uses the signed genesis `venture_id` as authoritative identity and reports filename divergence instead of trusting path names.
- I-56 reconciliation records now expose `chain_verified`, `filename_venture` and an `unreadable` status so malformed stores are distinguishable from semantically consistent or empty stores.
- I-57 the cross-store audit now isolates per-store SHA/read/reconciliation failures while remaining read-only and preserving the explicit `semantic_cross_store_reconciliation:false` boundary.
- I-58 the bridge now loads the authoritative JSONL ledger once, validates the hash chain and typed event/lifecycle semantics before any SQLite mutation, and preserves valid legacy proposal shapes.
- I-59 imported artifact/report pairs are created in one SQLite transaction, while artifact-only partial imports are repaired by reusing the exact matching artifact for its draft report.
- I-60 reconciliation now returns a venture-scoped structured report covering exact artifact locators, duplicate/unexpected/mismatched/malformed artifacts and reports, unlinked importer reports, draft violations, JSONL/kernel chains and bounded kernel-read errors.
- I-61 read-only finance snapshots now consume the same strict single-read typed ledger validator used by import/reconciliation, unifying the adapter and bridge evidence contract.
- I-62 `VentureWorkspace` now owns one canonical strict parse/hash/semantic validator shared by workspace reload, writer-boundary parity and bridge import.
- I-63 signed workspace state, returned events and nested payloads are immutable-by-copy snapshots, so inspection cannot mutate validated ledger state.
- I-64 canonical venture-ledger integrity verification is separately reusable from lifecycle semantics, allowing read-only projections to distinguish cryptographic/identity failure from semantic failure.
- I-65 the secondary JSONL adapter now reports `unreadable`, `chain_unverified`, `semantics_unverified`, `semantic_verified` and `verification_error` instead of one ambiguous trust state.
- I-66 the canonical-ownership audit now exposes `semantic_verified` for each authoritative venture ledger and rejects hash-valid lifecycle-invalid ledgers.
- I-67 canonical per-line venture-ledger parsing is reusable by salvage viewers without weakening strict reload/import behavior.
- I-68 `LedgerView` now exposes `semantic_verified`, `verification_error` and `semantic_ok` so operators can distinguish chain-valid bytes from trustworthy lifecycle state.
- I-69 venture/kernel reconciliation now reports `chain_verified`, `semantic_verified` and `verification_error` separately while counting only canonically valid results as checked.
- I-70 `venture-lifecycle-v1` now exposes `records_unverified`, `trusted`, `ok`, `semantic_ok` and repair-first guidance so diagnostic ledger rows cannot masquerade as lifecycle progress.
- I-71 malformed evidence `fields` containers now surface as explicit `unknown_bases` diagnostics while id-less evidence/artifact rows remain inspectable.
- I-72 read-only metric computation now excludes malformed/id-less evidence and preserves orphaned-numerator diagnostics without crashing.
- I-73 Gate-B status now exposes `ok`, `chain_ok`, `semantic_ok` and `verification_error`, and the real-world outcome gate requires full ledger trust before venture-readiness.
- I-74 `founder_tick` now emits a bounded `ledger_untrusted` repair card and suppresses ledger-derived recommendations until the venture history verifies.
- I-75 `validation-sprint-v1` now exposes `trusted`, `ledger.ok`, `chain_ok`, `semantic_ok` and `verification_error`, with a bounded `ledger_repair_required` recommendation for invalid ledgers.
- I-76 validation-sprint text rendering now surfaces the ledger-untrusted state and canonical verification error instead of silently presenting a funnel snapshot.
- I-77 `learning-readiness-v1` now exposes a structured ledger trust block with `ok`, `chain_ok`, `semantic_ok`, `verification_error` and warnings.
- I-78 invalid ledgers now produce a bounded `ledger_untrusted` readiness scan with zero metric rows, keeping malformed history visible without inflating learning distance.
- I-79 `economic-evidence-v1` now reports `ledgers_seen`, `ledgers_scanned` and structured `untrusted_ledgers` diagnostics with chain/semantic verification errors.
- I-80 `stage_beliefs()` now reports `malformed_field_events` so non-object evidence fields remain inspectable while staying out of numeric extraction.
- I-81 bounded metric-stream failures now surface as a sleep-cycle `error` report rather than crashing the read-only stage.
- I-82 `venture-viability-v1` now exposes `trusted` and a structured canonical `ledger` trust block alongside stage and trend results.
- I-83 `self-development-v1` now emits a p0 `ledger_repair` agenda item for untrusted venture ledgers instead of recommending normal stage work.
- I-84 `calibration-v1` now reports `ledgers_seen`, `ledgers_scanned` and structured `untrusted_ledgers` diagnostics alongside prediction/outcome pairs.
- I-85 calibration pairs now expose `result_created_at`, making the bounded closure timestamp used for day-granular outcomes inspectable.
- I-86 `decision-corpus-v1` now reports `ledgers_seen`, `ledgers_scanned` and structured `untrusted_ledgers` diagnostics alongside S6 gate counts.
- I-87 `decision_corpus._events()` is now a reusable fail-closed canonical event boundary for downstream read paths.
- I-88 `decision-spine-v1` now reports per-ledger trust diagnostics before exporting proposal/result training candidates.
- I-89 `decision-trace-v1` now reports `ledgers_seen`, `ledgers_scanned` and structured `untrusted_ledgers` diagnostics alongside end-to-end trace coverage.
- I-90 trace reconstruction now keys venture reports to signed genesis identity while preserving explicit kernel-link, orphan and receipt diagnostics.
- I-91 `capability-map-v1` now reports `ledgers_seen`, `ledgers_scanned` and structured `untrusted_ledgers` diagnostics alongside capability-level coverage.
- I-92 capability measurement now keys trusted venture inputs and synthetic/demo exclusions to signed genesis identity rather than filenames.
- I-93 `venture-metric-close-v1` now reports structured `chain_ok`, `semantic_ok` and `verification_error` diagnostics before registry or outreach metric computation.
- I-94 metric close now binds the writer snapshot to the exact verified ledger rows used for metric computation, closing a verify-compute-append race.
- I-95 `queue-approval-v1` now exposes typed trace-link failure reasons for unreadable, untrusted, identity-mismatched and missing-proposal cases.
- I-96 trace-linked approval requests now bind proposal roots to trusted signed venture identity before payload hashing and queueing.
- I-97 `import-maps-coding-v1` now reports `ok` plus a structured ledger trust block (`venture`, `path`, `chain_ok`, `semantic_ok`, `verification_error`, `events`) on every import result.
- I-98 the importer now emits typed bounded failure reasons — unreadable/non-list sheet, missing/unreadable/untrusted ledger, signed-identity mismatch, writer reopen failure, changed snapshot and append failure — and the CLI exits nonzero on any of them.
- I-99 `sleep-cycle-v1` reports now carry a structured `ledger` trust block (`path`, `venture`, `chain_ok`, `semantic_ok`, `verification_error`, `events`, `warnings`) whenever `--jsonl` is given.
- I-100 an untrusted ledger now yields a completed sleep-cycle report with `operator_review` and a `venture ledger untrusted` reason instead of an unhandled traceback, and reconcile import failures degrade to bounded per-stage errors while `reconcile()`'s check report still runs.
- I-101 `_milestone_facts` now reports `ledgers_seen`, `ledgers_scanned` and structured `untrusted_ledgers` diagnostics (`file`, `venture`, `chain_ok`, `semantic_ok`, `verification_error`) alongside the milestone counts.
- I-102 milestone measurement now keys trusted inputs and demo/synthetic exclusions to the signed genesis `venture_id`, consistent with `_venture_rows` and the decision corpus.
- I-103 `outcome-loop-v1` reports now carry a `ledger` trust block and untrusted ledgers return bounded `operator_review` reports — including on the `--apply` path — instead of unhandled tracebacks.
- I-104 `review-workspace` and `draft-factory` now exit nonzero with bounded JSON diagnostics for unreadable, untrusted, identity-mismatched and snapshot-changed ledgers; `draft_factory` also binds the artifact writer to the exact verified snapshot.
- I-105 `ledger_read.workspace_for`/`VID_RE` is now the single venture-id→path gate across the operator CLIs; invalid ids produce bounded `invalid venture id` errors under each script's exit convention before any file is opened.
- I-106 `import_sheet` rejects invalid venture ids at the function boundary, protecting API callers as well as the CLI from path-traversal reads/writes.
- I-107 `eval_track report` validates `--run` against a name charset before path construction — separators, empty and control inputs exit with a bounded `invalid run id` error.
- I-108 the VID gate now lives inside ops constructors — `learning_readiness.scan`, `venture_viability.evaluate`/`trend` and `waitlist.ingest` return bounded untrusted docs / typed outcomes on invalid ids, so non-CLI callers are defended in depth, not just argv.
- I-109 `founder_tick`, `weekly_report` and `program_status` reject invalid `--venture` via argparse `error` (exit 2) instead of unhandled `ValueError` tracebacks.

### WP-era shipped-surface enumeration (I-110–I-234)

Source: PLAN_STATUS sessions through the hardening arc + `[REPO]` re-verification in this tranche — each entry names a shipped capability/measurement surface, its module, and a backing test file or the `contract_coverage`/`full_system_architecture` audit (audits=29 green, rows=142). Granularity is one entry per contract/workflow surface — deliberately coarser than the per-field items above. These enumerate surfaces that *exist and are test/audit-backed*; none is claimed production-proven or externally exercised.
- I-110 `full-system-architecture-v1` — Full-system architecture registry and repository drift checks (`ops/architecture_registry.py`; contract-index audit).
- I-111 `autonomy-policy-v1` — autonomy-policy-v1 — bounded per-action-class autonomy envelopes (`ops/autonomy.py`; tests/test_autonomy.py).
- I-112 `claim-graph-v1` — Evidence Claim store — claim-graph-v1 (21 §4.3) (`ops/claim_graph.py`; tests/test_claim_graph.py).
- I-113 `ucr-1` — Unified Cognitive Runtime (ucr-1): thin integration, not a new brain (`ops/cognitive_runtime.py`; tests/test_cognitive_runtime.py).
- I-114 `commercial-readiness-v1` — Evidence-bound commercial-readiness gates for AEAN (`ops/commercial_readiness.py`; tests/test_commercial_readiness.py).
- I-115 `connector-contract-v1` — Connector registry — connector-contract-v1 (`ops/connectors.py`; tests/test_connectors.py).
- I-116 `decision-envelope-v1` — Normalize AEAN decision outputs without granting execution authority (`ops/decision_envelope.py`; tests/test_decision_envelope.py; tests/test_executive_decision_envelope.py).
- I-117 `dispute-v1` — Disputes and refund recommendations — dispute-v1 (`ops/disputes.py`; tests/test_quotes_disputes.py).
- I-118 `economic-model-v1` — Evidence-labelled preliminary economics for AEAN's first service (`ops/economic_model.py`; tests/test_economic_model.py).
- I-119 `entitlement-lifecycle-v1` — Kernel-resident subscription, license and entitlement lifecycle (`ops/entitlements.py`; tests/test_entitlements.py).
- I-120 `evidence-freshness-v1` — assess_evidence_freshness — deterministic evidence staleness audit (`ops/evidence_freshness.py`; tests/test_evidence_freshness.py).
- I-121 `external-review-v1` — external-review-v1 — bind external reviewer evidence into the (`ops/external_review.py`; tests/test_external_review.py).
- I-122 `financial-journal-v1` — Brain-independent double-entry journal and reconciliation prototype (`ops/financial_journal.py`; tests/test_financial_journal.py).
- I-123 `integration-check-v1` — check_integration_compat — deterministic integration coverage (`ops/integration_check.py`; tests/test_integration_check.py).
- I-124 `landing-v1` — Landing-page builder (landing-v1): deterministic site renderer (`ops/landing.py`; tests/test_landing_waitlist.py).
- I-125 `lead-qualification-v1` — lead-qualification-v1 — BANT + MEDDIC scoring over recorded signals (`ops/lead_qualification.py`; tests/test_lead_qualification.py).
- I-126 `lifecycle-projection-v1` — lifecycle-projection-v1 — read-only canonical lifecycle view across (`ops/lifecycle_projection.py`; tests/test_lifecycle_projection.py).
- I-127 `manual-outcome-v1` — Manual outcome records — manual-outcome-v1 (21 §11 Stage 2) (`ops/manual_outcome.py`; tests/test_manual_outcome.py).
- I-128 `observation-v1` — observation-adapter-v1 — non-destructive PerceptionFabric -> (`ops/observation_adapter.py`; tests/test_observation_adapter.py).
- I-129 `onboarding-status-v1` — onboarding-status-v1 — per-expert marketplace onboarding rollup (`ops/onboarding.py`; tests/test_onboarding.py; tests/test_onboarding_records.py).
- I-130 `onboarding-records-v1` — onboarding-records-v1 — vendor/expert intake application records (`ops/onboarding_records.py`; tests/test_onboarding_records.py).
- I-131 `order-projection-v1` — order-projection-v1 — read-only canonical projection over the two (`ops/order_projection.py`; tests/test_order_projection.py).
- I-132 `org-identity-v1` — org-identity-v1 — organization directory and role records (`ops/org_identity.py`; tests/test_org_identity.py).
- I-133 `package-registry-v1` — Outcome Package registry — package-registry-v1 (`ops/package_registry.py`; contract-index audit).
- I-134 `package-reputation-v1` — package-reputation-v1 — receipt-derived per-package counters (`ops/package_reputation.py`; tests/test_package_reputation.py).
- I-135 `package-search-v1` — package-search-v1 — deterministic, explainable Outcome Package search (`ops/package_search.py`; tests/test_package_search.py).
- I-136 `product-taxonomy-v1` — product-taxonomy-v1 — product type/category contract layer for the (`ops/product_taxonomy.py`; tests/test_product_taxonomy.py).
- I-137 `proposal-scan-v1` — proposal-scan-v1 — requirement-aware quote proposal scan (`ops/proposal_scan.py`; tests/test_proposal_scan.py).
- I-138 `quote-v1` — Priced quotes — quote-v1 (`ops/quotes.py`; tests/test_quotes_disputes.py).
- I-139 `business-recovery-drill-v1` — Encrypted, inventory-bound recovery drills for AEAN business stores (`ops/recovery.py`; tests/test_recovery.py).
- I-140 `review-queue-v1` — review-queue-v1 — the operator's "needs a decision" inbox for the (`ops/review_queue.py`; tests/test_review_queue.py).
- I-141 `role-policy-v1` — role-policy-v1 — declared role->permission-level policy per org (`ops/role_policy.py`; tests/test_role_policy.py).
- I-142 `self-coverage-v1` — self-coverage-v1 — enterprise self-model coverage from (`ops/self_coverage.py`; tests/test_self_coverage.py).
- I-143 `settlement-v1` — Settlement instructions — settlement-v1 (`ops/settlement.py`; tests/test_settlement.py; tests/test_settlement_evidence_gate.py).
- I-144 `skill-contract-v1` — Skill registry — skill-contract-v1 (`ops/skill_registry.py`; tests/test_skill_registry.py).
- I-145 `software-selection-v1` — Evidence-bound software selection for AEAN's first procurement service (`ops/software_selection.py`; tests/test_software_selection.py; tests/test_software_selection_screen.py).
- I-146 `store-adapters-v1` — store-adapters-v1 — one contract surface over the three business- (`ops/store_adapters.py`; tests/test_store_adapters.py).
- I-147 `store-consistency-v1` — Read-only structural audit across AEAN's three state backends (`ops/store_consistency.py`; tests/test_store_consistency.py).
- I-148 `tenant-access-v1` — Kernel-resident organization ownership and tenant-access prototype (`ops/tenant_access.py`; tests/test_tenant_access.py).
- I-149 `tenant-contacts-v1` — Kernel-owned bridge for the private contacts database (`ops/tenant_contacts.py`; tests/test_tenant_contacts.py).
- I-150 `tenant-data-surface-v1` — Static inventory of tenant-bearing database access surfaces (`ops/tenant_surface.py`; contract-index audit).
- I-151 `vendor-validate-v1` — Evidence-bound SaaS vendor validation — vendor-validate-v1 (`ops/vendor_validate.py`; contract-index audit).
- I-152 `work-order-v1` — Work Order state machine — work-order-v1 (`ops/work_orders.py`; tests/test_package_work_orders.py).
- I-153 `adapter-probe-v1` — Adapter probe (`adapter-probe-v1`): can a low-rank adapter on a (`scripts/adapter_probe.py`; contract-index audit).
- I-154 `aean-eb-v1` — Validate the aean-eb-v1 entrepreneurial benchmark program contract (`scripts/aean_eb.py`; tests/test_aean_eb.py).
- I-155 `ai-research-strategy-v1` — Validate AEAN's D09 AI research and training strategy (`scripts/ai_research_strategy.py`; tests/test_ai_research_strategy.py).
- I-156 `autonomous-economic-intelligence-v1` — Validate AEAN's autonomous-economic-intelligence-v1 target contract (`scripts/autonomous_economic_intelligence.py`; tests/test_autonomous_economic_intelligence.py).
- I-157 `awi-mech-v1` — awi-mech-v1: model construction vs fixed models under an unseen (`scripts/awi_mech_probe.py`; contract-index audit).
- I-158 `awi-mech-v2` — awi-mech-v2: confirmation of the awi-mech-v1 amended protocol on (`scripts/awi_mech_v2.py`; contract-index audit).
- I-159 `awi-mech-v3` — awi-mech-v3: second mechanism family (price latency — statistical (`scripts/awi_mech_v3.py`; contract-index audit).
- I-160 `business-strategy-v1` — Validate AEAN's evidence-bounded D03 business strategy contract (`scripts/business_strategy.py`; tests/test_business_strategy.py).
- I-161 `canonical-verdict-v1` — Canonical rules-vs-ranker verdict [MEASURED target] (`scripts/canonical_verdict.py`; tests/test_canonical_verdict.py).
- I-162 `canonical-verdict-v2` — Canonical rules-vs-ranker verdict [MEASURED target] (`scripts/canonical_verdict_v2.py`; contract-index audit).
- I-163 `cognitive-architecture-v1` — Validate AEAN's D05 as-built cognitive architecture contract (`scripts/cognitive_architecture.py`; tests/test_cognitive_architecture.py).
- I-164 `continuous-improvement-v1` — Validate AEAN's D10 continuous-improvement control contract (`scripts/continuous_improvement.py`; tests/test_continuous_improvement.py).
- I-165 `defer-shift-v1` — Defer-under-shift probe (`defer-shift-v1`) (`scripts/defer_shift_probe.py`; contract-index audit).
- I-166 `econ-wm-baseline-v1` — Validate the econ-wm-baseline-v1 coverage contract (`scripts/econ_wm_baseline.py`; tests/test_econ_wm_baseline.py).
- I-167 `enterprise-os-v1` — Validate AEAN's D06 Enterprise OS contract (`scripts/enterprise_os.py`; tests/test_enterprise_os.py).
- I-168 `entrepreneurial-intelligence-system-v1` — Validate AEAN's entrepreneurial-intelligence-system-v1 design contract (`scripts/entrepreneurial_intelligence_system.py`; tests/test_entrepreneurial_intelligence_system.py).
- I-169 `entrepreneurial-qualification-v1` — Validate the mandate-aligned entrepreneurial qualification contract (`scripts/entrepreneurial_qualification.py`; tests/test_entrepreneurial_qualification.py).
- I-170 `forgetting-suite-v1` — Forgetting regression suite (`forgetting-suite-v1`) (`scripts/forgetting_regression.py`; tests/test_forgetting_regression.py).
- I-171 `gate-a-operator-intake-v1` — Collect Gate-A operator facts without granting review or authority (`scripts/gate_a_operator_intake.py`; tests/test_gate_a_operator_intake.py).
- I-172 `gate-a-participant-pack-v1` — Validate and render AEAN's draft Gate-A participant information pack (`scripts/gate_a_participant_pack.py`; tests/test_gate_a_participant_pack.py).
- I-173 `gate-a-review-inputs-v1` — Validate Gate-A data-role and recruitment review briefing inputs (`scripts/gate_a_review_inputs.py`; tests/test_gate_a_review_inputs.py).
- I-174 `gate-a-review-packets-v1` — Assemble and verify the two private Gate-A reviewer packets (`scripts/gate_a_review_packets.py`; tests/test_gate_a_review_packets.py).
- I-175 `gate-a-status-v1` — Derive one read-only status matrix for AEAN research-pilot Gate A (`scripts/gate_a_status.py`; tests/test_cockpit_gate_a_status.py; tests/test_gate_a_status.py).
- I-176 `gate-a-technical-evidence-v1` — Build, verify, and replay synthetic Gate-A technical evidence (`scripts/gate_a_technical_evidence.py`; tests/test_gate_a_technical_evidence.py).
- I-177 `gate-a-technical-review-v1` — Prepare and validate an independent Gate-A technical review response (`scripts/gate_a_technical_review.py`; tests/test_gate_a_technical_review.py).
- I-178 `validation-reply-ingest-v1` — validation-reply-ingest-v1 -- operator-coded aean-beta reply evidence (`scripts/ingest_validation_replies.py`; contract-index audit).
- I-179 `learn-readiness-v1` — Validate the learn-readiness-v1 contract (`scripts/learn_readiness.py`; tests/test_learn_readiness.py).
- I-180 `mandate-roadmap-v1` — Validate AEAN's evidence-gated mandate roadmap (`scripts/mandate_roadmap.py`; tests/test_mandate_roadmap.py).
- I-181 `market-opportunity-v1` — Validate AEAN's D02 market-opportunity evidence contract (`scripts/market_opportunity.py`; tests/test_market_opportunity.py).
- I-182 `marketplace-architecture-v1` — Validate AEAN's D07 universal marketplace architecture contract (`scripts/marketplace_architecture.py`; tests/test_marketplace_architecture.py).
- I-183 `marketplace-brain-failure-drill-v1` — Run and verify a bounded marketplace-without-Brain failure drill (`scripts/marketplace_brain_failure_drill.py`; tests/test_marketplace_brain_failure_drill.py).
- I-184 `master-mandate-completion-v1` — Verify AEAN's honest D01-D15 master-mandate completion record (`scripts/master_mandate_completion.py`; tests/test_master_mandate_completion.py).
- I-185 `minimum-viable-implementation-v1` — Validate AEAN's D13 minimum viable implementation contract and receipt (`scripts/minimum_viable_implementation.py`; tests/test_minimum_viable_implementation.py).
- I-186 `program-status-v1` — program-status-v1: one read-only page answering "where is AEAN and (`scripts/program_status.py`; tests/test_program_status.py).
- I-187 `rhi-001` — rhi-001 experiment runner (`scripts/rhi_experiment.py`; contract-index audit).
- I-188 `rsi-research-v1` — Validate the rsi-research-v1 verification contract (`scripts/rsi_research.py`; tests/test_rsi_research.py).
- I-189 `security-governance-compliance-v1` — Validate AEAN's D11 security, governance and compliance contract (`scripts/security_governance_compliance.py`; tests/test_security_governance_compliance.py).
- I-190 `shift-stat-v1` — Shift-detection statistic battery (`shift-stat-v1`) -- the cheap (`scripts/shift_stat_battery.py`; contract-index audit).
- I-191 `stage1-workflow-demo-v1` — stage1-workflow-demo-v1 — the 21 §11 Stage-1 exit, made runnable (`scripts/stage1_workflow_demo.py`; contract-index audit).
- I-192 `typed-rhi-v1` — typed-rhi-v1 — adversarial falsification: can a learned linear (`scripts/typed_decision_rhi.py`; tests/test_typed_decision_rhi.py).
- I-193 `typed-s1-v1` — typed-s1-v1: learned surface vs rules on a grader where rules CAN (`scripts/typed_s1_falsification.py`; tests/test_typed_s1_falsification.py).
- I-194 `world-rep-v1` — world-rep-v1 — D2 representation-selection experiment runner (`scripts/world_rep_task.py`; contract-index audit).
- I-195 `answerer-temporal-v1` — answerer-temporal-v1 — does temporal/provenance-aware resolution in (`eval/answerer_temporal.py`; tests/test_answerer_temporal.py).
- I-196 `e2e-procurement-v1` — AEAN-E2E — end-to-end entrepreneurial loop (e2e-procurement-v1) (`eval/e2e.py`; tests/test_e2e.py).
- I-197 `gate-difficulty-v1` — gate-difficulty-v1 — predeclared descriptive measurement probe (`eval/gate_difficulty.py`; tests/test_gate_difficulty.py).
- I-198 `indexer-gate-v1` — indexer-gate-v1 — predeclared paired experiment, frozen before any (`eval/indexer_gate.py`; tests/test_indexer_gate.py; tests/test_indexer_gate_harness.py).
- I-199 `indexer-quality-v1` — indexer-quality-v1 — predeclared validity probe (`eval/indexer_quality.py`; tests/test_indexer_quality.py).
- I-200 `init-sensitivity-v1` — init-sensitivity-v1 — predeclared paired experiment, frozen before any (`eval/init_sensitivity_v1.py`; contract-index audit).
- I-201 `learning-curve-v1` — learning-curve-v1 — predeclared paired experiment, frozen before any (`eval/learning_curve_v1.py`; tests/test_learning_curve_v1.py).
- I-202 `learning-curve-v2` — learning-curve-v2 — predeclared paired experiment, frozen before any (`eval/learning_curve_v2.py`; tests/test_learning_curve_v2.py).
- I-203 `loop-ablation-v1` — loop-ablation-v1 — predeclared experiment for the loop-transformer (`eval/loop_ablation.py`; tests/test_loop_ablation.py; tests/test_loop_ablation_v2.py).
- I-204 `loop-ablation-v2` — loop-ablation-v2 — predeclared convert-then-loop experiment, mirroring (`eval/loop_ablation_v2.py`; tests/test_loop_ablation_v2.py).
- I-205 `lr-schedule-v1` — lr-schedule-v1 — predeclared paired experiment, frozen before any training (`eval/lr_schedule_v1.py`; tests/test_lr_schedule_v1.py).
- I-206 `mass-001` — AEAN-MASS — multi-agent workflow comparison (mass-001) (`eval/mass.py`; tests/test_mass.py).
- I-207 `retrieval-temporal-v1` — retrieval-temporal-v1 — does temporally-aware retrieval close the (`eval/retrieval_temporal.py`; tests/test_retrieval_temporal.py).
- I-208 `schedule-borrow-v1` — schedule-borrow-v1 — predeclared paired experiment, frozen before any (`eval/schedule_borrow_v1.py`; tests/test_schedule_borrow_v1.py).
- I-209 `substrate-upgrade-v1` — substrate-upgrade-v1 — predeclared paired experiment, frozen before any (`eval/substrate_upgrade.py`; tests/test_substrate_upgrade.py; tests/test_substrate_upgrade_v2.py).
- I-210 `substrate-upgrade-v2` — substrate-upgrade-v2 — predeclared paired experiment, frozen before any (`eval/substrate_upgrade_v2.py`; tests/test_substrate_upgrade_v2.py).
- I-211 `substrate-upgrade-v3` — substrate-upgrade-v3 — predeclared paired experiment, frozen before any (`eval/substrate_upgrade_v3.py`; tests/test_substrate_upgrade_v3.py).
- I-212 `substrate-upgrade-v4` — substrate-upgrade-v4 — predeclared paired experiment, frozen before any (`eval/substrate_upgrade_v4.py`; tests/test_substrate_upgrade_v4.py).
- I-213 `eval-track-v1` — Local model evaluation track — one frozen protocol for deciding (`eval/track.py`; tests/test_eval_track.py).
- I-214 `x1-tiered-memory-v1` — x1-tiered-memory-v1 — predeclared experiment for doc 88 layer L2 (`eval/x1_tiered_memory.py`; tests/test_x1_tiered_memory.py).
- I-215 `x2-looped-deliberation-v1` — X2 looped-deliberation experiment (doc 88, protocol x2-looped-deliberation-v1) (`eval/x2_looped_deliberation.py`; tests/test_x2_looped_deliberation.py).
- I-216 `x3-async-runtime-v1` — x3-async-runtime-v1 — predeclared experiment for doc 88 layer L4 (`eval/x3_async_runtime.py`; tests/test_x3_async_runtime.py).
- I-217 `operator cockpit surface` — read-only FastAPI cockpit over ledger/approval/status reads (`scripts/cockpit.py`; tests/test_cockpit_program.py).
- I-218 `venture-decision-report renderer` — preregistered proposal/report rendering from the ledger (`scripts/venture_decision_report.py`; tests/test_decision_report_marketplace.py).
- I-219 `venture-cycle orchestrator` — venture workflow subcommand surface (`scripts/venture_cycle.py`; tests/test_aean.py).
- I-220 `disk-report surface` — untracked/scratch file inventory (`scripts/disk_report.py`; contract-index audit).
- I-221 `verify-out claim checker` — typed output verification (`scripts/verify_out.py`; contract-index audit).
- I-222 `device-audit` — static device/violation pattern audit (`scripts/device_audit.py`; contract-index audit).
- I-223 `stage2-status surface` — Stage-2 readiness rollup (`scripts/stage2_status.py`; tests/test_stage2_status.py).
- I-224 `long-horizon proving ground` — private long-horizon journal + proving surface (`scripts/long_horizon_agent.py`; tests/test_long_horizon.py).
- I-225 `release-check runner` — committed-ledger + contract sweep runner (`scripts/release_check.py`; contract-index audit).
- I-226 `approval-exec bounded executor` — executes approved items through bounded adapters (`scripts/approval_exec.py`; tests/test_approval_exec_spacing.py).
- I-227 `sync-inbound orchestrator` — channel sync into ledger/contacts (`scripts/sync_inbound.py`; tests/test_sync_inbound.py).
- I-228 `ingest-replies surface` — operator-coded reply ingest (`scripts/ingest_replies.py`; tests/test_ingest_replies.py).
- I-229 `research-adapter surface` — bounded research artifact adapter (`scripts/research_adapter.py`; contract-index audit).
- I-230 `private contact book` — alias+sha256 contact records, private-dir bound (`ops/contacts.py`; tests/test_contacts.py).
- I-231 `inbound processing pipeline` — drop-dir reply classification/state machine (`ops/inbound.py`; tests/test_inbound.py).
- I-232 `public-web-research briefs` — source-independence-clustered research briefs (`ops/web_research.py`; tests/test_public_research.py).
- I-233 `approvals queue machinery` — queued/decided approval records (`ops/approvals.py`; tests/test_approvals.py).
- I-234 `kernel Operator store` — event/approval/budget/receipt durable store (`ops/kernel.py`; tests/test_approvals.py).
- I-235 `decision_spine`, `validation_sprint` and `sleep_cycle` validate `--venture`/`--today`/`--as-of` at parse time — malformed ids and dates exit 2 with typed argparse errors instead of `ValueError`/`fromisoformat` tracebacks.
- I-236 `ops/inbound` VID-gates venture at `process`/`poll_dropdir`/`poll_imap` entry — typed `invalid_venture` outcomes — and `_store` raises on invalid ids as defense-in-depth for the private-store write boundary.
- I-237 `test_perturbed_registry_and_delayed_reopen` derives outcome `observed_at`/`known_at` from the runtime date — the delayed-event regression exercises the hardened `record_outcomes` chronology invariant regardless of calendar date.
- I-238 `aean.memory.fsync_dir` + fsynced committed writes — ledger `_append`, waitlist `_store`/`_note_seen`, inbound `_store`, long-horizon journal creation and recovery restores now flush and fsync file data (and the parent dir entry on creation/replace) before returning — a reported commit is durable (`aean/memory.py`; tests/test_ledger_read.py, test_inbound.py, test_landing_waitlist.py).

- I-239 `ucr-lifecycle-scenarios-v1` frozen lifecycle qualification surface -- 20 scenario replay/failure/recovery receipts (`scripts/ucr_lifecycle_qualification.py`; audit result artifact).
- I-240 `ucr-evidence-adjustment-scenarios-v1` frozen evidence-adjustment surface -- validated-basis filtering, threshold, malformed-candidate and abstention cases (`tests/test_evidence_adjustment.py`; audit result artifact).
- I-241 `ucr-outcome-decision-scenarios-v1` frozen outcome-to-decision surface -- operator-confirmed outcomes alter a later synthetic decision while unconfirmed arms do not (`tests/test_outcome_to_decision.py`; audit result artifact).
- I-242 append-only `VentureWorkspace.confirm_result` -- operator confirmation preserves the original result basis and links `confirms_result` without mutation (`aean/memory.py`; tests/test_outcome_to_decision.py).
- I-243 lazy ledger-backed UCR belief source -- validated outcome history is read at decision time without a second authoritative outcome database (`ops/cognitive_runtime.py`; audit outcome-decision evidence).
- I-244 evidence-conflict surfacing -- `validate_cycle_spec` carries evidence conflicts into grounding output and operator-resolution flags (`ops/cognitive_runtime.py`; lifecycle qualification evidence).
- I-245 cross-store stale-write regression harness -- ledger append, JSON registry replace, send counters and IMAP watermarks fail closed on intervening writes (`tests/test_store_staleness.py`).
- I-246 bounded `business-state-ownership-contract-v1` owner -- kernel-SQLite append-only normalized business-state service with provenance/temporal/conflict/privacy/idempotency/immutability validation and explicit absent/stale/corrected-source semantics (`ops/business_state.py`; `tests/test_business_state_contract.py`).
- I-247 `business-state-source-reader-v1` -- explicit read-only physical source resolution and fingerprinting for bounded kernel-SQLite, kernel-artifact and venture-JSONL records, with unsupported logical records fail-closed (`ops/business_state_sources.py`; `tests/test_business_state_integration.py`).
- I-248 business-state failure/recovery integration gate -- kernel tip staleness, financial reversal, JSONL correction, append-only recovery, cross-venture/unsupported rejection and corrupted-ledger failure are measured against real local stores (`tests/test_business_state_integration.py`).
- I-249 `venture_decision_report`, `go_live_preflight` and `build_landing` validate `--venture` against `VID_RE` at parse time — the last `--venture`-to-path interpolation sites now exit 2 with typed argparse errors instead of traversal or unhandled `ValueError` tracebacks.
- I-250 size-bounded remote response reads — `env/edgar._get` (64MB, covers SEC's largest public JSON), `aean/escalation.HTTPEndpointAdapter` and `aean/weights.ExternalK3Provider` (16MB each) read at most `_MAX_RESPONSE + 1` bytes and fail closed with `ValueError`/`endpoint error` on overflow instead of buffering unbounded remote bytes (`tests/test_edgar_boundaries.py`, `tests/test_aean.py`, `tests/test_k3_parity.py`).
- I-251 unmigrated-surface disposition sweep — every remaining flagged tenant surface classified by call path into schema constructors, guard machinery, transitively-guarded helpers, `mode=ro` documented primitives or synthetic/demo code, with `ops/recovery.py` recorded as an inherently cross-tenant whole-store primitive (`docs/73_TENANT_DATA_SURFACE_V1.md` §"Unmigrated-surface disposition").

## D. Residual gap — what this inventory does and does not establish

- The fixed-weakness count (535) is enumerated and tranche-verified; it crosses the owner's 100-weakness floor, but the broader architecture audit is not thereby complete — Section B still records open boundaries that need evidence or operator decisions.
- The improvement registry (251) now enumerates the hardening-arc additions (I-1–I-109, I-235–I-251) plus the WP-era shipped surfaces (I-110–I-234), each `[REPO]`-verified to a module + test file or contract/architecture audit — the 200-item count is crossed at one-entry-per-surface granularity. This is an existence-verified capability registry, not a claim that the surfaces are production-proven or externally exercised.
- Every fixed item's verification is `[MEASURED]` in its tranche's PLAN_STATUS entry; this document re-ran nothing. Open items in Section B are declared, not hidden.
