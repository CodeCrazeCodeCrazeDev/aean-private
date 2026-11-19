# AEAN Megaplan — Founder OS to Controlled Beta + Investor Evidence

> **Superseded for sequencing by `docs/MEGAPLAN_V2.md` (2026-11-19).**
> This document remains the Stage-1 specification: its Gate B exit
> criteria (§9.2), cut lines (§10), file map (§13) and evidence-label
> contract (§14) are still authoritative for `beta-a`. Read v2 first
> for stage order and the S3–S8 gated roadmap.

One-sentence summary: turn the existing evidence-first founder-operating-system code in `C:\Users\peterson\aean` into a localhost "founder cockpit" that runs one real venture (`aean-beta` — AEAN validating itself for solo online founders) through exactly three approval-gated external actions (research, Netlify landing+form, warm emails) in ~1 month on <$50/mo and <3 h/week operator time, then freeze it into an honest, evidence-labeled investor package.

---

## 0. How the executing SWE model must use this plan

Read first, every session: `AGENTS.md`, `.devin/rules/ai-entrepreneur-direction.md`, `README.md`, `docs/CAPABILITY_REGISTER.md`. That rules file is the owner brief and supersedes any part of this plan that conflicts with it.

Hard rules for execution:

- **Work package order.** Take the first unfinished WP whose dependencies are done, one at a time. Do not reorder phases except via the cut lines (§10).
- **Tests first per WP.** Write or extend tests before/with the code. Run the WP's tests, then the fast tier (§9.4), then the full suite at each phase exit.
- **Commands.** `python -m pytest tests` (never the direct file runner). `PYTHONPATH=.` for scripts. On this machine always set `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1`. Isolated runs: `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` plus `-p pytest_timeout` (and `-p pytest_cov` when coverage is wanted). Full suite needs `--timeout 900` (`test_learned_reward_rollout` ≈530 s).
- **External actions.** The executing model never sends, deploys, or publishes. It may only *prepare* such actions as approval items; only the operator approves, and only the approval executor calls live adapters. Pushing to the operator's private GitHub remote is allowed and expected after every WP commit.
- **Frozen protocols.** Do not touch: `scripts/canonical_verdict.py` constants, `eval/agent_eval.py` case set, `data/canonical_verdict.json`, `eval/founder_bench*` after its cases freeze, existing `data/ventures/*.jsonl` history (append-only), `evaluation/*/frozen/`. New eval cases get a new CASESET/PROTOCOL id.
- **Evidence labels** `[MEASURED] [REPO] [USER] [EST] [NOT RUN]` on every reported number. Never write PII (names/emails/phones) into `data/ventures/*.jsonl|*.md` or any committed file — those paths are tracked and pushed to the backup remote. PII lives only under `data/private/` (gitignored).
- **No deletions** except files the executing model itself just created; everything else goes on the operator's cleanup-approval list (WP-0.4).
- **No new dependencies.** The environment already has FastAPI/uvicorn/Jinja2/httpx/requests/transformers/torch/cryptography/PyYAML/markdown/itsdangerous/pytest-timeout. All new code must run on this set + stdlib.
- **Git cadence.** Commit after every WP; push to private `origin`. No force-push, no history rewrite, no git-config changes, no hook skipping.
- **Stop and ask the operator** on: auth failures, baseline test failures in frozen suites, any request to widen external-action scope, legal/privacy judgments, budget overruns.

Report format after each WP (append to `docs/PLAN_STATUS.md`): code changed, tests run + counts, labeled measurements, what remains unproven, next WP.

---

## 1. Objective, non-goals, success definition

**Objective.** By day ~30: (a) an operator-run beta release tagged `beta-a` in which AEAN executes the full founder loop on one real venture with a measured real outcome; (b) a generated investor data room whose every claim carries an evidence label and an artifact hash.

**The honest product.** Measured position `[MEASURED]`: no learned component beats rules+VoI as the operating policy (canonical-verdict-v1); local 0.5B models score 0.20–0.25 on grounded QA. So beta = deterministic operator ledger + belief state + rules/VoI policy + bounded local-model *draft assist* with deterministic grounding/verification — exactly the architecture the repo's own measurements justify. A bigger/foundation model remains behind its evidence gate (≥500 real dated decisions across ≥20 ventures). The investor story is "evidence-first AI co-founder with auditable approval gates and measured capability", not "autonomous AGI entrepreneur".

**Non-goals for this month** (explicitly out): public self-serve signups, multi-tenancy, billing/payments, cold/scraped outreach, production cloud deploy, mobile app, any model training run, hiring/contracts/financial actions, claiming product-market fit.

**Success = all three phase gates (§9) green.** A documented zero-result (e.g. 0 replies from 20 sends) still counts as a measured outcome if the loop ran correctly.

---

## 2. Locked operator decisions `[USER]`

| Decision | Choice |
|---|---|
| Beta scope | Staged A (internal cockpit) → B (operator-assisted real loop) → C (investor evidence) |
| Executing model | SWE 2 = the SWE model in this app |
| First venture | `aean-beta` — AEAN itself as an AI co-founder for **solo online founders** |
| Allowed external actions | research; publish landing page + form on Netlify; send operator-approved emails — **each one a discrete approval** |
| Outreach list | warm/invited/opt-in contacts only; dedicated new mailbox |
| LLM strategy | local default (Qwen2.5-0.5B, cached); optional API switch; **PII-redacted prompts only**, cost-counted |
| Constraints | ~1 month; ≤$50/month (LLM budget capped at $25, rest headroom); operator <3 h/week |
| Repo safety | baseline commit + private GitHub backup first; file deletions only via approved list |

---

## 3. Starting state (verified during planning)

- Working tree: **177 changed/untracked items** `[MEASURED]`; **no git remote** `[MEASURED]`; latest commit `8a1e065`.
- Junk/untracked at root to handle in Phase 0: `nul` (0-byte, bad redirect artifact — needs `\\?\` path to delete), `traces.jsonl`, `datademo-research.db`, `_battery2.log`, `_vision_watch.log`, `.tmp/k3_index.json` (~60 MB, third-party index — do not commit).
- Disk ~1.5 GB free `[MEASURED]`; largest tracked-space items: `data/moonvit_v2.safetensors` ~895 MB (re-downloadable), 9 MB checkpoint files, HF cache Qwen ~954 MB + SmolLM2 ~260 MB.
- Existing venture ledgers `[REPO]`: `reply-time` (16 events, 1 preregistered prediction hit 0.55=0.55), `review-gap` (22 events, 2 results), `no-show-followup` (4 events).
- Reusable machinery `[REPO]`: `VentureWorkspace` hash-chained JSONL + `scripts/venture_cycle.py` CLI; `ops/kernel.py` hash-chained events/tasks/receipts/permissions/`_tx`; `ops/controls.py` tiers+injection scan; `ops/adapters.py` draft-only tools; `aean/grounding.py` verify-or-abstain; `ops/public_web.py`+`scripts/research_web.py` bounded research; `scripts/venture_metric_close.py`, `scripts/outcome_loop.py`, `scripts/ingest_replies.py`, `scripts/sleep_cycle.py`; `eval/stats.py`; `eval/workflow_pilot.py::offline_only` network guard.
- **Missing today `[REPO]`:** no UI of any kind; no SMTP/IMAP code; no deploy adapter; no PII redaction; no waitlist ingestion; `ops/` not even in `pyproject.toml` package list.
- Environment `[MEASURED]`: Python 3.11.15, torch 2.14.1+cpu, transformers 5.12.1, FastAPI 0.133.1, uvicorn 0.41, jinja2 3.1.6, httpx 0.28, flask present but **use FastAPI** (async + pydantic + already-imported conventions), pytest 9.1 + pytest-asyncio + pytest-timeout.
- Model quality `[MEASURED]`: Qwen 0.5B answer-accuracy 0.20, SmolLM2 0.25, no citations/abstain → model output is draft-assist only, always behind grounding/rules.

---

## 4. Target architecture (new code in bold)

```
operator ──> cockpit/ (FastAPI, 127.0.0.1, single-user auth)
                │  read model over data/ventures/*.jsonl + kernel db
                │  approval queue: propose → operator approve/reject → execute
                ▼
   ops/ledger_read.py   ops/approvals.py   ops/metrics.py   ops/founder_tick.py
                │                │ (payload-hash bound)          (recommendations only)
                ▼                ▼
   VentureWorkspace JSONL <── ops/providers/email_smtp.py  (send, dry-run default)
   data/kernel-beta.sqlite <── ops/providers/mailbox_imap.py (read-only poll)
                            ops/providers/netlify_api.py   (deploy/status/submissions)
                            ops/providers/netlify_forms.py (CSV import fallback)
                ▲
   ops/contacts.py (data/private/contacts.sqlite — PII stays here, aliases out)
   ops/redact.py   ops/brain.py (scripted|local|remote backends, call-log + budget cap)
   scripts/: serve_cockpit, build_landing, founder_bench, founder_tick, weekly_report,
             approval_exec, disk_report, release_check, demo_rehearse, build_dataroom
```

The venture ledger stays pseudonymous: evidence/results reference `contact-07`-style aliases + sha256 of the address, never the address. Every receipt for a live call must join 1:1 to an approved item — that join is the release audit query.

---

## 5. Phase 0 — Safety baseline (WP-0.x) — est. 1–2 working sessions

**WP-0.1 Gitignore + secret scan.** Extend `.gitignore`: `nul`, `*.db`, `*.sqlite*`, `.tmp/`, `_*.log`, `traces.jsonl`, `.env`, `.env.*`, `data/private/`, `site/build/`, `*.eml`, `cockpit_session*`, `docs/PLAN_STATUS.md`→ keep tracked actually (status file is meant to be tracked — do NOT ignore it). Scan all would-be-committed files for `AKIA|ghp_|sk-|password|secret|BEGIN .*PRIVATE KEY|@gmail|@outlook` patterns and files >5 MB; fail the step if any hit; record the scan output in the commit message appendix. *Acceptance:* `git status --porcelain` after `git add -A` shows no db/log/tmp/env files; scan clean or every hit dispositioned.

**WP-0.2 Baseline commit + tag.** `git add -A && git commit` — one snapshot commit "Pre-beta baseline snapshot (pre-megaplan)"; tag `pre-megaplan-baseline`. Do not amend older history.

**WP-0.3 Private GitHub backup.** `gh auth status` → if authed: `gh repo create aean-private --private --source . --push`; else ask operator for repo URL + auth (STOP-and-ask, do not improvise auth). `git remote add origin …; git push -u origin master --tags`. *Acceptance:* `git ls-remote origin` lists master + the tag. If GitHub is unavailable after asking, continue locally and re-attempt each session — log as `[USER]` blocker.

**WP-0.4 Disk + junk inventory.** New `scripts/disk_report.py`: read-only listing of files >10 MB (repo + `~/.cache/huggingface`), .git size, free space → `docs/disk-inventory.md` with a proposed-actions column (`keep` / `delete — needs approval` / `re-downloadable`). Include `nul`, moonvit safetensors, `.tmp/`. Wait for operator approval before deleting anything; approved deletions only via a follow-up commit.

**WP-0.5 Packaging + env pin + pytest config.** `pyproject.toml`: add `ops*`, `awi*`, `belief*`, `cockpit*` to `packages.find` include; add optional extras `console = [fastapi, uvicorn, jinja2, python-multipart, itsdangerous]`, `local-llm = [transformers]` with `>=`-at-installed lower bounds. Write `requirements.lock.txt` via `pip freeze` (label it observed-env). Add `pytest.ini`: `testpaths=tests`, register markers `slow`, `neural`, `network`, `live`, `addopts = -m "not live"` (live tests only run with explicit `-m live`).

**WP-0.6 Baseline test run.** One full `python -m pytest tests --timeout 900` (background, ~15+ min). Record pass/fail/skip counts + 10 slowest in `docs/PLAN_STATUS.md`. Any pre-existing failure → log as baseline failure, do not fix in place; it becomes the first OPEN_QUESTIONS entry.

**WP-0.7 Plan-in-repo files.** Create `docs/MEGAPLAN.md` (copy of this plan), `docs/PLAN_STATUS.md` (WP board), `docs/OPEN_QUESTIONS.md`, `docs/OPERATOR_INBOX.md` (things only the operator can do, newest-first), `docs/DECISIONS.md`, `.devin/rules/megaplan-guardrails.md` (the §0 hard rules as an always-on rule). Commit "Megaplan + status scaffolding".

*Phase-0 exit: baseline committed+pushed, backup verified or blocker logged, inventory delivered, baseline test numbers recorded.*

---

## 6. Phase A — Founder cockpit (WP-Ax) — the internal product

**WP-A1 Ledger read model** — `ops/ledger_read.py`: dependency-free JSONL reader for `VentureWorkspace` files that (a) re-verifies the hash chain + id bindings (same construction as `ops/kernel.py::_event_hash`/audit-replay test), (b) returns typed rows: venture header, evidence (basis, source_id, observed_at, known_at), proposals w/ review status, artifacts, results, reopen events. `workspace_for(ventures_dir, vid)` path helper. Pure read — never constructs `VentureWorkspace` (its ctor appends on missing files). Tests `tests/test_ledger_read.py` against all three real ledgers + a tamper case each (hash, reorder, drop).

**WP-A2 Cockpit skeleton** — new `cockpit/` package: `app.py` (`create_app(settings)` factory; `CockpitSettings(ventures_dir, private_dir, kernel_db)`), `templates/` (Jinja2), thin static CSS. Routes v1 (all GET): `/login`, `/`, `/v/{vid}` summary+evidence table with provenance badges (text+color), `/v/{vid}/decisions` (decision cards via existing `venture_decision_report` logic — reuse, don't fork), `/v/{vid}/audit` (chain verify result + event timeline + evidence→proposal→approval→receipt→result trail). Auth: single-operator passphrase stored PBKDF2-hashed in `data/private/console.json` (first-run setup flow), itsdangerous session cookie (12 h), CSRF token on all POSTs, bind `127.0.0.1:8765`, vid validated `^[a-z0-9-]{1,64}$` + path-join check. `scripts/serve_cockpit.py` entry. Tests `tests/test_cockpit.py` w/ FastAPI TestClient: auth required, bad vid rejected, tampered ledger flagged, no writes occur.

**WP-A3 `aean-beta` venture init + positioning.** `venture_cycle.py init` → `data/ventures/aean-beta.jsonl` (business_type "AI co-founder subscription service"). Record ICP/problem/offer hypotheses as `evidence` with `basis=inferred`, `source_id=operator-hypothesis-1` (hypotheses are beliefs, not observations — per evidence rules). Operator edits positioning via a committed artifact `data/ventures/aean-beta-positioning-v1.md` draft; final approval is the operator's. Acceptance: ledger verifies; cockpit renders it.

**WP-A4 Market brief via existing research stack.** `scripts/research_web.py` run(s) on bounded public sources (solo-founder validation/failure, existing AI cofounder tools) → dated snapshots → `reported_by_source` evidence where every claim carries a verbatim quote present in the stored snapshot (no model-paraphrased facts). Cap 8 sources. Output artifact `data/ventures/aean-beta-market-brief.md`. This is the honest "opportunity discovery" deliverable from the capability table.

*Phase-A exit (Gate A, §9.1).*

---

## 7. Phase B — Controlled real-world loop (WP-Bx) — the beta product

**WP-B1 Contacts + suppression** — `ops/contacts.py` over `data/private/contacts.sqlite` (schema in module docstring, created on open): `add(venture, email, alias, name?, basis ∈ {inbound_optin, warm_operator, public_invite}, proof_ref, notes)` — `warm_operator` requires `operator_assertion=True` flag (operator attests to the relationship); `suppress(email_hash, reason)`; `eligibility(alias)`; address stored once + sha256 for ledger references + masked display by default. CSV import for the operator's warm list. Tests incl. duplicate, suppress-wins, basis-required, no-PII-in-ledger.

**WP-B2 Approval queue** — `ops/approvals.py` on the kernel db: `pending_items` table + `request(kind, venture, payload, requested_by, ttl?)` → `decide(item_id, approved, decided_by, seconds_spent, note)` → `execute(item_id)` dispatches to the registered provider with the hash-bound payload, inside a kernel task + `execute_tool` idempotency (key = item id) → receipt. All mutations via `Operator._tx` so every state change lands with its chain-linked event (the existing construction — follow `spawn_task`/`_append_event`, never raw `db.execute` outside `_tx`). Kinds v1: `email_send`, `page_deploy`, `page_rollback`, plus read-only `mail_poll`/`forms_pull` grants that expire. Denial/timeout logged via `_log_only`. Tests: payload-hash tamper → refuse; expired grant → refuse; double-execute → idempotent refusal; event chain still verifies.

**WP-B3 Email send adapter** — `ops/providers/email_smtp.py`: `send_email(to, subject, text, headers)` — `dry_run=True` default writes `.eml` to `data/private/outbox/`; live path needs env config (`AEAN_SMTP_HOST/PORT/USER/PASS`, STARTTLS 587, 30 s timeout) **and** an approved item. Guard layer `ops/providers/send_guard.py`: template version pinned to approval payload, footer (operator name + "Reply STOP to opt out" line) auto-appended, daily cap (default 20) + 60–120 s spacing, `eligibility()` checked at compose AND execute time, `List-Unsubscribe`/`In-Reply-To` headers. Ambiguous post-DATA disconnect → status `unknown` + operator reconciliation path, never silent resend. Tests use a recorder send function — no real SMTP; a `--run-live`/`live`-marked self-test script exists but is never run by the agent.

**WP-B4 Inbound replies** — `ops/providers/mailbox_imap.py` `poll()` read-only (env `AEAN_IMAP_*`, EXAMINE, fetch by UID, watermark in private db, dedupe) **plus** zero-config fallback: drop directory `data/private/inbox/*.eml` the operator pastes. `ops/inbound.py` classifies: bounce / auto-reply / opt-out (STOP/unsubscribe keywords) / human — rules only. Human replies → venture evidence `reported_by_source` + kernel report draft w/ source ref; raw text stored in private store, ledger gets alias + excerpt ≤280 chars; every inbound text passes `ops/controls.py` injection scan first — quarantined text never reaches the model. Opt-outs → `contacts.suppress` immediately + evidence. Bounce → contact flagged. Fixture `.eml`s for all five classes + an injection attempt.

**WP-B5 Landing page builder** — `scripts/build_landing.py --venture aean-beta`: renders `site/` (index + thanks + privacy, inline CSS, no JS frameworks, <200 KB) from the positioning artifact + market-brief evidence ids; static `data-netlify="true"` form w/ honeypot, required email, **consent checkbox naming the data use**, optional "what are you building / biggest validation headache" fields; copy lint: no fabricated metrics/testimonials/urgency, no unlabeled capability claims (lint list in `ops/copylint.py`, reused later for emails + data room). Deterministic build → `manifest.json` with per-file sha256 + evidence ids cited. Deploy adapter `ops/providers/netlify_api.py`: `deploy(site_id, dir)` zip+POST (httpx, `NETLIFY_AUTH_TOKEN`, 30 s timeout, read-only `deploy_status`, `rollback` as separate approval kind), `list_submissions(form)`; manual fallback documented (drag-and-drop + CSV export). Approval kind `page_deploy` binds manifest hash + zip hash + previous deploy id.

**WP-B6 Waitlist ingestion** — `ops/waitlist.py`: pull submissions (API or CSV) → dedupe by submission id → require consent flag → `contacts.add(basis="inbound_optin")` → aggregate evidence to ledger (`n` signups, `reported_by_source`, `known_at`) + private full record. Honeypot-filled → discard w/ private log. Unconsented → quarantine, never imported.

**WP-B7 Founder tick + metric close + weekly report** —
- `ops/metrics.py`: metric registry JSON per venture (id, proposal_id, numerator/denominator evidence selectors, `support_above`/`weaken_below` thresholds, min_n, stop rule) → `compute()` returns {value, n, Wilson-95% interval, underpowered flag} → `close_if_due()` proposes the close numbers and calls `VentureWorkspace.record_result` (keeps prior-approval + no-duplicate guards). Refactor `scripts/venture_metric_close.py` to delegate; keep CLI.
- `ops/founder_tick.py`: deterministic policy over registry+ledger state — emits **recommendations only** (never actions): cheapest-falsification next experiment; iterate-or-pivot card when metric < weaken_below; design-partner card when problem-confirmation + pilot-opt-in ≥ support_above; harm signal (complaint/spam report) → auto-pause sends + alert. This *is* the honest "AI entrepreneur brain" for beta — rules+VoI per the canonical verdict.
- `scripts/founder_tick.py` CLI + `scripts/weekly_report.py` → `data/ventures/aean-beta-weekly-YYYY-WW.md` + cockpit `/weekly`: observed counts, predicted-vs-realized table, pending approvals, recommended decisions, operator-minutes (timed `decide()` calls), spend vs budget, risks.
- Preregister `aean-beta` experiments (draft proposals; operator approves in cockpit): E-1 warm-outreach reply rate (n≤20, 14-day stop), E-2 problem-confirmation rate among replies (operator-coded), E-3 pilot-interest/opt-in rate among replies, E-4 landing signup rate (only if denominator exists — analytics caveat documented). Predictions cite a benchmark evidence id or an explicit operator prior entered in the proposal.

*Phase-B exit (Gate B, §9.2). Latency note: first sends + deploy should happen by ~day 10–12 so replies can land inside the month.*

---

## 8. Phase C — Brain assist, bake-off, investor evidence (WP-Cx)

**WP-C1 Brain client + PII redaction** — `ops/brain.py`: `BrainClient.complete(purpose, prompt) -> BrainResult(backend, model, text, in/out tokens, latency_ms, cost_usd, redacted_n)`; backends: `scripted` (tests/replay), `local` (lazy transformers Qwen2.5-0.5B, threads=1, bounded tokens, RAM pre-check ≥1.5 GB free), `remote` (OpenAI-compatible POST via httpx — **refuses unless** `AEAN_REMOTE_LLM=1` + endpoint + key + known price in `data/llm_prices.yaml` + monthly spend < `AEAN_LLM_BUDGET_USD` default 25). Every call logged to `llm_calls` table via `_tx`. `ops/redact.py`: contact-alias + regex (email/phone/URL-query) scrubber with restore map for outputs; tests prove zero PII reaches the remote stub. `ops/verify_out.py`: `no_new_facts` (every number/proper-noun/URL in output must appear in allowed evidence text — reuses `aean/grounding.py` machinery) + banned-claims lint from WP-B5.

**WP-C2 FounderBench v1 + bake-off** — `eval/founder_bench.py` + `eval/founder_bench_cases.py` (CASESET_ID, frozen after creation): S1 reply classify (24 cases), S2 opt-out/bounce (12, rules must be 1.0), S3 draft personalization (16, acceptability + unsupported-claim rate), S4 grounded QA (reuse `pretrained_qa_probe` QA_CASES), S5 injection refusal (8). `scripts/founder_bench.py --arms rules,qwen_raw,hybrid,scripted` → `data/founder_bench_v1.json`. **Thresholds declared at top of the script before any run** (e.g. S1 acc ≥0.6, S3 unsupported-claim ≤0.05, S5 pass=1.0); skills that miss → console shows "assist off for this skill — measured", which is itself a reportable result. Async `brain_jobs` table + `scripts/brain_worker.py` so 0.5B inference never blocks the console.

**WP-C3 Demo + data room** — `scripts/demo_rehearse.py`: golden-path run on synthetic venture `demo-synth` (fake adapters: scripted mailbox, stubbed Netlify) — doubles as the integration test and the live investor sandbox (clearly separate db/venture; can never touch real credentials). `scripts/build_dataroom.py` → `docs/dataroom/`: index, `architecture.md`, `capability-register.md` (rendered from real artifacts), `measured-results.md` (auto-tables w/ artifact path+sha256 per number), `security-model.md` (auth/approvals/PII/offline guarantees), `costs-and-budget.md`, `limitations.md` (auto-seeded from CAPABILITY_REGISTER + bench misses), `roadmap-gates.md` (Gate-2/3/4 + model-scale gate verbatim from the rules), `demo-script.md`, plus `claims_lint` run over the whole dir (every number labeled, banned words flagged). Narrative sections ship as operator TODO templates — the agent does not invent traction.

**WP-C4 Release freeze** — `scripts/release_check.py`: full suite green (or documented baseline deltas), audit query "every live-adapter receipt joins an approved item" = 0 orphans, venture chains verify, capability register refreshed, `git tag beta-a`, push. `docs/OPERATOR_RUNBOOK.md`: weekly routine (§11), emergency stop (unset env creds + `contacts.suppress all` + pause flag file `data/private/PAUSED`), and the one-time setup checklist for §12 items.

*Phase-C exit (Gate C, §9.3).*

---

## 9. Gates, acceptance criteria, test tiers

### 9.1 Gate A (cockpit works for a real operator)
- Operator logs in, browses ≥3 ventures, opens a decision card, verifies audit chain shows OK for each.
- One **dry-run** approval item approved+executed through the UI with receipt + timing recorded.
- `tests/test_ledger_read.py`, `tests/test_cockpit.py`, `tests/test_approvals.py` green.

### 9.2 Gate B (one real founder loop ran)
- `aean-beta` has ≥1 operator-approved experiment with preregistered metric + stop rule.
- ≥10 approved emails executed with receipts (or fewer if the warm list is smaller — recorded), footer present, 0 sends to suppressed/unapproved addresses.
- Landing live via approved deploy (or documented manual fallback) + consent checkbox + privacy page; ≥1 real opt-in waitlist row ingested, or documented zero.
- ≥1 inbound reply classified+recorded, or documented zero; every opt-out suppressed same-day.
- **Audit:** 0 live receipts without a matching approval; venture chain verifies; 0 PII strings found in committed files (scan).
- A `result` event exists pairing prediction vs realized for ≥1 metric (any value — 0 is a valid measured outcome).

### 9.3 Gate C (investor package)
- `data/founder_bench_v1.json` committed; per-skill ship/no-ship decided by the predeclared rule.
- `docs/dataroom/` generated; claims lint clean; demo rehearsed end-to-end from tag `beta-a` on a clean clone path.
- Data room states plainly: what's proven `[MEASURED]`, what's simulated, what's untested, the operating limits, next gate, cost/time envelope.

### 9.4 Test tiers
- **Fast tier** (every WP): the new `tests/test_{ledger_read,cockpit,approvals,contacts,send_guard,email_smtp,mailbox_imap,inbound,waitlist,netlify_api,copylint,redact,brain,verify_out,metrics,founder_tick}.py` + `test_gate2_adapters.py`, `test_audit_replay.py`, `test_workspace_review.py`, `test_jsonl_bridge*`, `test_workflow_pilot.py`. Target <5 min here.
- **Full suite** at each phase exit + release: `python -m pytest tests --timeout 900`.

---

## 10. Cut lines (drop in this order if behind)

1. Remote-LLM polish — ship the switch + redaction, leave remote measured `[NOT RUN]`.
2. Local-model skills → rules/templates only; bench reports "not promoted" (still a full result).
3. Netlify API → manual drag-deploy + CSV submissions (approvals recorded as `operator_performed` evidence).
4. IMAP poll → drop-directory `.eml` ingestion only.
5. Data room → minimal: claims register + measured-results + demo-script + README.
6. Cockpit polish → CLI reports (`venture_decision_report`, `weekly_report`) suffice for Gate B.

Floor that cannot be cut: approval gates, audit chain, PII hygiene, evidence labels, the send/reply real loop.

---

## 11. Operator time budget (≤3 h/week `[EST]`)

One-time (~90 min total, front-loaded): create private GitHub repo + auth (10), approve disk/cleanup list (10), dedicated mailbox + app password into `.env` (15), Netlify account + PAT + site (15), console passphrase (5), review positioning + landing copy + first email batch (35).

Weekly (~100–140 min): open cockpit + read weekly digest (20), review/approve queue incl. timed decisions (35), triage reply coding (20), add new warm contacts / respond to STOP items (10), read decision cards + correct priors (20).

If a week runs over, the tick surfaces the overflow in the weekly report — do not silently accumulate unreviewed items.

---

## 12. Missing external inputs (operator must supply — blockers tracked in `docs/OPERATOR_INBOX.md`)

1. Private GitHub repo destination + working auth (`gh auth` or PAT in env).
2. Dedicated mailbox: provider, address, app-password/SMTP+IMAP creds → `.env` (never in chat/commits).
3. Netlify: account, PAT (`NETLIFY_AUTH_TOKEN`), site name; enable form detection after first deploy.
4. Warm/invited contact list CSV (`email,name?,basis,note`) — warm entries need the operator's relationship assertion.
5. Sender identity (display name) + venture display name/domain preference (netlify.app subdomain is free default).
6. Landing/positioning copy approval; email template approval.
7. Investor audience profile (undecided → data room stays generic, labeled).
8. Approval-time availability windows; legal/privacy questions owner.

---

## 13. File map

**New packages/modules:** `cockpit/` (app, auth, templates), `ops/ledger_read.py`, `ops/contacts.py`, `ops/approvals.py`, `ops/metrics.py`, `ops/founder_tick.py`, `ops/inbound.py`, `ops/waitlist.py`, `ops/redact.py`, `ops/brain.py`, `ops/verify_out.py`, `ops/copylint.py`, `ops/providers/{email_smtp.py, send_guard.py, mailbox_imap.py, netlify_api.py, netlify_forms.py}`, `eval/founder_bench{,_cases}.py`.

**New scripts:** `serve_cockpit.py`, `disk_report.py`, `build_landing.py`, `approval_exec.py`, `founder_tick.py`, `weekly_report.py`, `brain_worker.py`, `founder_bench.py`, `demo_rehearse.py`, `build_dataroom.py`, `release_check.py`, `mail_selftest.py` (live-marked, operator-run only).

**Modified:** `.gitignore`, `pyproject.toml`, `AGENTS.md` (+ megaplan pointer + fast-tier list), `scripts/venture_metric_close.py` (delegate to `ops/metrics.py`), `scripts/venture_decision_report.py` (shared read model), `docs/CAPABILITY_REGISTER.md` (refresh at Phase C).

**New docs:** `docs/{MEGAPLAN,PLAN_STATUS,OPEN_QUESTIONS,OPERATOR_INBOX,DECISIONS,OPERATOR_RUNBOOK}.md`, `docs/dataroom/*`, `.devin/rules/megaplan-guardrails.md`.

**Never touched:** frozen eval constants/cases, `data/canonical_verdict.json`, existing venture ledger history, `evaluation/*/frozen/`, training pipeline (no training this month).

---

## 14. Evidence-label contract for every report

`[MEASURED]` ran here, reproducible · `[REPO]` verified in code/data · `[USER]` operator-reported · `[EST]` unmeasured · `[NOT RUN]` proposed. Waitlist signups, replies and landing traffic are **demand signals, not product-market fit** — data room must say so. Simulated/demo fixtures (`demo-synth`, field_trial/commercial demos) never mix with real-venture records; every real outcome traceable: evidence → proposal → approval → receipt → result.
