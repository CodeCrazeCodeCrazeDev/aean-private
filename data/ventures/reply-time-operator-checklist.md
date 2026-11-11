# reply-time — operator checklist for the real discovery cycle

Everything below is BY HAND. The system drafted and preregistered;
only the operator can send, record, and time. Nothing here authorizes
the agent to contact anyone.

## State now (hash-chained ledger, verified)

Two preregistered predictions, operator-approved 2026-11-05:

| Proposal | Metric | Prediction | Stop rule | Budget |
|---|---|---|---|---|
| `3f566cc4e00fb6a6` | `reply_rate` | 0.20 | 40 sends or 2 weeks | $0 |
| `8348e5f4c61feaa5` | `lost_work_self_report_rate` | 0.50 | same | $0 |

Draft messages: `reply-time-outreach-drafts.md` (5 variants, edit to
sound like you — they must not read as a form letter).

## Consent rules (already preregistered)

- Send from your own account/number to people you can legitimately
  reach — warm contacts, public trade groups, or cold contacts where
  one polite research question is appropriate.
- One question per message, no pitch, no follow-up beyond draft #5.
- If anyone says stop or doesn't reply, they are done — no chasing.
- Do not paste anyone's real name, phone, or identifying details into
  the ledger: use `outreach-N` refs.

## Per send — log immediately

```powershell
PYTHONPATH=. python scripts/venture_cycle.py evidence --venture reply-time `
  --claim "sent outreach variant <1-5> to outreach-<N>" `
  --source-id outreach-<N>-send --observed-at <YYYY-MM-DD> `
  --known-at <YYYY-MM-DD> --basis observed
```

## Per reply — log verbatim or close summary, one event each

```powershell
PYTHONPATH=. python scripts/venture_cycle.py evidence --venture reply-time `
  --claim "outreach-<N> replied: <summary incl. whether they report losing booked work to missed/slow calls>" `
  --source-id outreach-<N>-reply --observed-at <YYYY-MM-DD> `
  --known-at <YYYY-MM-DD> --basis observed
```

Also log non-replies only at stop time (send without reply = one line
in your tally sheet; no per-event needed).

## Effort log — REQUIRED (human effort is currently unmeasured)

Keep a tally as you go; write it into the ledger as a note:

| Step | Minutes |
|---|---|
| Editing drafts to sound like you | |
| Sending each message (total) | |
| Reading/coding replies | |
| Recording results | |

```powershell
PYTHONPATH=. python scripts/venture_cycle.py evidence --venture reply-time `
  --claim "operator effort for outreach cycle: <X> min send, <Y> min code/record" `
  --source-id operator-effort-log --observed-at <YYYY-MM-DD> `
  --known-at <YYYY-MM-DD> --basis reported_by_source
```

## At the stop rule (40 sends OR 2 weeks — deadline ~2026-11-19)

The close is mechanical arithmetic over your logged events — use
`venture_metric_close.py` (it counts sends/replies from the ledger,
compares against the preregistered prediction, refuses double-close,
and appends the hash-chained result itself):

```powershell
# 1) dry-run first -- shows k, n, value, abs_error vs prediction
PYTHONPATH=. python scripts/venture_metric_close.py --venture reply-time `
  --metric reply_rate --observed-at <YYYY-MM-DD> --known-at <YYYY-MM-DD> --dry-run

# 2) rerun without --dry-run to append the result record
PYTHONPATH=. python scripts/venture_metric_close.py --venture reply-time `
  --metric reply_rate --observed-at <YYYY-MM-DD> --known-at <YYYY-MM-DD>

# 3) lost-work coding: YOU name which reply ids self-report lost work
#    (the agent never codes reply content)
PYTHONPATH=. python scripts/venture_metric_close.py --venture reply-time `
  --metric lost_work_self_report_rate --yes outreach-3 outreach-7 `
  --observed-at <YYYY-MM-DD> --known-at <YYYY-MM-DD> --dry-run
#    rerun without --dry-run to append
```

If a logged send/reply was entered wrong, fix it BEFORE closing:
`venture_cycle.py correct --venture reply-time --evidence <id>
--reason "..." --replacement "..."` — corrections append to the chain;
nothing is rewritten.

Then `python scripts/venture_cycle.py report --venture reply-time` to
see predicted-vs-realized side by side.

## What this does and does not prove

- DOES: exercise the full loop with genuine responses; test two
  preregistered numbers; measure real operator effort.
- DOES NOT: prove willingness to pay, conversion, or demand at any
  price. Small n and reply bias are expected failure modes — they are
  preregistered, so a null or biased result is still a valid outcome.
