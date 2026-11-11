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

## Before Phase B goes live (~30 min total)

- [ ] **Dedicated mailbox**: provider + address + app password. Put
  creds in `.env` at repo root (gitignored) as `AEAN_SMTP_HOST/PORT/
  USER/PASS` and `AEAN_IMAP_HOST/USER/PASS`. Never paste them in chat.
- [ ] **Netlify**: account + Personal Access Token → `.env` as
  `NETLIFY_AUTH_TOKEN`; tell me the site name. Enable Netlify Forms
  detection after first deploy.
- [ ] **Warm contact list**: CSV `email,name?,basis,note` — `basis`
  must be `warm` (you assert the relationship), `inbound_optin`, or
  `public_invite` (with a URL). Place at `data/private/contacts.csv`
  (gitignored) or hand me the rows.
- [ ] **Approvals**: positioning statement, landing copy, and each
  email batch need your explicit approve in the cockpit.
