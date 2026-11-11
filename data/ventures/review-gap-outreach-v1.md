# Outreach draft `outreach-v1` — customer discovery (NOT sent — requires operator approval per message)

Target: owner-operated plumbing/HVAC/electrical businesses with ≥15 Google reviews and at least one unanswered ≤3★ review visible.

Send channel: email or Google Business message. Manual send, one per business, no automation.

---

Subject: quick question about your Google reviews

Hi [first name],

I was looking at [business name]'s Google profile while researching [city] plumbers — solid ratings, clearly doing something right.

I noticed a couple of negative reviews from [month/season] that never got a public response. Honest question, no pitch: is responding to reviews just not worth your time, or is it one of those things that keeps slipping?

I ask because I'm researching whether local service businesses lose real jobs to unanswered reviews — most owners I talk to say [they don't have time / they didn't realize it mattered / pick what fits]. Would love 2 minutes of your honest take either way.

— [operator name]

---

## Coding rule for replies (operator codes; agent never reads intent)

- `reply`: any human response received within 14 days of send (any content, including "not interested")
- `no_reply`: 14 days elapsed, nothing received
- `bounce`: delivery failure — excluded from denominator
- Log each send as `outreach-N-send` evidence and each outcome as `outreach-N` (reply / no_reply / bounce), matching the `venture_metric_close.py` convention
