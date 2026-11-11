# Market brief — `review-gap` (draft, for operator review)

**Buyer:** owner-operated local service businesses (initial segment: plumbing/HVAC — same buyer as `reply-time`, potential outreach-list overlap).
**Pain:** negative Google reviews sit publicly unanswered; prospective customers read silence as indifference.

## Evidence base (see ledger for full records)

| Claim | Basis | Source |
|---|---|---|
| 9.8% of 1-star Google reviews get an owner reply; 19.5-day avg lag (n=229,882, to Aug 2026) | reported_by_source | ueni.com |
| 52.8% of 4,098 negative reviews unanswered; 76.8% of dental practices had ≥1 | reported_by_source | smallbusinesscurrents.com |
| 89% of consumers expect responses; 42% avoid businesses that ignore reviews; only 51% of owners respond | reported_by_source | brightlocal.com |
| Gap is adoption/execution, not tool availability (BrightLocal/Podium exist) | **inferred** | scan synthesis |
| WPForms answers 25/25 recent 1-2★ review topics — gap does NOT generalize to all small businesses | **observed** (measured this session, n=25) | wordpress.org |

## What the measured result means

Preregistered 0.40 unanswered → realized **0.00**. The "ignore bad reviews" pattern is NOT universal: where reviews live inside the support channel (wordpress.org forums), response is near-total. The gap lives where reviews are a *marketing surface* (Google/Yelp) disconnected from operations. This sharpens the wedge — it does not yet prove SMB willingness to pay.

## Offer hypothesis (draft-only)

Done-for-you review response service: monitor Google profile, draft professional responses to every ≤3★ review within 48h, owner approves via one-tap. Not DIY software — execution as a service. Price hypothesis: $99–199/mo (to be tested, not asserted).

## Next experiments (preregistered in ledger)

1. `google_maps_unanswered_negative_rate` — operator codes ≤3 recent ≤2★ reviews from 20 most-reviewed plumbing/HVAC businesses in operator's metro. Predicted 0.75 unanswered. Min n=40.
2. `outreach_reply_rate` — operator sends discovery email (draft attached, `outreach-v1`) to local service businesses. Predicted 0.20. 40 sends / 2 weeks.

## What would kill this

- Realized unanswered rate <0.40 in the market segment (gap smaller than sources suggest)
- Outreach reply rate <0.05 (pain not felt or channel wrong)
- Owners who reply report reviews don't affect bookings (pain not monetizable)
