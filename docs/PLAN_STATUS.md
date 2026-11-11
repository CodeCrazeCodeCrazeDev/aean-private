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
| WP-C1 `ops/brain.py` + `ops/redact.py` + `ops/verify_out.py` | pending | |
| WP-C2 FounderBench v1 + bake-off | pending | |
| WP-C3 demo + data room | pending | |
| WP-C4 release freeze `beta-a` | pending | |

## Baseline measurements

- Full suite baseline: pending (WP-0.6). Expected ~862 pass `[USER]`.
- Free disk: 9.07 GB `[MEASURED]` (was ~1.5 GB during earlier planning).
