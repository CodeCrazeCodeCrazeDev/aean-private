# Decision report — venture `review-gap`

- ledger: `data/ventures/review-gap.jsonl` (25 records), hash chain **VERIFIED**
- created: 2026-11-11 · business type: service · generated from observed records only (no simulated fields presented as fact)

## Evidence base

| id | basis | known_at | source | claim |
|---|---|---|---|---|
| `a921a73ecbdcc8c4` | reported_by_source | 2026-11-11 | ueni.com/blog/google-review-response-study | UENI analysis of 229,882 Google reviews of small businesses (18 months to Aug 2026): only 9.8% of one-star rev |
| `2a050c37f7de1d78` | reported_by_source | 2026-11-11 | smallbusinesscurrents.com/2026/10/09/the-silent-reputation-gap-costing-small-businesses-new-customers | Dental/medical-practice sample (4,098 negative reviews, reported Oct 2026): 52.8% of negative reviews had no o |
| `21c990e95525f0f5` | reported_by_source | 2026-11-11 | brightlocal.com/research/smb-report-enough-reviews | BrightLocal 2026 survey: 89% of consumers expect owner review responses; 42% unlikely to use a business that i |
| `f8a486298e325a57` | inferred | 2026-11-11 | scan-synthesis-2026-11-11 | Mature DIY review-management software exists (BrightLocal, Podium, Vendasta) yet the majority of negative revi |
| `4283c3aa9d6560c2` | inferred | 2026-11-11 | https://www.houzz.com/professionals/plumbers/c/Houston--TX | Houzz scan: 14 profiles fetched, 1 flagged as likely having negative reviews (rating<4.9, reviews>=3) |
| `7fba95a9c136af7f` | inferred | 2026-11-11 | https://www.houzz.com/professionals/plumbers/c/San-Antonio--TX,https://www.houzz.com/professionals/plumbers/c/Fort-Worth--TX | Houzz scan: 30 profiles fetched, 4 flagged as likely having negative reviews (rating<4.9, reviews>=3) |
| `a0d7e0ad82a829af` | observed | 2026-11-11 | houzz profile->business website scrape via scripts/build_send_kit.py 2026-11-11 (targets in data/ventures/review-gap-targets.json) | Contact-channel scan: 0 of 6 Dallas plumbing business websites publish a public email; all 11 scanned business |

## Decision cards

### `ef52aa3e15f42bd6` — metric `wp_negative_review_unanswered_rate`
**Hypothesis:** Small software businesses (WordPress plugin teams) also leave a substantial share of 1-2 star review topics publicly unanswered; if the ignore-bad-reviews pattern generalizes beyond local SMBs, a fetchable population will show near-majority unanswered

- preregistered prediction: **0.4** → realized **0.0** (wordpress.org/support/plugin/wpforms-lite/reviews filter=1+filter=2, coded 2026-11-11: 25 most recent 1-2 star topics, 0 unanswered (staff roles verified: Plugin Support badge / internal ticket refs); confounder noted: wp.org reviews ARE the support channel, observed 2026-11-11) — error 0.40
- alternatives: use Shopify app developer replies instead; use Google Play developer replies instead; skip proxy, go straight to operator-coded Google Maps sample
- cost cap: $0.0 (approved: $0.0)
- failure modes: role badges unreadable in fetched HTML; fewer than 10 recent 1-2 star topics exist; plugin team replies only via private channels; sample biased by recent support surges
- would change decision if: unanswered rate below 0.15 would suggest small software businesses already respond reliably and the gap may be local-SMB-specific
- stop rule: code the 25 most recent 1-2 star review topics for wordpress.org plugin wpforms-lite; a topic counts unanswered if no reply participant carries a plugin contributor/support-staff role; stop at 25 or when exhausted
- evidence: `a921a73ecbdcc8c4`, `2a050c37f7de1d78`
- review: **APPROVED by devin-agent** · permissions: ['read-only public web fetches']
- linked artifacts: 

### `89fc979f4e579bda` — metric `google_maps_unanswered_negative_rate`
**Hypothesis:** Among the 20 most-reviewed plumbing/HVAC businesses in the operator's metro, the majority of recent <=2-star Google reviews have no public owner response, consistent with UENI 0.90 (1-star all-SMB) and dental 0.53

- preregistered prediction: **0.75** → **awaiting real result**
- alternatives: code salons instead; code operator-visible platform other than Google; rely on published studies only
- cost cap: $0.0 (approved: $0.0)
- failure modes: metro unrepresentative; owner responses hidden by platform UI; fewer than 40 <=2-star reviews in sample; coding inconsistency
- would change decision if: realized below 0.40 weakens the adoption-gap premise; above 0.85 supports the done-for-you wedge
- stop rule: operator codes up to 3 most recent <=2-star reviews from each of the 20 most-reviewed plumbing/HVAC businesses in their metro on Google Maps; unanswered = no visible Response-from-owner; stop at 20 businesses or when n>=40 coded reviews
- evidence: `a921a73ecbdcc8c4`, `2a050c37f7de1d78`, `21c990e95525f0f5`
- review: **APPROVED by peterson** · permissions: ['operator manually views public Google Maps pages; agent has no access']
- linked artifacts: market-brief-v1

### `156ca194c07189ae` — metric `outreach_reply_rate`
**Hypothesis:** Discovery outreach to local service businesses about unanswered reviews earns replies at rates similar to reply-time's outreach estimate (agent estimate pending operator correction)

- preregistered prediction: **0.2** → **awaiting real result**
- alternatives: do nothing; switch segment; phone outreach instead of email
- cost cap: $0.0 (approved: $0.0)
- failure modes: wrong channel; wrong segment; message reads as spam; sample too small
- would change decision if: reply_rate below 0.05, or replying owners report reviews never cost them jobs
- stop rule: stop after 40 sends or 2 weeks, whichever first; bounces excluded from denominator
- evidence: `21c990e95525f0f5`, `f8a486298e325a57`
- review: **APPROVED by peterson** · permissions: ['operator sends each message manually; agent never sends']
- linked artifacts: outreach-v1, brand-brief-v1, landing-copy-v1, pricing-options-v1, outreach-sequence-v1

### `3cf7d21d2e33bf74` — metric `houzz_negative_review_unanswered_rate`
**Hypothesis:** Houzz-listed local service businesses (plumbing/HVAC/GC, Dallas metro) leave a substantial share of <=3-star reviews publicly unanswered; Houzz pros are marketing-engaged (claimed profiles) so unanswered should fall between software-seller ~0.0 and all-SMB-Google ~0.90

- preregistered prediction: **0.55** → realized **0.75** (houzz.com Dallas plumbers+general-contractors listings p1-p4, coded 2026-11-11: 8 profiles (C&W, Triple Crown, HEB, Crescer, Goloudon, CFB, Tazzam, Pipkin), 4 negative reviews (<=2 stars), 3 unanswered; EARLY STOP vs preregistered rule (20 negs/40 profiles): negatives sparse on Houzz (most profiles 4.8-5.0); n=4 underpowered, convenience sample, not market rate, observed 2026-11-11) — error 0.20
- alternatives: operator-coded Google Maps sample (proposal 89fc979f4e579bda, approved, pending); Shopify app dev replies; abandon proxy and wait for operator coding
- cost cap: $0.0 (approved: $0.0)
- failure modes: too few <=3-star reviews on Houzz (platform skews positive); response markup invisible in fetched HTML; Houzz pros unrepresentative of SMB population; business responses present but attributed ambiguously
- would change decision if: unanswered below 0.20 even among marketing-engaged pros would suggest response behavior is cheap/common and the gap on Google may be platform-friction-specific; above 0.70 suggests gap persists even among engaged SMBs
- stop rule: fetch houzz.com Dallas-area plumber and general-contractor profiles until >=20 <=3-star reviews are coded or 40 profiles exhausted; unanswered = review shows no response attributed to the business
- evidence: `a921a73ecbdcc8c4`, `2a050c37f7de1d78`, `f8a486298e325a57`
- review: **APPROVED by devin-agent** · permissions: ['read-only public web fetches']
- linked artifacts: 

## Recommended next action

- `89fc979f4e579bda`: operator executes approved google_maps_unanswered_negative_rate experiment — operator codes up to 3 most recent <=2-star reviews from each of the 20 most-reviewed plumbing/HVAC businesses in their metro on Google Maps; unanswered = no visible Response-from-owner; stop at 20 businesses or when n>=40 coded reviews; log each send/reply per the operator checklist, then re-run this report to compare realized vs preregistered prediction.
- `156ca194c07189ae`: operator executes approved outreach_reply_rate experiment — stop after 40 sends or 2 weeks, whichever first; bounces excluded from denominator; log each send/reply per the operator checklist, then re-run this report to compare realized vs preregistered prediction.

## Operator sign-off

- [ ] I reviewed the evidence table and every claim's basis
- [ ] predictions shown are preregistered, not post-hoc
- [ ] I approve the recommended next action / will send outreach myself

Signature: ______  Date: ______