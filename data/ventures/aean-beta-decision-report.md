# Decision report — venture `aean-beta`

- ledger: `data/ventures/aean-beta.jsonl` (15 records), hash chain **VERIFIED**
- created: 2026-11-11 · business type: b2b_software · generated from observed records only (no simulated fields presented as fact)

## Evidence base

| id | basis | known_at | source | claim |
|---|---|---|---|---|
| `409fd68678d914cd` | inferred | 2026-11-11 | operator-hypothesis-1 | ICP: solo online founders (indie hackers, newsletter creators, small SaaS/tool builders) who lack a cofounder  |
| `fb2fe13b0364c669` | inferred | 2026-11-11 | operator-hypothesis-1 | Problem: solo founders spend founder-hours on evidence gathering, decision bookkeeping and routine operations  |
| `5f6440d1df316f3d` | inferred | 2026-11-11 | operator-hypothesis-1 | Offer: an operator-controlled AI co-founder - dated evidence ledger, costed experiment proposals, approval-gat |
| `4e9a196ee656ca2e` | reported_by_source | 2026-11-11 | public-research.db:web_sources:24 (en.wikipedia.org/wiki/Startup_company, retrieved 2026-11-11, sha-pinned) | In a sample of 101 unsuccessful startups, companies reported that experiencing one or more of five common fact |
| `862b70e56f3216c0` | reported_by_source | 2026-11-11 | public-research.db:web_sources:25 (paulgraham.com/ds.html, retrieved 2026-11-11, sha-pinned) | The most common unscalable thing founders have to do at the start is to recruit users manually. |
| `34c30ba47b0bebe5` | reported_by_source | 2026-11-11 | public-research.db:web_sources:25 (paulgraham.com/ds.html, retrieved 2026-11-11, sha-pinned) | The most common unscalable thing founders have to do at the start is to recruit users manually. |
| `707c750b4589eee1` | reported_by_source | 2026-11-11 | public-research.db:web_sources:5 (en.wikipedia.org/wiki/Customer_development, retrieved 2026-11-11, sha-pinned) | Customer development starts with the key idea that there are no facts inside your building so get outside to t |
| `4440f189e686862f` | reported_by_source | 2026-11-11 | public-research.db:web_sources:25 (paulgraham.com/ds.html, retrieved 2026-11-11, sha-pinned) | The feedback you get from engaging directly with your earliest users will be the best you ever get. |
| `51cdd79c7fafea64` | reported_by_source | 2026-11-11 | public-research.db:web_sources:5 (en.wikipedia.org/wiki/Customer_development, retrieved 2026-11-11, sha-pinned) | Customer development starts with the key idea that there are no facts inside your building so get outside to t |
| `e9354bfb3193d4b6` | reported_by_source | 2026-11-11 | public-research.db:web_sources:25 (paulgraham.com/ds.html, retrieved 2026-11-11, sha-pinned) | The feedback you get from engaging directly with your earliest users will be the best you ever get. |

## Decision cards

### `7fa02021953d7d40` — metric `reply_rate`
**Hypothesis:** Warm or invited contacts will reply to a short research email about founder validation workflows

- preregistered prediction: **0.2** → **awaiting real result**
- alternatives: do nothing; ask in founder communities instead; run a survey
- cost cap: $0.0 (approved: $—)
- failure modes: warm list too small; contacts outside ICP; emails land in spam; research ask too vague
- would change decision if: reply_rate below 0.05
- stop rule: stop after 20 delivered sends or 14 days after last send, whichever first
- evidence: `34c30ba47b0bebe5`, `4440f189e686862f`, `5f6440d1df316f3d`
- review: **not yet approved** · permissions: ['email_send']
- linked artifacts: 

### `5c4543800bee009b` — metric `problem_confirm_rate`
**Hypothesis:** Replies will describe a validation or ops burden consistent with the operator problem hypothesis

- preregistered prediction: **0.4** → **awaiting real result**
- alternatives: different ICP; burden real but weak; burden real but different in kind
- cost cap: $0.0 (approved: $—)
- failure modes: replies polite but empty; burden described differently than hypothesized; coding bias - operator codes, not the model
- would change decision if: fewer than 1 in 4 replies describe the burden
- stop rule: close when all received replies are coded or 14 days after last reply
- evidence: `707c750b4589eee1`, `fb2fe13b0364c669`
- review: **not yet approved** · permissions: ['email_send']
- linked artifacts: 

### `f9380ae70a02a198` — metric `pilot_optin_rate`
**Hypothesis:** Some replying founders will opt in to hear about or try an evidence-first cofounder product

- preregistered prediction: **0.15** → **awaiting real result**
- alternatives: landing-only interest signal; different offer framing; defer product to services
- cost cap: $0.0 (approved: $—)
- failure modes: interest is curiosity not intent; ICP mismatch; pitch too early in relationship
- would change decision if: pilot_optin_rate below 0.05
- stop rule: close when all received replies are coded or 14 days after last reply
- evidence: `4e9a196ee656ca2e`, `5f6440d1df316f3d`
- review: **not yet approved** · permissions: ['email_send', 'page_deploy']
- linked artifacts: 

### `3f07b6fe47d405d5` — metric `signup_rate`
**Hypothesis:** A consent-first waitlist page will convert a measurable share of referred visitors

- preregistered prediction: **0.1** → **awaiting real result**
- alternatives: direct outreach only; community post with form; skip waitlist, book calls
- cost cap: $0.0 (approved: $—)
- failure modes: no referrer denominator - Netlify free tier analytics are limited; if visits cannot be counted the metric becomes signups-per-invite; copy does not communicate consent-first framing
- would change decision if: signup_rate below 0.02
- stop rule: stop after 200 qualified visits or 30 days
- evidence: `4e9a196ee656ca2e`, `34c30ba47b0bebe5`
- review: **not yet approved** · permissions: ['page_deploy']
- linked artifacts: 

## Recommended next action

- no approved-open proposals; draft the next experiment or close the venture.

## Marketplace & approvals

- catalog `data/marketplace`: packages — draft 1; 0 invalidating claims; 0 listed with stale deps

## Operator sign-off

- [ ] I reviewed the evidence table and every claim's basis
- [ ] predictions shown are preregistered, not post-hoc
- [ ] I approve the recommended next action / will send outreach myself

Signature: ______  Date: ______