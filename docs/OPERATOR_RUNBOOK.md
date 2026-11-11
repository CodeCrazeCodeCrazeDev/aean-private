# AEAN operator runbook (beta-a)

## Weekly routine (~2 h/week budget)

1. `python scripts/weekly_report.py --venture aean-beta` — skim
   predicted-vs-realized, pending approvals, tick cards. (~5 min)
2. `python scripts/founder_tick.py --venture aean-beta` — read the
   cards top-down; pause_sends always sorts first. (~5 min)
3. Cockpit (`python scripts/serve_cockpit.py`, 127.0.0.1:8787):
   decide pending items in `/approvals`. Nothing executes from the
   page — deciding is deliberate; executing is a separate step.
   (~15–30 min)
4. Execute what you approved:
   `python scripts/approval_exec.py --db data/kernel-beta.sqlite
    --item N --venture aean-beta`
   Re-run is idempotent. Check `orphan_receipts` in the output is
   `[]`.
5. Inbound: `python` drop `.eml`s into
   `data/private/inbox/aean-beta/` or approve a `mail_poll` grant
   for IMAP; replies land as alias-excerpt evidence.
6. Waitlist: approve a `forms_pull` grant + pull, or export the
   Netlify CSV and `python -m ops.waitlist` style import via the
   weekly script path.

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
- [ ] dedicated mailbox → `.env`: `AEAN_SMTP_HOST/PORT/USER/PASS`,
      `AEAN_IMAP_HOST/USER/PASS` (never in chat)
- [ ] Netlify PAT → `.env`: `NETLIFY_AUTH_TOKEN` + site name
- [ ] `data/private/contacts.csv` (warm contacts, `basis` column)
- [ ] cockpit passphrase (first `/login` visit)
- [ ] approve: positioning, landing copy, email template batch 1
- [ ] review the 4 draft experiments in `/v/aean-beta/decisions`

## Rules that don't bend

- Simulated/dry-run records never count as real outcomes — the
  metrics registry only counts `send_completed: sent`.
- A reply STOP suppresses immediately and forever.
- The ledger never stores raw emails — aliases and ≤280-char
  excerpts only.
- No remote model call without redaction + priced model + budget
  headroom.
