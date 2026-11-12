# Operator inbox — things only you can do

Newest first. Reply in chat or edit this file; the agent picks up
answers at the start of each session. Time estimates in brackets.

## Now (unblocks Phase 0)

- [ ] **Create the private backup repo** (~3 min): on github.com, make
  an EMPTY private repo (no README/license), name e.g. `aean-private`,
  and tell me the URL. Your git credential manager is already authed,
  so I'll `git remote add origin <url> && git push -u origin master
  --tags` myself. (WP-0.3)
- [ ] **Disk cleanup dispositions** (~10 min): see
  `docs/disk-inventory.md`. The big two are `data/moonvit_v2.safetensors`
  (895 MB, re-downloadable) and `.tmp/k3_index.json` (60 MB scratch).
  Reply keep/delete per row; ~30 nine-MB checkpoints need a keep/delete
  decision after you glance at `docs/CHECKPOINT_INVENTORY.md`.
- [ ] **`nul` file** — a 28-byte artifact at the repo root from a bad
  shell redirect. Approve deleting it (needs `del "\\?\...\nul"`).

## Before Phase B goes live (~30 min total) — ALL code is built and
## tested; these four inputs are the only remaining blockers

- [ ] **Dedicated mailbox**: provider + address + app password. A
  ready-to-fill `.env` template is at the repo root (gitignored,
  auto-loaded by `approval_exec`, `sync_inbound`, `brain_worker`) —
  fill `AEAN_SMTP_*` and `AEAN_IMAP_*`. Never paste creds in chat.
- [ ] **Netlify**: account + Personal Access Token → `.env` as
  `NETLIFY_AUTH_TOKEN` and `NETLIFY_SITE_ID` (Site settings → Site
  details). Enable Netlify Forms detection after first deploy.
- [ ] **Warm contact list**: `data/private/contacts.csv` already has
  the header row — add lines `email,name,basis,note` where `basis` is
  `warm` (you assert the relationship), `inbound_optin`, or
  `public_invite` (+ proof URL). Then I run
  `python scripts/import_contacts.py --csv data/private/contacts.csv
  --venture aean-beta --assert-warm`.
- [ ] **Approvals** (in the cockpit, `python scripts/serve_cockpit.py`):
  positioning statement, landing copy, the 4 draft experiments, and
  each email batch. The `/approvals` page decides; nothing executes
  from the page — `scripts/approval_exec.py` runs it. Items get
  queued via `scripts/queue_approval.py` (mail_poll=#1 and
  forms_pull=#2 grants already pending).
- [ ] **Experiment reviews**: the 4 preregistered experiments
  (E-1..E-4 in `/v/aean-beta/decisions`) need your approve/reject —
  metric close can't happen on drafts.

## Optional

- [ ] **Remote LLM** (only if you want the remote assist path):
  `.env` `AEAN_REMOTE_LLM=1`, `AEAN_LLM_ENDPOINT`, `AEAN_LLM_KEY`,
  `AEAN_LLM_MODEL` (must be priced in `data/llm_prices.yaml`),
  `AEAN_LLM_BUDGET_USD` (default 25). Off = local/scripted only.
