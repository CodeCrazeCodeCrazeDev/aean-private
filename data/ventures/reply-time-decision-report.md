# Decision report — venture `reply-time`

- ledger: `data/ventures/reply-time.jsonl` (14 records), hash chain **VERIFIED**
- created: 2026-10-12 · business type: service · generated from observed records only (no simulated fields presented as fact)

## Evidence base

| id | basis | known_at | source | claim |
|---|---|---|---|---|
| `84d8449a53bb988f` | reported_by_source | 2026-10-12 | thepathlesstraveled.beehiiv.com/p/31-the-cheapest-customer-you-will-ever-book | Operator-reported Sept 2026 actuals from home-services newsletter: AI agent books 65% of lead calls autonomous |
| `383c167cb63c6904` | reported_by_source | 2026-10-12 | learn.fluxath.com/articles/missed-call-bad-review-pipeline-local-service | Industry analysis article reports well over half of calls to service businesses go unanswered during business  |
| `976137f6afe84ca6` | observed | 2026-10-12 | apps.shopify.com/appointly/reviews?page=1 | 10 most recent Apntly reviews (Sep 11-Oct 8 2026, read 2026-10-12): 10/10 five-star; 10/10 explicitly cite sup |

## Decision cards

### `33fa3fb79276da05` — metric `responsiveness_mention_rate`
**Hypothesis:** Responsiveness/speed is a primary stated purchase criterion for SMB appointment-booking tooling; if so, the same signal seen on Apntly page 1 will replicate across fresh unseen reviews

- preregistered prediction: **0.55** → realized **0.55** (apps.shopify.com/appointly/reviews?page=2 + apps.shopify.com/appointments-and-bookings/reviews?page=1 (n=20, k=11 strict coding; k=12 incl borderline), observed 2026-10-12) — error 0.00
- alternatives: do nothing and treat page-1 result as sufficient; interview 5 local tradespeople directly instead; test a different pain (pricing) first
- cost cap: $0.0 (approved: $0.0)
- stop rule: stop after 20 coded reviews from unviewed pages (Apntly page 2 + one other booking app page 1); if fewer than 20 unviewed reviews exist, report actual n
- evidence: `84d8449a53bb988f`, `383c167cb63c6904`, `976137f6afe84ca6`
- review: **APPROVED by devin-agent** · permissions: ['none recorded']
- linked artifacts: coding-rule-v1

### `3f566cc4e00fb6a6` — metric `reply_rate`
**Hypothesis:** Outreach reply_rate among local service-business owners; predicted 0.20 is an AGENT estimate pending operator correction

- preregistered prediction: **0.2** → **awaiting real result**
- alternatives: do nothing; switch to email-only; different segment
- cost cap: $0.0 (approved: $0.0)
- failure modes: wrong channel; wrong segment; message reads as spam; sample too small
- would change decision if: reply_rate below 0.05 or owners report no lost work to slow replies
- stop rule: stop after 40 sends or 2 weeks, whichever first
- evidence: `84d8449a53bb988f`, `383c167cb63c6904`, `976137f6afe84ca6`
- review: **APPROVED by peterson** · permissions: ['none recorded']
- linked artifacts: outreach-v1, fieldwork-pack-v1

### `8348e5f4c61feaa5` — metric `lost_work_self_report_rate`
**Hypothesis:** Among owners who reply to outreach, at least half self-report losing booked work to missed or slow calls; predicted 0.50 is an AGENT estimate pending operator correction

- preregistered prediction: **0.5** → **awaiting real result**
- alternatives: do nothing; rely on review-site data only; different segment
- cost cap: $0.0 (approved: $0.0)
- failure modes: reply bias; yes-saying; vague question wording; sample too small
- would change decision if: fewer than 1 in 4 replying owners report lost work
- stop rule: stop after 40 sends or 2 weeks, whichever first
- evidence: `84d8449a53bb988f`, `383c167cb63c6904`, `976137f6afe84ca6`
- review: **APPROVED by peterson** · permissions: ['none recorded']
- linked artifacts: 

## Recommended next action

- `3f566cc4e00fb6a6`: operator executes approved reply_rate experiment — stop after 40 sends or 2 weeks, whichever first; log each send/reply per the operator checklist, then re-run this report to compare realized vs preregistered prediction.
- `8348e5f4c61feaa5`: operator executes approved lost_work_self_report_rate experiment — stop after 40 sends or 2 weeks, whichever first; log each send/reply per the operator checklist, then re-run this report to compare realized vs preregistered prediction.

## Operator sign-off

- [ ] I reviewed the evidence table and every claim's basis
- [ ] predictions shown are preregistered, not post-hoc
- [ ] I approve the recommended next action / will send outreach myself

Signature: ______  Date: ______