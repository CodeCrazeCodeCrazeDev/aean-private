# Megaplan status board

Tracks execution of `docs/MEGAPLAN.md`. Updated after every work
package. Evidence labels: `[MEASURED] [REPO] [USER] [EST] [NOT RUN]`.

## Phase 0 — Safety baseline

| WP | Status | Notes |
|---|---|---|
| WP-0.1 .gitignore + secret scan | **done** | scan: 0 hits over 422 staged files `[MEASURED]` |
| WP-0.2 baseline commit + tag | **done** | `af1e02e`, tag `pre-megaplan-baseline` `[MEASURED]` |
| WP-0.3 private GitHub backup | **blocked** | `gh` absent; GCM has a cached github.com credential. Needs operator-created empty private repo URL — see `docs/OPERATOR_INBOX.md` |
| WP-0.4 disk inventory | **done** | `docs/disk-inventory.md` — 33 files ≥8 MB, free 9.07 GB `[MEASURED]`; awaiting operator dispositions |
| WP-0.5 packaging + pins | **done** | `ops*/awi*/belief*/cockpit*` added to packages; extras `console`,`local-llm`,`dev`; `requirements.lock.txt` (observed env); `pytest.ini` with `live` marker |
| WP-0.6 baseline test run | **done** | **933 passed in 533 s, 0 failures** `[MEASURED]` (docs said 862 — suite grew); slowest `test_learned_reward_rollout` 51 s |
| WP-0.7 plan-in-repo files | **done** | this file + MEGAPLAN/OPEN_QUESTIONS/OPERATOR_INBOX/DECISIONS + `.devin/rules/megaplan-guardrails.md` |

## Phase A — Founder cockpit

| WP | Status | Notes |
|---|---|---|
| WP-A1 `ops/ledger_read.py` | **done** | 13 tests; both hash steps + id bindings replayed `[MEASURED]` |
| WP-A2 `cockpit/` app | **done** | 7 tests; FastAPI 127.0.0.1, PBKDF2 auth, GET-only `[MEASURED]` |
| WP-A3 `aean-beta` venture init | **done** | 15-event ledger verified; positioning + 4 draft experiments `[MEASURED]` |
| WP-A4 market brief | **done** | `aean-beta-market-brief.md` — verbatim-quote evidence from pinned snapshots `[MEASURED]` |

## Phase B — Controlled real-world loop

| WP | Status | Notes |
|---|---|---|
| WP-B1 `ops/contacts.py` | **done** | alias + sha256 only in ledger; suppression wins; 7 tests `[MEASURED]` |
| WP-B2 `ops/approvals.py` | **done** | hash-bound payloads, operator-only decide, idempotent execute, orphan-receipt audit; 13 tests `[MEASURED]` |
| WP-B3 `ops/providers/email_smtp.py` + send guard | **done** | dry-run default; caps/spacing/copylint/List-Unsubscribe; post-DATA ambiguity → `unknown`, never silent resend; 8 tests `[MEASURED]` |
| WP-B4 inbound replies (IMAP + drop-dir) | **done** | bounce/auto/opt-out/human/quarantine classes; injection scan; alias+≤280-char excerpt to ledger, raw in `data/private/`; 7 tests `[MEASURED]` |
| WP-B5 landing builder + Netlify adapter | **done** | deterministic build → manifest.json; deploy binds manifest+zip sha, refuses divergence; dry-run without token; 7 tests `[MEASURED]` |
| WP-B6 waitlist ingestion | **done** | consent-checked, honeypot drop, dedup by source+email_sha, `inbound_optin` basis → contact alias; CSV + `forms_pull`-gated API `[MEASURED]` |
| WP-B7 metrics + founder tick + weekly report | **done** | `aean-beta-metrics.json` registry; Wilson intervals; close goes through `record_result` guards; tick emits cards only; `approval_exec.py` is the sole provider door + receipt→ledger send sync; `/approvals` decide-only UI (CSRF) + `/weekly`; 8 tests `[MEASURED]` |

## Phase C — Brain assist + investor evidence

| WP | Status | Notes |
|---|---|---|
| WP-C1 `ops/brain.py` + `ops/redact.py` + `ops/verify_out.py` | **done** | scripted/local/remote backends; remote refuses without opt-in+price+budget; PII-redact proven against stub; llm_calls chain-logged; async brain_jobs + worker; 10 tests `[MEASURED]` |
| WP-C2 FounderBench v1 + bake-off | **done** | `founder-bench-v1` frozen (24/12/16/QA/8); thresholds predeclared in script. `[MEASURED]` **rules ships all 5 skills** (S1 acc .917, S2 1.0, S4 acc .60 + abstention 1.0); qwen_raw/hybrid **not_measured** — local backend refused all 68 calls/arm at the ≥1.5 GB RAM gate (~1.1–1.3 GB free on this box) — artifact records `backend_status` so refusals can't be misread as scores. Assist stays off for LLM skills until a run with free RAM measures them |
| WP-C3 demo + data room | **done** | `demo_rehearse.py` golden path on `demo-synth` closes end-to-end (4 tests); `docs/dataroom/` generated, every number hash-pinned, claims lint clean `[MEASURED]` |
| WP-C4 release freeze `beta-a` | code done, tag held | `release_check.py` → `go:true` (4 ledgers verify, 0 orphan receipts, 97 focused tests, lint clean) `[MEASURED]`; tag waits for Gate-B real-world exit |

## Baseline measurements

- Full suite baseline: **933 passed / 0 failed in 533 s** `[MEASURED]`.
- Focused tier (release gate): **97 passed in 52 s** `[MEASURED]`.
- Free disk: 9.07 GB `[MEASURED]` (was ~1.5 GB during earlier planning).
- 2026-11-12 baseline-delta fixes: `test_metrics_tick` hardcoded `TODAY="2026-11-11"` → now derives dates relative to the real clock (`record_result` rejected observed_at < created_at every day after the 11th); `test_staged_restart` subprocess `timeout=30` → `120` (interpreter startup under load). Focused run: **12 passed in 199 s** `[MEASURED]` — both former failure classes gone; full suite expected 1167/0 `[NOT RUN]`.

## Addendum — four-faces unification (2026-11-12, outside MEGAPLAN WP order)

Operator-directed parallel workstream; runs ahead of the `beta-a`
WP-B real-world gate. Catalog/declaration machinery only — no
external actions, no provider calls, nothing sent or spent.

| Item | Status | Notes |
|---|---|---|
| `docs/22_ONE_SPINE_FOUR_FACES.md` | done | as-built map of the four framings onto existing modules; complements `docs/21_UNIVERSAL_AEAN_DESIGN.md` (target) — note 21 and `ops/outcome_package.py` are a separate in-flight workstream, left untracked |
| `docs/23_CAPABILITY_GAP.md` | done | register rows re-sorted by face; missing proof named per stage of 21 §11 |
| `docs/CONNECTOR_CONTRACT_V1.md` + `ops/connectors.py` + `tests/test_connectors.py` | done | `connector-contract-v1` registry: spec validation, lifecycle state machine, kernel-permission preflight, reputation derived from `tool_receipts` (never stored). **37 passed** `[MEASURED]` |
| `docs/PACKAGE_WORK_ORDER_V1.md` + `ops/package_registry.py` + `ops/work_orders.py` + `tests/test_package_work_orders.py` | done | `package-registry-v1` listing lifecycle (eligibility-gated) + `work-order-v1` state machine (consent/kernel-receipt/acceptance/verified-outcome/settlement-ref gates, idempotent quotes, version pinning). **21 passed** `[MEASURED]`. Depends on untracked `ops/outcome_package.py` + `aean/local_model_v2.py` (separate in-flight workstream) |
| `docs/CLAIM_GRAPH_V1.md` + `ops/claim_graph.py` + `tests/test_claim_graph.py` | done | `claim-graph-v1`: claim lifecycle + dependency invalidation; package eligibility now registers claims and `purchasable()`/`quote()` fail closed on stale deps. **33 passed** `[MEASURED]` (12 new + 21 regression) |
| `scripts/stage1_workflow_demo.py` + `tests/test_stage1_demo.py` | done | `stage1-workflow-demo-v1`: the 21 §11 Stage-1 exit — one package through the full synthetic workflow (list → quote → consent → kernel receipt → accepted → verified outcome → settled), ops.jsonl + `--replay` re-execution diff. **1 passed** `[MEASURED]` |
| `ops/authorization.py` + `tests/test_authorization.py` | done | `authorization-v1`: dedicated operator authorization receipts (issue/verify/revoke/expiry, hash-chained events); work-order `executing` accepts `authorization_id` as an alternative to `tool_receipts`. **25 passed** `[MEASURED]` (4 new + 21 regression) |
| `ops/manual_outcome.py` + `tests/test_manual_outcome.py` + `docs/STAGE2_RUNBOOK.md` | done | `manual-outcome-v1`: Stage-2 record layer (consent/delivery/outcome/reopen) producing settlement_candidate-compatible outcomes. **7 passed** `[MEASURED]`. Stage-2 exit itself = operator-run real outcome — see runbook for required inputs |
| `ops/quotes.py` + `ops/disputes.py` + `tests/test_quotes_disputes.py` + `docs/QUOTE_DISPUTE_V1.md` | done | `quote-v1` immutable priced offers (accept → pinned work order) + `dispute-v1` objection/resolution records (refund = recommendation, `payment_executed: False` always). **12 passed** `[MEASURED]` |
| `ops/audit_emit.py` + emit wiring across all registries + `tests/test_audit_emit.py` | done | every catalog mutation (quote/WO/package/claim/connector/dispute/manual_outcome) optionally emits hash-chained kernel events when bound to an Operator; unbound mode unchanged. **96 passed** `[MEASURED]` (2 new + 94 regression across 6 files) |
| `cockpit/app.py` `/marketplace` + `templates/marketplace.html` + `tests/test_cockpit.py` | done | read-only catalog view (packages/quotes/WOs/disputes/claims/connectors/manual records) over `data/marketplace/`; corrupt files render as errors. **10 passed** `[MEASURED]` |
| `ops/settlement.py` + `tests/test_settlement.py` | done | `settlement-v1`: typed settlement instruction at settlement_candidate — amount/currency/payee-alias/rail/basis, `payment_executed: False` structural, one per WO, verified_observed re-checked. **5 passed** `[MEASURED]` |
| `ops/marketplace_bridge.py` + approvals kinds + `approval_exec`/`queue_approval` wiring + `tests/test_marketplace_bridge.py` | done | `marketplace-bridge-v1`: founder loop proposes `quote_issue`/`quote_accept` through the approval queue; executors re-validate (stale claims fail closed at execute); `scan_for_proposals` emits founder_tick-shaped cards; `pending_marketplace` is the queue view. **6 passed** `[MEASURED]` |
| `tick_marketplace` + `scripts/marketplace_tick.py` + `docs/24_CONTRACT_INDEX.md` | done | proactive entrepreneur pass: scans listed packages × customers, files idempotent quote_issue proposals (`--customers`/`--customers-file`, `--max-new` cap). Contract index maps all protocol ids → spec/module/tests/face. **6 passed** `[MEASURED]` |
| `aean/local_model_v2.py` + `ops/outcome_package.py` + `docs/20` + `docs/21` + fresh-100 evals | **done** | committed `1e7a072` (the "separate in-flight workstream" noted above — resolves the untracked dep of `package_registry`/`work_orders`). local-v2 fresh-100: controlled 0.85 vs raw 0.00, 0 external actions, but conflict_correction 0.0 + 10 unsupported -> `eligible_for_default:false` `[MEASURED]`; claim-ledger arm passes all gates `[MEASURED]`; **21 tests pass** `[MEASURED]` |
| Full suite `pytest tests` (post marketplace-tick) | **1163 passed, 4 failed** `[MEASURED]` 1281s | failures are pre-existing baseline deltas, NOT session regressions: `test_metrics_tick` ×2 = date-rollover bug (`TODAY="2026-11-11"` hardcoded vs real `created_at`=2026-11-12 → `record_result` rejects observed_at<created_at); `test_staged_restart` ×2 = subprocess 30s timeout under load (kernel.py untouched). All ~160 session tests green in focused runs |
| Baseline-failure remediation | **both fixed** `[MEASURED]` | `test_metrics_tick`: parallel workstream made TODAY dynamic — verified passing. `test_staged_restart`: child now loads kernel.py standalone (importlib stub) bypassing ops/__init__ eager imports — **4 passed** in 106s (was >120s timeout). `marketplace_candidates` + agent_loop integration: **7 passed** `[MEASURED]` |
| `sleep_cycle` marketplace stage + `tests/test_sleep_cycle.py` | done | `stage_marketplace`: read-only catalog health (states, invalidating claims, stale listed deps, disputes, WO/quote counts) feeding recommendation reasons; `--marketplace` flag, getattr-default for Namespace callers. **2 passed** `[MEASURED]` (marketplace + end_to_end) |
| `venture_decision_report` marketplace section + `tests/test_decision_report_marketplace.py` | done | optional "Marketplace & approvals" section reusing `stage_marketplace` + kernel pending queue; `--marketplace`/`--db` flags; renders nothing when absent. **2 passed** `[MEASURED]` |
| `weekly_report` marketplace section + `tests/test_weekly_report_marketplace.py` | done | "## Marketplace" section reusing `stage_marketplace` (`--marketplace` flag); render-level tests. **2 passed** `[MEASURED]` |
| `scripts/founder_tick.py` marketplace proposals + `tests/test_founder_tick_marketplace.py` | done | `marketplace_cards()`: listed packages × eligible contact aliases → proposal cards in tick output; `--marketplace` flag; absent/corrupt → empty/error card. **2 passed** `[MEASURED]` |
| `scripts/stage2_status.py` + `tests/test_stage2_status.py` | done | `stage2-status-v1`: per-WO runbook position (records, settlement_ready, next_step) — read-only. **2 passed** `[MEASURED]` |
| `ops/outcome_orders.py` + `ops/outcome_order_screen.py` + `scripts/outcome_order{,_demo,_e2e,_e2e_v2}.py` + `tests/test_outcome_orders.py` + `docs/22–24_OUTCOME_*` + `evaluation/outcome_order_e2e_v{1,2}` + cockpit `/orders/{v}/{o}` | **done** | audited Outcome Package order lifecycle (quote→authorize→execute→deliver→review→outcome→settlement): evidence corrections pause orders + cancel tasks via dependency rows, consent withdrawal/expiry enforced, deletion tombstones, dispute/refund records — all kernel-permissioned + hash-chained, `payment_executed:False` structural. e2e-v1 frozen run failed on a HARNESS bug (retry generated a different consent_expires_at → contract hash changed → idempotency guard correctly rejected); receipt preserved. e2e-v2 (fixed consent-expiry, new protocol id): freeze→verify→run **13/13 gate_passed**, 0 unauthorized/privacy/dup orders/dup settlements/broken replays, 0 external actions, 0 spend `[MEASURED]` `evaluation/outcome_order_e2e_v2/run-20261112/`. Focused tests **23 passed** (12 outcome_orders + 11 cockpit) `[MEASURED]`; demo replay byte-equal after restart `[MEASURED]`. Live pilot blocked on one consenting owner — `docs/24_OWNER_CALLBACK_PILOT_RECRUITMENT.md` |
| `docs/25_AEAN_MANDATE_AUDIT.md` + `docs/26_SOFTWARE_SELECTION_V1.md` + `ops/software_selection.py` + `ops/software_selection_screen.py` + `scripts/software_selection.py` + cockpit `/software-selection/{venture_id}/{case_id}` | **done** | mandate D01–D15 audit → bounded `software-selection-v1`: consent and requirements → independently reviewed product/claim/offer evidence → hard-gate comparison → abstain or operator quality review. Products≠offers, vendors≠payment recipients, corrections stale dependents and purchase/provisioning flags are structural False. Normal CLI commands now cover product, claim/correction, offer, case, compare, review, replay, show and list; the cockpit is authenticated and read-only. **11 direct selection/operator tests pass** `[MEASURED]`; marketplace bridge's 7 tests were previously measured passing. Frozen evaluation remains evidence-first **14/14** vs cheapest-offer **2/14**, with 12 unsupported naive recommendations and zero unauthorized/privacy/purchase-or-provisioning/broken-chain events or spend `[MEASURED]`. Next gate: one consenting customer using `docs/27_SOFTWARE_SELECTION_PILOT.md` `[NOT RUN]` |
| `docs/28_MARKET_OPPORTUNITY_EVIDENCE_V1.md` | **public-source pass complete; customer validation absent** | current first-party comparison covers AWS, Microsoft, Google Cloud, Salesforce, Shopify, Capterra/G2 and Tropic/Vendr; rejects the “no Amazon for software” premise and compares five entry-market hypotheses. No segment is selected because pain severity, willingness to pay, acquisition cost, delivery economics and real outcomes remain unknown `[REPO]`. Next gate is the zero-spend, same-protocol consenting-customer comparison `[NOT RUN]` |
| `docs/29_KENYA_INTERNATIONAL_COMPLIANCE_V1.md` + `ops/commercial_readiness.py` + `scripts/commercial_readiness.py` | **documentation gate implemented; professional determinations absent** | current official-source map covers Kenyan registration, tax/VAT/eTIMS, privacy/ODPC, remote contracts, direct marketing and payment regulation plus conditional US email rules. `commercial-readiness-v1` evaluates research-pilot, paid-advisory and marketplace-commerce controls against independently reviewed kernel evidence; corrections, expiry, retries and venture isolation are enforced. Outputs always retain `readiness_only:true`, `authority_granted:false`, `payment_authorized:false`. **5 focused tests pass** `[MEASURED]`. AEAN is not cleared for paid marketplace commerce `[NOT RUN]` |
| `docs/30_PACKAGE_SEARCH_V1.md` + `ops/package_search.py` + `scripts/package_search.py` + `tests/test_package_search.py` | **done** | `package-search-v1`: the Stage-3 catalog-search service named in 21 §5.1/§11 — deterministic gated ranking over listed+fresh packages (context/metric/verified-outcome components only; payment and popularity structurally absent from scoring). Hard gates: highest listed version, stale-evidence exclusion with claim ids, permission subset check when grants stated (unverified annotation otherwise), budget+currency, explicit exclusions. Exact ties flagged; absent outcome data reports `unmeasured`, never zero. Advisory only — `purchase_authorized:false` structural. **9 tests pass** `[MEASURED]`; CLI smoke run on `data/marketplace` clean `[MEASURED]` |
| `docs/31_PACKAGE_REPUTATION_V1.md` + `ops/package_reputation.py` + `scripts/package_reputation.py` + `tests/test_package_reputation.py` | **done** | `package-reputation-v1`: the honest Stage-3 counter the gap doc demands — per-package work-order/outcome/complaint/dispute/reopen counts from operator-recorded receipts only. Bound stores zero-fill, unbound report null (never zero); unmapped records counted, never guessed; `calibrated:false` + `is_score:false` structural — a counter, not a reputation. `verified_observed_outcomes` is the same count package-search consumes. **5 tests pass** `[MEASURED]`; CLI smoke on `data/marketplace` clean `[MEASURED]` |
| `tests/test_metrics_tick.py` + `tests/test_staged_restart.py` baseline-delta fixes | **done** | hardcoded `TODAY="2026-11-11"` → clock-relative dates (record_result rejected observed_at < created_at post-rollover); staged_restart subprocess now loads `ops/kernel.py` standalone (skips `ops/__init__.py` ~30 eager imports incl. torch chain) + timeout 30→120. **12 tests pass** `[MEASURED]`; both pre-existing failure classes removed |
