# Operator inbox — things only you can do

Newest first. Reply in chat or edit this file; the agent picks up
answers at the start of each session. Time estimates in brackets.
Order follows `docs/MEGAPLAN_V2.md` §9. `python scripts/program_status.py`
(or cockpit `/program`) shows live status of each item.

**If you have 20 minutes today, do exactly this and nothing else:**
(1) open `data/ventures/aean-beta-validation-pack.md` (~5 min),
(2) add 10–20 warm contacts to `data/private/contacts.csv` and tell
me it's done (~10 min), (3) run `python scripts/serve_cockpit.py`
and approve the E-1 outreach motion on `/approvals` (~5 min).
Everything below expands on those three steps. The agent-side
machinery is built; the only gate left is these operator inputs.

## Now — S1 go-live inputs (~60 min total, unblocks the real loop)

- [ ] **Use the simplified validation pack** (~5 min orientation):
  `data/ventures/aean-beta-validation-pack.md` — one outreach email,
  one interview script, one $29 pilot offer, one stop/pivot rule, and
  the blank customer-evidence table. It uses E-1 as the single formal
  outreach approval object; E-2..E-4 remain unapproved downstream drafts
  and are not required for the first validation motion.
- [x] **Dedicated mailbox** — `.env` verified populated 2026-11-26
  `[REPO]`: all `AEAN_SMTP_*`, `AEAN_FROM`, `AEAN_IMAP_*` vars
  non-empty (values never inspected). Deliverability itself is
  `[NOT RUN]` — first real `mail_poll`/`email_send` is the test.
- [x] **Netlify** — `NETLIFY_SITE_ID` written to `.env`
  2026-11-26 `[REPO]` via read-only Netlify API lookup (account has
  a single site, `adi-os-development`). Enable Netlify Forms
  detection after first deploy `[NOT RUN]`.
- [ ] **Warm contact list** (~15 min): `data/private/contacts.csv`
  already has the header row — add lines
  `email,name,basis,note,proof_ref` where `basis` is `warm` (you
  assert the relationship), `inbound_optin`, or `public_invite`
  (+ proof URL). Then I run
  `python scripts/import_contacts.py --csv data/private/contacts.csv
  --venture aean-beta --assert-warm`. Target 10–20 people.
- [ ] **Cockpit approvals** (~30 min): `python
  scripts/serve_cockpit.py` → 127.0.0.1:8765 → `/approvals` decides;
  `scripts/approval_exec.py` executes. Review: positioning
  statement, E-1 only for the first outreach motion, and each exact email
  batch. E-2..E-4 and landing work are optional later measurements, not
  prerequisites for direct customer conversations. `mail_poll` and
  `forms_pull` grants already pending as items #1/#2 — **update
  2026-11-28: both kernel `pending_items` now read `status=expired`
  (7-day TTL lapsed); re-queue them with
  `PYTHONPATH=. python scripts/queue_approval.py --venture aean-beta
  --kind mail_poll` (and `--kind forms_pull`) when you sit down to
  approve, or the reply-poll/INGEST path can't run after E-1 sends.**
- [x] **Self-improvement pipeline init** — `self_improve` schema
  created on `kernel-beta.sqlite` 2026-11-26 `[REPO]` (additive,
  idempotent). Capability sensing still needs real runs afterward —
  this only switched the pipeline on.

## Gate A + pilot prep (parallel; ~2 h spread over weeks)

- [ ] **Gate-A intake** (~45 min): cockpit `/gate-a/intake` — 46
  operator facts, exported to `data/private/gate-a/intake.json`.
  I run check + assemble once you export, then
  `scripts/gate_a_review_packets.py assemble` to build the two private
  reviewer packets under `data/private/` (WP-S2.2 done; verify before
  sending).
- [ ] **Name two reviewers**: (a) one independent person not
  involved in building AEAN for the consent/privacy/test-receipt
  controls; (b) one qualified Kenyan data-protection professional
  for the data-role/ODPC control — that control accepts
  `professional_review` only, a friend cannot substitute. Any review
  fee is a separate one-off approval (~KES/$ TBD by them).
- [ ] **Signed review return** (~30 min when reviews arrive): put the
  signed review documents and reviewer/verifier identity under
  `data/private/gate-a/reviews/` (or tell me the path). I draft each
  control JSON strictly from those real artifacts — never placeholders.
  Dry-run `python -m scripts.commercial_readiness check --db
  <kernel-db> --venture <venture-id> --record <control.json>
  --idempotency-key <stable-control-key>`; only after `ready_to_record`
  run the same command as `record`, then `assess`/`review`.
- [ ] **Consenting owner**: one real business owner with a real
  software-selection problem willing to do a zero-cost advisory
  pilot + 14/30-day follow-up (`docs/27_SOFTWARE_SELECTION_PILOT.md`
  has the invitation text). Needed only after Gate-A snapshot is
  approved.

## Optional

- [ ] **Colab eval cells** — CANCELLED: the whole `qwen_colab_*`
  runner family was removed with the Qwen program (operator
  decision 2026-11-26). The external-eval path is parked until
  AEAN model v1 exists (`docs/87_AEAN_MODEL_V1_SPEC.md`); the
  measured receipts stay frozen under `evaluation/` + `data/`.
- [ ] **AEAN model v1 decisions** (~20 min): the spec
  (`docs/87_AEAN_MODEL_V1_SPEC.md`) ends with three calls only
  you can make — protocol id/version pinning, supervised-vs-
  distilled first training source, and whether v1 binds to the
  retired `ops/brain.py` local slot or stays decision-path-only.
- [ ] **Remote LLM** (only if you want the remote assist path):
  `.env` `AEAN_REMOTE_LLM=1`, `AEAN_LLM_ENDPOINT`, `AEAN_LLM_KEY`,
  `AEAN_LLM_MODEL` (must be priced in `data/llm_prices.yaml`),
  `AEAN_LLM_BUDGET_USD` (default 25). Off = local/scripted only.

## Done

- [x] **Self-development agenda live** — `self-development-v1`
  composes venture viability (+stage history), decision corpus,
  improvement debt, capability coverage, marketplace queue and
  self-funding into a ranked p0/p1/p2 "what should the machine build
  next" list. Visible on `/program` (cockpit), `scripts/
  self_development.py --render`, founder_tick cards, weekly_report
  section, and every sleep_cycle run. Read-only; acting on items
  still needs your approvals. `agenda_trend` (`--trend`) will show
  whether recommendations persist once sleep reports accumulate.

- [x] **Private backup repo** — `origin` =
  github.com/CodeCrazeCodeCrazeDev/aean-private; master + tags
  pushed 2026-11-12. (WP-0.3)
- [x] **Megaplan v2 adopted + merged** — `devin/aean-genesis-rhi-skills`
  merged to master (`2a270f7`) 2026-11-19; sequencing now
  `docs/MEGAPLAN_V2.md`.
- [x] **Disk cleanup dispositions** — 2026-11-19: **delete nothing**
  (operator decision). Superseded in part on 2026-11-26: the Qwen
  program was retired and its ~4.3–4.5 GB local snapshot removed; free
  space was subsequently measured at 14 GB. The keep-all disposition
  otherwise stands.
- [x] **`nul` file** — kept per the same disposition.

## Corpus-review refresh (blocks the extended-LM-base experiment)

- [ ] **Re-review `evidence_sft_corpus.jsonl` (~5 min)**: `data/lm_docs.review.json` fails closed — sft-001 bytes changed post-review (`0e0c6913…` now vs `083873aa…` recorded). New helper does the bookkeeping: read the file, then run
  `PYTHONPATH=. python -B scripts/corpus_review_refresh.py --manifest data/lm_docs.review.json --attest "operator re-review 2026-11-28: <what you checked>"`
  It updates the stale sha, refreshes `reviewed_at`/`valid_until`, records your attest text as `review.source`, and re-validates through the real gate before finishing. Checked mode (no `--attest`) shows per-file MATCH/STALE without writing. This unblocks a stage0 steps-ladder run (300→1k/3k) that tests whether the measured copy ceiling is a base-training deficit vs a 2M-params deficit — the open question PLAN_STATUS's induction probe narrowed to "the circuit never formed."
