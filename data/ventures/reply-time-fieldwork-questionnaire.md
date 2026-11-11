# reply-time — fieldwork questionnaire pack

Venture: missed-call / speed-to-lead tooling for local service
businesses (plumbers, HVAC, electricians, cleaners, handymen, salons).

Preregistered metrics (do not change the questions after sending):
- `reply_rate` — replies / sends, predicted 0.20
- `lost_work_self_report_rate` — of owners who reply, share who
  self-report losing booked work to missed/slow calls, predicted 0.50

Stop rule: 40 sends or 2 weeks, whichever first.
Rules: one question per cold message, no pitch, honor any "stop",
log every send/reply via the checklist commands, refer to contacts
only as `outreach-N` in the ledger.

---

## PART A — cold message variants (pick one per contact)

### A1 — SMS / DM (shortest)

> Hi [name], I run a small research project on how local [trade]
> businesses handle missed calls — not selling anything. Honest
> question: when a customer calls and you can't answer, do you think
> you lose the job? A yes/no plus a rough guess is plenty. Thanks
> either way.

### A2 — cold email

> Subject: quick question about missed calls at [business name]
>
> Hi [name], I'm researching how often service businesses lose booked
> work to unanswered calls. Not selling anything — collecting real
> numbers. If you had to guess: what % of your missed calls turn into
> lost jobs? A one-line answer is plenty.

### A3 — trade-group / forum post (Facebook group, Nextdoor, Reddit)

> Question for the trades here: when you're on a job or it's after
> hours and can't pick up — what happens to that caller in your
> experience? Do they wait, call back later, or ring the next guy?
> Trying to gauge how much booked work evaporates this way.

### A4 — warm contact

> Hey [name] — quick question about your business. When you miss a
> call from a new customer, how often do they end up booking someone
> else? I'm looking into this and your honest rough guess helps.

### A5 — follow-up (only if they replied)

> Appreciate it — matches what I'm hearing. One more if you're game:
> would something that instantly texts the caller back ("sorry, on a
> job — what do you need?") change the answer, or do people just move
> on no matter what?

---

## PART B — phone / in-person discovery interview (~10 min)

Use when a contact agrees to talk. Consent first:

> "Can I take notes for a small research project? No names published,
> you can stop anytime."

1. **Context** — "Walk me through last week. Roughly how many
   inbound calls did you get, and how many could you not answer?"
2. **What happens next** — "What do you think happens to the ones
   you can't answer?" (do NOT lead; let them say wait/call back/lost)
3. **Frequency estimate** — "Out of 10 unanswered new-customer calls,
   how many would you guess still become a job?" (this is the
   lost-work estimate — record the number verbatim)
4. **Cost sense** — "What is one booked job worth to you, roughly?"
5. **Current workaround** — "What do you do about it today —
   voicemail, call-back list, answering service, nothing?"
6. **Tried solutions** — "Have you tried anything — texting back,
   booking apps, an answering service? What happened?"
7. **Reaction test** — "If something texted the caller back within
   a minute asking what they need, would that change anything for
   you?" (listen for "people just move on" vs "that would help")
8. **Money probe** — "Is that something a business like yours
   would pay for, or is voicemail good enough?"
9. **Close** — "Who else should I ask about this?"

Record verbatim quotes where possible; do not paraphrase numbers.

---

## PART C — coding sheet (fill per contact)

| Field | Value |
|---|---|
| outreach-N | N |
| channel | sms / email / forum / warm / call |
| sent (Y/N, date) | |
| replied (Y/N) | → reply_rate numerator |
| self-reports lost work (Y/N/unclear) | → lost_work numerator |
| their loss estimate (%, verbatim) | |
| job value mentioned | |
| current workaround | |
| would-pay signal (yes/no/maybe) | |
| verbatim quote worth keeping | |

Coding rule (preregistered): a reply counts as a
lost-work self-report only if the owner explicitly says missed/slow
calls cost them work — "yes, they book someone else", "probably half",
"all the time" count; "not sure", "maybe", silence do not.

---

## PART D — logging commands

Per send:
```bash
PYTHONPATH=. python scripts/venture_cycle.py evidence --venture reply-time \
  --claim "sent outreach variant <A1-A5> to outreach-<N> via <channel>" \
  --source-id outreach-<N>-send --observed-at <YYYY-MM-DD> \
  --known-at <YYYY-MM-DD> --basis observed
```

Per reply:
```bash
PYTHONPATH=. python scripts/venture_cycle.py evidence --venture reply-time \
  --claim "outreach-<N> replied: <verbatim or close summary>" \
  --source-id outreach-<N> --observed-at <YYYY-MM-DD> \
  --known-at <YYYY-MM-DD> --basis observed
```

When done (or stop rule hits):
```bash
PYTHONPATH=. python scripts/venture_metric_close.py \
  --venture reply-time --metric reply_rate

PYTHONPATH=. python scripts/venture_metric_close.py \
  --venture reply-time --metric lost_work_self_report_rate \
  --yes <outreach ids you coded as lost-work yes>
```

Then regenerate `data/ventures/reply-time-decision-report.md` via
`scripts/venture_decision_report.py` — it will show realized vs the
preregistered 0.20 / 0.50.
