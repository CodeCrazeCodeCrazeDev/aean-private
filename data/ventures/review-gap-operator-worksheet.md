# review-gap — operator worksheet (the two gates only you can execute)

Everything below is pre-staged so your manual work lands in the ledger
with correct provenance. Two tasks, ~40 min total.

---

## Task 1 — Google Maps coding → proposal `89fc979f4e579bda`

**Locked prediction: 0.75** unanswered rate on recent ≤2★ Google reviews.
You cannot change the prediction now — only measure it.

### Protocol (from the proposal's stop rule)
1. Google Maps, your metro: search "plumber" — take the **20
   most-reviewed** plumbing/HVAC businesses (sort by review count,
   skip chains/franchises if they dominate).
2. Per business: open Reviews → "Lowest" → code the **3 most recent
   ≤2-star reviews** (fewer if that's all that exist).
3. Per review, one Y/N: does it have a visible **"Response from the
   owner"**? (Any response counts, regardless of quality.)
4. Stop at 20 businesses or ≥40 coded reviews, whichever first.

### Fill this JSON as you code — then hand it back
Save as `data/ventures/review-gap-maps-coding.json` (template next to
this file). One object per business:

```json
[
  {"business": "Name", "profile_url": "maps.google.com/...",
   "negatives_coded": 3, "unanswered": 2},
  {"business": "...", "profile_url": "...", "negatives_coded": 0,
   "unanswered": 0}
]
```

I'll ingest it as evidence + record the result on the proposal —
**do not** round or summarize; I compute the rate from your raw counts.

---

## Task 2 — Outreach sends → proposal `156ca194c07189ae`

**Locked prediction: 0.20** reply rate. Copy: `review-gap-outreach-sequence-v1.md`
(3-touch; Touch 2/3 only if no reply / if engaged).

### Protocol (from the proposal's stop rule)
- Send Touch 1 to up to **40** local service businesses (plumbing/HVAC
  first; same businesses you coded in Task 1 is *fine and efficient* —
  disclosure line already in the copy: "I was looking at your profile").
- Personalize `{name}` / `{business}` / `{sender}` only. Do not add
  claims — no invented results, no scarcity.
- **Stop at 40 sends or 2 weeks**, whichever first. Bounces excluded
  from the denominator. Any "not interested" kills the sequence for
  that business.
- Space sends; this is manual labor by design — your judgment is the
  deliverability safeguard.

### Fill this JSON as replies arrive
Save as `data/ventures/review-gap-outreach-log.json`:

```json
[
  {"business": "Name", "sent_at": "2026-11-1X", "channel": "email",
   "bounced": false, "replied": true, "reply_at": "2026-11-1X",
   "reply_summary": "asked what it costs / said they handle it / angry", 
   "pain_signal": "reviews never cost jobs|no time|didn't know"}
]
```

I'll ingest it and record `outreach_reply_rate` from your raw log —
replies that mention reviews "never cost jobs" count for the metric AND
as disconfirming evidence per the would-change clause.

---

## What happens after

- Maps rate **< 0.40** → adoption-gap premise weakens; recommend
  shelving review-gap or pivoting wedge (recorded against
  `what_would_change`, not vibes).
- Maps rate **≥ 0.40** AND reply rate **≥ 0.05** → next gate: Option C
  free pilot (pricing-options-v1.md) → real willingness-to-pay data.
- Reply rate **< 0.05** → segment/channel problem, not necessarily
  demand problem; one re-test allowed with a different channel before
  the venture stalls.

*Everything in this session was read-only or draft. These two tasks are
the first real-world actions in the venture's life.*
