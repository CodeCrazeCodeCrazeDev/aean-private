# review-gap — operator call kit (Task 2, laziest viable path)

Channel reality (evidence `a0d7e0ad82a829af`): none of the scanned
businesses publish an email — the published channel is the phone.
A call takes ~90 seconds and is one action vs. an email you still have
to send manually anyway.

**Note:** this changes the outreach proposal's channel from email to
phone — approve or veto below before dialing. The metric
(`outreach_reply_rate`) and prediction (0.20) still work: a "reply" is
any engaged response, channel-agnostic. Script says the same thing the
email did.

## 60-second discovery script

> "Hi — quick question, not a sales call. I was looking at {BUSINESS}'s
> review profiles and noticed some unhappy reviews never got a public
> reply. Is responding to reviews something you've decided to skip, or
> just haven't had time for? … Whatever the answer is helps me — I'm
> researching how local businesses handle this. Thanks for your time."

Their answer IS the data. Log it in `review-gap-outreach-log.json`
(`replied: true/false`, `pain_signal`, `reply_summary`).

## Call list (Dallas plumbing, sorted by review count)

| # | Business | Phone | Rating | Reviews | Notes |
|---|---|---|---|---|---|
| 1 | Cody & Sons Plumbing, Heating & Air | (214) 339-3401 | 4.8 | 22 | real site codyandsons.com |
| 2 | C & W Plumbing | (972) 845-8220 | 4.3 | 7 | has unanswered 1★ on Houzz — prime target |
| 3 | HEB Plumbing | (817) 283-0183 | 4.3 | 4 | has unanswered 2★ — prime target |
| 4 | Pardue Plumbing LLC | (469) 443-2807 | 5.0 | 5 | — |
| 5 | Legacy Plumbing | (469) 389-4020 | 5.0 | 4 | — |
| 6 | Dallas Plumbing Company | (214) 340-6300 | 5.0 | 2 | — |
| 7 | Red Wrench Plumbing, Red Oak TX | (972) 374-8554 | 5.0 | 1 | — |
| 8 | 911 Water Heater Allen | (945) 292-2367 | 5.0 | 1 | ⚠ franchise/spam pattern (blogspot site) |
| 9 | 911 Water Heater Plano | (469) 430-9598 | 5.0 | 1 | ⚠ same |
| 10 | Water Heater Rowlett TX | (972) 843-1103 | 5.0 | 1 | ⚠ same |
| 11 | 911 Water Heater Grand Prairie | (682) 268-1879 | 5.0 | 1 | ⚠ same |

Rows 8–11 look like a directory-spam franchise — include or exclude is
your call; excluding them is defensible (they're not independent local
SMBs). That leaves 7 clean targets — thin; grab more from
`review-gap-targets.json` or the flagged list (Legend Plumbing SA,
Culpepper New Braunfels — different metros but reachable).

## Stop rule (unchanged)
Stop at 40 contacts or 2 weeks. Any "not interested" ends it for that
business.
