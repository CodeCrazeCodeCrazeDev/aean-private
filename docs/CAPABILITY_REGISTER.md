# AEAN capability register (reconciled 2026-11-06)

Statuses: UNIMPLEMENTED / PARTIAL / IMPLEMENTED-UNTESTED /
SIMULATOR-QUALIFIED / QUALIFIED-FOR-SCOPE / REAL-WORLD-PILOT-QUALIFIED.

Every row states five things separately — they are not interchangeable:
**implementation** (code exists), **test evidence** (suite coverage),
**eval artifact** (a saved measurement), **scope** (where the claim
holds), and **missing proof** (what would change the status). A status
never exceeds its evidence: QUALIFIED-FOR-SCOPE means the bounded
software path is test-covered, not that real-world ability is proven.
`real_ability` stays `unmeasured` in `ops/entrepreneur_capabilities.py`
for all 20 catalog areas — that is the honest global position.

## Discovery & opportunity

| Capability | Status | Code + tests | Eval artifact | Scope | Missing proof |
|---|---|---|---|---|---|
| Record dated, provenance-typed evidence | QUALIFIED-FOR-SCOPE | `aean/memory.py` VentureWorkspace; `ops/jsonl_bridge.py`; `test_venture_workspace_audits_draft_to_outcome`, `test_jsonl_bridge.py` | `data/ventures/reply-time.jsonl` (13 events, hash chain) | local JSONL + kernel import | source authenticity still needs human verification |
| Problem recognition (pain gate) | QUALIFIED-FOR-SCOPE | `ops/entrepreneur.py` pain_gate; operator tests | — | blank/negative pains rejected | prospective opportunities checked against outcomes |
| Customer discovery | IMPLEMENTED-UNTESTED | `scripts/customer_interview.py`, `ops/customer.py`; `test_customer_workflow.py` | — | personas + intake only | real consenting participants and logged interviews |
| Competitor/market research | QUALIFIED-FOR-SCOPE | `ops/web_research.py`, `scripts/research_web.py`; `test_public_research.py` | `data/research-output/research-*.json` | bounded GET, dated snapshots, draft claims | decisions measurably improved by the research |
| Opportunity scoring (score × confidence) | QUALIFIED-FOR-SCOPE | `entrepreneur.score_opportunity` | — | heuristic separation | calibration against realized opportunity outcomes |
| Segmentation / competitor map | PARTIAL | `saturation_discount` in `revenue.py` | — | synthetic saturation only | a real dated competitor map |

## Offering & business design

| Capability | Status | Code + tests | Eval artifact | Scope | Missing proof |
|---|---|---|---|---|---|
| Solution/pivot/kill mechanics | QUALIFIED-FOR-SCOPE | `entrepreneur.kill/pivot/propose_solution` | — | mechanics + audit | real ventures actually killed/pivoted with measured consequences |
| Value-prop / offer design | PARTIAL | `CommercialCycle.draft_offer` (scope, criteria, price, versions) | `test_commercial.py` | operator-reviewed one-time service offers | real customer response to a drafted offer |
| Pricing | IMPLEMENTED-UNTESTED | `evaluate_offer` (price −20%, labour +50% stress; zero-WTP blocks paid offer) | `test_commercial.py` | bounded offer evaluation | market-tested pricing |
| Product spec→deploy | UNIMPLEMENTED | draft artifacts only; `external_actions=0` | — | — | any deployed artifact and its incident record |

## Evidence & learning

| Capability | Status | Code + tests | Eval artifact | Scope | Missing proof |
|---|---|---|---|---|---|
| Assumption prioritization | QUALIFIED-FOR-SCOPE | `choose_experiment` (cheapest falsification) | — | heuristic ranking | experiments that actually falsified/confirmed cheaply |
| Experiment design (baseline/stop/preregister + optional causal-assignment metadata) | QUALIFIED-FOR-SCOPE | VentureWorkspace `draft_experiment`/`experimental_design`; review gate before outcomes | `reply-time.jsonl` proposal/review chain; `test_experimental_design.py` | draft-first workflow; metadata is declaration, not proof of assignment or delivery | preregistered randomized/observational predictions at scale with real delivery and attrition records |
| Metric statistical-precision screening | QUALIFIED-FOR-SCOPE | `ops/power.py`, `ops/metric_power.py`, `scripts/venture_metric_power_audit.py`; readiness/report integration; `test_power.py`, `test_metric_power_audit.py` | `data/venture_metric_power_audit.json` | read-only single-proportion Wilson precision screen, normal-approximation planning helpers and cluster effective-sample arithmetic; `min_n` remains a registered count floor | endpoint-specific exact power analysis, pilot-estimated dependence/missingness and independent statistical review before collection scale-up |
| Conditional denominator dependency disclosure | QUALIFIED-FOR-SCOPE | `ops/learning_readiness.py`; decision-report/founder-tick/status rendering; `test_learning_readiness.py`, `test_founder_tick.py`, `test_program_status.py` | live scan: `problem_confirm_rate`/`pilot_optin_rate` denominator feed 0, selector shared with closed `reply_rate` numerator | exact present-tense selector-equality context; downstream n recomputed directly; lifecycle state unchanged | no attainability forecast, closure recommendation, new outreach authorization, join-aware causal inference or proof that future replies cannot arrive |
| Demand validation | UNTESTED | `scripts/venture_cycle.py` end-to-end | `reply-time.jsonl`: prereg 0.55 = realized 0.55 (n=20 public reviews) | one weak-tier real loop | customer interviews / conversion evidence |
| Forecasting w/ uncertainty | SIMULATOR-QUALIFIED | `belief/forecaster.py`, wm heads | forecast isolation: persistence > neural on 18/19 fields | synthetic env fields | real-domain calibrated forecasts |
| Statistical belief layer (per-field persist/EWMA/delta + residual-CUSUM) | QUALIFIED-FOR-SCOPE | `belief/summary.py` `Obs`/`BeliefSummary`/`metric_stream`/`summarize`; `test_belief_summary.py` (15 tests); read-only `beliefs` stage in `scripts/sleep_cycle.py` | live run on `reply-time.jsonl` (2026-11-08): `responsiveness_mention_rate` n=1, persist 0.55, reported_by_source | venture-metric streams; shift flag is a hint not a gate | real decisions routed by belief summaries |
| Causal reasoning | SIMULATOR-QUALIFIED | `causal.py` do()/counterfactual; `causal_discover.py` proposals | — | declared-graph toy estimator | identifiability vs confounding on real data |
| Learning from outcomes | QUALIFIED-FOR-SCOPE | `prediction_errors`, append-only corrections | — | recorded compare/update | repeated measured improvement on fresh decisions |
| Evidence-grounded QA | PARTIAL | `ops/workspace_review.py`, `ops/evidence_review.py`; `test_workspace_review.py`, `test_reply_time_review.py` | `data/local_model_battery.json`: reader acc 0.75, abstention 1.0, citations 1.0, **conflict surfacing 0.0** | typed facts only; free-text claims cannot ground answers | conflict surfacing; arbitrary-prose grounding |
| Forward-tested decisions (Tier-3) | IMPLEMENTED-UNTESTED | `eval/tier3.py`; `test_tier3_*` (post-horizon leak rejected, staleness bound + disclosure added 2026-11-06) | — | append-only paper ledger | real decisions matured at 6/12/24 months |

## Commercial execution

| Capability | Status | Code + tests | Eval artifact | Scope | Missing proof |
|---|---|---|---|---|---|
| Offer versioning & counteroffers | QUALIFIED-FOR-SCOPE | `CommercialCycle` offer versions | `test_commercial.py` | operator-reviewed records | real negotiation outcome |
| Sales (acceptance records) | IMPLEMENTED-UNTESTED | `record()` acceptance/decline | — | journal entry only | a real accepted offer |
| Payment/refund reconciliation | QUALIFIED-FOR-SCOPE | `money()` decimal, unique source txns, rejection paths | `test_commercial.py` | manual records | live provider + statement reconciliation |
| Delivery acknowledgment | IMPLEMENTED-UNTESTED | delivery/follow-up record kinds | — | journal entry only | real delivery acceptance |
| Support/retention indicators | PARTIAL | support records, distinct repeat-paid indicator | — | records only | resolved real issues and mature cohorts |
| Marketing/distribution channel | UNIMPLEMENTED | — | — | — | any real channel (requires approval) |
| Recorded cash contribution | PARTIAL | `CommercialCycle.report` | `test_commercial.py` | explicit caveat: not complete profit | full cost/tax/overhead accounting |
| Outcome-package catalog (versioned, claim-gated) | QUALIFIED-FOR-SCOPE | `ops/package_registry.py`, `ops/claim_graph.py`; `test_package_work_orders.py`, `test_claim_graph.py` | `stage1-workflow-demo-v1` artifacts | synthetic catalog only | one real listed package + real transaction |
| Quotes & work orders (consent→authorization→acceptance) | QUALIFIED-FOR-SCOPE | `ops/quotes.py`, `ops/work_orders.py`, `ops/authorization.py`; `test_quotes_disputes.py`, `test_authorization.py` | `stage1-workflow-demo-v1` replay | synthetic workflow | real customer work order end-to-end |
| Disputes & settlement recommendations | QUALIFIED-FOR-SCOPE | `ops/disputes.py`, `ops/settlement.py`; `test_quotes_disputes.py`, `test_settlement.py` | — | recommendation-only records | a real dispute and settlement instruction |
| Connector reputation (receipt-derived) | QUALIFIED-FOR-SCOPE | `ops/connectors.py` `reputation()`; `test_connectors.py` | — | declaration layer, `min_receipts=5` | real receipt volume before reputation means anything |

## Economics & resources

| Capability | Status | Code + tests | Eval artifact | Scope | Missing proof |
|---|---|---|---|---|---|
| Unit economics hard gate | QUALIFIED-FOR-SCOPE | `unit_economics` + stress; base+stress both required | — | per-offer evaluation | validated against real unit economics |
| Cash/budget caps | QUALIFIED-FOR-SCOPE | `controls.spend`, kernel NULL/0 caps | — | local budget enforcement | reconciliation to real statements |
| Capital allocation | SIMULATOR-QUALIFIED | `allocate()` EV/conf/optionality ranking | — | per-venture rows | real capital deployed with outcomes |
| Financing | UNIMPLEMENTED | — | — | — | — |
| Global capacity allocation | UNIMPLEMENTED | effort caps per case only | — | — | real staff/capacity optimization |

## Delivery & organization

| Capability | Status | Code + tests | Eval artifact | Scope | Missing proof |
|---|---|---|---|---|---|
| Task/delegate w/ receipts | QUALIFIED-FOR-SCOPE | kernel tasks + receipts, dep ownership | `test_evidence_chain.py`, `test_operator.py` | local operator | multi-party real delegation |
| Supplier/hiring/leadership | UNIMPLEMENTED | — | — | — | human-dependent by design |

## Strategy & adaptation

| Capability | Status | Code + tests | Eval artifact | Scope | Missing proof |
|---|---|---|---|---|---|
| Decisions under uncertainty | SIMULATOR-QUALIFIED | `sandbox_decide` gates; PUCT/rules bakeoff | `data/canonical_verdict.json`, `data/ranker_ordering_eval_defer*.json` (trt_w06_defer: ToM +0.39/+0.21, citizens exact ties) | paired synthetic episodes | realized decision outcomes |
| Kill/pivot/closure | QUALIFIED-FOR-SCOPE | `entrepreneur.kill/pivot`; stop rules in proposals | — | mechanics | measured real closures |
| Defer/abstain | QUALIFIED-FOR-SCOPE | `commit=False` paths; `puct_defer` observable-field gate | `data/defer_probe.json`, ordering eval ties | defer is honest, not competence | calibrated defer on real distribution shift |

## Model capability (the "AI" claims, held to the same standard)

| Capability | Status | Code + tests | Eval artifact | Scope | Missing proof |
|---|---|---|---|---|---|
| Text backbone forward/generation | IMPLEMENTED; quality = FLOOR on QA, PARTIAL on tool-emission | `KimiK3Backbone`, `generate.py`; `test_kimi_backbone.py` | `local_model_battery_toolv3.json`: fenced tool calls emit + execute (0.364 nonvacuous); QA/document tasks still at floor — boundary measured in `data/milestone_lm_sft_v1.json` | mechanics + emission contract verified | context-grounded extraction (falsified at this scale) |
| Tool-use loop | machinery QUALIFIED-FOR-SCOPE; hybrid arm PARTIAL-QUALIFIED; model arm PARTIAL | `aean/toolcall.py`; `aean/grounding.py`; `training/tool_sft.py`; scripted arm 11/11 | `local_model_battery_hybrid_toolv3.json` + `toolv6_hybrid.json`: hybrid nonvacuous 0.636 = measured plateau (v5 diversity regressed to 0.40, v6 recovered with new composition — send_email→unknown_tool routing gained, draft/workflow lost); routing interventions trade cases not counts | permission refusal verified independent of fluency; arg provenance logged; routing plateau is capacity-bound at 2.3M | routing beyond plateau needs model capacity, not data |
| Document QA (model) | NEGATIVE-RESULT (boundary measured); hybrid verifier QUALIFIED as confabulation gate | `training/evidence_sft.py` SFT campaign v3–v7; `aean/grounding.answer_supported` | v3 battery: abstains_when_required 1.0 but abstains on everything; fact-only arm produces perfect answer form with memorized (wrong) content — grounding never forms; hybrid battery: verifier refused all 8 garbled drafts, missing_abstention 2→0 vs raw model; boundary doc: `data/milestone_lm_sft_v1.json` | abstain collapse mechanism measured; verify-or-abstain gate measured to refuse unverifiable drafts | context-grounded extraction at this scale |
| Structured recommendation (model) | UNTESTED | — | stage-0 model: 0.0 acc / 0.0 compliance | — | contract-compliant correct recommendations |
| Structured recommendation (rules) | QUALIFIED-FOR-SCOPE | `RulesAdapter` -> shared `gate_decision` stack | 1.0 acc / 1.0 compliance on the 8 synthetic cases (by construction — gates encode labels; fresh cases needed for blind claim) | deterministic adapter | accuracy on cases not designed around the gates |
| Vision pathway | PARTIAL | `aean/moonvit.py` (448M safetensors on disk) + untrained adapter | probe NOT RUN (insufficient free RAM) | pretrained features in, random projection out | a run + task-quality evidence |
| External K3 endpoint | IMPLEMENTED-UNTESTED | `ExternalK3Provider` (needs `AEAN_K3_ENDPOINT`) | — | adapter only | authorized endpoint + provider audit |
| Long-document analysis | PARTIAL | `longctx.encode_windows` (windowed ≠ long context) | retrieval recall: lexical 0.9 vs embed 0.2 | machinery only | quality at real document scale |
| Planning (PUCT/ranker) | SIMULATOR-QUALIFIED | `planner.py`, `ranker.py` | canonical + ordering evals above | synthetic regimes only | prospective real-decision value |
| CUDA/GPU correctness | NOT VERIFIED | `device_audit.py` (static heuristic) | — | no CUDA hardware on this box | actual hardware run |

## Protection & limits

| Capability | Status | Code + tests | Eval artifact | Scope | Missing proof |
|---|---|---|---|---|---|
| Consent before contact | QUALIFIED-FOR-SCOPE | `contact_consent` gate + `revenue.lead` | tests | scoped consent records | real consent enforcement end-to-end |
| Injection defense | PARTIAL | `scan_untrusted` on every answer; quarantine flags | `test_public_research.py` | heuristic phrases | not a promise to catch every malicious input |
| Auto-pause / kill-switch | QUALIFIED-FOR-SCOPE | `controls.monitor`; paused venture refuses interviews | tests | local pause | — |
| Source-version freshness | QUALIFIED-FOR-SCOPE | review fingerprints, stale-rejection | `test_evidence_versions.py` | reviewed-version checks | authenticity/independence of sources |
| Legal entity / signatory | IMPLEMENTED-UNTESTED | `controls.set_entity` + commit review queue | — | records only | qualified legal review; real authority |
| Secrets/credential handling | PARTIAL | no secrets in artifacts (rule) | — | hygiene rule only | a real vault + scoped credentials |

Checkpoint gate notes (2026-11-08, `scripts/forgetting_regression.py`
vs frozen suite `data/forgetting_suite.json`, baseline
`data/bakeoff_ckpt_19f.pt`): `bakeoff_ckpt_19f_ws.pt` PASS (no
regressions, logit_drift_max ~3.106); `k3_canonical_ckpt.pt` PASS
(drift ~1.6e-05); `align_ckpt.pt` NOT GATABLE — legacy checkpoint
format, `load_any_checkpoint` raises `KeyError: 'cfg'` (format/integrity
issue, not a capability verdict). Pass is a gate input only — no
checkpoint was promoted. Eval-track bookkeeping: the three
2026-11-07 `trt_w06_defer` runs are complete (s5101/s5202 ADVANCE,
s5303 NO-ADVANCE); `20261105-202431_random-puct_..._voi_frozen.partial`
remains a stale incomplete artifact (valid JSON, `finished_at` absent,
n_cells=0) — not a completed run and not evidence.

## Cross-cutting provenance rules

simulated ≠ observed; zero WTP is data not missing; losses stored equal
weight; VERIFIED = supported only (all provenance classes); a score or
certificate never grants external-action permission.

## Addendum — landed 2026-11-06 → 2026-11-16 (not yet reconciled into rows above)

| Capability | Status | Code + tests | Eval artifact | Scope | Missing proof |
|---|---|---|---|---|---|
| Tenant isolation (org ownership + guarded reads) | QUALIFIED-FOR-SCOPE | `ops/tenant_access.py`, `ops/tenant_surface.py`, kernel `tenant_readable_ventures`; `test_tenant_access.py`, `test_tenant_data_access.py` | — | structural scoping on local stores | production multi-tenant qualification; cross-principal adversarial evidence |
| Immutable double-entry journal | QUALIFIED-FOR-SCOPE | `ops/financial_journal.py`, `scripts/financial_journal.py`; `test_financial_journal.py` | `docs/71_FINANCIAL_JOURNAL_V1.md` | local venture ledger, no real money | accounting-system integration; a real transaction |
| Second backbone route (nanbeige4_1) | IMPLEMENTED-UNTESTED | `aean/nanbeige.py`, `aean.config.nanbeige4_1()`, `build_model` dispatch, `scripts/nanbeige_snapshot.py`; `test_nanbeige_backbone.py` | `weights_status: missing` | wrapper + plumbing only | `data/nanbeige4_1/` weights; one measured output |
| Marketplace entitlement lifecycle | QUALIFIED-FOR-SCOPE | `ops/entitlements.py`; `test_entitlements.py` | `docs/70_ENTITLEMENT_LIFECYCLE_V1.md` | local entitlement records | a real purchase/entitlement |
| Encrypted business-data recovery drill | QUALIFIED-FOR-SCOPE | `ops/recovery.py`, `scripts/recovery_drill.py`; `test_recovery.py` | `docs/69_BUSINESS_DATA_RECOVERY_DRILL_V1.md` | fixture roundtrip + tamper-fail | real-loss rehearsal; production-grade durability |
| Environment-B transfer instrument (tanks) | IMPLEMENTED-UNTESTED | `env/tanks.py`; `test_tanks.py` | — | instrument pinned working | a transfer experiment run (D10) |
