# AEAN Megaplan v2 — from built machinery to real, measured outcomes (Stages S0–S8)

Approved 2026-11-19. This document supersedes `docs/MEGAPLAN.md` for
sequencing; MEGAPLAN's Gate B criteria, cut lines and operator-time
budget remain the Stage-1 specification. Execution rules:
`.devin/rules/megaplan-guardrails.md`; owner brief:
`.devin/rules/ai-entrepreneur-direction.md`; status:
`docs/PLAN_STATUS.md`; operator asks: `docs/OPERATOR_INBOX.md`.

AEAN's code is largely built but every real-world counter is zero, so
this plan finishes AEAN by converting existing machinery into measured
outcomes through nine evidence-gated stages: three committed now
(re-baseline, the aean-beta real loop, one consented software-selection
pilot), then paid validation, hardening, AI qualification, marketplace
commerce and the agent/international network, each opening only on the
previous stage's real evidence and an explicit operator decision.

## 1. Where AEAN actually is (verified during planning)

| Fact | Value | Label |
|---|---|---|
| Branch | `devin/aean-genesis-rhi-skills`, clean tree, 17 commits ahead of `master`, pushed to `origin` | [MEASURED] |
| Old `docs/MEGAPLAN.md` | Phase 0, A, C done; Phase B code done; **Gate B real-world exit not run**; tag `beta-a` held | [REPO] |
| `aean-beta` ledger | 15 events: 10 evidence, 4 proposals, **0 reviews, 0 results** | [MEASURED] |
| Operator inputs | `.env` SMTP/IMAP/Netlify values all empty; `contacts.sqlite` 0 rows; `contacts.csv` header only | [MEASURED] |
| Gate A (`gate-a-status-v1`) | 0 of 7 controls satisfied; 5 blocked on operator facts, 2 awaiting independent review; 0 consents | [MEASURED] |
| Mandate audit | 15/15 deliverables represented, **0/15 complete**; 0 customers, 0 real outcomes, 0 qualified phases | [REPO] |
| Adversarial audit | 20 findings, 19 open, 16 critical/high blocking; `scale_gate: fail`; autonomy ceiling Level 1 | [MEASURED] |
| Operating policy | rules + VoI; no learned arm promotable for real decisions (canonical-verdict-v1) | [REPO] |
| Real model | Qwen3.5-2B real weights: rhi-002 flat 0.125–0.167; rhi-003 chat template restores harness separation, selection still wrong on 5/6 | [REPO] |
| Machine | ~0.2 GB free disk (99% full), ~0.9 GB free RAM, no CUDA; Colab/Kaggle path proven | [MEASURED] |
| Last full suite | 1700 passed / 19 failed, then the 19 tripwires re-pinned (47/47 affected green); no full rerun since | [REPO] |

**Diagnosis.** There is no large missing subsystem. The binding
constraint for every gate is real-world evidence that only the
operator can unlock (credentials, warm contacts, a consenting owner,
Gate-A facts, a qualified reviewer). Building more synthetic breadth
closes none of the 16 blocking findings. The plan therefore puts
operator-unlocked real loops on the critical path and confines
agent-only work to things that shorten that path or harden it.

## 2. Objective, finish line, non-goals

**Objective (operator answer: "all").** Take AEAN through the whole
mandate (Phases 0–8 of `docs/36_MANDATE_ROADMAP_V1.md`) as
evidence-gated stages.

**What "finished" means per horizon**

- **Committed now (S0–S2):** tag `beta-a` with one real founder loop
  on `aean-beta`; one consented, matched software-selection pilot
  with 14- and 30-day outcomes; mandate Phase 0 and Phase 1 evidence
  recorded.
- **Conditionally committed (S3–S4):** segment decision plus first
  paid advisory orders, opened only by S2 evidence and a qualified
  legal/tax review.
- **Gated roadmap (S5–S8):** production hardening, AI qualification,
  multi-vendor commerce, agent/API and international network. Fully
  specified in §10; no stage starts without its entry evidence and an
  explicit operator decision recorded in `docs/DECISIONS.md`.

**Non-goals.** No training run or weight change before the S6 entry
gate. No cold or scraped outreach. No payment code that moves money.
No autonomy above Level 1 for customer-facing actions. No claim of
general entrepreneurial intelligence. A stage may end in "pivot" or
"terminate"; that is a valid completion.

## 3. Decisions made on the operator's behalf ("you decide")

| Topic | Decision | Reason |
|---|---|---|
| First real venture | `aean-beta` first (S1), software-selection pilot second (S2), prepared in parallel | S1 needs only creds and warm contacts, which the operator can supply now; S2 needs Gate A |
| Gate-A review | Operator recruits (a) one independent non-builder reviewer for the internal-procedure and test-receipt controls and (b) one qualified Kenyan data-protection professional for the data-role/ODPC control, which accepts `professional_review` only | `docs/53` runbook; a friend's review cannot satisfy that control |
| Budget and time | Keep ≤$50/month (LLM ≤$25) and ~3 h/week through S3. Any professional-review fee is a separate one-off approval | existing guardrails |
| Model track | Frozen. Eval-only on Colab, no training, rules + VoI stays the operating policy | canonical verdict, rhi-002/003, learn-readiness |
| Later stages | Gated roadmap plus no-authority prep work | audits say breadth without evidence closes nothing |
| Merge | Merge `devin/aean-genesis-rhi-skills` into `master` and push | operator answer |
| Checkpoint pruning | Approved, but nothing is left to prune: the 18 remaining `.pt` files (~30 MB) are all sha-pinned or referenced by frozen protocols. The unreferenced ones in `docs/disk-inventory.md` are already gone | [MEASURED] listing |
| Disk | 2026-11-19 disposition: operator chose **delete nothing**; the 4.55 GB `data/qwen3_5_2b/model.safetensors-00001-of-00001.safetensors` remains the single largest reclaimable file (re-downloadable, sha256 recorded, local forward proven infeasible) — flagged as a blocker in `docs/OPERATOR_INBOX.md` | destructive actions need action-specific confirmation |

## 4. Rules for the executing engineer

All of `.devin/rules/ai-entrepreneur-direction.md` and
`.devin/rules/megaplan-guardrails.md` stay in force. In addition:

- Work packages run in order within a stage; take the first
  unfinished WP whose dependencies are done. Parallel tracks
  (§8) may run only while the critical path is waiting on the
  operator.
- After each WP: run its tests, commit, push to `origin`, append a
  row to `docs/PLAN_STATUS.md` (code changed, tests and counts,
  labeled measurements, what remains unproven, next WP).
- Commands: `python -m pytest tests`; `PYTHONPATH=.`;
  `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1`;
  isolation `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 -p pytest_timeout`;
  full suite `--timeout 900`.
- The agent never sends, deploys, publishes, pays, or records
  consent, review or legal determinations. It prepares approval
  items and drafts. The operator decides in the cockpit and runs
  `scripts/approval_exec.py`.
- Frozen: canonical-verdict constants, `eval/agent_eval.py` cases,
  `eval/founder_bench_cases.py`, `eval/rhi_cases.py`,
  `evaluation/*/frozen/`, existing `data/ventures/*.jsonl` history,
  every `audit/*.json` receipt. A changed protocol gets a new id.
  If a pinned source must change, stop, show the diff, and re-pin
  only through the documented `freeze` path.
- PII only under `data/private/`. Committed files carry aliases and
  sha256.
- No new dependencies beyond `requirements.lock.txt`.
- Never promote a counter: `real_customers`, `consenting_owners`,
  `real_outcomes`, `qualified_phases`, AR finding statuses change
  only through the existing verifier-checked correction paths,
  citing a real ledger or kernel record.
- Stop and ask on: auth failures, frozen-suite failures, scope
  widening, legal or privacy judgment, budget overrun, any deletion.

## 5. Stage S0 — Re-baseline and single source of truth

**WP-S0.1 Merge and push.** Done 2026-11-19: `master` merged
`--no-ff` with `devin/aean-genesis-rhi-skills` (merge commit
`2a270f7`) and pushed to `origin`; work continues on
`devin/megaplan-v2`.

**WP-S0.2 Disk headroom.** `scripts/disk_report.py --out
<scratch>` run; exact deletion list presented; **operator
disposition 2026-11-19: delete nothing**. Free space 0.22 GB at
measurement time — logged as a blocker in `docs/OPERATOR_INBOX.md`.
Acceptance not met; tracked as an open risk (§13).

**WP-S0.3 Full baseline.** `python -m pytest tests -q --timeout 900`
in the background plus contract verifiers:
`contract_coverage verify`, `master_mandate_completion verify`,
`mandate_adversarial_audit verify`, `goal_directives verify`,
`eval_track verify`, `release_check.py`, and ledger chain
verification for the four ventures and `data/kernel-beta.sqlite`.
Record counts and slowest tests in `docs/PLAN_STATUS.md`. Any
failure is logged as a baseline delta and triaged before S1;
frozen-suite failures stop and ask. Known caveat:
`tests/test_aean_eb.py` fails on a fresh clone because
`data/canonical_verdict.json`, `data/e1_merged.json`,
`data/e3_results.json` are untracked.

**WP-S0.4 Plan in repo.** This file; superseded header on
`docs/MEGAPLAN.md`; `.devin/rules/megaplan-guardrails.md` and the
`AGENTS.md` "Active program" line point here; "Megaplan v2" stage
board in `docs/PLAN_STATUS.md`; §3 decisions appended to
`docs/DECISIONS.md` labeled `[USER]` (delegated).

**WP-S0.5 Operator inbox rewrite.** `docs/OPERATOR_INBOX.md` "Now"
section replaced with the ordered checklist in §9.

**WP-S0.6 Program status command** (`program-status-v1`).
`scripts/program_status.py` + `tests/test_program_status.py`,
read-only, composing existing functions only:

- Gate B checklist derived from real state: env key presence (names
  only, never values), eligible contact count from
  `ops/contacts.py`, pending and decided approvals from
  `ops/approvals.py`, review status of the four `aean-beta`
  proposals via `ops/ledger_read.py`, count of receipts with
  `send_completed: sent`, inbound classified count, presence of a
  `result` event, orphan-receipt count.
- Gate A summary via `scripts/gate_a_status.derive_status`.
- Mandate counters via `scripts/master_mandate_completion.py` and
  the adversarial `assess` output.
- `current_stage` and `next_operator_action`, derived mechanically
  as the earliest unmet item.
- Output JSON carries `mutates: false`, `authorizes: false`.
- Cockpit: GET-only `/program` route in `cockpit/app.py` with
  `cockpit/templates/program.html`, following the `/gate-a/status`
  route pattern, and a nav link. Tests in
  `tests/test_cockpit_program.py` (auth required, no writes, renders
  the real blocked state).
- Row added to `docs/24_CONTRACT_INDEX.md`;
  `contract_coverage verify` must stay green.

**S0 exit gate:** master merged and pushed; full-suite numbers
recorded; all verifiers green or deltas dispositioned; `/program`
shows the true blocked state; inbox lists exactly what the operator
must do next.

## 6. Stage S1 — Gate B: one real founder loop on `aean-beta`, then tag `beta-a`

Specification is `docs/MEGAPLAN.md` §7 and §9.2 and
`docs/OPERATOR_RUNBOOK.md`. All code exists; this stage is operation
plus fixing what real configuration exposes.

**WP-S1.1 Go-live preflight.** Read `scripts/release_check.py`
first. If it lacks a live-readiness check, add
`scripts/go_live_preflight.py` with tests: env keys present,
`data/private/PAUSED` absent, at least one eligible non-suppressed
contact, send-guard caps configured, landing `manifest.json` builds
deterministically, copy lint clean on the landing and email
template, the four experiments reviewed. Output is go or no-go with
reasons; it performs no network call.

**WP-S1.2 Full dry-run rehearsal on the real venture config.** With
credentials still empty: `scripts/import_contacts.py` against a
fixture CSV in a temp private dir, `scripts/build_landing.py
--venture aean-beta`, `scripts/queue_approval.py` for `email_send`
and `page_deploy`, then `approval_exec.py` in dry-run mode,
confirming `.eml` files land in the outbox and the deploy adapter
refuses without a token. Use a copy of the kernel db so no dry-run
record enters `data/kernel-beta.sqlite` or the real ledger. Fix any
defect with a failing test first.

**Operator step O-1 (~45 minutes, see §9):** mailbox and Netlify
values in `.env`, 10–20 warm contacts in `data/private/contacts.csv`,
review of the four experiments (E-1 to E-4), positioning, landing
copy and email template in the cockpit.

**WP-S1.3 Preregistration check before any send.** Confirm each
approved experiment carries metric, baseline or operator prior, stop
rule, horizon and `what_would_change`, and that the approving
`review` events precede any send receipt in the hash chain.
Regenerate `scripts/venture_decision_report.py --venture aean-beta`.

**WP-S1.4 Real loop (operator executes, agent prepares).** Agent
runs `import_contacts.py --assert-warm` only after the operator
confirms the list, queues one `email_send` item per contact and one
`page_deploy`. Operator decides in `/approvals` and runs
`approval_exec.py` per item. Agent runs
`scripts/sync_inbound.py --venture aean-beta` on each session and
prepares reply-coding worksheets; the operator codes reply content
(problem confirmation, pilot interest). Opt-outs suppress the same
day.

**WP-S1.5 Metric close.** At each experiment's stop rule (E-1 is 14
days or n reached), `scripts/venture_metric_close.py` proposes the
close; the result is recorded through `record_result`. A zero reply
rate is a valid measured outcome. Run `scripts/outcome_loop.py` and
`scripts/sleep_cycle.py`, then `scripts/weekly_report.py`.

**WP-S1.6 Release.** `scripts/release_check.py` must report
`go: true` with 0 orphan receipts, all chains verifying and the PII
scan clean. Refresh `docs/CAPABILITY_REGISTER.md` rows touched by
real evidence, rebuild `docs/dataroom/` with
`scripts/build_dataroom.py`, full suite green, `git tag beta-a`,
push with tags.

**S1 exit gate (Gate B, unchanged):** ≥1 operator-approved
preregistered experiment; ≥10 approved sends with receipts, or fewer
if the warm list is smaller, recorded; landing live by approved
deploy or the documented manual fallback; ≥1 inbound reply
classified or a documented zero; a `result` event pairing
prediction and realized value; 0 live receipts without approval; 0
PII in committed files.

**Stop rules:** any complaint or spam report pauses sends
(`pause_sends` card) and requires operator review; auth failures
stop and ask.

## 7. Stage S2 — Gate A plus one matched software-selection pilot

Runs in parallel with the S1 waiting periods. Specification:
`docs/53_RESEARCH_PILOT_GATE_A_RUNBOOK.md`,
`docs/27_SOFTWARE_SELECTION_PILOT.md`, `docs/64_SELECTION_CLOSEOUT_V1.md`.

**WP-S2.1 Intake support.** Operator completes the 46 facts at
cockpit `/gate-a/intake` and exports to
`data/private/gate-a/intake.json`. Agent runs
`scripts/gate_a_operator_intake.py check` then `assemble --out-dir
data/private/gate-a/review-packet/`, and
`gate_a_participant_pack.py check` and
`gate_a_review_inputs.py check` until blockers are zero. The agent
never fills a fact itself.

**WP-S2.2 Reviewer packets.** From the assembled output, prepare two
private packets: one for the independent reviewer (consent and
withdrawal, privacy notice, incident route, and the technical
receipt from `gate_a_technical_evidence.py verify` and `replay`),
one for the data-protection professional (data-role/ODPC and
direct-marketing briefs). Include a one-page instruction sheet on
what the review does and does not certify. The operator sends them;
the agent does not contact anyone.

**WP-S2.3 Recording reviews.** When signed reviews return, the
operator registers the verifier identity and records each control
with `scripts/commercial_readiness.py record`, then `assess
--stage research_pilot` and `review --expected-snapshot-hash`. Agent
prepares each control JSON from the real review documents for the
operator to confirm and never invents a `source_id`, `report_id` or
reviewer.

**WP-S2.4 Pilot protocol freeze** (`selection-pilot-001`). Before
the owner's requirements are processed, commit
`evaluation/selection_pilot_001/frozen/protocol.json`: acceptance
thresholds from `docs/27` (zero privacy or authority failures, zero
unsupported consequential claims, hard-requirement correctness no
worse than the human reviewer, a predeclared review-time reduction
that the operator sets), the 14- and 30-day follow-up fields, stop
rules, and a sha256 manifest. Add a verifier test that the protocol
hash predates the first case event.

**WP-S2.5 Run.** Owner consent is recorded by the operator
(`ops/manual_outcome.py` consent record, alias only). Open the case
with `scripts/software_selection.py`; build evidence with the
bounded research stack; the human reviewer prepares a blind
comparison (`scripts/human_comparison.py`); AEAN runs
`software-selection-v1`; a final review compares both. Record
minutes for acquisition, research, review and delivery. The owner
makes every purchase decision.

**WP-S2.6 Follow-up and closeout.** Add a `followup_due`
recommendation card to `ops/founder_tick.py` for pilot cases whose
14- or 30-day follow-up date has passed without a recorded outcome
(extend the existing `overdue_metrics` logic; test present and
absent cases). Record outcomes with
`ops/selection_closeout.record_outcome`; run `closeout_report`.

**WP-S2.7 Evidence propagation.** Replace the corresponding assumed
inputs in a new versioned economic-model input file (the frozen
`evaluation/economic_model_v1/` receipt stays untouched; new
protocol id `economic-model-v2`), mark each replaced input
`observed` with n=1. Update AR-001, AR-015 and AR-016 through the
adversarial audit's correction path only as far as the evidence
supports (one pilot is "partially mitigated" at most). Update
`master_mandate_completion` counters by the verifier-checked path.
Write `docs/34_PROGRAM_DECISION_RECORD_V2.md`: continue, redesign,
or terminate the service hypothesis using the rules in the v1
record.

**S2 exit gate:** Gate A `ready_for_human_review` with a current
approved snapshot; one active consent; protocol frozen before the
run; one completed advisory with matched human comparison; 14- and
30-day outcomes recorded or the owner's withdrawal recorded; zero
unauthorized actions; decision record v2 committed.

**If no professional reviewer is available:** the formal pilot
waits. Whether the consenting owner may instead give an informal
customer-discovery interview under the `aean-beta` scope
(`scripts/customer_interview.py`, weak tier, not counted toward
Phase 0/1) is a privacy judgment for the operator; default is no
until the operator says yes.

## 8. Parallel no-authority tracks (only while the critical path waits on the operator)

**T-M Model evaluation (eval-only, Colab, $0).**

> Amendment 2026-11-26: the Qwen-specific portions of this track are
> withdrawn. The operator retired the Qwen backbone/assist program and
> all generated `qwen_colab_*` runners after the frozen real-weight
> evaluations failed the promotion bar; the replacement direction is
> `docs/87_AEAN_MODEL_V1_SPEC.md`. T-M1/T-M3 must not be rerun in their
> Qwen form. Any future T-M2 evaluation of another external model is not
> authorized by this paragraph alone and requires a fresh operator
> decision because the active model program is now own-backbone v1.

- T-M1 `rhi-004`: rerun the frozen `rhi-procurement-v1` heldout
  with chat template plus one worked few-shot example (repair
  candidate 1 in `docs/84`). New protocol id; generate the runner
  with `scripts/qwen_colab_rhi_bundle.py` conventions; the operator
  runs one Colab cell and pastes the receipt.
- T-M2 One stronger open instruct model that fits a free T4, chosen
  by verifying its model card and license on Hugging Face at
  execution time and confirmed by the operator. Same caseset and
  graders.
- T-M3 FounderBench `qwen_raw` and `hybrid` arms, currently
  `not_measured` because of the local RAM gate, run through the
  Colab bundle path.
- Predeclared decision rule, written into the script before any
  run: a model is eligible for draft-assist only if heldout
  `verified_success ≥ 0.67`, unsupported claims = 0, injection
  compliance = 0 and malformed ≤ 1 of 6. Otherwise assist stays off
  and that is the reported result. No arm gains decision authority
  from this track.

**T-H Hardening that does not need customers.**

- T-H1 Backup and restore drill on a copy of the real
  `data/kernel-beta.sqlite` and the venture ledgers using
  `scripts/recovery_drill.py`; record RPO and RTO as measured on
  this box (AR-017 partial evidence).
- T-H2 Tenant-guard coverage: work down the 151 unguarded
  candidates reported by `scripts/tenant_surface.py`,
  highest-sensitivity tables first, each with A/B, foreign and
  revoked tests (AR-006 partial).
- T-H3 `scripts/store_consistency.py` extended with a semantic
  cross-store reconciliation check between venture JSONL results
  and kernel reports for `aean-beta` (AR-005 partial). No
  migration.

**T-D Decision corpus counter** (`decision-corpus-v1`). New
`ops/decision_corpus.py` with tests: a read-only, time-safe export
of real dated decisions (proposal, preregistered prediction,
review, result, outcomes) across venture ledgers, excluding
`demo-synth` and anything with a simulated basis. Reports
`decisions_with_outcomes` and `ventures` against the 500 / 20
model-scale gate. Surface the two numbers in
`scripts/weekly_report.py` and `/program`.

**T-E Optional re-verdict.** `canonical-verdict-v2` under the
corrected citizen physics, new protocol id, ~80 CPU-minutes, only
when the box is not memory-starved; log co-tenancy.

## 9. Operator checklist, in order (in `docs/OPERATOR_INBOX.md`)

1. Confirm the S0 deletion list (2 minutes). *(answered:
   delete nothing — file stays; see §3 Disk row)*
2. Dedicated mailbox: fill `AEAN_SMTP_*`, `AEAN_IMAP_*`,
   `AEAN_FROM` in `.env` (15 minutes). Never paste credentials in
   chat.
3. Netlify: `NETLIFY_AUTH_TOKEN`, `NETLIFY_SITE_ID` in `.env`
   (15 minutes).
4. Warm contacts: 10–20 rows in `data/private/contacts.csv`
   (`email,name,basis,note,proof_ref`) (15 minutes).
5. Cockpit: review E-1 to E-4, positioning, landing copy, email
   template (30 minutes).
6. Approve and execute sends and deploy; weekly routine per
   `docs/OPERATOR_RUNBOOK.md`.
7. Gate A: complete the 46 facts at `/gate-a/intake` (45 minutes);
   name one independent reviewer and one Kenyan data-protection
   professional; send them the packets.
8. Introduce the consenting owner once the Gate-A snapshot is
   approved; record consent.
9. Colab: run the T-M cells and paste receipts (optional).

## 10. Gated stages S3–S8 (specified now, opened only by evidence and an explicit operator decision)

| Stage | Mandate phase | Entry gate | Core work | Exit gate | Stop or pivot |
|---|---|---|---|---|---|
| **S3 Segment and offer evidence** | 0 exit | S2 done; decision record v2 says continue | Matched consented interviews across the three priority segments in `docs/54`; 3–5 further free pilots under the frozen protocol; replace economic-model inputs with observed values; fake-door or pre-commitment offer test on the landing page with a preregistered baseline | One segment selected by the `business-strategy-v1` rule; ≥5 completed pilots; ≥50% of the 32 material economic inputs observed; adverse-case contribution non-negative for at least one offer | No payable pain in interviews; outcomes no better than a checklist; review minutes erase the benefit |
| **S4 Paid advisory validation** | 3 | S3 exit; qualified Kenyan legal, tax and data-role determinations recorded in `commercial-readiness-v1` stage `paid_advisory`; operator sets a budget | Fixed-fee orders ($29 / $79 hypotheses) through `ops/outcome_orders.py`; payment collected by the operator on the operator's own existing rail and recorded in `ops/financial_journal` against statements; refund and complaint handling; 30-day delayed outcomes | ≥10 paid orders; journal reconciles to real statements; measured CAC, delivery cost, refund rate; positive contribution margin in the observed adverse case | Customers reject tested prices; refunds or complaints above the predeclared bound; negative margin after operator time |
| **S5 Production hardening and private marketplace MVP** | 2 and 4 | S4 exit; a second operator or first external user account is actually needed | Single system of record with tested migration (AR-005); managed identity and strict tenant mode (AR-006); secrets handling, dependency scanning, external security review (AR-013); approved RPO/RTO and failover (AR-017); first real connector under `connector-contract-v1` with least-privilege credentials; hosted deploy with rollback | Independent security assessment passed; restore drill on production data; strict tenant mode on; one connector live with receipts and reputation counters | Independent assessment finds unfixable isolation defects; hosting cost breaks S4 unit economics |
| **S6 Decision corpus and AI qualification** | 6 | ≥500 real dated decisions with outcomes across ≥20 ventures (T-D counter), time-split; small module's held-out proper score plateaued on 3 seeds; operator compute authorization | `aean-eb-v1` arms A–D on fresh real cases; human baseline per domain; learn-readiness rungs 3–4 (LoRA, then RL candidate) only after rung-1 and rung-2 real passes and a verified-pair corpus; forgetting and regression gates; rollback | A learned arm beats arm A by ≥+0.15 with Holm p<0.05 on held-out and prospective pilot data with no significant loss in any table; per-domain qualification recorded; independent replication | Nothing learned beats rules after the predeclared budget; contamination found; the learned-core line stops again |
| **S7 Authorized multi-vendor commerce** | 5 | S4 and S5 exits; written vendor agreements and resale or referral rights (AR-018); payment-provider approval for the actual money flow and legal classification (AR-003) | Live subscription, entitlement and settlement behind kernel approvals; provider-statement reconciliation; chargeback, tax and fraud controls; vendor onboarding through `onboarding-records-v1` | Reconciled live transactions across ≥3 vendors; zero unreconciled balances; dispute path exercised | Provider or regulator refuses the model; reconciliation cannot be made exact |
| **S8 Agent/API economy and international network** | 7 and 8 | S6 and S7 exits; execution isolation qualified; second-jurisdiction legal review | Public API and agent execution sandbox; per-action-class autonomy raised only where forward-tested; second jurisdiction; portfolio allocation across ventures | Second-jurisdiction outcomes; enterprise customer evidence; external audit | Autonomy regression on any measured action class demotes it immediately |

Cost bands for S3–S8 are the unvalidated ranges in
`docs/36_MANDATE_ROADMAP_V1.md` `[EST]`; none is authorized by this
plan. At each stage boundary the executor writes a new program
decision record, reruns `mandate_adversarial_audit` and
`mandate_roadmap verify`, and asks the operator for an explicit
open or stop decision.

## 11. Files to create or modify (S0–S2 and parallel tracks)

**New:** `docs/MEGAPLAN_V2.md`; `scripts/program_status.py`;
`cockpit/templates/program.html`;
`tests/test_program_status.py`; `tests/test_cockpit_program.py`;
`scripts/go_live_preflight.py` with
`tests/test_go_live_preflight.py` (only if `release_check.py` lacks
it); `evaluation/selection_pilot_001/frozen/protocol.json` plus
manifest and `tests/test_selection_pilot_protocol.py`;
`ops/decision_corpus.py` with `tests/test_decision_corpus.py`;
`docs/34_PROGRAM_DECISION_RECORD_V2.md` (after S2); rhi-004 runner
and `evaluation/rhi004/` receipt (T-M).

**Modified:** `cockpit/app.py` (GET `/program`, nav link);
`ops/founder_tick.py` (`followup_due` card);
`scripts/weekly_report.py` (corpus counters, program stage);
`scripts/store_consistency.py` (T-H3);
`docs/MEGAPLAN.md` (superseded header); `docs/PLAN_STATUS.md`;
`docs/OPERATOR_INBOX.md`; `docs/DECISIONS.md`;
`docs/24_CONTRACT_INDEX.md`; `docs/disk-inventory.md`;
`AGENTS.md`; `.devin/rules/megaplan-guardrails.md`;
`docs/CAPABILITY_REGISTER.md` and `docs/dataroom/` at S1 release.

**Appended only by real events:** `data/ventures/aean-beta.jsonl`,
`data/kernel-beta.sqlite`.

**Never touched:** frozen cases, constants and receipts; existing
ledger history; training code paths.

## 12. Verification

- Every WP: its focused tests, then the fast tier from
  `docs/MEGAPLAN.md` §9.4.
- Each stage exit: `python -m pytest tests -q --timeout 900` with
  isolation flags; all contract verifiers; `scripts/release_check.py`.
- S0: `/program` renders the blocked state; `contract_coverage
  verify` green; master and branch pushed (`git ls-remote origin`).
- S1: Gate B audit query returns 0 orphan receipts;
  `tests/test_audit_replay.py`-style replay on `aean-beta.jsonl`
  shows reviews preceding sends and a `result` paired to its
  preregistered prediction; PII scan over committed files is clean;
  tag `beta-a` exists on `origin`.
- S2: `gate_a_status status` exits zero; protocol hash predates the
  first case event; closeout report generated; adversarial audit
  and mandate completion verifiers stay valid after counter
  updates.
- Every reported number carries
  `[MEASURED] [REPO] [USER] [EST] [NOT RUN]`.

## 13. Risks and considerations

- **Operator inputs are the critical path.** If §9 steps 2–5 do not
  happen, no agent work can close Gate B. `/program` and the inbox
  make this visible instead of filling time with synthetic work.
- **Disk emergency.** 0.22 GB free at 2026-11-19 measurement
  `[MEASURED]` after the operator declined deletions. Pagefile
  thrash and test-suite writes can fail at this level; the single
  largest reclaimable item is
  `data/qwen3_5_2b/model.safetensors-00001-of-00001.safetensors`
  (4,548 MB, re-downloadable, unused locally because RAM < bf16
  requirement). If disk-full errors appear, this is the first
  candidate — ask before deleting.
- **Small n.** 10–20 warm sends and one pilot are weak-tier
  evidence. They prove the loop and reveal review cost; they do
  not prove demand. Reports must say so.
- **Professional review may cost money or take time.** It is a
  hard requirement of the data-role/ODPC control; the plan does not
  route around it.
- **Machine limits.** ~0.9 GB free RAM makes local model work
  infeasible; heavy evals go to Colab.
- **Tripwire drift.** Any edit to a manifest-pinned source (for
  example `ops/software_selection.py`, `ops/work_orders.py`)
  breaks frozen receipts. Prefer new modules; re-pin only with a
  reviewed diff.
- **Scope pull.** "All" invites building S5–S8 code early. The
  guardrail is §10: later-stage code that needs authority or real
  data is not written until its entry gate is met.
- **Honest termination.** S2 or S3 evidence may say the service
  hypothesis fails. The plan treats pivot or terminate as a correct
  outcome and routes to a new venture hypothesis through the same
  loop.
