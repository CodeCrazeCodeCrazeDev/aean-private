# aean-beta validation pack — one funnel, one offer, one decision rule

Status: operator worksheet. Nothing here authorizes the agent to contact
anyone, deploy anything, collect payment or treat a polite reply as demand.
Use contact aliases only; do not paste names, email addresses or phone
numbers into this file.

## The validation unit

For the next two weeks, test only this unit:

- **Customer:** solo online founders making validation/ops decisions alone.
- **Problem:** deciding whether an idea, feature or market is worth pursuing
  eats founder time and lacks a reliable stop/pivot process.
- **Offer:** a one-week, operator-led validation-decision sprint for one real
  decision, priced at **$29 for the first paid pilot**.
- **Outcome sold:** a concise evidence-backed decision brief, a costed next
  experiment or stop/pivot recommendation, and one follow-up interpretation.
- **Not the offer yet:** an autonomous AI cofounder subscription. AEAN is
  internal tooling for the operator.

The Gate-A software-selection pilot is deferred until this funnel has real
rows. Do not blend the two customer/problem pairs.

## 1. Outreach email

Use template `warm-research-v1` only if you prefer its shorter reply-only
ask. The preferred template is `warm-research-v2`:

> I'm researching how solo founders decide whether an idea is worth
> building — especially where validation and routine operations eat time
> or go wrong.
>
> Would you be open to a 20-minute conversation? I'm trying to understand
> the workflow, not pitch you. If easier, a short reply is fine:
>
> 1. What are you building or deciding right now?
> 2. What did you do the last time you tried to decide whether anyone
>    wanted it, and where did that process break down?
>
> This is research, not a pitch — I won't add you to anything.

The approved send path already appends sender identity, AI-assistance
disclosure and STOP opt-out. Do not strip them.

## 2. Interview script

Ask permission to take notes first. Then use these questions in order;
do not pitch until the end, and record exact language where possible.

1. What are you building or deciding right now?
2. What did you do the last time you tried to decide whether anyone wanted it?
3. Walk me through the actual steps and tools you used.
4. How long did it take? What did it cost in money, delay or missed work?
5. Where did the process break down?
6. What have you already tried since then?
7. If I offered to structure one real validation decision end-to-end next
   week for $29, would you commit to that now? If not, what makes it not
   worth paying for?

A verbal "that sounds interesting" is not commitment. A commitment is a
payment, a deposit, or a scheduled start around a real decision with a
clear agreement to pay if the operator offers the sprint.

## 3. Operator execution sequence

Use existing proposal E-1 (`7fa02021953d7d40`) as the formal approval
object for the outreach motion. Its narrow metric is reply rate; this
pack's stop/pivot screen is the operator decision rule. E-2 through E-4
are downstream measurement fragments, not independent experiments to
approve now. Leave them unapproved unless real rows justify more formal
measurement; the agent cannot make that review decision for you.

This pack is the minimum commercial-validation motion, not a claim that
the wider Gate-B checklist is complete. Gate B still includes landing and
measurement plumbing if you choose to complete that broader gate. For the
next two weeks direct conversations take precedence; the landing page is
optional.

Then:

```powershell
# 1. Add 10-20 warm contacts to data/private/contacts.csv, then:
PYTHONPATH=. python scripts/import_contacts.py --csv data/private/contacts.csv `
  --venture aean-beta --assert-warm

# 2. Queue one approval item per eligible contact. Use your real display name.
PYTHONPATH=. python scripts/queue_approval.py --venture aean-beta `
  --kind email_send --template warm-research-v2 --sender "<your-name>" --all `
  --trace-id 7fa02021953d7d40

# 3. Review the exact bodies in the cockpit, approve only what you mean to send:
PYTHONPATH=. python scripts/serve_cockpit.py

# 4. After approval, execute through the approval executor. Prefer explicit
# item ids until you are confident what is approved.
PYTHONPATH=. python scripts/approval_exec.py --db data/kernel-beta.sqlite `
  --venture aean-beta --private data/private --item <id>
```

If any contact says stop, opt them out immediately and do not contact them
again. Do not use scraped or purchased lists for this test.

### Discovering more contacts and preparing replies

Run `python scripts/discover_outreach_contacts.py --venture aean-beta --query "solo founder available for interviews bootstrapping" --limit 20` from the checkout that holds your contact database. You can also pass specific first-party interview pages with repeatable `--url` options. The search provider can be unavailable. The command reports deferred sources and writes any candidates to a private review CSV.

Read each source and confirm the invitation covers this research request. Keep only qualifying rows, enter real names where known, and rename the reviewed CSV column `proposed_basis` to `basis`. Then import the reviewed file and queue the eligible new recipients with explicit `--to` arguments and the E-1 trace ID. Candidate rows never import or queue themselves.

To prepare acknowledgments for new human replies, run `python scripts/sync_inbound.py --venture aean-beta --reply-drafts-sender "peterson"`. IMAP still requires an active operator-approved `mail_poll` grant. A draft is queued only if the sender remains eligible and the inbound message replies to a recorded live send for that contact in this venture. The draft uses a fixed acknowledgment and the original thread. Review each item in the cockpit before execution.

### Recording replies into the evidence ledger

Keep raw reply text and notes under `data/private/`. When a reply arrives,
create or append to `data/private/validation-replies.txt` using one
pipe-delimited row per contacted alias. The summary and notes must be
de-identified; do not paste names, email addresses or phone numbers:

```text
r001 | deidentified reply summary | contact=c01 | problem=yes | pilot=unclear | interview=no | commitment=none | workaround=manual spreadsheets | cost_time=two weekends | notes=deidentified note
```

`problem`, `pilot` and `interview` accept `yes`, `no` or `unclear`;
`commitment` accepts `none`, `verbal_interest`, `scheduled_paid_start`,
`deposit_commitment`, `payment_commitment` or `unclear`. These are
operator codings, not model inference. `commitment` is only a reported
commitment signal; it is not a payment receipt and records no money.
Preview first, then
append:

```powershell
python scripts/ingest_validation_replies.py --venture aean-beta `
  --replies data/private/validation-replies.txt --dry-run
python scripts/ingest_validation_replies.py --venture aean-beta `
  --replies data/private/validation-replies.txt
```

The script emits `pack_rows` you can paste into the table below. Dry-run
uses a temporary ledger copy, so its metric preview is projected and the
real ledger is untouched. A first-time coded reply is accepted only for
an alias that already has a real `send_completed` receipt; dry-run sends
do not qualify, which prevents a typo from inflating the reply numerator.
The write path adds registry-compatible evidence
fields for `reply_rate`,
`problem_confirm_rate` and `pilot_optin_rate`. If you miscoded a row,
add a correction with a fresh source id and pass `--correct`; the ledger
stays append-only, and the correction supersedes the earlier coded
evidence in metric counting instead of double-counting the contact. Use
the same correction path when the mailbox poller has already ingested
the uncoded reply. Formal metric closure remains a separate
approval-gated step through `scripts/venture_metric_close.py`.

## 4. The only table that matters right now

Fill rows as events happen. Use aliases (`c01`, `c02`, ...), never raw
contact details.

| Contact | Replied? | Interview? | Pain repeated? | Current workaround | Cost/time | Would pay? | Amount/commitment | Exact language / notes |
|---|---:|---:|---:|---|---|---:|---|---|
| c01 |  |  |  |  |  |  |  |  |
| c02 |  |  |  |  |  |  |  |  |
| c03 |  |  |  |  |  |  |  |  |
| c04 |  |  |  |  |  |  |  |  |
| c05 |  |  |  |  |  |  |  |  |
| c06 |  |  |  |  |  |  |  |  |
| c07 |  |  |  |  |  |  |  |  |
| c08 |  |  |  |  |  |  |  |  |
| c09 |  |  |  |  |  |  |  |  |
| c10 |  |  |  |  |  |  |  |  |

## 5. Decision rule after 20 contacted or 14 days, whichever comes first

- **Weak access or weak pain:** fewer than 5 of 20 warm contacts agree to
  talk. Stop or change the segment.
- **Wrong problem:** fewer than 3 interviewees describe a repeated, costly
  validation workflow. Stop or change the problem hypothesis.
- **No demand:** nobody commits money, a deposit or a concrete paid start
  after confirming the problem. Do not build the subscription product.
- **Continue signal:** at least 3 interviewees confirm repeated costly pain
  AND at least 1 person commits to the $29 pilot around a real decision.
  This is still only a first signal, not product-market fit.

These are cheap stop/pivot screens, not statistically precise estimates.
Do not replace them with a landing-page metric before direct conversations.

## 6. Minimum consent/privacy posture for these interviews

- tell people what the notes are for;
- collect only what is needed;
- use aliases in committed artifacts;
- honor stop/deletion requests;
- do not scrape or buy contact lists;
- do not make automated claims you cannot support.

Bring in professional privacy/legal review when there is a real pilot shape,
customer records, automated decisioning, payment flow or commercial claims —
not before ordinary customer-discovery conversations.
