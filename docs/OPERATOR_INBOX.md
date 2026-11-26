# Operator inbox — things only you can do

Newest first. Reply in chat or edit this file; the agent picks up
answers at the start of each session. Time estimates in brackets.
Order follows `docs/MEGAPLAN_V2.md` §9. `python scripts/program_status.py`
(or cockpit `/program`) shows live status of each item.

## Now — S1 go-live inputs (~60 min total, unblocks the real loop)

- [x] **Dedicated mailbox** — `.env` verified populated 2026-11-26
  `[REPO]`: all `AEAN_SMTP_*`, `AEAN_FROM`, `AEAN_IMAP_*` vars
  non-empty (values never inspected). Deliverability itself is
  `[NOT RUN]` — first real `mail_poll`/`email_send` is the test.
- [ ] **Netlify** (~15 min): `NETLIFY_AUTH_TOKEN` is set `[REPO]`
  but **`NETLIFY_SITE_ID` is still empty** — Site settings → Site
  details → copy the site ID into `.env`. Enable Netlify Forms
  detection after first deploy.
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
  statement, landing copy, the 4 draft experiments (E-1..E-4 in
  `/v/aean-beta/decisions`), and each email batch. `mail_poll` and
  `forms_pull` grants already pending as items #1/#2.
- [ ] **Self-improvement pipeline init** (~2 min): the
  self-development agenda flags `improvement-uninitialized` — the
  `self_improve` schema was never created on `kernel-beta.sqlite`,
  so capability sensing has never run. One command creates the
  empty tables (additive, idempotent):
  `PYTHONPATH=. python -c "from ops.kernel import Operator; from
  ops.self_improve import SelfImproveLoop;
  SelfImproveLoop(Operator('data/kernel-beta.sqlite'))"`.
  Capability measurement still needs real runs afterward — this
  only switches the pipeline on.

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

- [ ] **Colab eval cells** (free tier; paste the `AEAN_*_RECEIPT`
  line back; eval-only, no weights change):
  - `scripts/qwen_colab_rhi6_quick.py` — **recommended next**:
    rhi-006, 4B + chat template + JSON-prefix forcing (~18 gens).
    The structural repair after rhi-005b rejected the truncation
    hypothesis; full: `qwen_colab_rhi6.py`
  - Optional extra ablation: edit `MODEL_ID` in
    `qwen_colab_rhi6_quick.py` to a non-thinking instruct
    checkpoint — isolates reasoning-style vs task difficulty
  - Full dev searches (`qwen_colab_rhi5b.py`, `qwen_colab_rhi6.py`,
    ~82 gens each) — optional; quick runs already show the
    0.167 invariant across five variants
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
  (operator decision). Note: free space measured 0.22 GB; the
  4.55 GB `data/qwen3_5_2b/model.safetensors` is the first reclaim
  candidate if disk-full errors appear — locally unusable (RAM <
  bf16 requirement), re-downloadable, sha256 recorded.
- [x] **`nul` file** — kept per the same disposition.
