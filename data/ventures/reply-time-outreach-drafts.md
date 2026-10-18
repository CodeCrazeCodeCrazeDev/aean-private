# reply-time — outreach drafts (operator review required; never sent autonomously)

Venture: reply-time (missed-call / speed-to-lead tooling for local service businesses).
Purpose: customer-discovery micro-experiment. One question per message. No pitch.
Preregistered metric suggestion: reply_rate among owners, and share who
self-report losing booked work to slow replies/missed calls.
Stop rule: stop after 40 sends or 2 weeks, whichever first.

Send these BY HAND from your own account/number to people you can reach.
Edit to sound like you — they should not read like a form letter.

---

## 1. Warm contact / acquaintance in a trade

Hey [name] — quick question about your business. When you miss a call
from a new customer, how often do they end up booking with someone else?
I'm looking into this and would love your honest take, even a rough
guess helps.

## 2. Cold SMS to a tradesperson (plumber/HVAC/electrician)

Hi [name], I run a small project studying how local [plumbers/hvac]
handle missed calls. Honest question — when a customer call goes
unanswered, do you think you lose the job? If you have 30 seconds I'd
love a yes/no and a rough guess at how often. Thanks either way.

## 3. Cold email variant

Subject: quick question about missed calls at [business name]

Hi [name],
I'm researching how often service businesses lose bookings to
unanswered calls. Not selling anything — genuinely collecting numbers.
If you had to guess: what % of your missed calls turn into lost jobs?
A one-line answer is plenty.

## 4. Trade-group / forum comment or DM (Facebook group, Nextdoor, Reddit r/smallbusiness)

Question for the trades here: when you can't answer the phone (on a job,
after hours), what happens to that caller in your experience — do they
wait, call back, or ring the next guy? Trying to gauge how much booked
work evaporates this way.

## 5. Follow-up for anyone who replies

Appreciate it — that matches what I'm hearing elsewhere. One more if
you're game: would something that instantly texts the caller back
("sorry, on a job — can you tell me what you need?") change the answer
for you, or do people just move on no matter what?

---

## Recording outcomes

Each send + reply goes into the venture ledger:

    PYTHONPATH=. python scripts/venture_cycle.py evidence --venture reply-time \
      --claim "owner X replied: <verbatim or summary>" \
      --source-id outreach-<n> --observed-at <YYYY-MM-DD> --known-at <YYYY-MM-DD> \
      --basis observed

Then preregister the aggregate prediction BEFORE the replies are in,
and record realized vs predicted with `result`.
