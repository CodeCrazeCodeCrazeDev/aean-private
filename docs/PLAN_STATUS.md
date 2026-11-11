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
| WP-A3 `aean-beta` venture init | in progress | |
| WP-A4 market brief | pending | |

## Phase B — Controlled real-world loop

| WP | Status | Notes |
|---|---|---|
| WP-B1 `ops/contacts.py` | pending | |
| WP-B2 `ops/approvals.py` | pending | |
| WP-B3 `ops/providers/email_smtp.py` + send guard | pending | |
| WP-B4 inbound replies (IMAP + drop-dir) | pending | |
| WP-B5 landing builder + Netlify adapter | pending | |
| WP-B6 waitlist ingestion | pending | |
| WP-B7 metrics + founder tick + weekly report | pending | |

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
