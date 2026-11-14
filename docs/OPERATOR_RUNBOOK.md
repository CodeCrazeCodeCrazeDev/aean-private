# AEAN operator runbook (beta-a)

## Weekly routine (~2 h/week budget)

1. `python scripts/weekly_report.py --venture aean-beta` — skim
   predicted-vs-realized, pending approvals, tick cards. (~5 min)
2. `python scripts/founder_tick.py --venture aean-beta` — read the
   cards top-down; pause_sends always sorts first. (~5 min)
3. Queue what needs deciding (agent-side, no execution):
   `python scripts/queue_approval.py --venture aean-beta --kind ...`
   — `email_send --all --sender <you>` (one item per contact),
   `page_deploy --site-id <id>` (after build_landing), `mail_poll`,
   `forms_pull` (grants). Already queued: mail_poll=#1, forms_pull=#2.
4. Cockpit (`python scripts/serve_cockpit.py`, 127.0.0.1:8765):
   decide pending items in `/approvals`. Nothing executes from the
   page — deciding is deliberate; executing is a separate step.
   Use `/gate-a/intake` to complete and locally export the 46 Gate-A
   operator facts; the page does not submit or save answers server-side.
   (~15–30 min)
5. Execute what you approved:
   `python scripts/approval_exec.py --db data/kernel-beta.sqlite
    --item N --venture aean-beta`
   Re-run is idempotent. Check `orphan_receipts` in the output is
   `[]`.
6. Inbound + waitlist:
   `python scripts/sync_inbound.py --venture aean-beta`
   Drop-dir `.eml`s always process; IMAP runs only with an approved
   `mail_poll` grant + `AEAN_IMAP_*`; Netlify pulls only with a
   `forms_pull` grant + `NETLIFY_SITE_ID`. Ungranted channels report
   "skipped", they don't fail. CSV fallback: add `--csv <export>`.

## Emergency stop — do all three, any order

- `touch data/private/PAUSED` and unset the env creds
  (`AEAN_SMTP_*`, `AEAN_IMAP_*`, `NETLIFY_AUTH_TOKEN`,
  `AEAN_REMOTE_LLM`) — providers dry-run/refuse without them.
- Expire or reject every pending item in `/approvals`.
- `contacts.suppress` any address that complained (suppression wins
  over every basis — it cannot be mailed again until you remove the
  row deliberately).

The stop is reversible: nothing was ever sent without a receipt, so
you can replay exactly what happened.

## One-time setup checklist (Phase-B go-live)

- [ ] private GitHub repo URL handed to agent → remote added
- [ ] dedicated mailbox → `.env` (template exists at repo root,
      auto-loaded): `AEAN_SMTP_*`, `AEAN_IMAP_*` — never in chat
- [ ] Netlify PAT → `.env`: `NETLIFY_AUTH_TOKEN` + `NETLIFY_SITE_ID`
- [ ] `data/private/contacts.csv` (warm contacts; header row is
      already there — `email,name,basis,note,proof_ref`)
- [ ] cockpit passphrase (first `/login` visit)
- [ ] approve: positioning, landing copy, email template batch 1
- [ ] review the 4 draft experiments in `/v/aean-beta/decisions`

### Forgotten cockpit passphrase

The original passphrase cannot be recovered because only its PBKDF2 hash is
stored. Rotate it from a private terminal instead:

```powershell
$env:PYTHONPATH='.'
python -m scripts.reset_cockpit_passphrase
```

The command prompts twice without echoing the value, requires at least eight
characters, creates a timestamped backup beside `data/private/console.json`,
and invalidates all existing browser sessions. It never accepts the
passphrase as a command-line argument. Keep the backup private; it contains
the previous password hash and session-signing secret.

## Rules that don't bend

- Simulated/dry-run records never count as real outcomes — the
  metrics registry only counts `send_completed: sent`.
- A reply STOP suppresses immediately and forever.
- The ledger never stores raw emails — aliases and ≤280-char
  excerpts only.
- No remote model call without redaction + priced model + budget
  headroom.
