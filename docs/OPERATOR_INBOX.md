# Operator inbox — things only you can do

Newest first. Reply in chat or edit this file; the agent picks up
answers at the start of each session. Time estimates in brackets.

## Done

- [x] **Private backup repo** — `origin` = github.com/CodeCrazeCodeCrazeDev/
  aean-private; master + tags pushed 2026-11-12. (WP-0.3)

## Now (unblocks Phase 0)
- [x] **DISK EMERGENCY — resolved ~23:30** (was 0 bytes at ~23:05 on
  2026-11-12): `data/moonvit_v2.safetensors` (895 MB bf16) was
  converted in place to `data/moonvit_v2_int8.safetensors` (432 MB)
  and the original removed — ~450 MB freed. C: back to ~250 MB free.
  **Verified 2026-11-14** `[MEASURED]`: int8 weights load and produce
  real features — `scripts/moonvit_real_image_probe.py` measured
  Fashion-MNIST linear probe 0.800 vs raw-pixel 0.722 vs chance
  0.10 (see `docs/K3_CAPABILITY_GAPS.md`). Note the recurring
  pagefile-growth disk thrash on this box (C: repeatedly hit 0 MB
  under torch+RAM load, then released); feature extraction now runs
  in retried subprocess chunks to survive it.
- [ ] **Disk cleanup dispositions** (~5 min — emergency over, this is
  now routine): the bf16 moonvit file is already gone (converted to
  int8, 432 MB). Remaining asks: `.tmp/k3_index.json` (57 MB scratch,
  re-derivable) — keep/delete; `nul` (28 B) below; ~30 nine-MB
  checkpoints — keep/delete after glancing at
  `docs/CHECKPOINT_INVENTORY.md`. See `docs/disk-inventory.md`.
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
